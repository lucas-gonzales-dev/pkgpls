"""Run a command until the system has what it needs: `pkgpls run --install -- pip install ...`.

An agent that predicts, installs, builds, reads the error and tries again pays for its whole
conversation at each step. This is one step, and its output is short. Only `--install` installs,
and only packages that the package manager takes from the distribution's own signed repositories.
"""

from __future__ import annotations

import contextlib
import functools
import json
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from queue import Queue
from threading import Condition
from typing import IO, Any, NamedTuple

from . import processor, turns
from .distro import Distro, find_distro
from .hook import is_root
from .memory import free as _free
from .memory import watched
from .modules import VIRTUALENV, needs_system_python
from .named import as_called
from .needs import BESIDE, RECIPES, is_manifest, named, needs_of, projects_in
from .sources import (
    COMPILED,
    IN_WHEEL,
    MANY_FILES,
    NO_CONFIGURE,
    OLD_CYTHON,
    ONE_BY_ONE,
    QMAKE,
    REQUIREMENT,
    RUNS,
    TOGETHER,
    WITH_TORCH,
    declared_by,
    names_of_source,
    release_without,
    released,
    releases_of,
    source_of,
    tag_with,
    unpacked,
)
from .survey import errors_in, logged_errors, one_of_each, provider, wrong_versions
from .verify import OFFICIAL, Check, verify
from .words import packages_named

MAX_ROUNDS = 12  # each one had something new done about it
MAX_READ = 4 * 1024 * 1024  # the end of a log, where the error is
TAIL = 25  # lines shown of a command that still fails
TAIL_OF_EACH = 6
MAX_REFUSED = 3
ELSEWHERE = 15  # lines shown of a log that is not this one, for each part that failed
_OTHER_LOG = re.compile(r"(?<!\S)(/\S*/(?:mkmf|\.cpanm/work/[\d.]+/build)\.log)(?!\S)")
_CPANM_FAILED = re.compile(
    r"^-> FAIL (?:Configure failed for|Installing) (\S+?)(?: failed)?\. ", re.M
)
# The part that failed, in the words of cpanm, gem and Bundler
_PART_FAILED = (
    (
        "cpan",
        re.compile(r"! (?:Configure failed for|Installing) ([\w-]+?)-v?\d[\w.]* ?(?:failed)?\."),
    ),
    ("cpan", re.compile(r"! Installing ([\w:-]+) failed\.")),
    ("cpan", re.compile(r"! Bailing out the installation for ([\w-]+?)-v?\d")),
    ("cran", re.compile(r"ERROR: (?:configuration|compilation) failed for package .([\w.]+).")),
    ("gem", re.compile(r"Error installing ([\w-]+):")),
    ("gem", re.compile(r"An error occurred while installing ([\w-]+) \(")),
)
_AS_SOURCE = re.compile(r"\s--platform[= ]ruby\b")
_NATIVE = re.compile(r"Failed to build gem native extension")
_R_INSTALLS = re.compile(r"install\.packages\(\s*(?:pkgs\s*=\s*)?(c\([^()]*\)|[\"'][\w.]+[\"'])")
_R_NAME = re.compile(r"[\"']([A-Za-z][\w.]*)[\"']")
_R_FAILED = re.compile(
    r"(?:installation of )?package .([\w.]+). (?:had non-zero exit status|is not available)"
)
_R_MANY_FAILED = re.compile(
    r"installation of (?:\d+ packages failed:|one or more packages failed,\s+probably)"
    r"\s+(.[\w.]+.(?:,\s+.[\w.]+.)*)"
)
_R_ERROR = re.compile(r"^ERROR: .{1,200} for package .([\w.]+).$", re.M)
_R_LOCKED = re.compile(
    r"failed to lock directory .(/[^\n]+?). for modifying\s+Try removing .(/[^\n]+?).$", re.M
)
_R_DONE = re.compile(r"^\* DONE \(([\w.]+)\)$", re.M)
MAX_SCRIPT = 1 << 16
_R_CRAN = "https://cloud.r-project.org"
_R_REPOSITORY = re.compile(r"repos\s*=\s*(?:c\([^()\"']*)?[\"'](https?://[^\"'\s]+)[\"']")
# Which of these and of what they depend on are to be compiled here
_R_ASKS = """a <- commandArgs(TRUE); db <- available.packages(repos = a[1]); a <- a[-1]
d <- unique(c(a, unlist(tools::package_dependencies(a, db, recursive = TRUE))))
d <- intersect(setdiff(d, setdiff(rownames(installed.packages()), a)), rownames(db))
cat("to compile:", d[db[d, "NeedsCompilation"] %in% "yes"], fill = 1e6)"""
# In the place of the user's own, that it reads first
_R_PROFILE = """for (p in c(".Rprofile", "~/.Rprofile")) if (file.exists(p)) {{ source(p); break }}
if (is.null(getOption("Ncpus"))) options(Ncpus = {})
"""
_R_USER = "R_PROFILE_USER"
_FOR_R = ("bin:gcc", "bin:g++", "bin:gfortran", "bin:make", "-lblas", "-llapack")
_R_HEADERS = {"alpine": "R-dev"} | dict.fromkeys(
    ("fedora", "rhel", "amazonlinux", "opensuse", "tumbleweed"), "R-core-devel"
)
_OF_BUNDLER = ("Gemfile.lock", "Gemfile")
_TESTS_FAILED = re.compile(
    r"^(?:Result: FAIL|Failed \d+/\d+ test programs|Bailout called\.)|\btest_dynamic\] Error", re.M
)
_CPANM_SAYS = re.compile(r"(?<!\S)! Installing ([\w:-]+) failed\.")
_TESTS_RAN = re.compile(r"^PERL_DL_NONLAZY=|^t/\S+\.t \.{2,}|\btest_\w+\] Error", re.M)
ONLY_TESTS = (
    "{0} compiled, and only its own tests failed, see above. If they do not matter here, as those"
    " that want a screen: cpanm --notest {1}"
)
_OF_TERMINAL = re.compile(r"\$?\bTERM\b|\bterminfo\b|\bTerm(?:cap|info)?\.pm\b|::Term\b")
# Ruby gives pkg-config one word, "--libs --static", for the gems that build a library of their own
_TWO_IN_ONE = re.compile(r"[Uu]nknown option (?:-- )?-{0,2}[\w-]+ --[\w-]+")
_PKG_CONFIG = """#!/bin/sh
for word do
    shift
    case $word in
        --*" --"*) set -- "$@" $word ;;
        *) set -- "$@" "$word" ;;
    esac
done
exec {} "$@"
"""
_AT_ONCE, MAX_TESTS = "HARNESS_OPTIONS", 8  # how many files of tests Perl runs at the same time
# DBD::Sybase: "Please set SYBASE in CONFIG, or set the $SYBASE environment variable"
_WANTS_FOLDER = re.compile(
    r"\b[Ss]et (?:the |your )?\$?(SYBASE|[A-Z][A-Z0-9_]*_(?:HOME|DIR|ROOT|PREFIX))\b"
    r"[^\n]{0,40}\benvironment variable"
)
MAX_OF_RECIPE = 6  # a longer one is of a program that has a module besides, as pcp's with its Qt
NOT_ALL = "this command installed {0}, and not {1}: only that is left to do"
# What pip writes around the error of a build, and Python around the line that raised it
_FRAME = re.compile(
    r'^[ \t]*File "[^"\n]*(?:/pip/|pip-build-env)[^\n]*\n(?:(?![ \t]*File ")[ \t]+[^\n]*\n)?', re.M
)
_NOISE = re.compile(
    r"^\s*(?:[~^\s|]+$|[\u00d7│╰]|\[end of output\]|\[notice\]|(?:note|hint): (?:See above|This )"
    r"|error: (?:subprocess-exited-with-error|metadata-generation-failed|failed-wheel-build)"
    r"|(?:ERROR: )?Failed (?:to build|building wheel)|Traceback \(most recent"
    r"|(?:\S*-)?(?:gcc|g\+\+|cc|c\+\+|clang|clang\+\+) -|error: Command '?\["
    r"|--(?:with|without|srcdir|curdir|ruby)\b|-{5,}$|extconf failed, exit|Gem files will remain"
    r"|Results logged to |To see why this extension failed|# [\d.]+ s$|# /\S+/mkmf\.log, from "
    r"|(?:Collecting|Downloading|Using cached) |.*(?:: started|finished with status '\w+')$)"
)
_ERROR = re.compile(
    r"\berror\b[^\w]*:|Error: |Exception: |^\s*CMake Error at "
    r"|\*\*\* (?!scikit-build|Configuring |Building |Installing |CMake )"
    r"|: command not found|\bcannot find |^\s*\S+:\d+:\d+: .* not found$",
    re.I,
)
_SURELY = re.compile(r"fatal error: Killed signal|^\s*thread '.*' .*panicked at ")
# A line of source with the word in it, and what a tool says of another program's failure
_NOT_THE_ERROR = re.compile(
    r"\s*(?:#|\d+ \||...<\d+ lines>)|.*(?:Subprocess failed$|\braise |\*\*\* \[)"
)
# A Python project that another one imports and does not declare: no system package is the cause
_PYTHON_ONLY = re.compile(r"No module named '([\w.]+)'")
MAX_WIDTH = 300
# pip's options that take the next word, which is then not a project
_PIP_VALUES = {"-c", "-t", "-i", "-f", "--no-binary", "--only-binary", "--index-url", "--target"}
_PIP_VALUES |= {"--extra-index-url", "--find-links", "--constraint", "--prefix", "--root"}
_PIP_VALUES |= {"--python", "--progress-bar", "--cache-dir", "--config-settings", "--log"}
# And those that change what is built, not where it goes
_BUILD_OPTIONS = {"-c", "-i", "-f", "--no-binary", "--only-binary", "--index-url", "--constraint"}
_BUILD_OPTIONS |= {"--extra-index-url", "--find-links", "--config-settings", "--cache-dir"}
MEMORY_OF_A_FILE = 520 * 1024 * 1024  # the largest of 48 files of C++ took 469 MB
MEMORY_OF_A_BUILD = 1536 * 1024 * 1024  # what takes more is seen by memory.py in time
WAIT = 5  # seconds between two looks at the free memory
_NOT_TO_BE_KILLED = {"sudo", "apt-get", "dnf", "yum", "zypper", "pacman", "apk", "xbps-install"}
MAX_WIDE = 4
PATIENCE = 20  # seconds without news of the last builds, to install those that are ready
LONG = 120  # seconds of a build that is not repeated only to see
# The package manager's own lists, which a new container does not have
_REFRESH = {"debian": "apt-get update -q", "ubuntu": "apt-get update -q"}

# Another index than PyPI's own: what it has under a name is not known here
_INDEX = ("-i", "--index-url", "--extra-index-url", "-f", "--find-links", "--no-index")
# A build says which of these it lacks, and its log speaks of them when it does not
_TOOLS = {"cmake", "swig", "gfortran", "pkgconf", "bison", "flex", "nasm", "yasm", "gperf", "git"}
_TOOLS |= {"autoconf", "automake", "libtool"}
_AUTOTOOLS = ("autoreconf", "automake", "libtoolize")
_FAILED = re.compile(r"Failed building (?:wheel|editable) for (\S+)")

# Debian and Fedora end the name with Python's version, and openSUSE does not. Seen with py3exiv2
_BOOST = "-lboost_python"
_LIBRARY_FOLDERS = ("/usr/lib64", "/usr/lib", "/usr/lib/*-linux-gnu")
BOOST_PYTHON = (
    "The linker looks for lib{0}.so. If this system has Boost.Python under another name (ls"
    " /usr/lib*/libboost_python*.so) for the same Python, give it that name in a folder of yours:"
    " mkdir -p ~/lib && ln -s THE_FILE ~/lib/lib{0}.so, and run this again with"
    " LIBRARY_PATH=~/lib before it."
)

# What an old setup.py imports, and its project does not declare. A fixed list: a name read in an
# error must not choose what is taken from PyPI. setuptools 81 took pkg_resources out
_UNDECLARED = re.compile(
    r"No module named '(numpy|scipy|Cython|pybind11|pkg_resources|torch)(?:\.[.\w]+)?'"
)
# Or in the project's own words: urh, and theseus-ai
_SAID_NEEDED = re.compile(
    r"^\W*pip3? install [\w ]*?\b(numpy|scipy|Cython|pybind11)\b"  # ncvis
    r"|\b(?:need|requires?|install) (Cython)\b|\brequires (?:Py)?(torch)\.?[ \t]*$",
    re.I | re.M,
)
# Or it declares what PyPI does not have, and pip stops there: eqcorrscan asks for pkg-resources,
# os, sys and glob, that come with setuptools and with Python
_NOT_ON_PYPI = re.compile(r"No matching distribution found for ([\w.-]+)")
# Since Python 3.13 what exec() makes in a function is not in its locals(), where the setup.py of
# mmcv, and of others that took it from there, looks for its version
_LOST_IN_EXEC = re.compile(r"KeyError: '_*version_*'", re.I)
FOR_A_BUILD = """\
import builtins, os, re, site, sys
# A folder of PYTHONPATH is not one of packages: its .pth files are not read, and cmeel's says where
# the rest of its packages is (coal)
site.addsitedir(os.path.dirname(os.path.abspath(__file__)))
_exec = builtins.exec
def exec(code, *spaces, **more):
    if isinstance(code, str) and "setup" in code:
        code = re.sub(r"([<>]=?\\s*\\d+(?:\\.\\d+)*)\\.\\*", r"\\1", code)
    if spaces or more:
        return _exec(code, *spaces, **more)
    frame = sys._getframe(1)
    names = frame.f_locals
    in_function = sys.version_info >= (3, 13) and frame.f_code.co_flags & 1
    made = dict(names) if in_function else names
    _exec(code, frame.f_globals, made)
    if in_function:
        names.update(made)
builtins.exec = exec
if os.environ.get("PKGPLS_CYTHON_2"):
    try:
        from Cython.Compiler.Options import _directive_defaults as _rules
        _old = {"cpow": True, "legacy_implicit_noexcept": True}
        _rules.update({name: rule for name, rule in _old.items() if name in _rules})
    except ImportError:
        pass
"""
# What Cython 3 changed in the language, and keeps an option for: what a power of two numbers is,
# and whether a function that says nothing of exceptions can raise one (tkwant)
_OLD_RULES = "PKGPLS_CYTHON_2"
_OF_CYTHON_2 = re.compile(
    r"\.p(?:yx|xd|xi):\d+:\d+: (?:complex types are unordered"
    r"|Cannot assign type .{1,300}Exception values are incompatible)"
)
# It asks for a pybind11 from before this Python, whose own headers do not compile (pp-sketchlib)
_OLD_PYBIND11 = re.compile(r"/pybind11/\w+\.h:\d+:\d+: error: .*Py(?:Frame|Code|Thread)[OS]")
# An asterisk after >= was let through, and no release of packaging since 22 takes it: ylearn
_OLD_SPECIFIER = re.compile(r"Invalid specifier: '\s*[<>]=?\s*[\d.]+\.\*")
NEEDS = "does not declare that its build needs {0}"
_WHY_APART = {
    _OLD_RULES: "was written in the Cython of before 3, whose rules it gets for this build",
    "exec": "was written for a Python before 3.13, whose exec() it gets for this build",
    "pybind11": "asks for a pybind11 from before this Python, and gets a later one",
    "specifier": "writes a version as no tool takes it now (>=3.6.*), read without the asterisk",
    "lib64": "looks in one folder for what pip leaves in two, lib and lib64",
}
# sip looks for PyQt where the wheel will be installed, and not where it was put for the build
_NO_BINDINGS = re.compile(r"'(Qt\w+)/\1mod\.sip' could not be found")
# The rpm and selinux of PyPI are only a way to those of the system
_OF_THE_SYSTEM = re.compile(r"system (RPM) module|(selinux) python bindings", re.I)
# What setuptools took away in its release 81, and older projects still call
# What a build brings from PyPI is the newest, and a source can be from before it
_LIMITS = (
    (re.compile(r"(?:unexpected keyword argument|has no attribute) 'dry_run'"), "setuptools<81"),
    # Since setuptools 84 it takes the rest only by name: pygsl-lite
    (re.compile(r"\bspawn\(\) takes \d positional arguments? but"), "setuptools<81"),
    (re.compile(r"/pybind11/\w+\.h:\d+:\d+: error: static assertion failed"), "pybind11<3"),
    (re.compile(r"undeclared name not builtin: long\b"), "Cython<3.1"),
)
# CMake says it itself of what pip brought: nanobind 3 for a gemmi that asks for 2.4 or later of 2
_OTHER_MAJOR = re.compile(
    r"compatible with requested version \"(\d+)[\d.]*\"\.\s.{0,200}?"
    r"/pip-build-env-[^/\s]+/\S*?/site-packages/([\w.-]+)/\S*[Cc]onfig\.cmake,\s+version:\s+(\d+)",
    re.S,
)
# GCC names the header that was forgotten only for some names. These are only in <algorithm>
_ALGORITHM = re.compile(
    r"error: ['\N{LEFT SINGLE QUOTATION MARK}](?:all_of|any_of|copy_if|copy_n|count_if|fill_n"
    r"|find_if|find_if_not|for_each|generate|generate_n|is_sorted|lower_bound|max_element"
    r"|min_element|minmax_element|none_of|nth_element|partial_sort|remove_if|reverse|shuffle|sort"
    r"|stable_sort|transform|unique|upper_bound)['\N{RIGHT SINGLE QUOTATION MARK}]"
    r" is not a member of ['\N{LEFT SINGLE QUOTATION MARK}]std['\N{RIGHT SINGLE QUOTATION MARK}]"
)
# And without a rule for each: pip can take what a build needs as PyPI had it some days after the
# source was released. Not from before there were wheels for this Python, some months after it
_AS_OF = "PIP_UPLOADED_PRIOR_TO"  # of pip 26
_OF_ANOTHER_TIME = re.compile(
    r"Error compiling Cython file|^\s*(?:AttributeError|ImportError|TypeError): "
    r"|: (?:fatal )?error: (?!.*No such file)",
    re.M,
)
_PYTHONS = {"310": "2021-10-04", "311": "2022-10-24", "312": "2023-10-02", "313": "2024-10-07"}
_PYTHONS |= {"314": "2025-10-07", "315": "2026-10-01"}
MAX_LOST = 40  # projects, to look for the files that PyPI has not
_SOME_DAYS, _SOME_MONTHS = timedelta(3), timedelta(180)
# PyPI's gdal is only the bindings, and each release of it wants a library that is not older
_OLD_GDAL = re.compile(r"bindings of GDAL [\d.]+ require at least libgdal [\d.]+, but ([\d.]+) was")
# A Makefile that does not say what comes before what, and an environment that asks for more than
# one job at a time
_UNORDERED = re.compile(r"Fatal error: can't create \S+\.o: No such file or directory")
_OLD_CMAKE = re.compile(r"add -DCMAKE_POLICY_VERSION_MINIMUM=([\d.]+) to try configuring anyway")
# pkg-config leaves out the system's own folders, and some look there for the file themselves
_NOT_IN_PLACE = re.compile(r"not found (?:in|under) (?:the )?standard (?:locations|places|paths)")
_ALL_FOLDERS = ("PKG_CONFIG_ALLOW_SYSTEM_LIBS", "PKG_CONFIG_ALLOW_SYSTEM_CFLAGS")
# One compiler alone took more than there is: without the notes for a debugger, that SUSE's Python
# asks for, it needs much less, and without its longest optimizations less again
_NO_MEMORY = re.compile(
    r"virtual memory exhausted|out of memory allocating|Killed signal terminated program cc1"
    r"|unable to execute command: Killed|\bld terminated with signal 9|\(signal: 9, SIGKILL"
)
_SMALLER = ("-g0", "-O1")
# A project can add its own -O3 after the flags that it is given, as diode does, and the last one
# counts: only what comes after all of them is sure
_COMPILERS: tuple[str, ...] = ("gcc", "g++", "cc", "c++")
# The Python of Debian and Ubuntu, and so setuptools, calls them by these names
_COMPILERS += tuple(f"{platform.machine()}-linux-gnu-{name}" for name in ("gcc", "g++"))
# One source without memory for it ends a build of minutes. It is compiled again when no other one
# is, with less: the lock is shared by those that compile, and it waits to have it alone
_PATIENT = """#!/bin/sh
if [ "${cython}" ]; then
    now=$(cython --version 2>&1 | sed -n 's/^Cython version //p')
    # A project that asks for the Cython of its day (imgui, <0.30) would get the same C again
    case $now in "" | 0.*)
        if [ -x "${cython}/bin/cython" ]; then
            cython() {{
                PYTHONPATH="${cython}${{PYTHONPATH:+:$PYTHONPATH}}" "${cython}/bin/cython" "$@"
            }}
            now=$(cython --version 2>&1 | sed -n 's/^Cython version //p')
        fi ;;
    esac
    # The last one is asked first: 3.0 does not take imgui, and later ones not the names of Python 2
    before=${cython}/before
    for word; do
        case $word in *.c) plus= ;; *.cc | *.cpp | *.cxx) plus=--cplus ;; *) continue ;; esac
        [ "$now" ] && [ -f "$word" ] && [ -f "${{word%.*}}.pyx" ] || continue
        old=$(head -n 1 "$word" | sed -n 's/.*Generated by Cython \\([0-9][^ ]*\\).*/\\1/p')
        [ "$old" ] && [ "$old" != "$now" ] || continue
        # What a source is without a word of its own was another thing before Cython 3
        level=
        case $old in 0.*)
            grep -q language_level "${{word%.*}}.pyx" || level='-X language_level=2'
            case $now in 0.*) ;; *)
                level="$level -X legacy_implicit_noexcept=True -X cpow=True" ;;
            esac ;;
        esac
        cp "$word" "$word.old" || continue
        near=$(dirname "$word")
        cython $plus $level -I . -I "$near" -o "$word" "${{word%.*}}.pyx" >&2 ||
            {{ [ -x "$before/bin/cython" ] && PYTHONPATH="$before${{PYTHONPATH:+:$PYTHONPATH}}" \
                "$before/bin/cython" $plus $level -I . -I "$near" -o "$word" \
                "${{word%.*}}.pyx" >&2; }} || mv "$word.old" "$word"
    done
fi
killed() {{
    # Clang compiles in the program that was called, and then only its code says it: ccache's is 255
    [ $code = 137 ] || [ $code = 255 ] || {{ [ $code != 0 ] && grep -q "$ended" "$said"; }}
}}
said=$(mktemp) || exec {program} "$@" {less} {last}
trap 'rm -f "$said"' EXIT
exec 9>>{lock}
flock -s 9 2>/dev/null
{program} "$@" {first} {last} 2>"$said" 9>&-
code=$?
ended='Killed\\|memory exhausted\\|memory allocating\\|signal 9'
by_clang() {{
    clang++ "$@" {less} {last} -Qunused-arguments -Wno-unknown-warning-option \\
        >/dev/null 2>&1 9>&- && code=0 && : >"$said"
}}
if killed; then
    flock -x 9 2>/dev/null
    alone=${{{alone}:-/dev/null}}
    # Not one that uses OpenMP: clang's is another, and a program must not have both
    case "{cpp}  $* " in
    "+ "*" -fopenmp "*) other= ;;
    "+ "*" -c "*) other=$(command -v clang++) ;;
    *) other= ;;
    esac
    # What GCC had no memory for even alone tells of the next one: it is not asked again
    if ! {{ [ "$other" ] && grep -q clang "$alone" && by_clang "$@"; }}; then
        echo less >>"$alone"
        {program} "$@" {less} {last} 2>"$said" 9>&-
        code=$?
        if [ "$other" ] && killed && by_clang "$@"; then echo clang >>"$alone"; fi
    fi
fi
cat "$said" >&2
case $code in 137 | 255) echo "error: unable to execute command: Killed" >&2 ;; esac
exit $code
"""
# A build that fails after half an hour is not begun again from nothing: ccache has what it did.
# pip builds in folders with a name of chance, that ccache takes for another compilation, so the
# compiler gets them by a link whose name stays. Two builds that are alive never share a link: the
# second goes on without one. What the compiler writes keeps its name, for ninja compares it. And
# nothing changes when it links: ccache keeps none of that, and CMake looks in the library, to
# install it, for the folders that it gave (xgrammar)
_KEPT = """#!/bin/sh
case " $* " in *" -c "*) ;; *) exec {program} "$@" ;; esac
export CCACHE_DIR={cache} CCACHE_NOHASHDIR=1 CCACHE_MAXSIZE={size}
case "${{{at}:+$*}}" in *{tmp}/*) ;; *) exec {ccache} {program} "$@" ;; esac
before=
for word; do
    shift
    case $before in -o | -M[FTQ]) before= ; set -- "$@" "$word"; continue ;; esac
    before=$word
    found=$(printf '%s\\n' "$word" | sed -n 's#.*\\({tmp}/pip-[wi][a-z]*-[^/]*/[^/]*\\).*#src \\1#p
        t
        s#.*\\({tmp}/pip-req-build-[^/]*\\).*#src \\1#p
        t
        s#.*\\({tmp}/pip-build-env-[^/]*\\).*#env \\1#p
        t
        s#.*\\({tmp}/tmp[^/]*\\).*#tmp \\1#p')
    if [ -n "$found" ]; then
        link=${at}/${{found%% *}} folder=${{found#* }}
        now=$(readlink "$link")
        if [ "$now" != "$folder" ] && [ ! -d "$now" ] && [ -d "$folder" ]; then
            mkdir -p "${at}" && ln -s "$folder" "$link.$$" && mv -Tf "$link.$$" "$link"
            now=$(readlink "$link")
        fi
        [ "$now" != "$folder" ] || word=${{word%%"$folder"*}}$link${{word#*"$folder"}}
    fi
    set -- "$@" "$word"
done
exec {ccache} {program} "$@"
"""
# The C in a source was made by the Cython of its day, and its setup.py names that and not the .pyx
# beside it: nothing asks Cython for it again but who compiles it (cosmic-profiles)
_CYTHON = "PKGPLS_CYTHON"
_ALONE = "PKGPLS_ALONE"  # the file that says how a project's largest sources were compiled
_AT = "PKGPLS_AT"  # the folder with the links of a project
_KEPT_SIZE = "2G"
# Of the templates of C++, clang keeps much less: a file of diode takes GCC over 3.5 GB even with
# no optimization, and clang 2.2
_CLANG = "clang++"
_NO_OPENMP = re.compile(
    r"Could NOT find OpenMP|\bomp\.h['\"]? (?:file )?not found|cannot find -lomp\b"
)
_OF_DEBIAN = ("debian", "ubuntu")
_NO_FILE = re.compile(r"fatal error: .{1,200}(?:file not found|No such file)")
_IN_CPP = re.compile(r"\bcc1plus\b|\b[gc]\+\+[ :]")
_LAST_CPP = "PKGPLS_LAST_CPP"  # the same, of those that compile C++
# A name of PyTorch with a string in it. C++ has two kinds of them since 2015, Ss and __cxx11, and
# a project can ask for the one that the PyTorch of its time was built with
_OTHER_STRINGS = re.compile(r"undefined symbol: (_ZNK?(?:3c10|2at|5torch)\w*)")
# A build that looks for its libraries only where conda has them: here that is the system (pyqstrat)
_CONDA = "CONDA_PREFIX"
_FOR_CONDA = re.compile(
    r"KeyError: 'CONDA_PREFIX'|\bCONDA_PREFIX\b[^\n]{0,60}? (?:not found|not set|not defined)"
)
_NO_CBLAS = re.compile(r"libgsl\.so[.\d]*: undefined symbol: cblas_")
GSL_CBLAS = "-Wl,--push-state,--no-as-needed -lgslcblas -Wl,--pop-state"
_STRINGS = "-D_GLIBCXX_USE_CXX11_ABI="
_NO_PIC = re.compile(r"recompile with -fPIC")
_LAST_WORD = "PKGPLS_LAST"  # what the compiler is given after all that the build gives it
# A script of the build that asks for `python`, where the system has only python3 and pip was called
# by its whole path: Meson only says 127 (pfapack)
_NO_PYTHON = re.compile(
    r"env: \W?python\W?: No such file|\bpython: (?:command not found|not found|No such file)"
    r"|\.py\W? failed with status 127"
)
_LOOK_FOR = "LD_RUN_PATH"  # what the linker writes in a library that is given no -rpath
_CMAKE_JOBS = "CMAKE_BUILD_PARALLEL_LEVEL"
_CARGO_JOBS = "CARGO_BUILD_JOBS"
# What cargo itself was compiling, and not a compiler of C that a build.rs called
_NO_MEMORY_IN_RUST = re.compile(r"\brustc\b[^\n]*\(signal: 9, SIGKILL")
# The same for rustc as _SMALLER for GCC. Cargo takes these before what a Cargo.toml says
_RUST_SMALLER = {
    _CARGO_JOBS: ["1"],
    "CARGO_PROFILE_RELEASE_LTO": ["off"],
    "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": ["16"],
    "CARGO_PROFILE_RELEASE_DEBUG": ["0"],
    "CARGO_PROFILE_RELEASE_OPT_LEVEL": ["1"],
}
_UNREADY = re.compile(r"Failed to build '([\w.-]+)' when")
_TO_BUILD = {"pkg_resources": "setuptools<81", "pybind11": "pybind11<3", "scipy": "scipy"}
# And to run, when a project does not declare it. A fixed list again, and the first of those that
# it takes: "pyreadr requires either pandas or polars to be installed"
_TO_RUN = {name: name for name in ("numpy", "pandas", "polars", "scipy", "typing_extensions")}
_TO_RUN["pkg_resources"] = _TO_BUILD["pkg_resources"]
_SAYS_IT_RUNS_WITH = re.compile(
    r"\brequires (?:either )?(numpy|pandas|polars|scipy)\b[^:\n]* install"
)
# Any other only if the project itself names it, as something optional: "Apache Sedona requires
# PySpark. Please install PySpark", which is in its extra of that name
_ASKS_FOR = re.compile(r"\brequires? ([\w-]{2,40})\b.{0,80}?\binstall \1\b", re.I)

# pip puts what a build asks for in a folder of its own, that only PATH names, and CMake looks for a
# package there if it is told to
_TOOLCHAIN_FILE = "CMAKE_TOOLCHAIN_FILE"
IN_WHEELS = """\
string(REPLACE ":" ";" _pkgpls_path "$ENV{PATH}")
foreach(_pkgpls_bin IN LISTS _pkgpls_path)
  if(_pkgpls_bin MATCHES "pip-build-env")
    get_filename_component(_pkgpls_env "${_pkgpls_bin}" DIRECTORY)
    file(GLOB _pkgpls_found "${_pkgpls_env}/lib*/python3*/site-packages/*/share/cmake")
    list(APPEND CMAKE_PREFIX_PATH ${_pkgpls_found})
  endif()
endforeach()
"""
# Its libraries change with each release: what is compiled with one does not load with another, so
# the build has to have the one that will be installed
_SAME_RELEASE = {"torch"}
# What a build says that uses PyTorch and does not declare it, as aihwkit's
_NO_TORCH = re.compile(
    r"\btorch/(?:extension|torch)\.h\b|package configuration file provided by \"Torch\""
)
_INDEX_MORE = "PIP_EXTRA_INDEX_URL"
_FROM_PYPI = "With PIP_INDEX_URL=https://pypi.org/simple before the command, it is PyPI's"
_IN_PINS = re.compile(r"^torch==", re.M)
# And what one says that then goes on without its compiled modules: mmcv, and those that follow it
_WITHOUT_TORCH = re.compile(r"\bskip\w* .{0,60}\b(?:absence of|without|no) (?:py)?torch\b", re.I)
_LIMITED = ("PIP_BUILD_CONSTRAINT", "PIP_CONSTRAINT")  # the second for a pip before 25.3

# Debian's libfftw3-dev has both, and so have the others: a project that wants FFTW can want this
_COMPANIONS = {
    "fftw3-devel": ("fftw3-threads-devel",),
    "autoconf": ("automake", "libtool"),  # autoreconf runs the three, and stops at each that lacks
}
JNI = "jni.h"  # what talks to Java includes it, and looks for a JDK in JAVA_HOME
# Where distributions keep an MPI, so that several can be there: the loader looks in none of them
_ASIDE = ("/usr/lib64/mpi/gcc/*/lib64", "/usr/lib64/openmpi/lib", "/usr/lib64/mpich/lib")
_NO_LIBRARY = re.compile(r"(lib[\w+.-]+\.so[.\d]*): cannot open shared object file")
# Where a build puts a library of its own with `make install`: the loader looks there, but in a list
# that is made again only when it is asked for, as a package manager does (spt3g)
_LISTED = ("/usr/local/lib", "/usr/local/lib64")
# And its compilers are in no folder of PATH. So nobody is told of the package as an answer, for a
# build would still not find it; here it does, for the build gets that folder too
_MPI_PROGRAMS = ("/usr/lib64/mpi/gcc/*/bin", "/usr/lib64/openmpi/bin", "/usr/lib64/mpich/bin")
_MPI = {"opensuse": "openmpi4-devel", "tumbleweed": "openmpi4-devel"}
_MPI |= {"fedora": "openmpi-devel", "rhel": "openmpi-devel"}
_OF_MPI = re.compile(
    r"(?:bin:)?mpi(?:cc|cxx|c\+\+|f90|fort|run|exec)?|mpi\.(?:h|pc)|cmake:mpi(?:_\w+)?|ompi(?:-\w+)?\.pc"
    r"|-lmpi|libmpi\.so[.\d]*",
    re.I,
)
ASIDE = (
    "{0} is here in {1}, where the loader does not look. {2} loads with"
    " `export LD_LIBRARY_PATH={1}` before the program."
)
MPI4PY = " mpi4py also looks in the environment, and this is for good: ln -s {0}/{1} {2}/lib/"
OLDER = "{0} {1} does not compile here. {2} has {3}: ask for {0}=={4}"
# The compiler says itself which header the source forgot, that an older one brought along
# CMake writes the output of a build of its own again, in lines of 78 letters: yaml-cpp, that
# openimageio builds
_FORGOTTEN = re.compile(r"probably\s+fixable\s+by\s+adding\s+.#include\s+<([\w./+-]+)>")
# And of a function in C it says only that nobody declared it, an error since GCC 14: robotjs calls
# strdup without string.h. What the standard has, and in which header, is known without asking
_IMPLICIT = re.compile(
    "error: implicit declaration of function ['\N{LEFT SINGLE QUOTATION MARK}](\\w+)"
)
_DECLARED_IN = {
    name: header
    for header, names in {
        "string.h": "memcmp memcpy memmove memset strcat strchr strcmp strcpy strcspn strdup"
        " strerror strlen strncat strncmp strncpy strndup strrchr strspn strstr strtok",
        "stdlib.h": "abort abs atof atoi atol calloc exit free getenv labs malloc qsort rand"
        " realloc srand strtod strtol strtoul system",
        "stdio.h": "fclose fflush fopen fprintf fputs fread fwrite printf putchar puts snprintf"
        " sprintf sscanf vsnprintf",
        "ctype.h": "isalnum isalpha isdigit islower isprint isspace isupper isxdigit tolower"
        " toupper",
        "unistd.h": "access close dup2 fork getpid isatty lseek read sleep unlink usleep write",
        "time.h": "clock ctime difftime gmtime localtime mktime strftime time",
    }.items()
    for name in names.split()
}
# An error since GCC 14, and a warning in what these sources were written with. The others that
# became errors with it can cut a pointer in half: those stay errors
_STRICTER = re.compile(r"error: .*\[-W(?:error=)?(incompatible-pointer-types)\]")
# SUSE's Python makes an error of this one, that is a warning elsewhere. In C such a function is
# only wrong if its value is used (gevent's libev); in C++ the program can go anywhere from there
# (a .h can be of either: medpy's is C++, and what it returns would be of chance)
_NO_RETURN = re.compile(r"\.c:\d+:\d+: error: .*\[-Werror=(return-type)\]")
# But a project can try the compiler with a source of its own that has the same mistake, and take it
# for one that does not know C++14 (galsim): nothing of the project itself was compiled yet
_TRIED_IN_VAIN = re.compile(
    r"did not successfully compile C\+\+\d\d code|[Cc]ompiler is not C\+\+-?\d\d compatible"
)
_AN_ERROR_HERE = "-Werror=return-type"
# GCC 15 reads the templates that nobody uses, and CGAL has some with a mistake. One that is used
# is still an error
_TEMPLATES = re.compile(r"error: .*\[-Wtemplate-body\]")
_NO_TEMPLATES = "-Wno-template-body"
# A project that says itself how to go on with a version that it was not tested with: gwframe
_REGARDLESS = re.compile(
    r"-D(\w*(?:ALLOW|FORCE|IGNORE|SKIP|UNSUPPORTED)\w*=(?:ON|1|TRUE|YES))\b\s+to\s+"
    r"(?:(?:try|build|continue|proceed|go on)\s+(?:regardless|anyway)|override|bypass)\b"
)
# A project that makes errors of all warnings meets, in a newer compiler, some it never saw. Only
# those are let through; the ones that say the program is wrong stay errors
_ALL_WARNINGS = "all warnings being treated as errors"
_AS_ERROR = re.compile(r"\.(\w+):\d+:\d+: error: .*\[-Werror=([\w+-]+)=?\]")
_STAY = {"return-type", "int-conversion", "implicit-int", "implicit-function-declaration"}
FLAGS = "{0} was built with {1}, set for that build only: it does not work here without it"
INSTEAD = "{0}=={4} was installed, and not {1}, which does not compile here: {2} has {3}"

# What a source asks of a library that does not have it. Of Python itself, an older release of the
# project would ask for even older things; and a name of C++ is not written so in any source
_Q = "[`'\N{LEFT SINGLE QUOTATION MARK}\N{RIGHT SINGLE QUOTATION MARK}]"
# What has no type is `int`, as every GCC before 14 read it, and the report says where it is:
# ruby-pcap. Its extconf.rb drops the CFLAGS that it is given, so the compiler itself is told
_NO_TYPE = re.compile(
    rf"([\w.+-]+\.c:\d+):\d+: error: (?:type of {_Q}(\w+){_Q}|(?:return )?type) defaults to"
    rf" {_Q}int{_Q}[^\n]*\[-Wimplicit-int\]"
)
_INT = "-Wno-error=implicit-int"
NO_TYPE = "{0}: {1} has no type there, and is read as `int`, as compilers did until GCC 14"
# What was Python's own and is now for all, with the same name but for the _ before it
_NOW_PUBLIC = re.compile(rf"error: [^\n]*{_Q}_(Py\w+){_Q}[^\n]*; did you mean {_Q}\1{_Q}")
# What Python 3.13 took away and has the same arguments under another name (rtmidi)
_RENAMED = {
    "PyEval_CallFunction": "PyObject_CallFunction",
    "PyEval_CallMethod": "PyObject_CallMethod",
    "PyEval_CallObject": "PyObject_CallObject",
}
_GONE = re.compile(rf"error: [^\n]*{_Q}({'|'.join(_RENAMED)}){_Q}")
# The compiler names the header only for what is of the language, and not for what is of the system
_OF_SYSTEM = {
    **dict.fromkeys(("gettimeofday", "TIMEVAL_TO_TIMESPEC", "timersub"), "sys/time.h"),
    **dict.fromkeys(("usleep", "getpid", "isatty", "sysconf", "unlink"), "unistd.h"),
}
_NO_SYSTEM = re.compile(
    rf"error: (?:implicit declaration of function )?{_Q}({'|'.join(_OF_SYSTEM)}){_Q}"
    r"(?: was not declared| undeclared|[;,]? (?:did you mean|\[-W)|$)",
    re.M,
)
_TOO_NEW = re.compile(
    rf"(?:undefined symbol: |undefined reference to {_Q}"
    rf"|error: implicit declaration of function {_Q}"
    rf"|error: {_Q}(?=\w+{_Q} (?:undeclared|was not declared)))"
    r"(?!_?Py|_Z|va_)(\w+)"  # and va_start is of the language (ylearn)
)
# Since GCC 15 a C source is read as C23, where `bool` is a word of the language and `f()` takes
# nothing: a source from before is read as it was until then
# The headers of PyTorch, for a project that asks CMake for the C++ of when it was written
_OLD_CPP = re.compile(r"#error C\+\+(\d\d) or later compatible compiler is required")
_OLD_C = re.compile(
    rf"with {_Q}-std=c23{_Q} onwards"
    rf"|error: too many arguments to function {_Q}\w+{_Q}; expected 0, have"
    rf"|error: cannot use keyword {_Q}(?:true|false){_Q} as enumeration constant"
)
# What an older Cython wrote uses the inside of Python, that has changed since
_OLD_CYTHON = re.compile(
    # In C++ the compiler writes all of its declaration (kenlm)
    rf"error: too few arguments to function {_Q}(?:int )?_PyLong_AsByteArray(?:{_Q}|\()"
    rf"|error: {_Q}_PyGC_FINALIZED{_Q} (?:was not declared|undeclared)"
    rf"|has no member named {_Q}(?:ob_digit|curexc_type|exc_type|use_tracing){_Q}"
)
# A file of the project's own, in the folder where pip unpacks it or named from there
_OWN_FILE = re.compile(
    r"/pip-\w+-\w+/[\w.-]+_[0-9a-f]{32}/([\w./+-]+)[^\n]{0,3}(?: does not exist|: No such file)"
    r"|No such file or directory: ['\"]([\w+-][\w./+-]*\.\w+)['\"]"
    r"|fatal error: ([\w+-][\w./+-]*\.(?:c|cc|cpp|cxx)): No such file"
    r"|include could not find requested file:\s+([\w./+-]+)"  # cryptoauthlib
    r"|\.p(?:yx|xd|xi):\d+:\d+: '([\w./+-]+\.pxi)' not found"  # Cython, cosmic-profiles
)
MEMORY = (
    "{0} has sources that the compiler has no memory for here beside others: they were compiled"
    " alone and with less, and pip by itself does not do that"
)
IN_ITS_TAG = (
    "the source of {0} {1} on PyPI came without its own {2}, and the project's repository has it at"
    " that release: ask pip for '{0}@{3}' in the place of {0}, with the same options"
)
FITS = (
    "{0}=={1} was installed, and not the last one, that uses {2}: the library that is here does not"
    " have it"
)

GDAL = (
    "PyPI's gdal is only the bindings, and the last one wants a newer library than the {0} that is"
    " here: ask pip for 'gdal<={0}' too"
)
IN_ITS_FOLDER = (
    "{0} {1} was built from a folder named {0}-{1}: its source takes the version from there, and"
    " pip, whose folder has another name, leaves it out and takes an older one without a word"
)
LEFT_OUT = (
    "pip left out {0} {1} and took an older one: that source takes its version from the name of its"
    " folder. Unpack it in one named {0}-{1} and give that folder to pip install"
)

# What a build of a Python project needs whatever it is
_TOOLCHAIN = ("bin:gcc", "bin:g++", "bin:make", "bin:pkg-config", "Python.h")


@dataclass
class Report:
    code: int
    log: Path
    rounds: int = 0
    seconds: float = 0
    installed: list[str] = field(default_factory=list)
    why: dict[str, str] = field(default_factory=dict)  # of those that no project asked for
    refused: list[Check] = field(default_factory=list)  # not the distribution's own, or not found
    conflicts: list[str] = field(default_factory=list)  # the package manager did not take them
    wanted: list[str] = field(default_factory=list)  # official, and --install was not given
    unknown: list[str] = field(default_factory=list)  # missing, and in no package known here
    advice: list[str] = field(default_factory=list)
    elsewhere: bool = False  # the end of the log has what other logs say of each part that failed
    stopped: str = ""
    worked: list[str] = field(default_factory=list)  # when projects were tried one by one
    wants: dict[str, str] = field(default_factory=dict)  # a Python module it does not declare
    loads: list[str] = field(default_factory=list)  # imported after the install, without an error
    failed: dict[str, list[str]] = field(default_factory=dict)  # with the end of its output
    not_loading: dict[str, str] = field(default_factory=dict)  # installed, and its import fails
    partial: dict[str, str] = field(default_factory=dict)  # installed without what is compiled
    not_packaged: dict[str, list[str]] = field(default_factory=dict)  # of those two, what lacks


def projects_of(command: Sequence[str]) -> list[str]:
    """What `pip install --no-binary` builds from source, to know its packages before it fails."""
    return [project for project, _ in _projects_at(command)]


def _projects_at(command: Sequence[str]) -> list[tuple[str, int]]:
    """Each project with its position in the command, or -1 when a file names it."""
    words = list(command)
    if "install" not in words or not any("pip" in Path(w).name for w in words[:4]):
        return []
    if not any(word.startswith("--no-binary") for word in words):
        return []  # wheels need nothing to be built
    projects: list[tuple[str, int]] = []
    first = words.index("install") + 1
    rest = iter(enumerate(words[first:], first))
    for position, word in rest:
        if word in ("-r", "--requirement"):
            path = Path(next(rest, (0, ""))[1])
            if path.is_file() and is_manifest(path):
                projects += [(project, -1) for project in projects_in(path)]
        elif word in _PIP_VALUES:
            next(rest, None)
        elif word[:1].isalnum() and "/" not in word.partition("@")[0]:
            projects.append((named(re.split(r"[\[<>=!~;@ ]", word)[0]), position))
    return projects


def _program_of(command: Sequence[str]) -> int:
    """The position of the program that this runs, after `env` and what is set for it."""
    words = enumerate(command)
    return next((i for i, w in words if w != "env" and not re.match(r"\w+=", w)), 0)


def others_of(command: Sequence[str]) -> list[str]:
    """What cpanm, cpan, gem and Bundler are told to install: cpan:DBD::Pg, gem:pg."""
    words = list(command[_program_of(command) :])
    program = Path(words[0]).name if words else ""
    words = words[1 : words.index("--") if "--" in words else None]
    if program in ("cpanm", "cpan"):
        if "--installdeps" in words:
            return [p for word in words if Path(word).is_dir() for p in projects_in(Path(word))]
        kind = "cpan"
    elif program == "gem" and "install" in words[:2]:
        kind, words = "gem", words[words.index("install") + 1 :]
    elif program in ("bundle", "bundler") and words[:1] in ([], ["install"]):
        lock = next((file for file in map(Path, _OF_BUNDLER) if file.is_file()), None)
        return projects_in(lock) if lock else []
    else:
        return []
    words = [word for word in words if "/" not in word]
    names = [re.match(r"([A-Za-z][\w:.-]*)(?:[@~:]|$)", word) for word in words]
    return [named(f"{kind}:{name[1].rstrip(':')}") for name in names if name]


def r_packages(command: Sequence[str]) -> list[str]:
    """What `install.packages` is told to install, in an expression or a script given to R."""
    words = list(command[_program_of(command) :])
    if not words or Path(words[0]).name not in ("R", "Rscript"):
        return []
    says = [word for word in words[1:] if "install.packages" in word]
    for word in words[1:]:
        with contextlib.suppress(OSError):
            if word.endswith((".R", ".r")) and Path(word).stat().st_size < MAX_SCRIPT:
                says.append(Path(word).read_text(errors="replace"))
    lists = [names for said in says for names in _R_INSTALLS.findall(said)]
    return list(dict.fromkeys(name for names in lists for name in _R_NAME.findall(names)))


def r_failed(text: str) -> list[str]:
    """What R did not install. It says so in a warning, and ends as if all had gone well."""
    failed = _R_FAILED.findall(text)
    for names in _R_MANY_FAILED.findall(text):
        failed += re.findall(r"[\w.]+", names)
    # With several at once it can only guess which, or not say it
    done = _R_DONE.findall(text)
    failed += [name for name in _R_ERROR.findall(text) if name not in done]
    return list(dict.fromkeys(failed))


def _without(command: Sequence[str], done: Iterable[str]) -> list[str]:
    """The same install.packages for the others: it compiles again all that it is told."""
    words = list(command)
    for i, word in enumerate(words):
        if len(_R_INSTALLS.findall(word)) == 1:
            for name in done:
                word = re.sub(rf"([(,\s])([\"']){re.escape(name)}\2\s*(?:,\s*|(?=\)))", r"\1", word)
            word = re.sub(r",\s*\)", ")", word)
            words[i] = word if _R_NAME.search("".join(_R_INSTALLS.findall(word))) else words[i]
    return words


def told_elsewhere(text: str) -> tuple[str, str]:
    """What cpanm and Ruby's mkmf wrote to files of their own about what failed, and the end of it
    for who reads: they print that something failed and where that file is."""
    every: dict[str, str] = {}
    for name in dict.fromkeys(_OTHER_LOG.findall(text)):
        path = Path(name)
        try:
            if not path.is_file():
                continue
            with path.open("rb") as log:
                log.seek(max(0, path.stat().st_size - MAX_READ))
                said = log.read().decode(errors="replace")
        except OSError:
            continue
        parts = {"": said}
        if path.name == "build.log":  # of all that this cpanm did
            parts = {}
            for failed in _CPANM_FAILED.finditer(said):
                folder = failed[1].replace("::", "-")
                begins = said.rfind(f"\nEntering {folder}", 0, failed.start())
                if begins < 0:  # EAV-XS-v0.7.8 fails, and its folder is EAV-XS-0.7.8
                    folder = re.sub(r"-v(?=\d[\d.]*$)", "-", folder)
                    begins = said.rfind(f"\nEntering {folder}", 0, failed.start())
                parts[failed[1]] = said[begins + 1 : failed.start()] if begins >= 0 else ""
        for part, words in parts.items():
            if words.strip():
                every[f"{part or name}, from {name}"] = words
    return "\n".join(every.values()), _ends_of(every)


def _ends_of(parts: Mapping[str, str]) -> str:
    """The end of each, all of them in the lines that are shown."""
    ends = []
    for what, words in parts.items():
        lines = [line[:MAX_WIDTH] for line in words.splitlines() if line.strip()]
        most = min(ELSEWHERE, max(3, (TAIL - 2) // len(parts) - 1))
        ends.append("\n".join(["", f"# {what}:", *lines[-most:], ""]))
    return "".join(ends)


def r_said_of(text: str, failed: Iterable[str]) -> dict[str, str]:
    """What was said of the packages that failed, and not what those that went well looked for."""
    parts = re.split(r"^\* installing \*source\* package .([\w.]+). \.\.\.$", text, flags=re.M)
    said = dict(zip(parts[1::2], parts[2::2], strict=True))
    ends = r"^\* removing .*$|^The downloaded source packages"
    return {name: re.split(ends, said[name], flags=re.M)[0] for name in failed if name in said}


def _unlocked(text: str) -> list[str]:
    """The locks of installs of R that were stopped, moved out of its library: it installs nothing
    more there while they are in it. They can hold the release from before, so they are kept."""
    moved: list[str] = []
    for library, lock in _R_LOCKED.findall(text):
        path = Path(lock)
        if path.parent != Path(library) or not path.name.startswith("00LOCK") or path.is_symlink():
            continue
        if path.is_dir() and not _r_is_installing():
            with contextlib.suppress(OSError):
                aside = Path(tempfile.mkdtemp(prefix="pkgpls-lock-"), path.name)
                shutil.move(path, aside)
                moved.append(str(aside))
    return moved


def _r_is_installing() -> bool:
    for process in Path("/proc").glob("[0-9]*/cmdline"):
        with contextlib.suppress(OSError):
            words = process.read_bytes().split(b"\0")
            if b"INSTALL" in words or any(b"tools:::.install_packages" in word for word in words):
                return True
    return False


def of_older_c(text: str) -> tuple[list[str], list[str]]:
    """The flags with which C that is older than this compiler builds, and what is read so."""
    found = [
        (_INT, NO_TYPE.format(w, f"`{n}`" if n else "a name")) for w, n in _NO_TYPE.findall(text)
    ]
    found += [(f"-Wno-error={warning}", "") for warning in _STRICTER.findall(text)]
    found += [("-std=gnu17", "")] * bool(_OLD_C.search(text))
    flags = list(dict.fromkeys(flag for flag, _ in found))
    return flags, list(dict.fromkeys(says for _, says in found if says))


def only_tests_failed(text: str) -> list[str]:
    """The modules of CPAN that were compiled, and whose own tests did not pass."""
    parts = re.split(r"^Entering (\S+)$", text, flags=re.M)
    said = dict(zip(parts[1::2], parts[2::2], strict=True))
    failed = dict.fromkeys(name.replace("::", "-") for name in _CPANM_SAYS.findall(text))
    return [
        name
        for name in failed
        for part, words in said.items()
        if re.match(rf"{re.escape(name)}-v?\d", part) and _TESTS_RAN.search(words)
    ]


def _one_by_one(command: Sequence[str]) -> dict[str, list[str]]:
    """The same command for each project alone: pip installs none of them if one fails."""
    at = _projects_at(command)
    if len(at) < 2 or any(position < 0 for _, position in at):
        return {}
    every = {position for _, position in at}
    return {
        project: [word for i, word in enumerate(command) if i == position or i not in every]
        for project, position in at
    }


def _wheels(command: Sequence[str], folder: str) -> dict[str, list[str]]:
    """What builds each project of the command and installs nothing: pip keeps the wheels, and then
    the command finds them. Nothing if the command says not to."""
    at = _projects_at(command)
    if not at or any(position < 0 for _, position in at) or "--no-cache-dir" in command:
        return {}
    build = _wheel(command, folder)
    return {project: [*build, command[position]] for project, position in at}


def _wheel(command: Sequence[str], folder: str) -> list[str]:
    """`pip wheel` with those options of this `pip install` that it has too."""
    options: list[str] = []
    words = iter(command[command.index("install") + 1 :])
    for word in words:
        if word in _BUILD_OPTIONS:
            options += [word, next(words, "")]
        elif word.partition("=")[0] in _BUILD_OPTIONS or word == "--pre":
            options.append(word)
        elif word in _PIP_VALUES:
            next(words, None)
    pip = command[: command.index("install")]
    return [*pip, "wheel", "--no-deps", "--wheel-dir", folder, *options]


def _settle(
    command: Sequence[str], folder: str, execute: Callable[[Sequence[str], IO[bytes]], int]
) -> tuple[str, bytes]:
    """A file with the versions that pip chooses for this command, and what it said. It can take
    minutes to choose, and to build what has no wheel among the dependencies: this does both while
    the projects are built. Nothing is installed, and without the file pip chooses again."""
    report, pins = Path(folder, "report.json"), Path(folder, "pins.txt")
    ours = {project.partition(":")[2] for project in projects_of(command)}
    with tempfile.TemporaryFile() as own:
        chosen: list[dict[str, Any]] = []
        if not {"--dry-run", "--report"} & set(command):
            code = execute([*command, "--quiet", "--dry-run", "--report", str(report)], own)
            try:
                chosen = [] if code else json.loads(report.read_text())["install"]
                chosen = [one for one in chosen if not one.get("is_direct")]
                named_as = [(one["metadata"]["name"], one["metadata"]["version"]) for one in chosen]
                files = [one["download_info"]["url"] for one in chosen]
            except (OSError, ValueError, KeyError, TypeError):
                chosen = []  # a pip that is too old for this, or a project that has to be built
        if chosen:
            exact = [f"{name}=={version}" for name, version in named_as]
            pins.write_text("".join(f"{one}\n" for one in exact))
            others = [
                one
                for one, (name, _), file in zip(exact, named_as, files, strict=True)
                if not file.endswith(".whl") and named(name).partition(":")[2] not in ours
            ]
            if others:
                execute([*_wheel(command, str(Path(folder, "others"))), *others], own)
        own.seek(max(0, own.seek(0, os.SEEK_END) - MAX_READ))
        return str(pins) if chosen else "", own.read()


def _pinned(pins: str, name: str) -> str:
    """This project and its version, among those that pip chose."""
    try:
        chosen = Path(pins).read_text().split() if pins else []
    except OSError:
        return ""  # it was in a folder of its own, that is gone
    return next((one for one in chosen if one.partition("==")[0].lower() == name), "")


def _folder_of(python: str, module: str) -> str:
    """Where this Python has a module, without importing it."""
    code = (
        "import importlib.util, sys; found = importlib.util.find_spec(sys.argv[1]);"
        "print(*(found.submodule_search_locations or [])[:1] if found else [])"
    )
    try:
        done = subprocess.run(  # noqa: S603
            [python, "-I", "-c", code, module],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=MAX_LOAD,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip()


def _processors() -> list[int]:
    return sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else []


def width_of_machine() -> int:
    """How many builds this machine takes at the same time. Each starts several compilers."""
    return max(1, min(len(_processors()) // 2, _free() // MEMORY_OF_A_BUILD, MAX_WIDE))


class _Apart(NamedTuple):
    bring: list[str]
    build: list[str]


class _Builds:
    """Builds that run at the same time, each with its share of the processors."""

    def __init__(
        self,
        execute: Callable[[Sequence[str], IO[bytes]], int],
        log: IO[bytes],
        width: int,
        progress: IO[str] | None = None,
    ) -> None:
        self.execute, self.log, self.width, self.progress = execute, log, width, progress
        self.running: dict[Future[tuple[int, bytes, float]], str] = {}
        self._pool = ThreadPoolExecutor(width)
        self._turn, self._busy = Condition(), 0
        self._shares: Queue[list[int]] = Queue()
        processors = _processors()
        for number in range(width):
            self._shares.put(processors[number::width])

    def __enter__(self) -> _Builds:
        return self

    def __exit__(self, *_: object) -> None:
        self._pool.shutdown()

    def start(self, project: str, command: Sequence[str]) -> None:
        self.running[self._pool.submit(self._one, project, command)] = project

    def ended(
        self, patience: float | None = None, also: Sequence[Future[Any]] = ()
    ) -> dict[str, tuple[str | None, float]]:
        """Those that ended, one at least: what each said if it failed, and its seconds. The log
        has them one after another. None, if there was not one in the seconds of `patience`, or
        if one of the others that a build waits for ended before."""
        done, _ = wait([*self.running, *also], patience, return_when=FIRST_COMPLETED)
        said: dict[str, tuple[str | None, float]] = {}
        for one in done & self.running.keys():
            code, text, seconds = one.result()
            self.log.write(text)
            said[self.running.pop(one)] = text.decode(errors="replace") if code else None, seconds
        self.log.flush()
        return said

    def _one(self, project: str, command: Sequence[str]) -> tuple[int, bytes, float]:
        with self._turn:
            while self._busy and _free() < MEMORY_OF_A_BUILD:
                self._turn.wait(WAIT)
            self._busy += 1
        share = self._shares.get()
        try:
            if share:
                # Of this thread, and its build inherits it: ninja and nproc count these, and
                # start as many compilers. All of them for each build took all the memory
                os.sched_setaffinity(0, share)
            with tempfile.TemporaryFile() as own:
                start = time.monotonic()
                code = self.execute(command, own)
                seconds = time.monotonic() - start
                how = "not built" if code else "built"
                name = project.partition(":")[2] or project
                say(self.progress, f"{name} {how} ({seconds:.0f} s)")
                own.seek(max(0, own.seek(0, os.SEEK_END) - MAX_READ))
                return code, own.read(), seconds
        finally:
            self._shares.put(share)
            with self._turn:
                self._busy -= 1
                self._turn.notify_all()


def read_sources(command: Sequence[str]) -> dict[str, list[str]]:
    """What the source of each project asks for, of those whose source could be had."""
    index = any(word.partition("=")[0] in _INDEX for word in command)
    if index or any(name in os.environ for name in ("PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL")):
        return {}
    pinned = {}
    for project, position in _projects_at(command):
        version = re.search(r"==([\w.!+-]+)$", command[position]) if position >= 0 else None
        pinned[project.partition(":")[2]] = version[1] if version else ""
    with ThreadPoolExecutor(4) as pool:
        archives = pool.map(source_of, pinned, pinned.values())
        had = [(name, data) for name, data in zip(pinned, archives, strict=True) if data]
    return {f"pypi:{name}": names_of_source(data) for name, data in had}


@dataclass
class _Forecast:
    now: set[str] = field(default_factory=set)
    later: dict[str, str] = field(default_factory=dict)  # word of a log -> package
    programs: dict[str, str] = field(default_factory=dict)  # that its build runs -> package
    qt: str = ""  # its version, for a build that runs qmake
    in_wheel: set[str] = field(default_factory=set)  # projects of PyPI that its CMake looks for
    absent: list[str] = field(default_factory=list)  # Debian's names of what is not packaged


def _stem(name: str) -> str:
    """rsync for librsync-dev, librsync.h and -lrsync; nothing for what is too short to tell."""
    name = name.lower().removeprefix("pc:").removeprefix("cmake:").removeprefix("-l")
    name = re.sub(r"[\d.-]*(?:-dev|\.h)?$", "", re.sub(r"-dev$", "", name)).removeprefix("lib")
    return name if len(name) > 2 else ""


_OPENSSL = [f"perl:{name}" for name in ("FindBin", "IPC::Cmd", "File::Compare", "File::Copy")]
_OPENSSL += ["bin:perl", "perl:Time::Piece"]
_LIBRESSL, _OPENSSL_OF_SUSE = "libressl-devel", "libopenssl-devel"
MAX_OF_CRATES = 6


def _for_bindgen(distro: Distro) -> dict[str, str | None]:
    """What bindgen needs. SUSE's libclang comes without the headers of its own, clang has them."""
    names = ["libclang.so"]
    if distro.id.startswith(("opensuse", "tumbleweed")):
        names.append("bin:clang")
    return {name: provider(name, distro) for name in names}


def _forecast(
    needs: Mapping[str, str | None], asked: Sequence[str] | None, distro: Distro
) -> _Forecast:
    """The recipe's packages that the source asks for too. The recipe can be longer than the build,
    or of a program that only shares the name: the rest waits for a failure that speaks of it."""
    absent = [name for name, package in needs.items() if not package]
    if asked is None:
        return _Forecast({p for p in needs.values() if p}, absent=absent)
    crates = needs_of([word for word in asked if word.startswith("crate:")], distro)
    others = ("crate:", "bin:", QMAKE, RUNS, COMPILED, IN_WHEEL, MANY_FILES, WITH_TORCH, OLD_CYTHON)
    words = [word for word in asked if not word.startswith((*others, TOGETHER))]
    proofs: dict[str, set[bool]] = {}
    for word in words:
        if package := provider(word, distro):
            proofs.setdefault(package, set()).add(word.startswith(("-l", "pc:")))
            # scylla-driver, of libev: many packages have an ev.h, so ev.h alone names none
            if word.startswith("-l") and f"{word[2:]}.h" in words:
                proofs[package].add(False)
    seen = set(proofs) | {p for need in crates.values() for p in need.values() if p}
    called = {_stem(word) for word in words} - {""}
    seen |= {package for name, package in needs.items() if package and _stem(name) in called}
    forecast = _Forecast({p for p in needs.values() if p in seen})
    if "crate:clang-sys" in asked:  # each failure of a Rust project costs all of its build
        forecast.now |= {package for package in _for_bindgen(distro).values() if package}
    if "crate:openssl-src" in asked:  # the whole of OpenSSL, that perl configures
        forecast.now |= {package for name in _OPENSSL if (package := provider(name, distro))}
    # Cargo.lock names what is optional too, but a few packages cost less than a second build
    of_crates = {package for need in crates.values() for package in need.values() if package}
    if len(of_crates) <= MAX_OF_CRATES:
        forecast.now |= of_crates
    # No recipe has it, and the source both includes it and links with it
    forecast.now |= {package for package, kinds in proofs.items() if len(kinds) == 2}
    for word in asked:
        if word.startswith(TOGETHER):
            modules = word[len(TOGETHER) :].split()
            all_of_it = {p for name in modules if (p := provider(f"pc:{name}", distro))}
            forecast.now |= all_of_it if all_of_it & forecast.now else set()
    for name, package in needs.items():
        word = "" if name in _TOOLS else _stem(name)
        if word and package and package not in forecast.now:
            forecast.later[word] = package
    for word in words:  # it links with this, and only one of its own words says so
        package = provider(word, distro) if word.startswith(("-l", "pc:")) else None
        if package and package not in forecast.now and _stem(word):
            forecast.later.setdefault(_stem(word), package)
    forecast.in_wheel = {word[len(IN_WHEEL) :] for word in asked if word.startswith(IN_WHEEL)}
    programs = {word[4:]: provider(word, distro) for word in asked if word.startswith("bin:")}
    forecast.programs = {name: package for name, package in programs.items() if package}
    if JNI in asked and (jdk := provider("bin:javac", distro)):
        forecast.programs["javac"] = jdk  # some only say that None is not a path (javabridge)
    if qt := next((word[len(QMAKE) :] for word in asked if word.startswith(QMAKE)), ""):
        forecast.qt = qt
        parts = [f"pc:Qt{qt}{part}" for part in ("Core", "Gui", "Widgets", "PrintSupport")]
        names = ["bin:qmake6" if qt == "6" else "bin:qmake-qt5", *parts]
        forecast.now |= {package for n in names if (package := provider(n, distro))}
    runs = [word[len(RUNS) :] for word in asked if word.startswith(RUNS)]
    runs = [name for name in runs if not shutil.which(name)]
    forecast.now |= {p for name in runs if (p := provider(f"bin:{name}", distro))}
    if NO_CONFIGURE in asked:
        forecast.now |= {forecast.programs[n] for n in _AUTOTOOLS if n in forecast.programs}
    if any(word.startswith("boost/python") for word in words):  # which is not only headers
        both = provider("boost/python.hpp", distro), provider(f"{_BOOST}3", distro)
        forecast.now |= {package for package in both if package}
    if distro.id.startswith(("opensuse", "tumbleweed")):
        # The plain BLAS has no interface for C there, and dlib finds that out when it is loaded
        plain = {provider(name, distro) for name in ("-lblas", "-llapack")} - {None}
        if plain & forecast.now and (whole := provider("cblas.h", distro)):
            forecast.now.add(whole)
    if absent:
        debian = find_distro(RECIPES)
        there = {provider(word, debian) for word in words}
        forecast.absent = [name for name in absent if name in there] or absent
    return forecast


HEADERS_OF_R = _R_HEADERS


def forecast_of(needs: Mapping[str, str | None], asked: Sequence[str], distro: Distro) -> set[str]:
    """The packages to have before the first try, those of the programs that it runs too."""
    forecast = _forecast(needs, asked, distro)
    now = forecast.now | {
        package for name, package in forecast.programs.items() if name in _AUTOTOOLS
    }
    # gsl-config says how to link with GSL: with one of its headers these are the two words
    configs = [name for name in asked if re.fullmatch(r"bin:.+-config", name)]
    headers = [name for name in asked if name.endswith((".h", ".hpp"))] if configs else []
    of_headers = {provider(name, distro) for name in headers}
    now |= {p for name in configs if (p := provider(name, distro)) and p in of_headers}
    return now | _of_one_name(asked, distro)


def _of_one_name(asked: Sequence[str], distro: Distro) -> set[str]:
    """What a module of pkg-config brings, where a header has its name: gtkspell-2.0 and
    gtkspell/gtkspell.h. Such a header is in a folder of its version, so its package is not known,
    or it is the one of another version: gtk/gtk.h is of GTK 3, and Gtk2 asks for gtk+-2.0."""
    folders = {name.partition("/")[0] for name in asked if re.fullmatch(r"[\w-]+/.+\.h(pp)?", name)}
    found: dict[str, set[str]] = {}
    for name in asked:
        stem = re.match(r"pc:([a-z]{3,})", name)
        if stem and stem[1] in folders and (package := provider(name, distro)):
            found.setdefault(stem[1], set()).add(package)
    return {package for ones in found.values() if len(ones) == 1 for package in ones}


def run(
    command: Sequence[str],
    distro: Distro,
    *,
    install: bool,
    execute: Callable[[Sequence[str], IO[bytes]], int] | None = None,
    check: Callable[[Sequence[str]], list[Check]] = verify,
    load: Callable[[str, str], str] | None = None,
    read: Callable[[Sequence[str]], dict[str, list[str]]] | None = None,
    progress: IO[str] | None = None,
) -> Report:
    _heard()
    load = load or load_of_python
    plainly = execute or execute_in
    index = ""  # of the PyTorch for processors, from when one is needed
    descriptor, name = tempfile.mkstemp(prefix="pkgpls-run-", suffix=".log")
    report = Report(1, Path(name))
    start = time.monotonic()
    tried: set[str] = set()
    watch = watched(functools.partial(say, progress)) if install else contextlib.nullcontext()
    with os.fdopen(descriptor, "wb") as log, watch:

        def execute(argv: Sequence[str], log: IO[bytes]) -> int:
            # That index does not say when each file came, and pip refuses it if it is asked to look
            dated = any(word.startswith(f"{_AS_OF}=") for word in argv)
            pips = index and not dated and any("pip" in word for word in argv)
            return plainly(["env", f"{_INDEX_MORE}={index}", *argv] if pips else argv, log)

        def for_processors() -> None:
            """From here on pip takes the PyTorch without the libraries of a card, for there is none
            here: 0.2 GB in the place of 3, and no build asks for CUDA for having found it."""
            nonlocal index
            if install and not index and (index := processor.small_index(command)):
                say(progress, f"no NVIDIA card here: PyTorch comes from {index}. {_FROM_PYPI}")

        def swaps_openssl(names: Sequence[str]) -> bool:
            """Whether zypper is about to bring LibreSSL for a package that takes either, as
            postgresql-devel. From then on it refuses all that needs OpenSSL itself."""
            if not distro.id.startswith(("opensuse", "tumbleweed")) or _LIBRESSL in names:
                return False
            log.flush()
            start = log.tell()
            line = distro.install_command(names, unattended=True)
            install_line(line.replace(" install ", " install --dry-run ", 1), execute, log)
            said = _read(report.log, start)
            if _LIBRESSL not in said or "Problem:" in said:
                return False
            return all(c.verdict == OFFICIAL and not c.installed for c in check([_OPENSSL_OF_SUSE]))

        def get(packages: Iterable[str]) -> bool:
            """Whether any of them was installed."""
            since = time.time()
            packages = set(packages)
            packages |= {c for p in packages & set(_COMPANIONS) for c in _COMPANIONS[p]}
            new = sorted({package for package in packages if package not in tried})
            tried.update(new)
            if not new:
                return False
            checks = checked(new, distro, check, execute if install else None, log)
            good = [c.package for c in checks if c.verdict == OFFICIAL and not c.installed]
            report.refused += [c for c in checks if c.verdict != OFFICIAL]
            if not install:
                report.wanted += good
                return False
            if not good:
                return False
            repositories = {package.partition("@")[0]: package for package in new}
            if swaps_openssl(good):
                good.append(_OPENSSL_OF_SUSE)
                repositories[_OPENSSL_OF_SUSE] = _OPENSSL_OF_SUSE
            say(progress, f"installing {' '.join(good)}")

            def fails(names: Sequence[str]) -> bool:
                line = distro.install_command([repositories[n] for n in names], unattended=True)
                return bool(install_line(line, execute, log))

            if fails(good):
                # One that conflicts with what is here must not keep the others out
                entered: list[str] = []
                for tries, name in enumerate(good if len(good) > 1 else []):
                    if tries == MAX_REFUSED and not entered:
                        break  # no network, no permission: it is not about a package
                    if not fails([name]):
                        entered.append(name)
                report.conflicts += [name for name in good if name not in entered]
                good = entered
            if not good and not report.installed:  # or else it works, and refused only these
                report.stopped = "the package manager failed and installed nothing, see the log"
            report.installed += good
            if good:
                for name, file in links_unsaid(since).items():
                    if (package := provider(name, distro)) and get([package]):
                        report.why[package] = f"{name}, asked by {file}"
            return bool(good)

        def recipes(names: Iterable[str]) -> list[str]:
            """The packages of the short recipes among those that Debian builds these with."""
            needs = [need.values() for need in needs_of([*names], distro).values()]
            return [p for need in needs if len(need) <= MAX_OF_RECIPE for p in need if p]

        at = _program_of(command)
        if command and "/" not in command[at] and not _is_here(command[at]):
            get(filter(None, [provider(f"bin:{command[at]}", distro)]))
        others = others_of(command)
        # A gem can come compiled, unless it is asked for as source, and what CPAN has never does
        from_source = (
            _AS_SOURCE.search(" ".join(command)) and others[:1] and others[0][:4] == "gem:"
        )
        if of_source := recipes(n for n in others if from_source or n.startswith("cpan:")):
            tools = [provider(name, distro) for name in ("bin:gcc", "bin:make")]
            if from_source:
                tools += [provider(name, distro) for name in ("bin:g++", "ruby.h")]
            get(filter(None, [*tools, *of_source]))
        of_r = r_packages(command)
        others += [named(f"cran:{name}") for name in of_r]

        def compiled_by_r() -> list[str]:
            """What R will compile for these, of what they depend on too."""
            log.flush()
            start = log.tell()
            said = " ".join(command)
            chosen = _R_REPOSITORY.search(said)
            asks = ["Rscript", "--vanilla", "-e", _R_ASKS, chosen[1] if chosen else _R_CRAN]
            if execute([*asks, *of_r], log):
                return of_r
            log.flush()
            names = re.search(r"^to compile:(.*)$", _read(report.log, start), re.M)
            return names[1].split() if names else of_r

        if install and of_r and (to_compile := compiled_by_r()):
            tools = [provider(name, distro) for name in _FOR_R]
            headers_of_r = _R_HEADERS.get(distro.name)
            get(
                filter(
                    None, [*tools, headers_of_r, *recipes(named(f"cran:{n}") for n in to_compile)]
                )
            )
        projects = projects_of(command)
        found = needs_of(projects, distro)
        asked = (read or read_sources)(command) if projects else {}
        forecasts = {p: _forecast(found.get(p, {}), asked.get(p), distro) for p in projects}
        # Seen to need all of theirs, for what they are loaded beside
        forecasts |= {p: _forecast(found[p], None, distro) for p in found if p in BESIDE}
        before = {package for one in forecasts.values() for package in one.now}
        if projects:
            before |= {tool for name in _TOOLCHAIN if (tool := provider(name, distro))}
            if any(MANY_FILES in words for words in asked.values()):
                ccache = provider("bin:ccache", distro)
                before |= {ccache} if ccache and "@" not in ccache else set()
        get(before)
        if any(WITH_TORCH in words for words in asked.values()):
            for_processors()

        too_old: list[str] = []  # what was said of libraries that are here in another version

        def lacks(text: str) -> bool:
            """Whether something that this output misses was installed."""
            names = list(dict.fromkeys(logged_errors(text) + errors_in(text, probes=True)))
            names = one_of_each(names, distro)
            names = [n for n in names if not (n.startswith("bin:") and shutil.which(n[4:]))]
            packages = {n: provider(n, distro) for n in names}
            if "libclang.so" in packages:
                packages |= _for_bindgen(distro)
            if install:
                for n in [n for n, package in packages.items() if not package]:
                    packages[n] = (_OF_MPI.fullmatch(n) and _MPI.get(distro.name)) or (
                        _development_of(n, distro, check)
                    )
                for folder, name in _NO_DATA.findall(text):
                    if not Path(folder).exists():
                        packages[folder] = _data_of(name, check)
            report.unknown += [n for n, p in packages.items() if not p and n not in report.unknown]
            if not report.stopped and get(filter(None, packages.values())):
                return True
            too_old.extend(item.advice for item in wrong_versions(text))
            report.advice += too_old
            if any(map(needs_system_python, names)):
                report.advice.append(VIRTUALENV)
            return False

        begins = 0
        links = ""
        settling: Future[tuple[str, bytes]] | None = None
        tools_at: dict[int, str] = {}  # the programs that pip brought for the build of each
        with_torch: set[int] = set()  # the forecasts of those that did not declare it
        lacked: dict[int, list[str]] = {}  # all that was brought for the build of each, apart
        hopeless: dict[str, str] = {}  # what a long build said, that nothing was found to do about
        lost: list[str] = []  # not built at the same time as the others: each has its turn alone

        def linked(text: str) -> bool:
            """Whether a library that is here under another name was given the one looked for."""
            wanted = [n[2:] for n in errors_in(text, probes=True) if n.startswith(_BOOST)]
            return link_to(wanted)

        def link_to(wanted: Iterable[str]) -> bool:
            nonlocal links
            for name in wanted:
                file = _under_another_name(name) if install else ""
                if not file:
                    report.advice.append(BOOST_PYTHON.format(name))
                else:
                    links = links or tempfile.mkdtemp(prefix="pkgpls-lib-")
                    link = Path(links, f"lib{name}.so")
                    if not link.is_symlink():
                        link.symlink_to(file)
                        say(progress, f"lib{name}.so is {file} here, linked for this build only")
                        return True
            return False

        extra: dict[str, str] = {}  # what the environment of this command is given
        at_once = min(len(_processors()), MAX_TESTS)
        of_cpan = bool(others) and others[0].startswith("cpan:")
        if install and of_cpan and at_once > 1 and _AT_ONCE not in os.environ:
            # Most of the time of a module is its tests: 68 s of Sereal::Decoder were 42 with this
            extra[_AT_ONCE] = f"j{at_once}"
        profiles: list[str] = []  # the folder with what R reads first
        if install and of_r:
            extra["LANGUAGE"] = "en"  # what failed is only in its words
            if _R_USER not in os.environ and (width := width_of_machine()) > 1:
                profiles.append(tempfile.mkdtemp(prefix="pkgpls-r-"))
                Path(profiles[0], "profile.R").write_text(_R_PROFILE.format(width))
                extra[_R_USER] = str(Path(profiles[0], "profile.R"))
            files = min(len(_processors()), _free() // MEMORY_OF_A_FILE)
            if files > 1 and _CMAKE_JOBS not in os.environ:
                # otelsdk compiles one file at a time if nobody says more, as CRAN asks: 347 s and
                # not 157, on four processors
                extra[_CMAKE_JOBS] = str(files)
        shims: list[str] = []  # the folder with a pkg-config that takes two options in one word

        def of_its_parts(text: str) -> bool:
            """Whether something was got that Debian builds the part that failed with."""
            parts = [f"{kind}:{name}" for kind, says in _PART_FAILED for name in says.findall(text)]
            packages: list[str | None] = [*recipes(map(named, parts))]
            if _NATIVE.search(text):  # it says one of these at a time, and goes on for each
                packages += [provider(name, distro) for name in ("ruby.h", "bin:gcc", "bin:make")]
            return get(filter(None, packages))

        def around(text: str) -> bool:
            """Whether something was changed around a command that lacks no package."""
            if not install:
                return False
            if not shims and _TWO_IN_ONE.search(text) and (program := shutil.which("pkg-config")):
                shims.append(tempfile.mkdtemp(prefix="pkgpls-pc-"))
                for name in ("pkg-config", f"{platform.machine()}-linux-gnu-pkg-config"):
                    wrapper = Path(shims[0], name)
                    wrapper.write_text(_PKG_CONFIG.format(shlex.quote(program)))
                    wrapper.chmod(0o755)
                say(progress, "pkg-config takes two options in one word, for this build only")
                return True
            if _NO_MEMORY.search(text) and extra.pop(_CMAKE_JOBS, ""):
                extra.pop(_R_USER, "")
                say(progress, "no memory for several files at once: one after another")
                return True
            if _NO_MEMORY.search(text) and extra.pop(_R_USER, ""):
                say(progress, "no memory for several packages of R at once: one after another")
                return True
            if of_r and (locks := _unlocked(text)):
                say(progress, f"R left a lock when it was stopped, now in {' '.join(locks)}")
                return True
            tests = _TESTS_FAILED.search(text)
            if tests and not {"TERM"} & {*os.environ, *extra} and _OF_TERMINAL.search(text):
                extra["TERM"] = "xterm"
                say(progress, "its tests want a terminal's name: again with TERM=xterm")
                return True
            if tests and extra.pop(_AT_ONCE, ""):
                say(progress, "tests failed: again, one after another")
                return True
            asks = _WANTS_FOLDER.search(text) if others else None
            if asks and asks[1] not in {*os.environ, *extra, "JAVA_HOME"}:
                extra[asks[1]] = "/usr"  # where the distribution's own library is
                say(progress, f"it asks for a folder in {asks[1]}: again with /usr")
                return True
            return False

        qmakes: dict[str, str] = {}
        headers = cythons = ""
        flags: dict[int, dict[str, list[str]]] = {}  # of the forecast of each project

        own_flags: list[str] = []
        # Whether the build of this forecast, whose compiler gets the last word on its size, has
        # clang for C++
        small: dict[int, bool] = {}
        # Those in which only a source that had no memory is compiled again, and not all of them
        patient: set[int] = set()
        of_mpi: set[int] = set()  # those that said that they lack an MPI
        alone_for: dict[int, Path] = {}  # what they had no memory for, and no flag says it
        compilers: dict[bool | None, str] = {}
        keep: list[str] = []  # the folder with the compilers that keep what they did, and ccache
        plain: list[str] = []  # the folder with a `python`, where there is only python3

        def kept(name: str) -> str | None:
            """This compiler, by a program that does not compile the same source twice."""
            program = shutil.which(name)
            if not program or not keeping():
                return program
            wrapper = Path(keep[0], name)
            if not wrapper.exists():
                wrapper.write_text(_keeper(program, keep[1], _cache()))
                wrapper.chmod(0o755)
            return str(wrapper)

        def keeping() -> bool:
            """Whether ccache is here. One that the user has in the place of the compiler stays."""
            if not keep and install and projects and (ccache := _ccache()):
                keep.extend([tempfile.mkdtemp(prefix="pkgpls-kept-"), ccache])
            return bool(keep)

        def small_compilers(clang: bool | None) -> str:
            """A folder with compilers that take less: at once, or (None) when it is needed."""
            if clang not in compilers:
                compilers[clang] = tempfile.mkdtemp(prefix="pkgpls-cc-")
                lock = Path(tempfile.gettempdir(), f"pkgpls-cc-{os.getpid()}.lock")
                for name in _COMPILERS:
                    if program := kept(_CLANG if clang and "+" in name else name):
                        wrapper = Path(compilers[clang], name)
                        less = " ".join((*_SMALLER, "-fno-lto"))
                        wrapper.write_text(
                            _PATIENT.format(
                                cython=_CYTHON,
                                cpp="+" if "+" in name else "",
                                alone=_ALONE,
                                lock=shlex.quote(str(lock)),
                                program=shlex.quote(program),
                                first="" if clang is None else less,
                                less=less,
                                last=" ".join(
                                    f"${word}"
                                    for word in (_LAST_WORD, _LAST_CPP)[: 1 + ("+" in name)]
                                ),
                            )
                        )
                        wrapper.chmod(0o755)
            return compilers[clang]

        def has_clang() -> bool:
            if not shutil.which(_CLANG):
                get(
                    filter(
                        None, [provider(f"bin:{_CLANG}", distro) or provider("bin:clang", distro)]
                    )
                )
            return bool(shutil.which(_CLANG))

        def openmp() -> str:
            """The package with the OpenMP of this system's clang."""
            # Debian has one for each release of clang, and this one is of its default
            return "libomp-dev" if distro.name in _OF_DEBIAN else provider("-lomp", distro) or ""

        def usual(name: str) -> str:
            """What Python compiles with: a CFLAGS takes the place of it all, -O2 included."""
            if name in ("MAKEFLAGS", _CMAKE_JOBS, *_RUST_SMALLER):
                return ""  # what takes less, in the place of what the environment asks for
            if os.environ.get(name) or name not in ("CFLAGS", "CXXFLAGS"):
                return os.environ.get(name, "")
            if not own_flags:
                own_flags.append(_flags_of(_python_of(command)))
            return own_flags[0]

        def limited(given: dict[str, list[str]], limit: str) -> bool:
            """Whether what pip brings for this build has a limit that it did not have."""
            if _LIMITED[0] not in given:
                limits = Path(tempfile.mkdtemp(prefix="pkgpls-limits-"), "limits.txt")
                limits.write_text("")
                given |= {name: [str(limits)] for name in _LIMITED}
            limits = Path(given[_LIMITED[0]][0])
            if limit in (before := limits.read_text()).split():
                return False
            limits.write_text(f"{before}{limit}\n")
            return True

        def flagged(text: str, left: Iterable[_Forecast]) -> bool:
            """Whether the compiler told what makes it take a source that is older than it."""
            mine = list(left)
            if not install or len(mine) != 1:
                return False
            given = flags.setdefault(id(mine[0]), {})
            if _FOR_CONDA.search(text) and _CONDA not in {*given, *os.environ}:
                given[_CONDA] = ["/usr"]
                say(progress, "it asks for conda's folder, and gets that of the system")
                return True
            if _OLD_CYTHON.search(text) and _CYTHON not in given:
                # And nothing else yet: what the new code needs is not what the old one did
                given |= {"CYTHON_FORCE_REGEN": ["1"], _CYTHON: [later_cython()]}
                patient.add(id(mine[0]))
                say(progress, "its C is of an older Cython: made again from its .pyx files")
                return True
            if _CYTHON in given and "Error compiling Cython file" in text:
                return False  # what the old C still says is not to be mended with flags
            new = False
            last = given.setdefault(_LAST_WORD, [])
            for name in ("CFLAGS", "CXXFLAGS"):
                # A Makefile's own flags are only for who gives none, and -fPIC was one of them
                if _NO_PIC.search(text) and (ours := given.pop(name, [])):
                    last += [flag for flag in ours if flag not in last]
                    patient.add(id(mine[0]))
                    new = True
            forgotten = _FORGOTTEN.findall(text) + (
                ["algorithm"] if _ALGORITHM.search(text) else []
            )
            forgotten += [_OF_SYSTEM[name] for name in _NO_SYSTEM.findall(text)]
            called = _IMPLICIT.findall(text)
            forgotten += [_DECLARED_IN[name] for name in called if name in _DECLARED_IN]
            for header in dict.fromkeys(forgotten):
                # Those of C++ have no ending, and a C compiler would not find them
                # And setuptools gives CFLAGS to a source of C++ only if there is no CXXFLAGS
                flag = f"-include {header}"
                for name in ("CFLAGS", "CXXFLAGS") if header.endswith(".h") else ("CXXFLAGS",):
                    if flag not in last and flag not in given.setdefault(name, []):
                        given[name].append(flag)
                        new = True
            renamed = {f"_{public}": public for public in _NOW_PUBLIC.findall(text)}
            renamed |= {old: _RENAMED[old] for old in _GONE.findall(text)}
            for gone, now in renamed.items():
                for name in ("CFLAGS", "CXXFLAGS"):
                    flag = f"-D{gone}={now}"
                    if flag not in last and flag not in given.setdefault(name, []):
                        given[name].append(flag)
                        new = True
            warnings = _STRICTER.findall(text) + _NO_RETURN.findall(text)
            if _TRIED_IN_VAIN.search(text) and _AN_ERROR_HERE in _flags_of(_python_of(command)):
                warnings.append("return-type")
            for warning in dict.fromkeys(warnings):
                flag = f"-Wno-error={warning}"
                if flag not in last and flag not in given.setdefault("CFLAGS", []):
                    given["CFLAGS"].append(flag)
                    new = True
            if (untyped := list(dict.fromkeys(_NO_TYPE.findall(text)))) and _INT not in last:
                last.append(_INT)
                patient.add(id(mine[0]))
                for where, name in untyped[:3]:
                    report.advice.append(NO_TYPE.format(where, f"`{name}`" if name else "a name"))
                new = True
            last_cpp = given.get(_LAST_CPP, [])
            if _TEMPLATES.search(text) and _NO_TEMPLATES not in last_cpp:
                given[_LAST_CPP] = [*last_cpp, _NO_TEMPLATES]
                patient.add(id(mine[0]))
                new = True
            for option in dict.fromkeys(_REGARDLESS.findall(text)):
                if f"-D{option}" not in given.setdefault("CMAKE_ARGS", []):
                    given["CMAKE_ARGS"].append(f"-D{option}")
                    new = True
            for ending, warning in dict.fromkeys(_AS_ERROR.findall(text)):
                if _ALL_WARNINGS not in text or warning in _STAY:
                    continue
                # A flag of one language is itself a warning in the other
                in_c = ending == "c" or (ending == "h" and f"cc1: {_ALL_WARNINGS}" in text)
                name = "CFLAGS" if in_c else "CXXFLAGS"
                flag = f"-Wno-error={warning}"
                if flag in last:
                    continue
                if flag not in given.setdefault(name, []):
                    given[name].append(flag)
                else:
                    # pynng gives CMake flags of its own: only the compiler itself can be told
                    last.append(flag)
                    patient.add(id(mine[0]))
                new = True
            if (old_gdal := _OLD_GDAL.search(text)) and limited(given, f"gdal<={old_gdal[1]}"):
                report.advice.append(GDAL.format(old_gdal[1]))
                new = True
            for major, project, here in _OTHER_MAJOR.findall(text):
                limit = f"{project}<{int(major) + 1}"
                if int(here) > int(major) and limited(given, limit):
                    say(progress, f"building with {limit}, that its CMakeLists.txt asks for")
                    return True
            for says, limit in _LIMITS:
                if not says.search(text):
                    continue
                if limited(given, limit):
                    say(progress, f"building with {limit}, that its source was written for")
                    return True
            last_cpp = given.get(_LAST_CPP, [])
            old_cpp = _OLD_CPP.search(text)
            if old_cpp and not any(flag.startswith("-std=") for flag in last_cpp):
                given[_LAST_CPP] = [*last_cpp, f"-std=c++{old_cpp[1]}"]
                patient.add(id(mine[0]))
                new = True
            old_c = _OLD_C.search(text) and "-std=gnu17" not in last
            if old_c and "-std=gnu17" not in given.setdefault("CFLAGS", []):
                given["CFLAGS"].append("-std=gnu17")
                new = True
            jobs = "j" in os.environ.get("MAKEFLAGS", "")
            if jobs and "MAKEFLAGS" not in given and _UNORDERED.search(text):
                given["MAKEFLAGS"] = ["-j1"]
                new = True
            if (old := _OLD_CMAKE.search(text)) and "CMAKE_POLICY_VERSION_MINIMUM" not in given:
                given["CMAKE_POLICY_VERSION_MINIMUM"] = [old[1]]
                new = True
            if _NOT_IN_PLACE.search(text) and _ALL_FOLDERS[0] not in given:
                given |= {name: ["1"] for name in _ALL_FOLDERS}
                new = True
            if _NO_MEMORY_IN_RUST.search(text):
                if all(given.get(name) == value for name, value in _RUST_SMALLER.items()):
                    # It is one crate, alone and with less: each other try takes as long and ends
                    # the same. raygeo took 64 minutes that others needed
                    say(progress, "one crate has no memory here even alone: not tried again")
                    return False
                given |= _RUST_SMALLER
                new = True
            elif _NO_MEMORY.search(text):
                if "SIGKILL" in text:  # of a compiler of C, as a build.rs says it
                    given[_CARGO_JOBS] = ["1"]
                this = id(mine[0])
                waited, had = this in patient, bool(shutil.which(_CLANG))
                patient.add(this)
                clang = bool(_IN_CPP.search(text)) and has_clang()
                smaller = [flag for flag in _SMALLER if flag not in last]
                if smaller and shutil.which("flock") and (not waited or (clang and not had)):
                    # The flags of all stay, for with others all is compiled again: 11 minutes of
                    # eigenpy, for three of its sources
                    say(progress, "compiling alone, and with less, only what had no memory")
                    return True
                last += smaller
                if smaller:  # and then one compiler at a time
                    small[this] = clang
                    if not shutil.which("flock"):
                        given |= {"MAKEFLAGS": ["-j1"], _CMAKE_JOBS: ["1"]}
                    new = True
                elif small.get(this):
                    small[this] = False
                    new = True
            elif (
                small.get(id(mine[0])) and _NO_OPENMP.search(text) and get(filter(None, [openmp()]))
            ):
                new = True  # clang has its own, apart from it
            # A source that only GCC takes. What is not here is not here for GCC either
            elif small.get(id(mine[0])) and not _NO_FILE.search(text):
                small[id(mine[0])] = False
                new = True
            if new and (_told(given) or small.get(id(mine[0]))):
                said = _told(given) + (f" and {_CLANG}" if small.get(id(mine[0])) else "")
                say(progress, f"compiling with {said}")
            return new

        def of_its_time(text: str, left: Iterable[_Forecast]) -> bool:
            """Whether a source that newer releases broke is built with those of its own time."""
            mine = [p for p, one in forecasts.items() if any(one is each for each in left)]
            if not install or len(mine) != 1 or _AS_OF in os.environ or mine[0] not in asked:
                return False
            given = flags.setdefault(id(forecasts[mine[0]]), {})
            if _AS_OF in given or not _OF_ANOTHER_TIME.search(text) or _NO_MEMORY.search(text):
                return False
            if _OF_CYTHON_2.search(text) and _OLD_RULES not in given:
                return False  # the rules of then are enough, and all that is brought stays new
            position = dict(_projects_at(command)).get(mine[0], -1)
            pinned = re.search(r"==([\w.!+-]+)$", command[position]) if position >= 0 else None
            pip_of = _python_of(command)
            day = _day_for(released(mine[0].partition(":")[2], pinned[1] if pinned else ""), pip_of)
            if not day or not _takes_a_day(pip_of):
                return False
            given[_AS_OF] = [day]
            say(progress, f"building with what PyPI had on {day}, soon after its release")
            return True

        def in_words(text: str) -> bool:
            """Whether a package was got for a name in what the project itself says that it lacks.
            Only to try: it is not an answer, and what it did not help with says so again."""
            lines = telling(text, TAIL)
            end = "\n".join(lines)
            other = (_COMPILER, _NO_MEMORY, _UNDECLARED, _NO_TORCH)  # those say what is wrong
            if not install or any(known.search(end) for known in other):
                return False
            return get(packages_named(lines, distro))

        def in_a_folder(text: str, left: Iterable[_Forecast]) -> bool:
            """Whether a build was told of the folder of a header that is here: Eigen/Core is in
            /usr/include/eigen3, and not all projects look there."""
            mine = list(left)
            if not install or len(mine) != 1:
                return False
            given, new = flags.setdefault(id(mine[0]), {}), []
            for header in errors_in(text, probes=False):
                if ("." not in header and "/" not in header) or not provider(header, distro):
                    continue
                if (folder := _folder_with(header)) and folder not in str(given.get("CFLAGS")):
                    for name in ("CFLAGS", "CXXFLAGS"):  # after all others: it hides nothing
                        given.setdefault(name, []).append(f"-idirafter {folder}")
                    new.append(folder)
            if new:
                say(progress, f"compiling with the headers of {' '.join(new)}")
            return bool(new)

        def numpy_for(text: str) -> bool:
            """Whether the headers of numpy were got for a build that does not look where its own
            numpy is. They come from PyPI, and no distribution's would be of the same version."""
            nonlocal headers
            if not install or headers or not re.search(r"\bnumpy/\w+\.h: No such file", text):
                return False
            if len(at := _projects_at(command)) < 1 or "install" not in command[: at[0][1]]:
                return False
            headers = tempfile.mkdtemp(prefix="pkgpls-numpy-")
            pip = command[: command.index("install")]
            if execute([*pip, "install", "--quiet", "--target", headers, "numpy"], log):
                return False
            say(progress, "numpy's headers given to this build only")
            return True

        def later_cython() -> str:
            """The folder of a Cython that knows this Python, for a build whose own does not."""
            nonlocal cythons
            if cythons or not (at := _projects_at(command)):
                return cythons or "1"
            if "install" not in command[: at[0][1]]:
                return "1"
            folder = tempfile.mkdtemp(prefix="pkgpls-cython-")
            pip = [*command[: command.index("install")], "install", "--quiet", "--target"]
            if _version_of(_python_of(command)) in ("310", "311", "312", "313"):
                execute([*pip, f"{folder}/before", "Cython<3.1"], log)  # 3.14 has none of these
            if execute([*pip, folder, "Cython"], log):
                shutil.rmtree(folder, ignore_errors=True)
                return "1"
            cythons = folder
            return folder

        given_qt: set[str] = set()

        def pyqt_for(text: str, left: Iterable[_Forecast]) -> bool:
            """Whether PyQt, that these projects depend on, was installed before them."""
            versions = {one.qt for one in left} - {""} - given_qt
            if not install or len(versions) != 1 or not _NO_BINDINGS.search(text):
                return False
            if "install" not in command[: _projects_at(command)[0][1]]:
                return False
            given_qt.update(versions)
            name = f"PyQt{versions.pop()}"
            say(progress, f"{name} is needed where the project will be, installing it first")
            pip = command[: command.index("install")]
            return execute([*pip, "install", "--quiet", name], log) == 0

        def system_module(error: str) -> bool:
            """Whether the module of the system that this one only leads to was installed."""
            if not install or not (found := _OF_THE_SYSTEM.search(error)):
                return False
            name = (found[1] or found[2]).lower()
            names = [f"python{_version_of(python)}-{name}", f"python3-{name}"]
            official = [c.package for c in check(names) if c.verdict == OFFICIAL]
            return get(official[:1])

        def searching(left: Iterable[_Forecast]) -> list[str]:
            """What the environment of these builds needs besides the packages."""
            left = list(left)
            mine = [p for p, one in forecasts.items() if len(left) == 1 and one is left[0]]
            many = [project for project in mine if MANY_FILES in asked.get(project, ())]
            versions = {one.qt for one in left} - {""}
            qt = versions.pop() if len(versions) == 1 else ""
            if install and qt and not qmakes.get(qt) and (program := _qmake_of(qt)):
                qmakes[qt] = tempfile.mkdtemp(prefix="pkgpls-bin-")
                # Not a link: qmake looks for Qt from where it was called
                wrapper = Path(qmakes[qt], "qmake")
                wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(program)} "$@"\n')
                wrapper.chmod(0o755)
                say(progress, f"qmake is {program} for Qt {qt} here, given to this build only")
            found = next(Path(headers).glob("numpy/*core/include"), "") if headers else ""
            programs = [
                *plain,
                *shims,
                qmakes.get(qt, ""),
                *(tools_at.get(id(one), "") for one in left),
            ]
            mpi = _places(_MPI_PROGRAMS)[-1:] if install and not shutil.which("mpicc") else []
            programs += map(str, mpi)
            if len(left) == 1 and id(left[0]) in small:
                programs.append(small_compilers(small[id(left[0])]))
            elif (len(left) == 1 and id(left[0]) in patient) or (many and keeping()):
                # From the first build on for a large one: its first failure takes it all with it
                patient.add(id(left[0]))
                programs.append(small_compilers(None))
            paths = _searching(links, ":".join(filter(None, programs)), str(found))
            given = dict(flags.get(id(left[0]), {})) if len(left) == 1 else {}
            names = [name for project in mine for name in asked.get(project, ())]
            if mpi and mine and (id(left[0]) in of_mpi or any(map(_OF_MPI.fullmatch, names))):
                # Or it is built with an MPI that it does not find when it is loaded
                for folder in [d for d in mpi[0].parent.glob("lib*") if [*d.glob("libmpi.so*")]]:
                    path = f"-Wl,-rpath,{folder}"
                    given["LDFLAGS"] = [*given.get("LDFLAGS", []), path]
            java = install and JNI in names and "JAVA_HOME" not in os.environ
            if java and (home := _java_home()):
                given["JAVA_HOME"] = [home]
            if many and keep and (at := _links_of(many[0])):
                given[_AT] = [at]
            more = [f"{name}={value}" for name, value in extra.items()]
            more += [
                f"{name}={' '.join(filter(None, (usual(name), *some)))}"
                for name, some in given.items()
                if some
            ]
            if len(left) == 1 and id(left[0]) in patient:
                if id(left[0]) not in alone_for:
                    alone_for[id(left[0])] = Path(tempfile.mkdtemp(prefix="pkgpls-alone-"), "how")
                more.append(f"{_ALONE}={alone_for[id(left[0])]}")
            return [*(paths or ["env"]), *more] if more else paths

        def helps(text: str, left: Iterable[_Forecast]) -> bool:
            """Whether something was done about what this failure says."""
            # Only the end: a build says what it looks for long before it fails
            end = end_of(text).lower()
            hints = {word: p for one in left for word, p in one.later.items()}
            flags_help = flagged(text, left)  # besides the packages: each build takes minutes
            if _NO_MEMORY.search(text) and (flags_help or not _NO_FILE.search(text)):
                # It was compiling: what it looked for and did not find, it can do without. With
                # the system's Kokkos in the place of its own, pennylane-lightning does not build.
                # And when nothing is left to ask of the compiler, no package gives it memory
                return flags_help or (bool(of_r) and around(text))
            parts_help = of_its_parts(text)  # besides what it says: the next failure is theirs
            helped = (
                as_python(text)
                or lacks(text)
                or parts_help
                or around(text)
                or get(p for word, p in hints.items() if word in end)
                or linked(text)
                or numpy_for(text)
                or pyqt_for(text, left)
                or flags_help
            )
            of_mpi.update(
                id(one) for one in left if any(map(_OF_MPI.fullmatch, errors_in(text, probes=True)))
            )
            # Last, for the package of a header can be here only since a moment ago
            return in_a_folder(text, left) or helped or in_words(text)

        def as_python(text: str) -> bool:
            """Whether the builds have the user's own Python from now on as `python` too."""
            python = _python_of(command)
            if plain or not install or not _NO_PYTHON.search(text) or shutil.which("python"):
                return False
            if not (python := shutil.which(python) or ""):
                return False
            plain.append(tempfile.mkdtemp(prefix="pkgpls-python-"))
            # Not a link: Python looks for its environment from where it was called
            wrapper = Path(plain[0], "python")
            wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(python)} "$@"\n')
            wrapper.chmod(0o755)
            say(progress, "python is given to these builds, that have only python3 here")
            return True

        def runs(left: Iterable[_Forecast]) -> bool:
            """The failure names nothing that a package has: what its build runs and is not here."""
            programs = {name: p for one in left for name, p in one.programs.items()}
            return get(p for name, p in programs.items() if not shutil.which(name))

        def torch_from(pins: str) -> str:
            """The folder of PyTorch, installed if it is not here. It is in the user's environment,
            where the command puts it too: the project needs it to run, and in this release."""
            python = _python_of(command)
            if not (here := _folder_of(python, "torch")) and install:
                for_processors()
                pip, chosen = command[: command.index("install")], _pinned(pins, "torch")
                say(progress, f"installing {chosen or 'torch'}, that a build here needs first")
                some = [chosen, "-c", pins] if chosen else ["torch"]
                if execute([*pip, "install", *some], log) == 0:
                    here = _folder_of(python, "torch")
            return here

        def shown(here: str, one: _Forecast) -> bool:
            """Whether CMake now finds the PyTorch that this project did not declare."""
            if not here:
                return False
            toolchain = Path(tempfile.mkdtemp(prefix="pkgpls-cmake-"), "in-wheels.cmake")
            toolchain.write_text(f"{IN_WHEELS}list(APPEND CMAKE_PREFIX_PATH [=[{here}]=])\n")
            flags.setdefault(id(one), {})[_TOOLCHAIN_FILE] = [str(toolchain)]
            return True

        def lacks_torch(text: str, left: Iterable[_Forecast]) -> bool:
            """Whether a project that is built alone was given the PyTorch that it did not find."""
            mine = list(left)
            if not install or len(mine) != 1 or not _NO_TORCH.search(text):
                return False
            if id(mine[0]) in with_torch or os.environ.get(_TOOLCHAIN_FILE):
                return False
            with_torch.add(id(mine[0]))
            if settling:
                return shown(torch_from(settling.result()[0]), mine[0])
            with tempfile.TemporaryDirectory(prefix="pkgpls-pins-") as folder:
                return shown(torch_from(_settle(command, folder, execute)[0]), mine[0])

        def forgets(text: str, project: str) -> str:
            """What this build lacks that no package of the system is: it is built apart then."""
            end = end_of(text)
            if found := _UNDECLARED.search(end) or _SAID_NEEDED.search(end):
                name = next(filter(None, found.groups()))
                return "Cython" if name.lower() == "cython" else name.lower()
            if (absent := _NOT_ON_PYPI.search(text)) and _of_python(absent[1]):
                return "pkg_resources"
            if _LOST_IN_EXEC.search(end):
                return "exec"
            if _OLD_PYBIND11.search(text):
                return "pybind11"
            if _OLD_SPECIFIER.search(text):
                return "specifier"
            if _OF_CYTHON_2.search(text):
                return _OLD_RULES
            wanted = {n[6:].lower() for n in errors_in(text, probes=True) if n[:6] == "cmake:"}
            if wanted and _in_two_folders(_python_of(command)):
                own, _, version = project.partition("==")
                if wanted & {_name_in(one) for one in declared_by(source_of(own, version))}:
                    return "lib64"
            return ""

        def apart(name: str, project: str, folder: str, left: Iterable[_Forecast]) -> _Apart:
            """How a project is built with what it forgot to declare: that is brought to a folder
            of its own first, with what it did declare, for pip brings nothing to such a build."""
            pip, mine = command[: command.index("install")], list(left)
            if name == _OLD_RULES and len(mine) == 1:
                flags.setdefault(id(mine[0]), {})[_OLD_RULES] = ["1"]
            names = lacked.setdefault(id(mine[0]), []) if len(mine) == 1 else []
            names += [name] if name not in names else []
            chosen = [_TO_BUILD[one] for one in names if one in _TO_BUILD]
            if not any(one.startswith("setuptools") for one in chosen):
                chosen.append("setuptools")
            tools = [*chosen, "wheel", "numpy", "Cython"]
            own, _, version = project.partition("==")
            declared = [
                one
                for one in declared_by(source_of(own, version))
                if not _of_python(_name_in(one)) and _name_in(one) not in _TO_BUILD.keys() & names
            ]
            if "pybind11" not in [*names, *map(_name_in, declared)]:
                tools.append("pybind11")  # small, and who forgets one of these forgets them all
            Path(folder, "sitecustomize.py").write_text(FOR_A_BUILD)
            # Nor does it take limits for one: they are for what is brought here
            limits = flags.get(id(mine[0]), {}).get(_LIMITED[0], []) if len(mine) == 1 else []
            tools += [word for file in limits for word in ("-c", file)]
            if len(mine) == 1:
                tools_at[id(mine[0])] = str(Path(folder, "bin"))
            wheel = [*pip, "wheel", "--no-deps", "--no-build-isolation", "--wheel-dir", folder]
            both = _in_two_folders(_python_of(command))
            # With --target, pip leaves out the half of a folder that is in both, as cmeel.prefix
            at = Path(folder, "both")
            where = ["--prefix", str(at), "--ignore-installed"] if both else ["--target", folder]
            bring = [*pip, "install", "--quiet", *where, *tools]
            if declared and "torch" in names:
                bring += declared
            elif declared:
                # One of them for an older Python, as numpy==1.21, must not take the rest away
                bring = ["sh", "-c", f"{shlex.join([*bring, *declared])} || {shlex.join(bring)}"]
            if both:
                at.mkdir(exist_ok=True)
                (at / "lib").mkdir(exist_ok=True)
                if not (at / "lib64").is_symlink():
                    (at / "lib64").symlink_to("lib")
                moved = f"{shlex.quote(str(at))}/lib/python3*/site-packages/*"
                to = shlex.quote(folder)
                script = f"{shlex.join(bring)} && mv {moved} {to}/ && mv {to}/both/bin {to}/bin"
                bring = ["sh", "-c", script]
            return _Apart(
                bring,
                ["env", f"PYTHONPATH={folder}", *wheel, "--no-binary", ":all:", project],
            )

        def built_with(
            name: str, whose: str, command: Sequence[str], left: Iterable[_Forecast]
        ) -> bool:
            """Whether the project was built with what it forgot to declare. That is in a folder of
            its own, and pip keeps the wheel: the user's command then only has to install it."""
            at = _projects_at(command)
            if not install or len(at) != 1 or at[0][1] < 0 or "--no-cache-dir" in command:
                return False
            project = command[at[0][1]]
            if whose and named(whose) != at[0][0]:
                project = whose  # one that this project depends on
            why = _WHY_APART.get(name) or NEEDS.format(name)
            say(progress, f"{project} {why}")
            with tempfile.TemporaryDirectory(prefix="pkgpls-build-") as folder:
                seen: set[str] = set()
                while name and name not in seen:
                    seen.add(name)
                    pins = settling.result()[0] if settling and name == "torch" else ""
                    if name == "torch" and not torch_from(pins):
                        break
                    parts = apart(name, project, folder, left)
                    if execute(parts.bring, log):
                        break
                    start = log.tell()
                    if attempt(parts.build, left) == 0:
                        tools_at.clear()
                        return True
                    # What it lacks is said one at a time: tkwant, scipy and then the old Cython
                    name = forgets(_read(report.log, start), project)
                    if name and name not in seen:
                        why = _WHY_APART.get(name) or NEEDS.format(name)
                        say(progress, f"{project} {why}")
                tools_at.clear()
                return False

        def attempt(
            command: Sequence[str], left: Iterable[_Forecast], together: bool = False
        ) -> int:
            nonlocal begins
            helped = False
            # Once even if the install failed: part of it, or what was here, may be enough
            for _ in range(MAX_ROUNDS):
                report.rounds += 1
                if report.rounds == 1 and (projects or others):
                    say(progress, as_called(turns.WAIT))
                say(progress, f"round {report.rounds}: {shlex.join(command)[:MAX_WIDTH]}")
                log.flush()
                begins = log.tell()
                mine = forecasts.values() if together else left
                given = searching(mine)
                if "--no-build-isolation" in command:
                    given = [word for word in given if word.partition("=")[0] not in _LIMITED]
                code = execute([*given, *command], log)
                said_by_r: dict[str, str] = {}
                if of_r and (failed := r_failed(all_said := _read(report.log, begins))):
                    code = code or 1
                    done = set(_R_DONE.findall(all_said)) - set(failed)
                    command = _without(command, done)
                    said_by_r = r_said_of(all_said, failed)
                if code == 0:
                    break
                text = _read(report.log, begins)
                if said_by_r:
                    log.write(_ends_of(said_by_r).encode())
                    log.flush()
                    locks = [lock[0] for lock in _R_LOCKED.finditer(text)]  # said before any part
                    text = "\n".join([*said_by_r.values(), *locks])
                    report.elsewhere = True
                more, shown_of_it = told_elsewhere(text)
                if more:
                    log.write(shown_of_it.encode())
                    log.flush()
                    text += more
                if together and len(set(_FAILED.findall(text))) > 1:
                    # Each on its own from here: together, all of them are built again for one
                    lacks(text)
                    break
                if helps(text, left) or lacks_torch(text, left):
                    continue
                at = _projects_at(command)
                named_so = command[at[0][1]] if len(at) == 1 and at[0][1] >= 0 else ""
                if not helped and (undeclared := forgets(text, named_so)):
                    helped = True
                    whose = _UNREADY.search(text)
                    if built_with(
                        undeclared,
                        whose[1] if whose else "",
                        command,
                        left,
                    ):
                        continue
                if _NO_MEMORY.search(text) or not (runs(left) or of_its_time(text, left)):
                    break
            return code

        def ahead(builds: Mapping[str, Sequence[str]]) -> bool:
            """Build the wheels at the same time, as pip does it one after another, and leave them
            in its cache. Whether the command itself has a chance now."""
            width = width_of_machine() if install else 1
            if len(builds) < 2 or width < 2:
                return True
            waiting, said = list(builds), dict.fromkeys(builds, "")
            # Setuptools compiles the modules of a project one after another unless it is told.
            # Two modules that share a source can get in each other's way: that one goes alone
            settings = Path(folder, "setup.cfg")
            settings.write_text(f"[build_ext]\nparallel = {max(1, len(_processors()) // width)}\n")
            nonlocal settling
            settling = aside.submit(_settle, command, folder, execute)
            quick = [] if "DIST_EXTRA_CONFIG" in os.environ else [f"DIST_EXTRA_CONFIG={settings}"]
            names = " ".join(project.partition(":")[2] for project in builds)
            say(progress, f"building {names}, {width} at a time")
            tries, since = dict.fromkeys(builds, 0), dict.fromkeys(builds, 0)
            lines = {project: list(line) for project, line in builds.items()}
            in_parts: set[str] = set()  # those that are built with what they forgot to declare
            parked: list[str] = []  # nothing was found for these, but another can bring it
            built: list[str] = []
            positions = dict(_projects_at(command))
            same = {p: forecasts[p].in_wheel & _SAME_RELEASE for p in builds}
            held = {p for p in builds if same[p]}

            def so_far() -> None:
                """Install those that were built, while others go on: who waits for this may not
                wait for the longest of them. Nor does it wait for pip to choose the versions of
                all, that for a project built with PyTorch took longer than all the others."""
                if min(positions.values()) < 0:
                    return
                out = {at for project, at in positions.items() if project not in built}
                some = [word for at, word in enumerate(command) if at not in out]
                pins = settling.result()[0] if settling and settling.done() else ""
                if execute([*some, *(["-c", pins] if pins else [])], log) == 0:
                    names = " ".join(project.partition(":")[2] for project in built)
                    say(progress, f"installed so far: {names}")
                built.clear()

            bringing: Future[str] | None = None  # PyTorch, that takes minutes

            def turn() -> str | None:
                """The next to build. One that must be built with the release that pip will choose
                waits for the choice, and one that did not declare PyTorch for it to be there."""
                nonlocal bringing
                if held and settling and settling.done():
                    pins = settling.result()[0]
                    bare = {p for p in held if id(forecasts[p]) in with_torch}
                    if bare and not bringing:
                        bringing = aside.submit(torch_from, pins)
                    ready = held if bringing and bringing.done() else held - bare
                    for p in ready & bare:
                        shown(bringing.result() if bringing else "", forecasts[p])
                    for one in Path(pins).read_text().split() if pins else []:
                        for p in ready:
                            if one.partition("==")[0].lower() in same[p]:
                                limited(flags.setdefault(id(forecasts[p]), {}), one)
                    held.difference_update(set(ready))
                return next((p for p in waiting if p not in held), None)

            # A short build does not wait for a long one to be tried again
            with _Builds(execute, log, width, progress) as pool:
                while waiting or pool.running:
                    while len(pool.running) < width and (p := turn()):
                        waiting.remove(p)
                        tries[p] += 1
                        report.rounds = max(report.rounds, tries[p])
                        since[p] = len(report.installed)
                        own = searching([forecasts[p]]) or ["env"]
                        if p in in_parts:
                            own = [w for w in own if w.partition("=")[0] not in _LIMITED]
                        alone = ONE_BY_ONE in asked.get(p, ())
                        pool.start(p, [*own, *([] if alone else quick), *lines[p]])
                    # What runs takes its time
                    due = [one for one in (settling, bringing) if held and one and not one.done()]
                    ended = pool.ended(PATIENCE if built else None, due)
                    # Not two pips at the same time in one environment
                    if not ended and built and not (bringing and not bringing.done()):
                        so_far()
                    for p, (text, seconds) in ended.items():
                        if text is None:
                            built.append(p)
                            continue
                        had = len(report.installed)
                        helped = helps(text, [forecasts[p]])
                        no_torch = _NO_TORCH.search(text) and not os.environ.get(_TOOLCHAIN_FILE)
                        if not helped and no_torch and not same[p]:
                            # Not declared: it waits as well, and is given what will be installed
                            with_torch.add(id(forecasts[p]))
                            same[p] = _SAME_RELEASE
                            held.add(p)
                            helped = True
                        if not helped and not _NO_MEMORY.search(text):  # no program is missing
                            helped = runs([forecasts[p]])
                        if len(report.installed) > had:
                            waiting += parked
                            parked.clear()
                        # What one lacked can be what another lacks, but not if it says the same
                        got = set(report.installed[since[p] :])
                        again, said[p] = end_of(text) == said[p], end_of(text)
                        lacking = one_of_each(errors_in(text, probes=True), distro)
                        useful = helped or got & {provider(name, distro) for name in lacking}
                        # What it forgot to declare comes first, and no package brings it
                        project = builds[p][-1]
                        forgot = "" if helped else forgets(text, project)
                        # One thing at a time: pyqstrat says Cython, and then pybind11
                        another = forgot and forgot not in lacked.get(id(forecasts[p]), [])
                        old = not useful and not another
                        if old and of_its_time(text, [forecasts[p]]):
                            helped = useful = True
                            again = False
                        if seconds > LONG and not useful:
                            hopeless[p] = text
                        # Without memory it always says the same, and what helps is counted
                        again = again and not (helped and _NO_MEMORY.search(text))
                        if another and "--no-cache-dir" not in command:
                            in_parts.add(p)
                            why = _WHY_APART.get(forgot) or f"does not declare {forgot}"
                            say(progress, f"{project} {why}")
                            if forgot == "torch" and id(forecasts[p]) not in with_torch:
                                with_torch.add(id(forecasts[p]))
                                same[p] = _SAME_RELEASE
                                held.add(p)
                            tools = tempfile.mkdtemp(prefix="tools-", dir=folder)
                            parts = apart(forgot, project, tools, [forecasts[p]])
                            both = (  # what was brought stays there for another try
                                f"[ -d {shlex.quote(tools)}/setuptools ] ||"
                                f" {shlex.join(parts.bring)} || exit 1;"
                                f" exec {shlex.join(parts.build)}"
                            )
                            lines[p] = ["sh", "-c", both]
                            waiting.append(p)
                            continue
                        if p in hopeless or again or forgot or tries[p] >= MAX_ROUNDS:
                            lost.append(p)
                        elif helped or got:
                            waiting.append(p)
                        else:
                            parked.append(p)
            lost.extend(parked)
            return not lost

        def listed(error: str) -> bool:
            """Whether the loader was told of a library that the build put where it looks."""
            names = _NO_LIBRARY.findall(error)
            if not install or not any(Path(d, name).is_file() for d in _LISTED for name in names):
                return False
            say(progress, f"{names[0]} is where the loader looks, but not in its list: ldconfig")
            return execute(_as_root([shutil.which("ldconfig") or "/sbin/ldconfig"]), log) == 0

        def aside_of(error: str, project: str) -> bool:
            """Whether it loads with a library that is here, in a folder of its own."""
            for name in dict.fromkeys(_NO_LIBRARY.findall(error)):
                there = _aside(name)
                # Or beside the module itself: simgrid's is not told to look there
                venv = Path(python).parent.parent
                there += venv.glob(f"lib/python3*/site-packages/{name}")
                for file in there:
                    before = os.environ.get("LD_LIBRARY_PATH")
                    os.environ["LD_LIBRARY_PATH"] = f"{file.parent}{':' + before if before else ''}"
                    try:
                        ready = not trouble(project)
                    finally:
                        os.environ.pop("LD_LIBRARY_PATH")
                        if before:
                            os.environ["LD_LIBRARY_PATH"] = before
                    if ready:
                        if (
                            name.startswith("libmpi.")
                            and install
                            and (venv / "pyvenv.cfg").exists()
                        ):
                            # Where mpi4py looks first. Only in the environment of this command
                            to = venv / "lib" / name
                            with contextlib.suppress(OSError):
                                to.symlink_to(file)
                                say(progress, f"{to} is a link to {file}, for mpi4py to find it")
                                if not trouble(project):
                                    return True
                        advice = ASIDE.format(name, file.parent, project.partition(":")[2])
                        if name.startswith("libmpi."):
                            advice += MPI4PY.format(file.parent, name, Path(python).parent.parent)
                        report.advice.append(advice)
                        return True
            return False

        def skipped(said: str) -> bool:
            """What Meson did not find and went on without: the programs, and then the libraries."""
            for kind, words in (("bin:", "Program"), ("pc:", "Run-time dependency")):
                names = re.findall(rf"^\s*{words} ([\w.+-]+) found: NO", said, re.M)
                if get(p for name in names if (p := provider(kind + name, distro))):
                    return True
            return False

        def other_strings(project: str, error: str) -> bool:
            """Whether a module does not find a name of PyTorch only for how strings are built."""
            missing = _OTHER_STRINGS.search(error)
            given = flags.setdefault(id(forecasts[project]), {}).setdefault(_LAST_CPP, [])
            if not missing or any(flag.startswith(_STRINGS) for flag in given):
                return False
            new = "__cxx11" not in missing[1]
            if new and "Ss" not in missing[1]:
                return False
            given.append(f"{_STRINGS}{int(new)}")
            patient.add(id(forecasts[project]))
            return True

        def without_cblas(project: str, error: str) -> bool:
            """Whether the system's GSL leaves it to who uses it to bring a CBLAS, and none came:
            openSUSE's does, and `-lgsl` alone then builds a module that does not load."""
            given = flags.setdefault(id(forecasts[project]), {}).setdefault("LDFLAGS", [])
            if not _NO_CBLAS.search(error) or GSL_CBLAS in given:
                return False
            given.append(GSL_CBLAS)
            return True

        def beside_it(project: str, error: str) -> bool:
            """Whether it lacks its own library, that was put beside its module: simgrid's."""
            given = flags.setdefault(id(forecasts[project]), {})
            sites = list(Path(python).parent.parent.glob("lib/python3*/site-packages"))
            missing = _NO_LIBRARY.findall(error)
            where = "$ORIGIN"
            if " does not look beside it for " not in error and not any(
                (site / name).is_file() for name in missing for site in sites
            ):
                # Or one in a folder that the loader does not look in, that its own modules ask for:
                # what fails can also be another project that it imports, as mpi4py
                own = project.partition(":")[2]
                there = [file for name in missing for file in _aside(name)[:1]]
                if not there or not _asks_for(python, own, there[0].name):
                    return False
                where = str(there[0].parent)
            # Meson takes a path like this out when it installs, but not one that the user gave
            tools = declared_by(source_of(project.partition(":")[2], ""))
            meson = any(tool.startswith("meson") for tool in tools)
            name, path = ("LDFLAGS", f"-Wl,-rpath,{where}") if meson else (_LOOK_FOR, where)
            if path in given.get(name, []):
                return False
            given.setdefault(name, []).append(path)
            return True

        def whole(
            project: str, one: Sequence[str], why: str = "installed without its compiled modules"
        ) -> None:
            """Some projects go on without their compiled modules and say so only in a log that pip
            does not show. Get what they lacked and build it again, or say what they are without."""
            pip = one[: one.index("install")]
            word = one[_projects_at(one)[0][1]]
            said = ""
            for _ in range(MAX_ROUNDS):
                report.rounds += 1
                name = project.partition(":")[2]
                say(progress, f"{name} was {why}, building again")
                with tempfile.TemporaryDirectory(prefix="pkgpls-whole-") as folder:
                    build = [*_wheel(one, folder), "-v", "--no-cache-dir", word]
                    given = searching([forecasts[project]]) or ["env"]
                    if names := lacked.get(id(forecasts[project]), []):
                        parts = apart(names[-1], word, folder, [forecasts[project]])
                        if execute(parts.bring, log):
                            break
                        build = [*parts.build, "-v", "--no-cache-dir"]
                        given = [w for w in given if w.partition("=")[0] not in _LIMITED]
                    log.flush()
                    start = log.tell()
                    code = execute([*given, *build], log)
                    said = _read(report.log, start)
                    built = [file for file in Path(folder).glob("*.whl") if _has_modules(file)]
                    if not code and built:
                        again = ["install", "--force-reinstall", "--no-deps", str(built[0])]
                        if execute([*pip, *again], log) == 0:
                            return
                left = [forecasts[project]]
                forgot = "torch" if _WITHOUT_TORCH.search(said) else forgets(said, word)
                if forgot in lacked.get(id(left[0]), []):
                    forgot = ""
                if forgot == "torch" and not torch_from(settling.result()[0] if settling else ""):
                    forgot = ""
                if forgot:
                    say(progress, f"{name} {_WHY_APART.get(forgot) or NEEDS.format(forgot)}")
                    lacked.setdefault(id(left[0]), []).append(forgot)
                    continue
                if not (helps(said, left) or skipped(said)):
                    break
            errors = [line.strip() for line in said.splitlines() if _COMPILER.search(line)]
            report.partial[project] = (errors or ["the log does not say why"])[0][:MAX_WIDTH]

        def by_itself(project: str, one: Sequence[str]) -> int:
            """Install one project. pip gets all that a project will need before it compiles it,
            and that can be gigabytes: one that has already failed is compiled first."""
            left = [forecasts[project]]
            if project in lost:
                with tempfile.TemporaryDirectory(prefix="pkgpls-alone-") as folder:
                    for build in _wheels(one, folder).values():
                        code = attempt(build, left)
                        end = end_of(_read(report.log, begins))
                        # What it forgot to declare is given to the user's own command
                        if code and not forgets(end, project.partition(":")[2]):
                            return code
            return attempt(one, left)

        if install and any(w.startswith("boost/python") for words in asked.values() for w in words):
            version = _version_of(_python_of(command))
            if version and not _has_library(f"boost_python{version}"):
                link_to([f"boost_python{version}"])
                report.advice.clear()  # not looked for yet
        for forecast in forecasts.values():
            if install and forecast.in_wheel and not os.environ.get(_TOOLCHAIN_FILE):
                toolchain = Path(tempfile.mkdtemp(prefix="pkgpls-cmake-"), "in-wheels.cmake")
                toolchain.write_text(IN_WHEELS)
                flags.setdefault(id(forecast), {})[_TOOLCHAIN_FILE] = [str(toolchain)]
        of_cython_0 = [p for p in projects if install and OLD_CYTHON in asked.get(p, ())]
        if of_cython_0 and _version_of(_python_of(command)) >= "313":
            # That C uses what Python 3.13 took away: the first build would only say so
            for project in of_cython_0:
                flags.setdefault(id(forecasts[project]), {})[_CYTHON] = [later_cython()]
                patient.add(id(forecasts[project]))
                name = project.partition(":")[2]
                say(progress, f"{name} has C of an older Cython: made again from its .pyx files")
        else:
            of_cython_0 = []
        alone = _one_by_one(command)
        # pip ends with the names of all the projects, and hiredis there says nothing of libhiredis:
        # what was left out waits for the project that fails alone
        report.code = 1
        with (
            tempfile.TemporaryDirectory(prefix="pkgpls-wheels-") as folder,
            ThreadPoolExecutor(1) as aside,
        ):
            ready = ahead(_wheels(command, folder))
            pins, said = settling.result() if settling else ("", b"")
            if pins and _IN_PINS.search(Path(pins).read_text()):
                for_processors()  # one that another needs only to run
            log.write(said)
            if ready and len(alone) > 1 and of_cython_0:
                # What each build is given goes to it alone
                lost += of_cython_0
                ready = False
            chosen = ["-c", pins] if pins else []
            if ready:
                left = [] if alone else list(forecasts.values())
                report.code = attempt([*command, *chosen], left, bool(alone))
            if not ready and len(alone) - len(set(lost)) > 1:
                # Those that were built go in together: only the others need a turn alone
                out = {position for project, position in _projects_at(command) if project in lost}
                rest = [word for position, word in enumerate(command) if position not in out]
                if attempt([*rest, *chosen], [], True) == 0:
                    report.worked = [project for project in alone if project not in lost]
                    alone = {project: one for project, one in alone.items() if project in lost}
        ends = {} if alone else {project: _read(report.log, begins) for project in projects}
        if report.code and alone:
            report.code = 0
            for project, one in alone.items():
                if project in hopeless:
                    report.code = 1
                    ends[project] = hopeless[project]
                    report.failed[project] = telling(hopeless[project], TAIL_OF_EACH)
                elif code := by_itself(project, one):
                    report.code = code
                    log.flush()
                    ends[project] = _read(report.log, begins)
                    report.failed[project] = telling(ends[project], TAIL_OF_EACH)
                else:
                    report.worked.append(project)

        def with_older(project: str, one: Sequence[str]) -> list[str]:
            """The command that installed the release that fits this distribution, if one did. The
            user's names the project and no version, so pip could have chosen that one too."""
            older = _older(project, asked.get(project, ()), distro, _python_of(command), check)
            if not older:
                return []
            position = _projects_at(one)[0][1]
            if install and position >= 0 and re.fullmatch(r"[\w.-]+", one[position]):
                fits = [*one[:position], f"{one[position]}=={older[-1]}", *one[position + 1 :]]
                if attempt(fits, [forecasts[project]]) == 0:
                    report.advice.append(INSTEAD.format(*older))
                    return fits
            report.advice.append(OLDER.format(*older))
            return []

        def without_it(project: str, one: Sequence[str], text: str) -> list[str]:
            """The command that installed a release from before a name that is missing here."""
            position = _projects_at(one)[0][1]
            if not install or position < 0 or not re.fullmatch(r"[\w.-]+", one[position]):
                return []
            for name in list(dict.fromkeys(_TOO_NEW.findall(text)))[:MAX_NAMES]:
                if version := release_without(project.partition(":")[2], name):
                    say(progress, f"{name} is not in the library here, and {version} is before it")
                    fits = [*one[:position], f"{one[position]}=={version}", *one[position + 1 :]]
                    if attempt(fits, [forecasts[project]]) == 0:
                        report.advice.append(FITS.format(one[position], version, name))
                        return fits
                    return []
            return []

        for project in list(report.failed):
            own = alone.get(project) or list(command)
            if with_older(project, own) or without_it(project, own, ends.get(project, "")):
                report.failed.pop(project)
                report.worked.append(project)
                report.code = 1 if report.failed else 0
        if (
            report.code
            and not alone
            and len(projects) == 1
            and (
                with_older(projects[0], command)
                or without_it(projects[0], command, ends.get(projects[0], ""))
            )
        ):
            report.code = 0

        def in_its_folder(project: str, version: str, one: Sequence[str]) -> None:
            """Build the release that pip left out without a word. Its source takes the version
            from the name of its folder, and that of pip has another name."""
            name, position = project.partition(":")[2], _projects_at(one)[0][1]
            if position < 0 or not re.fullmatch(r"[\w.-]+", one[position]):
                return
            with tempfile.TemporaryDirectory(prefix="pkgpls-source-") as place:
                if source := unpacked(source_of(name, version), Path(place, f"{name}-{version}")):
                    say(progress, f"pip left out {name} {version}: building it in its own folder")
                    here = [*one[:position], str(source), *one[position + 1 :]]
                    if attempt(here, [forecasts[project]]) == 0:
                        report.advice.append(IN_ITS_FOLDER.format(name, version))
                        return
            report.advice.append(LEFT_OUT.format(name, version))

        for project in list(report.failed) or (projects if report.code else []):
            own_files = [next(filter(None, f)) for f in _OWN_FILE.findall(ends.get(project, ""))]
            if own_files and len(projects) <= MAX_LOST:
                name, at = project.partition(":")[2], dict(_projects_at(command))[project]
                pinned = re.search(r"==([\w.!+-]+)$", command[at]) if at >= 0 else None
                file, version, tag = tag_with(name, pinned[1] if pinned else "", set(own_files))
                if file:
                    report.advice.append(IN_ITS_TAG.format(name, version, file, tag))

        def trouble(project: str) -> str:
            """Why it cannot be imported. What only a part of it wants is told apart from that."""
            error = load(python, project.partition(":")[2])
            report.wants.pop(project, None)
            if error.startswith(WANTS):
                report.wants[project], error = error[len(WANTS) :], ""
            return error

        singles = _one_by_one(command) or (
            {projects[0]: list(command)} if len(projects) == 1 else {}
        )
        if python := _python_of(command):
            left_out: dict[str, str] = {}
            for name, version in _LEFT_OUT.findall(_read(report.log, 0)):
                left_out.setdefault(named(name), version)  # pip begins with the newest
            for project in report.worked or ([] if report.code else projects):
                newest = left_out.get(named(project.partition(":")[2]))
                if install and newest and project in singles:
                    in_its_folder(project, newest, singles[project])
                name = project.partition(":")[2]
                compiled = install and project in singles and COMPILED in asked.get(project, ())
                lost_them = install and project in singles and _lost_its_modules(python, name)
                if (compiled and _is_pure(python, name)) or lost_them:
                    whole(project, singles[project])
                    if project in report.partial and (
                        fits := with_older(project, singles[project])
                    ):
                        report.partial.pop(project)
                        if _is_pure(python, project.partition(":")[2]):
                            whole(project, fits)
                error = trouble(project)
                if install and NOTHING in error and project in singles:  # libnvme without swig
                    whole(project, singles[project])
                    error = trouble(project)
                if install and project in singles and other_strings(project, error):
                    whole(project, singles[project], "built for the strings of another PyTorch")
                    error = trouble(project)
                if install and project in singles and without_cblas(project, error):
                    whole(project, singles[project], "built without the CBLAS that GSL needs here")
                    error = trouble(project)
                if install and project in singles and beside_it(project, error):
                    whole(project, singles[project], "built without a path to its own library")
                    error = trouble(project)
                    if error:
                        flags[id(forecasts[project])].pop(_LOOK_FOR, None)
                for _ in range(MAX_ROUNDS):  # OpenCV says one library at a time
                    absent = _NO_LIBRARY.findall(error)
                    is_here = bool(absent) and all(map(_aside, absent))
                    if not error or not (
                        listed(error) or system_module(error) or (not is_here and lacks(error))
                    ):
                        break
                    same_as, error = error, trouble(project)
                    if error == same_as:
                        break
                if error and project in singles and without_it(project, singles[project], error):
                    error = trouble(project)
                asked_for: set[str] = set()
                for _ in range(MAX_ROUNDS if install else 0):  # as fastwsgi
                    module = report.wants.get(project, "").rpartition(" ")[2]
                    if says := (
                        _SAYS_IT_RUNS_WITH.search(error)
                        or _ASKS_FOR.search(error)
                        or _PYTHON_ONLY.search(error)
                    ):
                        module = says[1].partition(".")[0]
                    if not module or module in asked_for:
                        break
                    asked_for.add(module)
                    optional = _optional_of(python, project.partition(":")[2], module)
                    if not (wanted := _TO_RUN.get(module) or optional):
                        break
                    how = "says that it is optional" if optional else "does not declare it"
                    say(progress, f"{project} needs {module} to run, and {how}")
                    pip = command[: command.index("install")]
                    if execute([*pip, "install", "--quiet", wanted], log):
                        break
                    error = trouble(project)
                if error and aside_of(error, project):
                    error = trouble(project)
                if error:
                    report.not_loading[project] = error
                else:
                    report.loads.append(project)
        # One project alone is not in report.failed: then only the code says that it was not built
        built = set(projects if report.failed or not report.code else ()) - set(report.failed)
        for project in projects:
            given = flags.get(id(forecasts[project]), {})
            for name in (_LIMITED[0], _TOOLCHAIN_FILE):
                for file in given.pop(name, []):
                    shutil.rmtree(Path(file).parent, ignore_errors=True)
            given.pop(_LIMITED[1], None)
            if project in built and any(given.values()):
                said_flags = _told(given) + (
                    f" and {_CLANG}" if small.get(id(forecasts[project])) else ""
                )
                report.advice.append(FLAGS.format(project.partition(":")[2], said_flags))
            elif project in built and _has_lines(alone_for.get(id(forecasts[project]))):
                report.advice.append(MEMORY.format(project.partition(":")[2]))
        folders = [str(file.parent) for file in alone_for.values()]
        for folder in filter(
            None,
            (
                links,
                headers,
                cythons,
                *compilers.values(),
                *qmakes.values(),
                *keep[:1],
                *plain,
                *shims,
                *profiles,
                *folders,
            ),
        ):
            shutil.rmtree(folder, ignore_errors=True)
        # How to make it load is of no use to who has it loading
        report.advice += [BESIDE[p] for p in found if p in BESIDE and p not in report.loads]
        ending = _read(report.log, begins) if report.code and others else ""
        elsewhere = told_elsewhere(ending)[0]
        report.elsewhere = report.elsewhere or bool(elsewhere)
        if untested := only_tests_failed(f"{ending}\n{elsewhere}"):
            modules = " ".join(name.replace("-", "::") for name in untested)
            report.advice.append(ONLY_TESTS.format(modules, modules))
        if report.code and len(others) > 1:
            whole_log = _read(report.log, 0) if of_r else ending
            done = [name for name in others if _was_installed(name, whole_log)]
            if done and len(done) < len(others):
                rest = [name for name in others if name not in done]
                report.advice.append(NOT_ALL.format(" ".join(done), " ".join(rest)))
        if projects:
            # What was solved on the way is of no use to who reads how it ended
            last = "\n".join(
                [*(ends.get(p, "") for p in report.failed), *report.not_loading.values()]
            )
            if report.code and not report.failed:
                last = "\n".join(ends.values())
            still = {item.advice for item in wrong_versions(last)}
            report.advice = [a for a in report.advice if a not in too_old or a in still]
            names = {*logged_errors(last), *errors_in(last, probes=True)}
            report.unknown = [name for name in report.unknown if name in names]
        native = [p for p, error in report.not_loading.items() if not _PYTHON_ONLY.search(error)]
        for project in [*(report.failed or (projects if report.code else [])), *native]:
            if absent := forecasts[project].absent:
                report.not_packaged[project] = absent
    report.seconds = time.monotonic() - start
    return report


def _development_of(
    name: str, distro: Distro, check: Callable[[Sequence[str]], list[Check]]
) -> str | None:
    """For the -lzfp of a library that this release has and whose other package the index does not
    know: the usual name of that package, if the distribution's own repository has it."""
    stem = _stem(name)
    if not re.fullmatch(r"[A-Za-z][\w+.-]+", stem) or not distro.library_named(stem):
        return None
    names = [f"{own}-{kind}" for kind in ("dev", "devel") for own in (f"lib{stem}", stem)]
    return next((one.package for one in check(names) if one.verdict == OFFICIAL), None)


# pygplates copies the data of GDAL into its wheel, once all is compiled
_NO_DATA = re.compile(r"[\"'](/usr/share/([a-z][\w+-]+))/?[\"']\s+does not exist")


def _data_of(name: str, check: Callable[[Sequence[str]], list[Check]]) -> str | None:
    """The package with the folder of a library in /usr/share, which no index of names has: by its
    usual names, if the distribution's own repository has one."""
    names = [f"{name}-data", f"{name}-common", name]
    return next((one.package for one in check(names) if one.verdict == OFFICIAL), None)


_LEFT_OUT = re.compile(
    r"Requested ([\w.-]+) from \S+(?: \([^\n]{0,200}?\))? has inconsistent version:"
    r" expected '([\w.+!-]+)'"
)
_COMPILER = re.compile(r"\b(?:fatal )?error: (?!subprocess|command )|cannot find -l")
_PURE = """
import importlib.metadata, sys
files = importlib.metadata.files(sys.argv[1]) or []
sys.exit(3 if files and not any(file.suffix == ".so" for file in files) else 0)
"""


# torchopt's extension is optional: pip builds it in vain, says nothing, and installs a project of
# this platform that has nothing of it
_LOST = """
import importlib.metadata, sys
one = importlib.metadata.distribution(sys.argv[1])
def compiled(file):
    if file.suffix in (".py", ".pyc", ".pyi", ".txt", ".json"):
        return False
    try:
        with open(file.locate(), "rb") as data:
            return data.read(4) == b"\\x7fELF"
    except OSError:
        return False
here = "Root-Is-Purelib: false" in (one.read_text("WHEEL") or "")
sys.exit(3 if here and one.files and not any(map(compiled, one.files)) else 0)
"""


# The names of the libraries that it is linked with are whole words in a module
_LINKED = """
import sys
from importlib import metadata
for file in metadata.files(sys.argv[1]) or []:
    if ".so" in file.name and file.locate().is_file():
        if b"\\0" + sys.argv[2].encode() + b"\\0" in file.locate().read_bytes():
            sys.exit(3)
"""


def _has_lines(file: Path | None) -> bool:
    return bool(file and file.is_file() and file.stat().st_size)


def _name_in(requirement: str) -> str:
    """pybind11 for pybind11~=2.6.1, as PyPI compares names."""
    found = re.match(r"\s*([\w.-]+)", requirement)
    return re.sub(r"[-_.]+", "-", found[1]).lower() if found else ""


def _of_python(name: str) -> bool:
    """Whether this is a part of Python, or of setuptools, and no project of PyPI."""
    plain = name.replace("-", "_").lower()
    return plain in {"pkg_resources", "distutils", *getattr(sys, "stdlib_module_names", ())}


_TWO = """
import sys, sysconfig
sys.exit(3 if sysconfig.get_path("purelib", vars={"base": "/x", "platbase": "/x"}) !=
         sysconfig.get_path("platlib", vars={"base": "/x", "platbase": "/x"}) else 0)
"""


def _java_home() -> str:
    """The folder of a JDK. /usr/bin/javac can be a link to it, or to what chooses among them."""
    javac = shutil.which("javac")
    homes = [Path(javac).resolve().parent.parent] if javac else []
    homes += _places(("/usr/lib/jvm/*", "/usr/lib64/jvm/*"))[::-1]
    fits = (home for home in homes if _is_file(home / "include" / JNI))
    return str(next((home.resolve() for home in fits), ""))


def _in_two_folders(python: str) -> bool:
    """Whether pip puts what is compiled apart from what is not, as in openSUSE and Fedora."""
    return bool(python) and _says_so(python, _TWO, "")


_OPTIONAL = """
import importlib.metadata, sys
from pip._vendor.packaging.requirements import Requirement
own = importlib.metadata.metadata(sys.argv[1])
for line in importlib.metadata.requires(sys.argv[1]) or []:
    one = Requirement(line)
    extras = own.get_all("Provides-Extra") or []
    if one.marker and not one.url and not one.marker.evaluate({"extra": ""}):
        if any(one.marker.evaluate({"extra": extra}) for extra in extras):
            print(f"{one.name}{one.specifier}")
"""


def _optional_of(python: str, project: str, module: str) -> str:
    """How the project itself writes this module among what is optional, or nothing."""
    try:
        done = subprocess.run(  # noqa: S603 as in load_of_python
            [python, "-I", "-c", _OPTIONAL, project], capture_output=True, text=True, check=False
        )
    except OSError:
        return ""
    lines = done.stdout.splitlines()
    fits = (one for one in lines if _name_in(one) == _name_in(module))
    return next((one for one in fits if REQUIREMENT.fullmatch(one)), "")


def _is_pure(python: str, project: str) -> bool:
    """Whether nothing of what was installed is compiled."""
    return _says_so(python, _PURE, project)


def _says_so(python: str, asks: str, *words: str) -> bool:
    try:
        done = subprocess.run(  # noqa: S603 as in load_of_python
            [python, "-I", "-c", asks, *words], capture_output=True, timeout=MAX_LOAD, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 3


def _lost_its_modules(python: str, project: str) -> bool:
    """Whether what was built for this platform has nothing compiled."""
    return _says_so(python, _LOST, project)


def _asks_for(python: str, project: str, library: str) -> bool:
    """Whether a compiled module of this project itself is linked with this library."""
    return _says_so(python, _LINKED, project, library)


def _has_modules(wheel: Path) -> bool:
    try:
        with zipfile.ZipFile(wheel) as opened:
            names = [name for name in opened.namelist() if name.endswith(".so")]
            return any(not name.partition("/")[0].endswith(".libs") for name in names)
    except (OSError, zipfile.BadZipFile):
        return False


def _older(
    project: str,
    asked: Iterable[str],
    distro: Distro,
    python: str,
    check: Callable[[Sequence[str]], list[Check]],
) -> tuple[str, ...]:
    """A release of this project that fits the older libraries of this distribution. A project that
    comes with its library has the same numbers, and what the distribution itself packages of the
    project was built with them. The words of `OLDER`, with that release at the end."""
    name = project.partition(":")[2]
    releases = releases_of(name)
    if not releases:
        return ()
    latest = max((r for r in releases if re.fullmatch(r"[\d.]+", r)), key=_numbers, default="")
    of_that_name = {provider(w, distro) for w in asked if w.startswith(("-l", "pc:"))} - {None}
    kinds = ["python3", "python", "py3"]
    if version := _version_of(python) if python else "":
        kinds.insert(0, f"python{version}")
    own = [*(f"{kind}-{name.lower()}" for kind in kinds), name.lower()]
    for one in [*check(sorted(filter(None, of_that_name))), *check(own)]:
        packaged = one.package in own
        if one.verdict != OFFICIAL or not (packaged or one.installed):
            continue
        found = re.match(r"(?:\d+:)?(\d+(?:\.\d+)*)", one.version if packaged else one.installed)
        if found and found[1] in releases and _numbers(found[1]) < _numbers(latest):
            what = f"{one.package} {found[1]}"
            return name, latest, distro.id, what, found[1]
    return ()


def _numbers(version: str) -> list[int]:
    return [int(number) for number in re.findall(r"\d+", version)]


def _flags_of(python: str) -> str:
    """The flags that this Python gives to setuptools for a compiler."""
    ask = "import sysconfig; print(sysconfig.get_config_var('CFLAGS') or '')"
    try:
        done = subprocess.run(  # noqa: S603 as in load_of_python
            [python, "-I", "-c", ask], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return "-O2"
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else "-O2"


def _day_for(released_on: str, python: str) -> str:
    """The day whose releases a source from this other day is built with, if it is long gone."""
    if not released_on:
        return ""
    day = date.fromisoformat(released_on) + _SOME_DAYS
    if since := _PYTHONS.get(_version_of(python)):
        day = max(day, date.fromisoformat(since) + _SOME_MONTHS)
    return str(day) if day + _SOME_DAYS < date.today() else ""


def _takes_a_day(python: str) -> bool:
    try:
        done = subprocess.run(  # noqa: S603 the Python of the user's own command
            [python, "-I", "-m", "pip", "install", "--help"], capture_output=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return b"--uploaded-prior-to" in done.stdout


def _told(given: Mapping[str, list[str]]) -> str:
    """These settings of a build in words, each flag once."""
    names = ("CFLAGS", "CXXFLAGS", _LAST_WORD, _LAST_CPP)
    files = (*_LIMITED, _TOOLCHAIN_FILE, _CYTHON, _OLD_RULES)
    shown = {name: some for name, some in given.items() if name not in files}
    flags = [flag if name in names else f"{name}={flag}" for name in shown for flag in shown[name]]
    again = ["and cython called on its .pyx files"] if given.get(_CYTHON) else []
    again += ["and the rules of the Cython before 3"] if given.get(_OLD_RULES) else []
    return " ".join([*dict.fromkeys(flags), *again]).removeprefix("and ")


def _ccache() -> str:
    """Where ccache is, unless the user has it in the place of the compiler already."""
    ccache, compiler = shutil.which("ccache"), shutil.which("gcc")
    if not ccache or not compiler or Path(compiler).resolve().name == "ccache":
        return ""
    # What the shell and sed would take for more than a name
    return ccache if re.fullmatch(r"[\w./-]+", tempfile.gettempdir()) else ""


def _cache() -> Path:
    base = os.environ.get("XDG_CACHE_HOME", "")
    return (Path(base) if base.startswith("/") else Path.home() / ".cache") / "pkgpls"


def _links_of(project: str) -> str:
    """The folder with the links of a project: the user's own, for others can write in /tmp."""
    name = re.sub(r"[^\w.-]", "_", project.partition(":")[2])
    return str(_cache() / "at" / name) if name.strip(".") else ""


def _keeper(program: str, ccache: str, cache: Path) -> str:
    return _KEPT.format(
        cache=shlex.quote(str(cache / "ccache")),
        size=_KEPT_SIZE,
        at=_AT,
        tmp=tempfile.gettempdir(),
        ccache=shlex.quote(ccache),
        program=shlex.quote(program),
    )


def _searching(libraries: str, programs: str, headers: str = "") -> list[str]:
    """What makes a build look in these folders first, and then where it looked before."""
    paths = []
    given = {"LIBRARY_PATH": libraries, "PATH": programs, "CPATH": headers}
    for name, folder in given.items():
        if folder:
            before = os.environ.get(name)
            paths.append(f"{name}={folder}{':' + before if before else ''}")
    return ["env", *paths] if paths else []


_HEADERS = Path("/usr/include")


def _places(patterns: Iterable[str]) -> list[Path]:
    """The folders that are here, of these."""
    return [place for one in patterns for place in sorted(Path("/").glob(one[1:]))]


def _aside(library: str) -> list[Path]:
    """Where it is, of the folders that the loader does not look in: first in the MPI of a build."""
    return _places(f"{place}/{library}" for place in _ASIDE)[::-1]


def _folder_with(header: str) -> str:
    """The only folder of the system's headers that has this one, if a compiler does not look
    there: not one that is in more, or that it finds by itself."""
    if header.startswith("/") or ".." in header or _is_file(_HEADERS / header):
        return ""
    try:
        found = [folder for folder in _HEADERS.iterdir() if _is_file(folder / header)]
    except OSError:
        return ""
    return str(found[0]) if len(found) == 1 and "linux-" not in found[0].name else ""


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _qmake_of(qt: str) -> str:
    """The qmake of this version of Qt, whatever this distribution calls it."""
    if found := shutil.which(f"qmake{qt}") or shutil.which(f"qmake-qt{qt}"):
        return found
    folders = (f"{folder[1:]}/qt{qt}/bin/qmake" for folder in _LIBRARY_FOLDERS)
    return next((str(file) for folder in folders for file in Path("/").glob(folder)), "")


def _has_library(name: str) -> bool:
    folders = (folder[1:] for folder in _LIBRARY_FOLDERS)
    return any(any(Path("/").glob(f"{folder}/lib{name}.so")) for folder in folders)


def links_unsaid(since: float) -> dict[str, str]:
    """What the libraries that came since then are linked with, and is not here, with the file that
    asks for each.

    Debian's coinor-libsymphony-dev asks for -lz and does not depend on it. The project then says
    that it cannot find SYMPHONY, and nothing of zlib. The files are read, for gRPC brings 200 and
    pkg-config takes half a minute to say it of each one.
    """
    if not (program := shutil.which("pkg-config")):
        return {}
    try:
        done = subprocess.run(  # noqa: S603  # fixed words
            [program, "--variable", "pc_path", "pkg-config"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=9,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    flags: dict[str, str] = {}
    for folder in filter(None, done.stdout.strip().split(":")):
        for file in sorted(Path(folder).glob("*.pc")):
            with contextlib.suppress(OSError):
                if file.stat().st_ctime >= since:  # when it came here, not when it was made
                    for flag in _linked_by(file.read_text(errors="replace")):
                        flags.setdefault(flag, str(file))
    places = [Path(flag[2:]) for flag in flags if flag.startswith("-L")]
    lacking = {}
    for flag, file_of_it in flags.items():
        name = flag[2:]
        if not re.fullmatch(r"-l[\w.+-]+", flag) or _has_library(name):
            continue
        if not any((at / f"lib{name}{end}").exists() for at in places for end in (".so", ".a")):
            lacking[flag] = file_of_it
    return lacking


def _linked_by(module: str) -> list[str]:
    """The flags of the Libs of a file of pkg-config, with its own variables in their place."""
    said: dict[str, str] = {}
    for line in module.replace("\\\n", " ").splitlines():
        if match := re.match(r"\s*([\w.]+)\s*(=|:)\s*(.*)", line):
            value = re.sub(r"\$\{([\w.]+)\}", lambda one: said.get(one[1], ""), match[3])
            said[match[1] if match[2] == "=" else f"{match[1]}:"] = value
    return said.get("Libs:", "").split()


def _version_of(python: str) -> str:
    """313 for Python 3.13, as Boost.Python has it in its name."""
    code = "import sys; print(*sys.version_info[:2], sep='')"
    try:
        done = subprocess.run(  # noqa: S603 the Python of the user's own command
            [python, "-I", "-c", code], capture_output=True, text=True, timeout=MAX_LOAD
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip()


def _under_another_name(name: str) -> str:
    """The only Boost.Python here, if its name does not say that it is for another Python."""
    files: dict[Path, Path] = {}
    for folder in _LIBRARY_FOLDERS:
        for file in sorted(Path("/").glob(f"{folder[1:]}/libboost_python*.so")):
            files.setdefault(file.resolve(), file)
    if len(files) != 1:
        return ""
    found = next(iter(files.values()))
    ours, theirs = (re.sub(r"\D", "", text) for text in (name, found.stem))
    return "" if min(len(ours), len(theirs)) > 1 and ours != theirs else str(found)


# Everything the project installed that Python can import: its packages, then its native modules
_IMPORTS = """
import ctypes, importlib, importlib.metadata, sys
names, plain = {}, {}
files = importlib.metadata.files(sys.argv[1]) or []
# A module of one file is no package: what is in a folder of its name is not under it, as the
# libzim/libzim.so that libzim.abi3.so links with
single = {file.name.split(".")[0] for file in files if len(file.parts) == 1}
for file in files:
    parts = [*file.parts[:-1], file.name.split(".")[0]]
    # pywfa's modules are written as ../../../lib64/python3.13/site-packages/pywfa/align.so
    # and eigenpy's in cmeel.prefix/lib/python3.13/site-packages, that a .pth file adds
    while "site-packages" in parts:
        parts = parts[parts.index("site-packages") + 1 :]
    if not parts:
        continue
    if file.suffix not in (".py", ".so") or not all(part.isidentifier() for part in parts):
        continue
    names[parts[0]] = 0
    if file.suffix == ".so" and not (len(parts) > 1 and parts[0] in single):
        names[".".join(parts)] = 1
        plain[".".join(parts)] = file
loaded, missing, wants = 0, "", ""
bare = lambda name: "".join(filter(str.isalnum, name)).lower()
for name, file in plain.items():
    # Only a library to load in another way: capstone's, and to import scalene's kills Python
    try:
        with open(file.locate(), "rb") as opened:
            code = opened.read()
    except (AttributeError, OSError):
        continue
    if code[:4] in (b"\\xcf\\xfa\\xed\\xfe", b"\\xca\\xfe\\xba\\xbe"):
        del names[name]  # of macOS, that socketify brings to every system
    elif code[:4] == b"\x7fELF" and b"PyInit_" + name.rpartition(".")[2].encode() not in code:
        del names[name]
for name in sorted(names, key=names.get)[:30]:
    if name.split(".")[0] not in ("test", "tests", "setup"):
        try:
            importlib.import_module(name)
            loaded += 1
        except Exception as error:
            text = f"import {name}: {type(error).__name__}: {error}"
            # A library for the others to load, as spglib's libsymspg.so
            if "does not define module export function" in text:
                continue
            # Half of another project, which is not there: psycopg-c without psycopg
            if "should be imported before" in text:
                continue
            # Nor is a failure an inner module for an optional companion, as Pillow's for tkinter,
            # or an example that is installed beside what the project is
            if isinstance(error, ModuleNotFoundError):
                missing = missing or ("" if "." in name else text)
                root = (error.name or "").split(".")[0]
                own = {"", *getattr(sys, "stdlib_module_names", ())}
                own.update(name.split(".")[0] for name in names)
                # Nothing inside a package comes without it, and Python says that it does: what was
                # loaded before the error stays in its memory (ffcv without Pillow)
                native = names[name] or any(names[n] and n.startswith(name + ".") for n in names)
                # Or what the project is named after: fastwsgi.py, with _fastwsgi.so beside it
                native = native or bare(name) == bare("".join(sys.argv[1:]))
                if native and root not in own:
                    wants = wants or f"{name} needs the Python module {root}"
                continue
            # Some hide why their own library does not load: cryptoauthlib says to reinstall it
            for file in [] if ".so" in text else [f for f in files if ".so" in f.name][:5]:
                try:
                    ctypes.CDLL(str(file.locate()))
                except OSError as why:
                    text += f" ({why})"
                    break
            sys.exit(text)
if missing and not loaded:
    sys.exit(missing)
# Libraries that only ctypes opens, one of them for the other: pfapack loads, and none of its work
libraries = [] if any(names.values()) else [file for file in files if ".so" in file.name]
for file in libraries:
    try:
        ctypes.CDLL(str(file.locate()))
    except AttributeError:
        break
    except OSError as why:
        if any(str(why).startswith(o.name + ":") and o.parent == file.parent for o in libraries):
            sys.exit(f"{file.name} does not look beside it for {why}")
if not names and any(".so" in file.name for file in files):
    sys.exit("nothing that Python can import was installed, only libraries")
if wants:
    sys.exit("wants: " + wants)
"""
WANTS = "wants: "  # as said above
NOTHING = "nothing that Python can import"  # as said above
MAX_NAMES = 3  # missing from a library, that are looked for in the releases of a project
MAX_LOAD = 120  # seconds


def _python_of(command: Sequence[str]) -> str:
    """The Python that this pip installs for: /venv/bin/python for /venv/bin/pip."""
    program = Path(command[0])
    if program.name.startswith("python"):
        return str(program)
    if program.name.startswith("pip") and program.parent != Path():
        beside = program.with_name("python" + program.name[3:])
        return next((str(p) for p in (beside, program.with_name("python3")) if p.exists()), "")
    return ""


def load_of_python(python: str, project: str) -> str:
    """Why what was just installed cannot be imported, or nothing: a build that passed is not
    yet one that works."""
    try:
        # The Python of the user's own command, a fixed script and a project's name
        done = subprocess.run(  # noqa: S603
            [python, "-I", "-c", _IMPORTS, project],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=MAX_LOAD,
        )
    except subprocess.TimeoutExpired:
        return f"the import did not end in {MAX_LOAD} seconds"
    except OSError:
        return ""
    lines = [line for line in done.stderr.splitlines() if line.strip()]
    if done.returncode < 0:
        return f"killed by signal {-done.returncode} when imported"
    return "\n".join(lines[-5:])[:1000] if done.returncode else ""


def checked(
    packages: Sequence[str],
    distro: Distro,
    check: Callable[[Sequence[str]], list[Check]],
    execute: Callable[[Sequence[str], IO[bytes]], int] | None,
    log: IO[bytes],
) -> list[Check]:
    names = [package.partition("@")[0] for package in packages]
    checks = check(names)
    refresh = _REFRESH.get(distro.name)
    if execute and refresh and any(c.verdict != OFFICIAL for c in checks):
        execute(_as_root(refresh.split()), log)
        checks = check(names)
    return checks


def _is_here(program: str) -> bool:
    return bool(shutil.which(program))


def _was_installed(project: str, said: str) -> bool:
    """Whether cpanm, gem or R says so of cpan:dbd-pg: it is written DBD-Pg, or DBD::Pg."""
    name = re.escape(project.partition(":")[2]).replace(r"\-", "(?:[-_.]|::)")
    words = rf"^Successfully installed {name}-v?\d|^{name} is up to date|^\* DONE \({name}\)$"
    return bool(re.search(words, said, re.M | re.I))


def _heard(signals: Iterable[int] = (signal.SIGINT, signal.SIGQUIT)) -> None:
    """A shell without a terminal makes what it runs with & deaf to these, and so all that it
    starts: the tests of AnyEvent then fail. One with a handler here is as usual for the builds."""
    for one in signals:
        if threading.current_thread() is threading.main_thread() and (
            signal.getsignal(one) is signal.SIG_IGN
        ):
            signal.signal(one, lambda *_: None)


def install_line(
    line: str, execute: Callable[[Sequence[str], IO[bytes]], int], log: IO[bytes]
) -> int:
    for step in line.split(" && "):
        if code := execute(_as_root(step.split()), log):
            return code
    return 0


def _as_root(argv: Sequence[str]) -> list[str]:
    # -n: a password cannot be typed here, so sudo fails at once instead of waiting
    return list(argv) if is_root() else ["sudo", "-n", *argv]


def execute_in(argv: Sequence[str], log: IO[bytes]) -> int:
    log.write(f"\n$ {shlex.join(argv)}\n".encode())
    log.flush()
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
    start = time.monotonic()
    try:
        # The command is the one the user gave, or fixed words with checked package names
        with subprocess.Popen(  # noqa: S603
            argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env
        ) as process:
            if argv[0] not in _NOT_TO_BE_KILLED:
                _offer(process.pid)
            return process.wait()
    except OSError as error:
        log.write(f"{argv[0]}: {error.strerror}\n".encode())
        return 127
    finally:
        log.write(f"# {time.monotonic() - start:.0f} s\n".encode())
        log.flush()


def _offer(pid: int) -> None:
    """If the memory ends, the kernel takes a compiler and not the user's own programs."""
    with contextlib.suppress(OSError):
        Path(f"/proc/{pid}/oom_score_adj").write_text("800")


def _read(log: Path, start: int) -> str:
    with log.open("rb") as file:
        size = file.seek(0, os.SEEK_END)
        file.seek(max(start, size - MAX_READ))
        return file.read().decode(errors="replace")


def tail(report: Report) -> list[str]:
    """Less of it when the cause is known."""
    known = report.advice and not report.elsewhere
    return telling(_read(report.log, 0), TAIL_OF_EACH if known else TAIL)


def end_of(text: str) -> str:
    return "\n".join(telling(text, TAIL))


def telling(text: str, most: int) -> list[str]:
    """The end of a failure without pip's words around it, and its first error if that is before:
    compilers go on after it, and the last lines only say that something failed."""
    raw = [line.rstrip() for line in text.splitlines() if line.strip()]
    lines = [line.rstrip() for line in _FRAME.sub("", text).splitlines() if line.strip()]
    lines = [line for line in lines if not _NOISE.match(line)] or raw
    errors = [i for i, line in enumerate(lines) if _ERROR.search(line)]
    causes = [i for i in errors if not _NOT_THE_ERROR.match(lines[i])] or errors
    # Without memory the assembler complains of the half that it was given, and cargo says that a
    # program of the build failed before it says of what
    sure = [i for i, line in enumerate(lines) if _SURELY.search(line)]
    first = (sure or causes or [len(lines)])[0]
    if first < len(lines) - most:
        # CMake and Rust say where in one line, and what in those after it
        two = re.search(r"^\s*CMake Error at |\bpanicked at ", lines[first])
        many = min(3, most - 1) if two else 1
        lines = [*lines[first : first + many], *lines[-(most - many) :]]
    return [line[:MAX_WIDTH] for line in lines[-most:]]


def say(progress: IO[str] | None, text: str) -> None:
    print(f"pkgpls: {text}", file=progress or sys.stderr, flush=True)
