"""Answer a question for every distro at once."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import distro as distro_module
from .distro import (
    HEADERS,
    PACKAGE,
    PACKAGES,
    Distro,
    Table,
    find_distro,
    names_starting_with,
    read_table,
    supported,
)
from .english import in_english
from .modules import KINDS, SYSTEM_PYTHON, is_module
from .scan import ScanResult, find_too_new, parse_version, scan

# Any dotted name. Whether it is a library is decided by _is_library, because a pattern that
# also required the ".so" would take cubic time on names such as lib.so.so.so.
_DOTTED = r"[\w+-]+(?:\.[\w+-]+)*"
_LIBRARY = rf"(?<![\w.+-]){_DOTTED}"
_HEADER = r"[\w./+-]+\.(?:h|hh|hpp|hxx)"
_MODULE = r"[\w.+-]+"
_CONFIG = r"[\w.+-]+?[-_]config"  # gsl-config, mysql_config
_PROGRAM = r"[\w+-]+"
_PATH = r"\w+(?:/\w+){0,8}"
_PACKAGE = r"[A-Za-z0-9][\w.+-]*(?<![.])"
_LOOKS_PACKAGED = re.compile(r"^lib|[-\d]")  # libasound2, zlib1g-dev, openssl-devel
_QUOTE = "[\"'`\N{LEFT SINGLE QUOTATION MARK}\N{RIGHT SINGLE QUOTATION MARK}]"
_VERSION = re.compile(r"(?<!\w)(GLIBC|GLIBCXX|CXXABI|GCC)_(\d+(?:\.\d+)+)")


def _opened(name: str) -> str:
    """-lhdf5 for libhdf5.so: a program that opens the bare name needs the file the linker uses,
    which comes with the development package (h5py's build). libhdf5.so.310 stays as it is."""
    return f"-l{name[3:-3]}" if name.startswith("lib") and name.endswith(".so") else name


def _library_file(name: str) -> str:
    """libgobject-2.0.so.0 for gobject-2.0-0, libcairo.so.2 for cairo-2, libGL.so for GL."""
    if _is_library(name):
        return name
    name = name.removeprefix("lib")
    numbered = re.fullmatch(r"(.+?)-(\d+)", name)
    return f"lib{numbered[1]}.so.{numbered[2]}" if numbered else f"lib{name}.so"


# A header of what each module of a Python built from source (pyenv, asdf) is built with.
_PYTHON_MODULES = {
    "bz2": "bzlib.h",
    "ctypes": "ffi.h",
    "curses": "ncurses.h",
    "curses_panel": "ncurses.h",
    "dbm": "ndbm.h",
    "gdbm": "gdbm.h",
    "lzma": "lzma.h",
    "readline": "readline/readline.h",
    "sqlite3": "sqlite3.h",
    "ssl": "openssl/ssl.h",
    "hashlib": "openssl/ssl.h",
    "tkinter": "tk.h",
    "uuid": "uuid/uuid.h",
    "zlib": "zlib.h",
    "zstd": "zstd.h",
}
_PYTHON_MODULE = "|".join(_PYTHON_MODULES)
# The system Python packages tkinter apart, so a missing _tkinter can mean either package.
_IMPORTED = "|".join(name for name in _PYTHON_MODULES if name != "tkinter")


def _python_module(name: str) -> str:
    return _PYTHON_MODULES[name.removeprefix("_")]


def _pillow_dependency(name: str) -> str:
    """Pillow names what it lacks by a short name: jpeg, zlib, freetype..."""
    return {"jpeg": "jpeglib.h", "zlib": "zlib.h"}.get(name, f"-l{name}")


def _r_missing(name: str) -> str:
    """R packages name a pkg-config module (libxml-2.0) or the library file (libudunits2.so)."""
    if _is_library(name):
        return f"-l{name.removeprefix('lib').partition('.so')[0]}"
    return f"{name}.pc"


def _cmake_tool(name: str) -> str:
    """CMake names a compiler by its language, C or CXX, and make or Ninja by its generator."""
    tools = {"C": "cc", "CXX": "c++", "Ninja": "ninja", "Unix Makefiles": "make"}
    return f"bin:{tools[name]}"


def _linked(names: str) -> str:
    return " ".join(f"-l{name}" for name in names.split(", "))


def _package_names(names: str) -> str:
    return " ".join(f"package:{name}" for name in names.split())


def _perl_module(path: str) -> str:
    return "perl:" + path.replace("/", "::")


def _python_part(name: str) -> str:
    return f"python:{name}" if name in SYSTEM_PYTHON else ""


# PHP calls a function that an extension has, and does not say which
_PHP_FUNCTIONS = {
    "mb_": "mbstring",
    "curl_": "curl",
    "simplexml_": "simplexml",
    "xml_parser_": "xml",
    "gmp_": "gmp",
    "bcadd": "bcmath",
    "bcsub": "bcmath",
    "bcmul": "bcmath",
    "bcdiv": "bcmath",
    "bccomp": "bcmath",
    "ldap_": "ldap",
    "mysqli_": "mysqli",
    "pg_": "pgsql",
    "imagecreate": "gd",
    "imagettf": "gd",
    "gd_info": "gd",
    "sodium_": "sodium",
    "pcntl_": "pcntl",
    "posix_": "posix",
    "iconv_": "iconv",
    "ctype_": "ctype",
    "snmp": "snmp",
    "imap_": "imap",
}


def _php_function(name: str) -> str:
    found = (ext for start, ext in _PHP_FUNCTIONS.items() if name.startswith(start))
    return next((f"php:{extension}" for extension in found), "")


# "file not found" and "page not found" are not about the programs of that name
_NOT_PROGRAMS = (
    "file|command|page|user|key|test|host|image|module|package|resource|task|time|id|which|date"
    "|group|link|join|device|error|name|path|service|session|node|project|program|library"
)


_LIB_PROGRAMS = ("libtool", "libtoolize", "libreoffice", "libinput")


def _program_or_library(name: str) -> str:
    """FFmpeg's configure says "ERROR: libsoxr not found", other scripts "cmake not found"."""
    if name.isupper():
        name = name.lower()
    library = name.startswith("lib") and name not in _LIB_PROGRAMS
    return f"-l{name[3:]}" if library else f"bin:{name}"


def _required_tool(name: str) -> str:
    """rugged says "CMake is required to build", and the program is cmake."""
    return "bin:cmake" if name == "CMake" else f"bin:{name}"


def _boost_part(name: str) -> str:
    return f"cmake:boost_{name.partition(' ')[2]}"


def _libraries_or_packages(names: str) -> str:
    listed = names.split(", ")
    return " ".join(name if _is_library(name) else f"package:{name}" for name in listed)


def _checked_by_perl(names: str) -> str:
    """Devel::CheckLib: 'X11/Xlib.h', 'X11/Xutil.h', 'X11'. Headers first, and then libraries."""
    listed = re.findall(r"'([^']+)'", names)
    return " ".join(name if re.search(r"\.h\w*$", name) else f"-l{name}" for name in listed)


def _qml_module(name: str) -> str:
    """Qt 5 and Qt 6 say it in the same words, and each needs its own package."""
    return f"qml:{name} qml5:{name}"


def _tools(names: str) -> str:
    return " ".join(f"bin:{name}" for name in names.replace(",", " ").split())


def _pc_list(names: str) -> str:
    """CMake's pkg_check_modules writes one module per line: " - gtk+-3.0"."""
    return " ".join(f"{name.strip(' -')}.pc" for name in names.split("\n") if name.strip(" -"))


# How loaders, compilers, linkers and pkg-config say that something is missing.
# Headers that come with the compiler, not with the C library
# (glibc's limits.h includes the compiler's with #include_next)
_CLANG_OWN = ("stddef", "stdarg", "stdbool", "stdatomic", "stdalign", "float", "limits", "iso646")

# The libraries FFmpeg's bindings link by default
_FFMPEG = (
    "libavutil",
    "libavcodec",
    "libavformat",
    "libavfilter",
    "libavdevice",
    "libswscale",
    "libswresample",
)

# A kernel of the distribution, whose headers the usual package brings: 6.12.48+deb13-amd64,
# 6.8.0-90-generic. Not a cloud's, a board's or one built by hand
_USUAL_KERNEL = (
    r"(?![\w.+-]{0,60}(?:cloud|rt-))\d[\w.+-]{0,60}?"
    r"(?:-generic|-amd64|-arm64|-default|-lts|\.fc\d\d\.\w{1,10}|\.el\d\w{0,6}\.\w{1,10}|-arch\d-\d)"
)

_ERRORS: list[tuple[re.Pattern[str], str | Callable[[str], str]]] = [
    (re.compile(pattern), kind)
    for pattern, kind in (
        (r"version [`']((?:GLIBC|GLIBCXX|CXXABI|GCC)_\d{1,4}(?:\.\d{1,4}){1,3})' not found", "{}"),
        (rf"({_LIBRARY}): cannot open shared object file", _opened),
        (rf"Error loading shared library ({_DOTTED})", _opened),  # musl
        (rf"({_LIBRARY}) => not found", "{}"),  # ldd
        (rf"fatal error: ({_HEADER}): No such file", "{}"),  # GCC
        (rf"error: {_QUOTE}({_HEADER}){_QUOTE} file not found", "{}"),  # Clang, Swift, Zig
        (  # Eigen/Core, QtWidgets/QWidget: those of C++ can have no extension
            rf"fatal error: {_QUOTE}?([A-Z]\w*(?:/\w+)+)(?:: No such file|{_QUOTE} file not found)",
            "{}",
        ),
        (rf"Missing \(or bad\) header file: ({_HEADER})", "{}"),  # Cabal
        (rf"No file ({_HEADER}) in /", "{}"),  # LuaRocks
        (  # ls or cat, as an agent looks for a header before it compiles
            rf"/usr/include/(?:[\w]+-linux-[\w]+/)?({_HEADER}){_QUOTE}?: No such file or directory",
            "{}",
        ),
        (rf"cannot find -l({_MODULE})", "-l{}"),  # ld
        (rf"unable to find library -l({_MODULE})", "-l{}"),  # lld
        (rf"mold: (?:fatal|error): library not found: ({_MODULE})", "-l{}"),
        (rf"unable to find dynamic system library '({_MODULE})'", "-l{}"),  # Zig
        (rf"(?:shared|static) library '({_MODULE})' not found", "-l{}"),  # Meson
        (  # Cabal
            rf"Missing \(or bad\) C librar(?:y|ies): ({_MODULE}(?:, {_MODULE}){{0,30}})",
            _linked,
        ),
        (rf"Unable to load shared library '({_DOTTED})' or one of", _library_file),  # .NET
        (r"Couldn't find a valid ICU (package)", "libicuuc.so"),  # .NET
        (r"(cursor0) is needed to load the Qt xcb platform", "libxcb-cursor.so.0"),
        (  # Meson
            rf"Dependency {_QUOTE}({_MODULE}){_QUOTE} not found(?:, | \()"
            r"tried (?:config-tool and )?pkg",
            "{}.pc",
        ),
        (rf"Dependency {_QUOTE}({_MODULE}){_QUOTE} is required but not found", "{}.pc"),
        (rf"No package {_QUOTE}({_MODULE}){_QUOTE} found", "{}.pc"),
        (rf"Package {_QUOTE}?({_MODULE}){_QUOTE}? was not found in the pkg-config", "{}.pc"),
        (rf"Package {_QUOTE}({_MODULE}){_QUOTE}, required by [^\n]{{0,200}}?, not found", "{}.pc"),
        # pkgconf's short form, alone in cgo and node-gyp output; not xbps' "in repository pool"
        (rf"Package '({_MODULE})' not found(?! in)", "{}.pc"),
        (rf"The system library {_QUOTE}({_MODULE}){_QUOTE} required by crate", "{}.pc"),  # Cargo
        (
            r"\b(pg_config|curl-config|xml2-config|xslt-config)\b.{0,20}(?:not found|\.\.\. no)",
            "{}",
        ),
        (rf"(?<![\w.+-])({_CONFIG}):? not found", "{}"),
        (rf"(?:Could not run |No such file or directory: {_QUOTE})({_CONFIG})\b", "{}"),
        (
            rf"Could NOT find ({_MODULE})"
            r"(?![\w.+-]|: Found\s+unsuitable(?!\s+version\s+\"[\w.-]{0,80}NOTFOUND))",
            "cmake:{}",
        ),  # CMake find modules
        # Its libraries for threads are in packages of their own in some distributions: shtns
        (r"Could NOT find (FFTW)\w*\s+\(missing:[^)]{0,300}?_(?:OMP|OPENMP)_LIB", "-lfftw3_omp"),
        (r"Could NOT find (FFTW)\w*\s+\(missing:[^)]{0,300}?_THREADS_LIB", "-lfftw3_threads"),
        (  # find_package(QT NAMES Qt6 Qt5): the first is only what the project calls it
            # CMake breaks its lines, and a long name is on the next: boost_program_options
            r'package configuration file provided by\s+(?:"[\w.+-]{1,60}"(?: \([^)\n]{0,80}\))?'
            r"\s+with\s+any\s+of\s+the\s+following\s+names:\s+(\w{1,60}?)(?:Config|-config)\.cmake"
            rf"|{_QUOTE}?\"?({_MODULE}))",
            "cmake:{}",
        ),
        (rf"Configuration failed because ({_MODULE}) was not found", _r_missing),  # R packages
        # Net::Libwebsockets
        (rf"Your pkg-config can.t find ({_MODULE}); aborting", "{}.pc"),
        (rf"pkg-config knows about ({_MODULE})\.\.\. no", "{}.pc"),  # R and autoconf scripts
        # A program, not a library: protoc, h5cc, dot
        (rf"\b(?:ba|da|z)?sh: (?:\w+ )?(?:\d+: )?({_PROGRAM}): (?:command )?not found", "bin:{}"),
        (
            r"Failed to run (?!(?:tasks?|the|a|all|commands?|scripts?|tests?|build|hook)\b)"
            rf"({_PROGRAM})\b",
            "bin:{}",
        ),
        (rf": line \d+: (?!-|AX_)({_PROGRAM}): command not found", "bin:{}"),
        (
            rf"(?m)^(?:/bin/sh|[./][\w./+-]{{0,300}}): \d+: ({_PROGRAM}): not found",
            "bin:{}",
        ),  # dash
        (r": line \d+: (AX_)\w+: command not found", "autoconf-archive"),  # not expanded
        (rf"\bzsh: command not found: ({_PROGRAM})(?![\w./+-])", "bin:{}"),
        (rf"\bfish: Unknown command: ({_PROGRAM})(?![\w./+-])", "bin:{}"),
        (
            rf"\benv: (?:can't execute )?{_QUOTE}({_PROGRAM}){_QUOTE}: No such file or directory",
            "bin:{}",
        ),
        (
            rf"\bmake(?:\[\d+\])?: (?!GNUmakefile|[Mm]akefile)({_PROGRAM}):"
            r" (?:No such file or directory|Command not found)",
            "bin:{}",
        ),
        (r"no acceptable (C) compiler found", _cmake_tool),  # autoconf
        (r"No CMAKE_(C|CXX)_COMPILER could be found", _cmake_tool),
        (r"build program corresponding to \"(Ninja|Unix Makefiles)\"", _cmake_tool),
        (rf"Program '({_PROGRAM})' not found or not executable", "bin:{}"),  # Meson
        (  # Meson with no pkg-config program: it needs that and the module (shapely)
            rf"Dependency lookup for ({_MODULE}) with method '[\w-]{{1,20}}' failed:"
            r" Pkg-config (?:binary )?for machine [^\n]{1,40}? not found",
            "bin:pkg-config {}.pc",
        ),
        (rf"Unknown compiler\(s\): \[\['({_PROGRAM})'", "bin:{}"),
        (rf"Can't exec \"({_PROGRAM})\": No such file or directory", "bin:{}"),  # autoreconf
        (rf"command '({_PROGRAM})' failed: No such file or directory", "bin:{}"),  # setuptools
        (rf"Error: not found: ({_PROGRAM})(?![\w./+-])", "bin:{}"),  # node-gyp
        (rf"(?<![\w+-])({_PROGRAM}) executable not found\. Please set", "bin:{}"),  # pyproj
        (r"ERROR: Unable to find (CMake)(?!\S)", "bin:cmake"),  # Meson, for a CMake subproject
        (r"(CMake) executable is not found\. Please use", "bin:cmake"),  # cmake-js (taglib3)
        (r"Could not find a recent (CMake) to build", "bin:cmake"),  # horovod
        # ruby-gnome's gems (cairo): "checking for cairo version (>= 1.2.0)... no (nonexistent)"
        (
            rf"checking for ({_MODULE})(?: version \(>= [\w.]{{1,20}}\))?"
            r"\.\.\. (?:-+ )?no \(nonexistent\)",
            "{}.pc",
        ),
        # ffmpeg-sys-next asks pkg-config for one library at a time and needs them all
        (r"error: (FFmpeg) not found\.", " ".join(f"{lib}.pc" for lib in _FFMPEG)),
        (r"(Unable) to locate HDF5 root directory and/or headers", "hdf5.h"),  # hdf5-sys
        # bindgen's libclang finds its own stddef.h only where the clang program is (tesseract-sys)
        (
            r"ClangDiagnostic\(\"[^\"]{0,300}?fatal error: "
            rf"'((?:{'|'.join(_CLANG_OWN)})\.h)' file not found",
            "bin:clang",
        ),
        # CMake's ExternalProject, which clones what it builds (taglib3)
        (r"error: could not find (git) for clone of", "bin:git"),
        (r"ERROR: (Git) program not found, cannot download", "bin:git"),  # Meson
        (r"No CMAKE_(Fortran)_COMPILER could be found", "bin:gfortran"),
        (r"Can't find a local Oracle (Berkeley DB) installation", "-ldb"),
        # EAV::XS, which takes either of them
        (rf"Could not f(?:ou|i)nd (lib{_MODULE}) and lib\S+ libraries on this system", "{}.pc"),
        (r"Failed to find (SWI-Prolog) components", "bin:swipl"),  # janus-swi
        (rf"Could not find required package: ({_MODULE})\.(?!\S)", "{}.pc"),  # ffcv
        (r"Could not load (OpenGL) library", "libGL.so.1"),  # vispy
        (r"(GL ES) 2\.0 library not found", "libGLESv2.so.2"),
        (rf"Could not locate ({_PROGRAM}) executable(?!\S)", "bin:{}"),  # PETSc
        (r"Could not find a functional (BLAS|LAPACK)\.", "-lblas -llapack"),
        # CMake's own words for what a project says it cannot do without (multipers)
        (
            r"\(find_library\):\s{1,9}Could not find \w{1,60} using the following names:"
            r"\s{1,9}(?:lib)?([\w+-]{1,40})(?![\w.])",
            "-l{}",
        ),
        (
            r"\(find_program\):\s{1,9}Could not find \w{1,60} using the following names:"
            rf"\s{{1,9}}({_PROGRAM})",
            "bin:{}",
        ),
        (
            r"\(find_(?:path|file)\):\s{1,9}Could not find \w{1,60} using the following files:"
            r"\s{1,9}([\w./+-]{1,120}\.h\w{0,2})\b",
            "{}",
        ),
        # And those of a project's own FindOpenBLAS.cmake (aihwkit)
        (
            r"CMake Error at \S{0,200}\bFind(\w{2,40})\.cmake:\d+ \((?:message|MESSAGE)\):"
            r"\s{1,9}(?:Could not find|Could NOT find) (?:the )?\1\b",
            "cmake:{}",
        ),
        (rf"Command '({_PROGRAM})' not found\. Is \1 installed", "bin:{}"),  # openssl-src
        # PETSc finds Open MPI's own compiler, which calls one that is not there
        (r"Cannot compile FC with \S*(mpif(?:ort|90|77))\b", "bin:gfortran"),
        # rpy2 asks the program where R is, and then compiles with its headers
        (r"cannot be built without (R) in the PATH", "bin:R libR.pc"),
        # node-gphoto2: "ERROR: libgphoto2 seems not to be installed." after pkg-config said no
        (r"ERROR: (lib[\w+-]{1,40}) seems not to be installed", "{}.pc"),
        (rf"Error: spawn ({_PROGRAM}) ENOENT", "bin:{}"),  # Node.js
        (rf"code ENOENT\n[^\n]{{0,20}}syscall spawn ({_PROGRAM})(?![\w./+-])", "bin:{}"),  # npm
        (rf"linker `({_PROGRAM})` not found", "bin:{}"),  # rustc
        (r"error: can't find Rust (compiler)", "bin:cargo"),  # setuptools-rust, which needs both
        (rf"failed to find tool \"({_PROGRAM})\"", "bin:{}"),  # Rust's cc crate
        (rf"is `({_PROGRAM})` not installed\?", "bin:{}"),  # Rust's cmake crate
        (rf"Could not find `({_PROGRAM})`\. If", "bin:{}"),  # prost
        # llvmlite, which finds the release's usual LLVM: another one installs beside it
        (r"LLVM version is \d+,\s+[\w-]+\s+only\s+(?:officially\s+)?supports\s+(\d+)", "llvm:{}"),
        (rf"Cannot run program \"({_PROGRAM})\"[^\n]{{0,200}}?error[=:] ?2\b", "bin:{}"),  # Java
        (rf"Errno::ENOENT: No such file or directory - ({_PROGRAM})(?![\w./+-])", "bin:{}"),
        (rf"No such file or directory - ({_PROGRAM}) \(Errno::ENOENT\)", "bin:{}"),  # extconf.rb
        # Fedora's compiler flags name a spec file from redhat-rpm-config, a weak dependency of
        # ruby-devel and python3-devel that --setopt=install_weak_deps=False leaves out (#19)
        (
            rf"cannot read spec file {_QUOTE}/usr/lib/rpm/redhat/(redhat-[\w-]{{1,40}}){_QUOTE}",
            "{}",
        ),
        # opentelemetry-cpp, in otelsdk of CRAN: "A required protobuf target (protobuf::protoc)"
        (rf"target \(\w+::(?!lib)({_PROGRAM})\) was not imported", "bin:{}"),
        # CMake's own, when a -dev package names a program that is in another package
        (
            r"The imported target \"[^\"\n]{1,80}\" references the file\s{1,20}"
            rf"\"/usr/bin/({_PROGRAM})\"\s{{1,20}}but this file does not exist",
            "bin:{}",
        ),
        # Ubuntu's command-not-found, in any language: the program, then how to install it
        (rf"'({_PROGRAM})'[^\n]{{1,120}}:\n{{1,2}}sudo (?:apt|snap) {{1,2}}install ", "bin:{}"),
        (rf'exec: \\?"({_PROGRAM})\\?": executable file not found in \$PATH', "bin:{}"),  # Go
        (rf"Could not find `?({_PROGRAM})`? executable", "bin:{}"),
        (  # pygplates, of patchelf. Without the quotes it can be "Could not find the program"
            r"(?:Unable to find |(?:unable to|[Cc]annot|[Cc]an't|[Cc]ould not|[Cc]ouldn't"
            rf"|[Ff]ailed to) find )(?:the )?{_QUOTE}({_PROGRAM}){_QUOTE}"
            r" (?:command|program|executable|binary)\b",
            "bin:{}",
        ),
        (
            rf"\[Errno 2\] No such file or directory: "  # aicspylibczi: "error: [Errno 2]..."
            rf"{_QUOTE}({_PROGRAM}){_QUOTE}",
            "bin:{}",
        ),
        # setup.py scripts: lxml, Pillow, xmlsec, mysqlclient
        (
            r"(?<![\w+-])lib([\w+-]+)"
            r"(?= (?:and lib[\w+-]+ )?development packages? (?:is|are) installed)",
            "-l{}",
        ),
        (r"RequiredDependencyException: (\w+)", _pillow_dependency),
        # M2Crypto runs gcc -E on OpenSSL's headers and keeps gcc's own message to itself
        (r"RuntimeError: (gcc) -E ended with return code [1-9]", "openssl/ssl.h"),
        # Ruby gems: rmagick
        (r"Can't find the (ImageMagick) library", "MagickCore.pc"),
        (rf"error: ({_MODULE}) is not installed or not in path", "{}.pc"),
        (rf"pkg-config --exists ({_MODULE}){_QUOTE}? returned non-zero", "{}.pc"),
        (
            r"Could not find (?:directory of )?(OpenSSL) (?:installation|via pkg-config)",
            "openssl.pc",
        ),
        # Rust's pkg-config crate, when pkg-config itself is missing, and mysqlclient-sys
        (rf"Could not run `[^`\n]{{0,120}}?pkg-config (?:--[\w-]+ )+({_MODULE})", "{}.pc"),
        (r"Did not find a compatible version of lib(mysqlclient)\b", "{}.pc"),
        # The Python one, whose first line names nothing
        (r"Specify (MYSQLCLIENT)_CFLAGS and MYSQLCLIENT_LDFLAGS env vars", "mysqlclient.pc"),
        # clang-sys, and bindgen through it, looking for libclang
        (r"valid shared libraries matching: \[(?:'|\\?\")(lib[\w+-]+\.so)\b", "{}"),
        # pkg-config itself, as Rust's build scripts, Meson and configure scripts miss it
        (
            r"(pkg-config)(?:`?\s{1,20}(?:command\s{1,20})?could\s{1,20}not\s{1,20}be\s{1,20}found"
            r"|: (?:command )?not found)|Did not find (pkg-config) by name",
            "pkg-config",
        ),
        # Python built from source, as pyenv, CPython's configure and the import say it
        (rf"The Python ({_PYTHON_MODULE}) extension was not compiled", _python_module),
        (
            rf"checking for stdlib extension module (_?(?:{_PYTHON_MODULE}))"
            r"\.\.\. (?:missing|disabled)",
            _python_module,
        ),
        (rf"No module named {_QUOTE}(_(?:{_IMPORTED})|readline|zlib){_QUOTE}", _python_module),
        # ctypes and cffi, which take Windows-style names such as gobject-2.0-0 too
        # Package managers, given a name that another release or distro uses
        (rf"Unable to locate package ({_PACKAGE})", "package:{}"),  # apt
        (
            rf"Package '?({_PACKAGE})'? (?:has no installation candidate|is not available, but)",
            "package:{}",
        ),
        (rf"No match for argument: ({_PACKAGE})", "package:{}"),  # dnf
        (rf"Unable to find a match: ({_PACKAGE}(?: {_PACKAGE}){{0,50}})", _package_names),
        (rf"No package ({_PACKAGE}) available", "package:{}"),  # yum
        (rf"No provider of '({_PACKAGE})' found", "package:{}"),  # zypper
        (rf"(?<![\w.+-])({_PACKAGE}) \(no such package\):", "package:{}"),  # apk
        (rf"target not found: ({_PACKAGE})", "package:{}"),  # pacman
        (rf"Package '({_PACKAGE})' not found in repository pool", "package:{}"),  # xbps
        (r"cannot load crypto library for (xmlsec)", "libxmlsec1-openssl.so.1"),
        # What languages and frameworks load by name, see modules.py
        (r"Unable to load dynamic library '(\w+)(?:\.so)?' \(tried", "php:{}"),
        (rf"Can't locate ({_PATH})\.pm in @INC", _perl_module),
        (rf"No module named {_QUOTE}(\w+){_QUOTE}", _python_part),
        (r"because (ensurepip) is not\s+available", _python_part),  # Debian's python3 -m venv
        (r"requires? (?:PHP extension )?ext-(\w+) [^\n]{1,60}?\bis missing", "php:{}"),  # Composer
        (r"Call to undefined function \\?(\w+)\(\)", _php_function),
        (  # PyGObject and GJS
            r"(?:Namespace|namespace) '?(\w+)'?(?: not available for|,) version '?([\d.]+?)'?"
            r"(?=\.?(?:\s|$)| not found)",
            "typelib:{}-{}",
        ),
        (r"ValueError: Namespace (\w+) not available(?! for)", "typelib:{}"),
        # Fedora's Python, for the parts it splits off
        (rf"Install the ({_PACKAGE}) RPM package to use", "package:{}"),
        (r"cannot import name '?(\w+)'?, introspection typelib not found", "typelib:{}"),
        (r"LaTeX Error: File `([\w.+-]+\.(?:sty|cls))' not found", "tex:{}"),
        (r"no element \"([\w-]+)\"", "gst:{}"),  # gst-launch
        (rf"Cannot open module file {_QUOTE}([\w.-]+\.mod){_QUOTE}", "fortran:{}"),  # gfortran
        (r"Settings schema '([\w.-]+)' is not installed", "schema:{}"),
        (r"could not find application file: (\w+)\.app\b", "erlang:{}"),
        (
            r"open extension control file \"/usr/share/(?:postgresql|pgsql)/(\d+/)?extension/"
            r"([\w-]+)\.control\"",
            "pgext:{}{}",
        ),
        # Tools that say it in their own words
        (r"gyp ERR! find Python (Python) is not set from command line", "bin:python3"),
        (r"gyp ERR! find (Python) Could not find any Python", "bin:python3"),
        (r"no '(java)' command could be found", "bin:java"),  # Gradle, Maven
        (r"(Fontconfig) head is null", "libfontconfig.so.1"),  # OpenJDK's AWT without a screen
        (r"can't find header files for (ruby) at", "ruby.h"),
        (r"Cannot find (autoconf)\. Please check your autoconf", "bin:autoconf"),  # phpize
        (r"(Expat) must be installed prior to building XML::Parser", "expat.h"),
        (r"pkg-config package ([\w.+-]+?)-(?:any|[<>=^][^\n,]{0,40}), not found", "{}.pc"),  # Cabal
        (r"\(Mix\) \"(\w+)\" not found in the path", "bin:{}"),
        (r"possibly undefined macro: (AC_PROG_LIBTOOL|LT_INIT|AM_PROG_LIBTOOL)", "bin:libtoolize"),
        (rf"requires ({_PROGRAM})\b[^\n]{{0,40}}; \1 was not found", "bin:{}"),  # RcppParallel
        (r"\b(patch)\(1\) or git\(1\) is required", "bin:{}"),  # mini_portile
        (r"Libtool library used but '(LIBTOOL)' is undefined", lambda _: "bin:libtoolize"),
        (r"unable to find GNU (libtool|make)\b", "bin:{}"),  # Alien::make::Module::Build
        (rf"requires the ({_PROGRAM}) utility, but it doesn't", "bin:{}"),  # ExtUtils::PkgConfig
        (r"The (libssl) header files are required to build", "openssl/ssl.h"),  # Net::SSLeay
        (
            r"syntax error near unexpected token `[^\n]{1,200}\n[^\n]{1,200}`(PKG_)",
            "bin:pkg-config",
        ),
        (r"Cannot find (gcc) or CC; either correct your path", "bin:gcc"),  # Bazel
        (r"required tools \(as specified by HOSTTOOLS\)[^\n]{1,120}:\n +([\w +.-]+)", _tools),
        (r"please install (libelf)-dev, libelf-devel", "libelf.pc"),  # Linux's Makefile
        (
            r"The following required packages were not found:\n\n?((?: *- [\w.+-]+\n?){1,20})",
            _pc_list,
        ),
        (r"No time zone (found) with key", "tzdata"),
        (r"failed to exec (fusermount3?):", "bin:{}"),
        (
            r"Can't configure the distribution\. You probably need to have '(make)'",
            "bin:{}",
        ),  # cpanm
        (r"Cannot find '([\w-]+)' in path", "bin:{}"),  # libvirt
        # Python packages that run a program or open a library of the system
        (
            rf"(?<![\w./+-])({_PROGRAM}) is not installed or it's not in your PATH",
            "bin:{}",
        ),  # pytesseract
        (r"Unable to get page count\. Is (poppler) installed", "bin:pdfinfo"),  # pdf2image
        (rf"failed to execute (?:PosixPath\()?{_QUOTE}({_PROGRAM}){_QUOTE}", "bin:{}"),  # graphviz
        (r"Couldn't find (ffmpeg) or avconv", "bin:ffmpeg"),  # pydub
        (r"Couldn't find (ffprobe) or avprobe", "bin:ffprobe"),
        (r"failed to find (libmagic)\b", "libmagic.so.1"),  # python-magic
        (r"Unable to find (zbar) shared library", "libzbar.so.0"),  # pyzbar
        (r"could not find any library for (SDL2) ", "libSDL2-2.0.so.0"),  # PySDL2
        (r"usb\.core\.(NoBackendError)", "libusb-1.0.so.0"),  # PyUSB
        # Scripts that look for a program before they start
        (rf"{_QUOTE}({_PROGRAM}){_QUOTE} executable needs to be in PATH", "bin:{}"),  # Selenium
        (rf"{_QUOTE}({_PROGRAM}){_QUOTE} was not found on your path", "bin:{}"),  # Git LFS
        (rf"(?<![\w./+-])({_PROGRAM}) is required but (?:it's )?not installed", "bin:{}"),
        (rf"must have {_QUOTE}?({_PROGRAM}){_QUOTE}? installed to (?:compile|build)", "bin:{}"),
        (rf"must install the ({_PROGRAM}) program", "bin:{}"),  # Ansible, sshpass
        (rf"WARNING: {_QUOTE}({_PROGRAM}){_QUOTE} is missing on your system", "bin:{}"),  # automake
        (
            rf"(?<![\w./+-])({_PROGRAM}) not found\. Please select a different --pdf-engine",
            "bin:{}",
        ),
        (rf"FailedToExecuteCommand [`'\"]+({_PROGRAM})", "bin:{}"),  # ImageMagick's delegates
        (r"error: (xauth) command not found", "bin:xauth"),  # xvfb-run
        # From bug reports: what installers, build scripts and test suites say
        (rf"Checking availability of ({_PROGRAM})\.\.\. Missing", "bin:{}"),
        (rf"(?m)^\W{{0,4}}({_PROGRAM}): MISSING$", "bin:{}"),
        (
            rf"Missing (?:build )?tools?: ({_PROGRAM}(?:,? {_PROGRAM}){{0,12}})"
            r"(?=\.(?:\s|$)|\n|$)",
            _tools,
        ),
        # For any other name it can be a Python or npm package
        (
            r"Missing dependency: (cmake|make|gcc|g\+\+|git|curl|wget|ninja|pkg-config|unzip|jq)"
            r"(?![\w./+-])",
            "bin:{}",
        ),
        (rf"tool is missing: ({_PROGRAM})(?![\w./+-])", "bin:{}"),
        (rf"ERROR: ({_PROGRAM}) is required to ", _required_tool),
        (
            rf"(?m)(?:ERROR: |^)(?!(?:{_NOT_PROGRAMS})\b)({_PROGRAM}) not found\.?$",
            _program_or_library,
        ),
        (rf"(?<![\w./+-])({_PROGRAM}) is not installed(?:\)| or not found in )", "bin:{}"),
        (rf"tar \(child\): ({_PROGRAM}): Cannot exec: No such file", "bin:{}"),
        (rf"execvp\(({_PROGRAM}), \.\.\.\)\": No such file", "bin:{}"),  # Bazel
        (rf"spawnSync ({_PROGRAM}) ENOENT", "bin:{}"),
        (
            rf"trying to start process '({_PROGRAM})'[^\n]{{0,300}}\n? ?No such file",
            "bin:{}",
        ),  # .NET
        (r"Failed to find (C) compiler", _cmake_tool),
        (r"GStreamer element ([\w-]+) not found", "gst:{}"),  # WebKitGTK
        (
            r"module [\"\u201c]([\w.]+)[\"\u201d]"
            r" (?:(?:version [\d.]+ )?is not installed|plugin \"\w+\" not found)",
            _qml_module,
        ),
        (r"Could NOT find ([\w.]+)-QMLModule", "qml:{}"),  # KDE's find module
        (r"The name ([\w.-]+) was not provided by any \.service files", "dbus:{}"),
        (
            r"(?:[Kk]ernel headers for kernel |/lib/modules/)"
            rf"({_USUAL_KERNEL})(?: cannot be found|/build: No such file or directory)",
            "kernel-headers",
        ),
        (
            r"error setting certificate (?:file|verify locations):\s+(?:CAfile: )?"
            r"(/etc/ssl/certs/ca-certificates\.crt)",
            "ca-certificates",
        ),
        (rf"Command '({_PROGRAM})' required by nextflow", "bin:{}"),
        (r"(PortAudio) library not found", "libportaudio.so.2"),  # sounddevice
        (r"(google/protobuf/)\w+\.proto: File not found", "google/protobuf/descriptor.h"),
        (r"working (curses) library is required", "ncurses.h"),
        (
            r"link/include C library ('[\w./+-]{1,80}'(?:, '[\w./+-]{1,80}'){0,20}), aborting",
            _checked_by_perl,
        ),
        (r"link with (Boost (?:system|thread|filesystem|regex))\b", _boost_part),
        # pip looks for it on PyPI, and it comes with the system
        (r"find a version that satisfies the requirement (\w+)", _python_part),
        (rf"'({_PACKAGE})' package is missing", "package:{}"),
        (
            r"[Mm]issing[^\n:]{0,40}: (lib[\w.+-]+(?:, lib[\w.+-]+){0,30})(?=\s|$)",
            _libraries_or_packages,
        ),
        (r"No rule to make target [`']/[\w./-]{1,200}/lib([\w+-]+)\.so'", "-l{}"),
        (rf"requirement '({_MODULE}) [<>=]+ [\w.]+' could not be satisfied", "{}.pc"),
        (  # Rust's debug form of a pkg-config that could not run
            rf"\\?\"pkg-config\\?\"(?: \\?\"--[\w-]+\\?\"){{1,5}} \\?\"({_MODULE})\\?\""
            r"[^\n]{0,200}?NotFound",
            "bin:pkg-config {}.pc",
        ),
        (
            r"(?:Run-time dependency (Boost) found: NO|Dependency \"(boost)\" not found)",
            "boost/version.hpp",
        ),
        (r"specify a valid (zlib) installation", "zlib.h"),
        (r"Cannot find (libmpv) at the usual places", "libmpv.so.2"),
        (r"The '(enchant)' C library was not found", "libenchant-2.so.2"),
        (r"detect any (appindicator) library", "libayatana-appindicator3.so.1"),  # Tauri
        (r"Could not load library: (gstreamer)$", "libgstreamer-1.0.so.0"),
        # opam's depext, SwiftPM and R packages, which name the package of one distribution
        (
            r"system packages will first need to be installed:"
            rf"\n +({_PACKAGE}(?: {_PACKAGE}){{0,30}})",
            _package_names,
        ),
        (rf"using your system-packager:\n +apt-get install ({_PACKAGE})", "package:{}"),
        (rf"cannot load library {_QUOTE}({_DOTTED}){_QUOTE}", _library_file),
        (rf"no library called {_QUOTE}({_DOTTED}){_QUOTE} was found", _library_file),
    )
]
# The library is there, with a version that the build does not take. Groups: name, needs, found.
_NUMBER = r"[\w.+~:-]{1,60}"
_NEEDS = rf"[<>=!]{{1,2}} ?{_NUMBER}"
_WRONG_VERSIONS = [
    (re.compile(pattern), needs)
    for pattern, needs in (
        (  # pkgconf
            rf"Package '(?P<name>{_MODULE})' has version '(?P<found>{_NUMBER})',"
            rf" required version is '(?P<needs>{_NEEDS})'",
            "{}",
        ),
        (  # pkg-config
            rf"(?:Requested|requires) '(?P<name>{_MODULE}) (?P<needs>{_NEEDS})'"
            rf" but version of [^\n]{{1,80}}? is (?P<found>{_NUMBER})",
            "{}",
        ),
        (  # Meson
            rf"Invalid version, need '(?P<name>{_MODULE})'"
            rf" \[(?P<needs>'{_NEEDS}'(?:, '{_NEEDS}'){{0,5}})\] found '(?P<found>{_NUMBER})'",
            "{}",
        ),
        (  # CMake's find modules, which wrap the line anywhere
            rf"Could NOT find (?P<name>{_MODULE}): Found\s+unsuitable\s+version"
            rf"\s+\"(?P<found>(?![\w.-]{{0,80}}NOTFOUND){_NUMBER})\",\s+but\s+required\s+is\s+at\s+least"
            rf"\s+\"(?P<needs>{_NUMBER})\"",
            ">= {}",
        ),
        (
            rf"Could NOT find (?P<name>{_MODULE}): Found\s+unsuitable\s+version"
            rf"\s+\"(?P<found>(?![\w.-]{{0,80}}NOTFOUND){_NUMBER})\",\s+but\s+required\s+is\s+exact\s+version"
            rf"\s+\"(?P<needs>{_NUMBER})\"",
            "= {}",
        ),
        (  # CMake packages
            rf"for\s+package\s+\"(?P<name>{_MODULE})\"\s+that\s+is\s+compatible\s+with\s+requested"
            rf"\s+version\s+\"(?P<needs>{_NUMBER})\"\.\s+The\s+following\s+configuration\s+files"
            rf"\s+were\s+considered\s+but\s+not\s+accepted:\s+[^\s,]{{1,500}},"
            rf"\s+version:\s+(?P<found>{_NUMBER})",
            "{}",
        ),
        # An #error of the source: confluent-kafka-go
        (r"requires (?P<name>lib[\w+-]+) v?(?P<needs>\d[\d.]{0,30}) or later", ">= {}"),
        # pillow-heif
        (
            r"#error \"[\w-]{1,60} requires (?P<name>lib[\w+-]+) (?P<needs>>= ?\d[\d.]{0,30})\"",
            "{}",
        ),
        (  # GDAL's Python bindings
            r"requires? at least (?P<name>[\w+-]{1,40}) (?P<needs>\d[\d.]{0,30}),"
            r" but (?P<found>\d[\d.]{0,30}) was found",
            ">= {}",
        ),
        # pygit2
        (r"You need a compatible (?P<name>libgit2) version \((?P<needs>[\d.x]{1,20})\)", "{}"),
        (  # pyproj
            rf"Minimum supported (?P<name>{_MODULE}) version is (?P<needs>{_NUMBER}),"
            rf" installed version is (?P<found>\d[\d.]{{0,30}}\d)",
            ">= {}",
        ),
    )
]
# A configure script probes for many headers that it can do without, so a whole log names them
# only when it names nothing else. Ruby's mkmf writes the same.
_PROBE = re.compile(rf"checking for ({_HEADER})\.\.\. no")
# What CMake's and autoconf's checks found, which a whole log names next to what is missing
_FOUND_PROBE = re.compile(rf"(?:Looking for|checking for) ({_HEADER})(?: - found|\.\.\. yes)")
# AC_CHECK_LIB: checking for ut_read_xml in -ludunits2... no
# Function checks look the same, but function names have underscores: pthread_create
# Builds look for a package manager to learn where they run, and do without it
_PACKAGE_MANAGERS = "brew|port|pacman|apt|apt-get|yum|dnf|zypper|apk|emerge|pkg|nix|xbps-install"
_PROGRAM_PROBE = re.compile(
    rf"checking for (?!(?:{_PACKAGE_MANAGERS})\.)([a-zA-Z][a-zA-Z0-9+-]*)\.\.\. no"
)
_CONFIG_PROBE = re.compile(rf"checking for ({_CONFIG})\.\.\. no")
# Ruby's mkmf writes the function with brackets, or no function: checking for -lmysqlclient... no
# Solaris keeps sockets and t_open() in libraries of their own; glibc and musl have them in libc
_SOLARIS = frozenset({"nsl", "socket"})
_LIBRARY_PROBE = re.compile(
    r"checking for (?:\w+(?:\(\))? in )?-l([\w+-]+(?:\.[\w+-]+)*?)\.\.\. no"
)
_PKG_CONFIG_PROBE = re.compile(rf"checking for pkg-config for ({_MODULE})\.\.\. not found")
# Anything else that looks like a name. After a slash it is the file that failed to load, not
# the library it lacks.
_NAMES = re.compile(
    rf"(?<![^\s\"'`<]){_HEADER}(?![^\s\"'`>:,])|(?<!\S){_MODULE}\.pc(?!\S)|(?<!\S)-l{_MODULE}(?<!\.)(?!\S)"
    rf"|(?<!\S)\w+-?_?config(?!\S)|(?<!\S)cmake:{_MODULE}(?!\S)|(?<!\S)(?:{'|'.join(KINDS)})[\w.:/+-]+(?!\S)|(?<![\w./+-])(?P<library>{_DOTTED})"
)


# Libraries of the NVIDIA driver. They must match the kernel module, so no package can be named.
DRIVER_LIBRARY = re.compile(
    r"lib(?:cuda|nvcuvid|nvoptix|nvidia-(?!egl-)[\w.-]+|(?:GLX|EGL|GLESv2|GLESv1_CM|vdpau)_nvidia)"
    r"\.so(?:\.[\d.]+)?"
)
DRIVER_ADVICE = (
    "Comes with the NVIDIA driver, which must match the kernel's. On a machine, install the driver"
    " for the GPU. In a container, run it with --gpus all and the NVIDIA Container Toolkit, which"
    " brings the host's."
)
PYPI = Path(__file__).parent / "pypi.txt.gz"
# libpari-dev<tab>fedora:45=pari-devel arch=pari, by tools/build_names.py
NAMES = Path(__file__).parent / "names.txt.gz"
NAMED = re.compile(rf"[\w:.]+={PACKAGE.pattern}(?: [\w:.]+={PACKAGE.pattern})*")

_LIBRARY_ERRORS = (f"({_LIBRARY})", f"Error loading shared library ({_DOTTED})")


@dataclass(frozen=True)
class Verdict:
    distro: Distro
    packages: list[str]
    unpackaged: list[str]
    obstacle: str | None = None
    """Why the files cannot run there, whatever is installed."""
    driver: bool = False
    """Some libraries come with the NVIDIA driver."""


def names_in(text: str) -> list[str]:
    """Libraries, symbol versions, headers and pkg-config modules that an error message lacks.

    A header is written openssl/ssl.h, a module cairo.pc, a library to link with -lz and a
    CMake package cmake:ZLIB.
    """
    # A build that points to its log failed, and the end of the log says why
    found = logged_errors(text) + errors_in(text, probes=True)
    found += [match[0] for match in _VERSION.finditer(text)]
    wrong = wrong_versions(text)
    # libheif is there but too old: libheif/heif_tiling.h is newer, not in a missing package
    found = [name for name in found if not name.startswith(tuple(f"{w.name}/" for w in wrong))]
    found = [name for name in found if name not in {f"{w.name}.pc" for w in wrong}]
    if not found and not wrong:
        # A whole build log also names many files that are fine, so plain names are the last resort.
        matches = _NAMES.finditer(text)
        found = [m[0] for m in matches if not m["library"] or _is_library(m["library"])]
        # ls -la, and the loader's cache, which a message names next to what it looked for
        found = [n for n in found if n not in _LS_FLAGS and not _NOT_MISSING.fullmatch(n)]
        # ... but not those the build says it has: "-- Looking for stdint.h - found"
        present = {m[1] for m in _FOUND_PROBE.finditer(text)}
        found = [name for name in found if name not in present]
    if not found and re.fullmatch(
        rf"\s*(?:package:)?{_PACKAGE}(?:\s+(?:package:)?{_PACKAGE}){{0,50}}\s*", text
    ):
        # Only names, as an agent lists the packages it wants: each has to be a package somewhere
        # A lone ordinary word ("hello") is a question about nothing, not a package to rename
        words = [word.removeprefix("package:") for word in text.split()]
        words = words if all(len(word) < 100 for word in words) else []  # no package is that long
        named = "package:" in text or all(_LOOKS_PACKAGED.search(word) for word in words)
        found = [f"package:{word}" for word in words if named and _files_of(word, "")]
        found = found if len(found) == len(words) else []
    return list(dict.fromkeys(found))


def _written(kind: str, name: str, match: re.Match[str]) -> str:
    """The kind with what was found in its braces: two for typelib:{}-{}, Gtk and 4.0."""
    return kind.format(name) if kind.count("{}") < 2 else kind.format(*match.groups(default=""))


def errors_in(text: str, *, probes: bool) -> list[str]:
    """What error messages in the text say is missing, without the plain names of names_in.

    With `probes`, the headers a configure script looked for and did not find count when
    nothing else does: right for a configure that failed, wrong for one that went on.
    """
    text = in_english(_TERMINAL.sub("", text))
    if "lines of output]" in text:  # pip moves all that a build says to the right
        text = _PIPS_MARGIN.sub("", text)
    found = [
        missing
        for error, kind in _ERRORS
        for match in error.finditer(text)
        if (name := next(group for group in match.groups() if group))
        and (not error.pattern.startswith(_LIBRARY_ERRORS) or _is_library(name))
        for missing in (kind(name) if callable(kind) else _written(kind, name, match)).split()
    ]
    found = found or _less_direct(text)
    without = _went_on_without(text)
    found = [n for n in found if n.removeprefix("cmake:") not in without]
    if not found and probes:
        found = [match[1] for match in _PROBE.finditer(text)]
        modules = [f"{match[1]}.pc" for match in _PKG_CONFIG_PROBE.finditer(text)]
        # mkmf says the same when there is no pkg-config program at all (Debian's ruby-dev)
        found += modules + ["bin:pkg-config"] * bool(modules)
        found += [
            f"-l{match[1]}"
            for match in _LIBRARY_PROBE.finditer(text)
            if match[1] not in _SOLARIS  # what mkmf and configure look for on every system
        ]
        found += [match[1] for match in _CONFIG_PROBE.finditer(text)]
        found += [f"bin:{match[1]}" for match in _PROGRAM_PROBE.finditer(text)]
    found = [name for name in found if not _NOT_MISSING.fullmatch(name)]
    if "bin:clang" in found:  # libclang's own headers, which come with clang
        found = [name for name in found if name.removesuffix(".h") not in _CLANG_OWN]
    # gsl-config is read as a config program already
    return list(dict.fromkeys(n for n in found if not n.startswith("bin:") or n[4:] not in found))


def _went_on_without(text: str) -> set[str]:
    """What CMake looked for and went on without, when it is another thing that failed: GSSAPI for
    libgit2 (rugged), and what only makes the documentation. That is worse than of no use: with
    Doxygen there, coal makes its documentation too, and the build stops at it."""
    names = set()
    for said in _GOES_ON.finditer(text):
        # The first failure from there on: pip writes one of its own above all that the build said
        failure = _FAILURE.search(text, said.end())
        if failure and said[1][:3].lower() not in text[failure.start() :].lower():
            names.add(said[1])
    return names | ({"heimdal-gssapi.pc"} if "GSSAPI" in names else set())


_GOES_ON = re.compile(r"-- Could NOT find (GSSAPI|Doxygen|Sphinx|LATEX)\b")
_FAILURE = re.compile(r"CMake Error|\berror: ")
# Colours and line clearing, also as a log viewer copies them: ^[[0K
_PIPS_MARGIN = re.compile(r"(?m)^ {6}")
_TERMINAL = re.compile(r"(?:\x1b|\^\[)\[[\d;?]{0,20}[A-Za-z]")
# A slip of a script (e: command not found), builtins of the shell, and the loader's own files
_NOT_MISSING = re.compile(
    r"bin:(?:[a-z]|mapfile|readarray|shopt|declare|local|source|pushd|popd|\d+)|ld\.so(?:\.\w+)*"
)
# Built for another system, or from the crate's own copy of the library
_OTHER_BUILD = re.compile(r"\b[A-Z]:\\|windows|apple-darwin|-src: failed to build")
_LS_FLAGS = {"-la", "-lh", "-lah", "-lha", "-lt", "-ltr", "-lR", "-ld"}
_CRATE = re.compile(r"failed to run custom build command for `([\w-]+)[ `]")
_COMPLAINT = re.compile(r"not installed|not found|[Mm]issing|is required|[Cc]annot find|MISSING")
# Not after a prompt, where it is a command that a log shows
_ADVICE = re.compile(
    r"(?<!\$ )(?<!\$ sudo )\b(?:apt|apt-get|dnf|yum|zypper) install (?:-{1,2}[\w-]+ ){0,4}"
    rf"({_PACKAGE}(?: {_PACKAGE}){{0,20}})"
)
_NEAR = 300  # characters between what is missing and how to install it


def _less_direct(text: str) -> list[str]:
    """When the message itself does not name what is missing: the crate that wraps one library,
    whose build failed with its reason cut out of the log, and the message's own advice."""
    from .needs import needs_in_words  # which needs this module

    if wrong_versions(text):
        return []
    other = _OTHER_BUILD.search(text)
    crates = dict.fromkeys(match[1] for match in _CRATE.finditer(text) if not other)
    found = [name for crate in crates for name in needs_in_words(f"crate:{crate}")]
    advice = (
        match[1]
        for match in _ADVICE.finditer(text)
        if _COMPLAINT.search(text, max(0, match.start() - _NEAR), match.start())
    )
    return found or [name for names in advice for name in _package_names(names).split()]


# Ruby's mkmf prints that a check failed and where its log is; what is missing is in the log
_MKMF_LOG = re.compile(r"(?<!\S)/\S*/mkmf\.log(?!\S)")
_MKMF_CHECK_END = re.compile(r"^-{20}$", re.MULTILINE)
MKMF_LOG_READ = 1 << 20


def logged_errors(text: str) -> list[str]:
    """What the mkmf.log files the text points to say is missing.

    A log tells every check, and checks fail that do not matter: only the last one stopped the
    build. Only regular files are read, and only their end.
    """
    found: list[str] = []
    for name in dict.fromkeys(_MKMF_LOG.findall(text)):
        path = Path(name)
        try:
            if not path.is_file():
                continue
            with path.open("rb") as log:
                log.seek(max(0, path.stat().st_size - MKMF_LOG_READ))
                tail = log.read().decode(errors="replace")
        except OSError:
            continue
        checks = [check for check in _MKMF_CHECK_END.split(tail) if check.strip()]
        if checks:
            found += errors_in(checks[-1], probes=True)
    return list(dict.fromkeys(found))


def _is_library(name: str) -> bool:
    """libz.so.1, libz.so or ld-linux-x86-64.so.2, but not lib.so or libz.sox"""
    return "so" in name.split(".")[1:]


_COMES_WITH = {"GLIBC": "glibc", "GLIBCXX": "libstdc++", "CXXABI": "libstdc++", "GCC": "libgcc_s"}


def is_symbol_version(name: str) -> bool:
    """GLIBC_2.38, GLIBCXX_3.4.33, CXXABI_1.3.15 or GCC_14.0.0: the release has it or not."""
    return bool(_VERSION.fullmatch(name))


def version_advice(name: str) -> str:
    """Why no package installs a symbol version, and what to do instead."""
    family = name.partition("_")[0]
    older = "glibc" if family == "GLIBC" else "GCC"
    return (
        f"{_COMES_WITH[family]} comes with the release, and no package installs a newer one:"
        f" use a release that has {name}, or a build made with an older {older}."
    )


# Libraries with no pkg-config module, whose development files the indexes leave out (they list
# libltdl.so.7, not libltdl.so): the package with them, by distro. xmlsec links with -lltdl, and
# cgo packages that wrap C++ (grocksdb) with -lstdc++. Debian's is versioned, so g++ brings it.
_REDHAT_RPM_CONFIG = {
    "fedora": "redhat-rpm-config",
    "rhel": "redhat-rpm-config",
    "amazonlinux": "amazon-rpm-config",
}
_FREETDS = {
    "debian": "freetds-dev",
    "ubuntu": "freetds-dev",
    "fedora": "freetds-devel",
    "rhel": "freetds-devel@EPEL",
    "amazonlinux": "freetds-devel",
    "opensuse": "freetds-devel",
    "tumbleweed": "freetds-devel",
    "alpine": "freetds-dev",
    "wolfi": "freetds-dev",
    "arch": "freetds",
    "void": "freetds-devel",
}
_INSTALLABLE = (
    "debian",
    "ubuntu",
    "fedora",
    "rhel",
    "amazonlinux",
    "alpine",
    "wolfi",
    "arch",
    "void",
)
_PULSE = "alsa-plugins-pulseaudio"
_ALSA_PLUGINS = {
    "pipewire": dict.fromkeys(
        ("debian", "ubuntu", "fedora", "rhel", "arch", "opensuse", "tumbleweed", "alpine"),
        "pipewire-alsa",
    )
    | {"void": "alsa-pipewire"}
    # Before PipeWire had a package for it
    | dict.fromkeys(("debian:11", "ubuntu:20.04", "ubuntu:22.04", "opensuse:15.6", "rhel:8"), ""),
    "pulse": {
        "debian": "libasound2-plugins",
        "ubuntu": "libasound2-plugins",
        "fedora": _PULSE,
        "rhel": _PULSE,
        "void": _PULSE,
        "arch": "alsa-plugins",
        "opensuse": "alsa-plugins-pulse",
        "tumbleweed": "alsa-plugins-pulse",
        "alpine": "alsa-plugins-pulse",
    },
    **{
        own: {
            "debian": "libasound2-plugins",
            "ubuntu": "libasound2-plugins",
            "arch": "alsa-plugins",
        }
        for own in ("jack", "oss", "a52")
    },
}
_DEVELOPMENT = {
    # openSUSE leaves glx.pc to libglvnd and this header to Mesa: adjenk's Go run on Tumbleweed
    "GL/glx.h": {"opensuse": "Mesa-libGL-devel", "tumbleweed": "Mesa-libGL-devel"},
    # Debian chooses these files among alternatives when it installs, and no list of files has them
    "-lblas": {"debian": "libblas-dev", "ubuntu": "libblas-dev"},
    "blas.pc": {"debian": "libblas-dev", "ubuntu": "libblas-dev"},
    "-llapack": {"debian": "liblapack-dev", "ubuntu": "liblapack-dev"},
    "lapack.pc": {"debian": "liblapack-dev", "ubuntu": "liblapack-dev"},
    "-lfftw3_threads": {"opensuse": "fftw3-threads-devel", "tumbleweed": "fftw3-threads-devel"},
    "boost_python": {
        "debian": "libboost-python-dev",
        "ubuntu": "libboost-python-dev",
        "fedora": "boost-python3-devel",
        "rhel": "boost-python3-devel",
        "opensuse": "libboost_python3-devel",
        "tumbleweed": "libboost_python3-devel",
        "alpine": "boost-dev",
        "arch": "boost-libs",
    },
    "stdc++": {
        "debian": "g++",
        "ubuntu": "g++",
        # libstdc++-devel has the headers; libstdc++.so is in gcc-c++ (Fedora 45, #16)
        "fedora": "gcc-c++",
        "rhel": "gcc-c++",
        "amazonlinux": "gcc-c++",
        "opensuse": "gcc-c++",
        "tumbleweed": "gcc-c++",
        "alpine": "libstdc++-dev",
        "void": "libstdc++-devel",
        "wolfi": "libstdc++-dev",
    },
    # gmpy2 includes mpc.h. Fedora's index also has a libmpc.so: an XFCE panel plugin.
    "mpc": {
        "debian": "libmpc-dev",
        "ubuntu": "libmpc-dev",
        "fedora": "libmpc-devel",
        "rhel": "libmpc-devel",
        "amazonlinux": "libmpc-devel",
        "opensuse": "mpc-devel",
        "tumbleweed": "mpc-devel",
        "alpine": "mpc1-dev",
        "arch": "libmpc",
        "void": "libmpc-devel",
        "wolfi": "mpc-dev",
    },
    # plyvel includes leveldb/db.h. Only Fedora's and RHEL's leveldb have a pkg-config module.
    "leveldb/": {
        "debian": "libleveldb-dev",
        "ubuntu": "libleveldb-dev",
        "fedora": "leveldb-devel",
        "rhel": "leveldb-devel@EPEL",
        "opensuse": "leveldb-devel",
        "tumbleweed": "leveldb-devel",
        "alpine": "leveldb-dev",
        "arch": "leveldb",
        "void": "leveldb-devel",
    },
    # Ceph's client headers (go-ceph): rados/librados.h, rbd/librbd.h, cephfs/libcephfs.h
    **{
        f"{part}/": {
            family: f"{library}-{suffix}"
            for family, suffix in (
                ("debian", "dev"),
                ("ubuntu", "dev"),
                ("fedora", "devel"),
                ("opensuse", "devel"),
                ("tumbleweed", "devel"),
            )
        }
        for part, library in (("rados", "librados"), ("rbd", "librbd"), ("cephfs", "libcephfs"))
    },
    # Python's zoneinfo without the time zones of the system
    "tzdata": dict.fromkeys(_INSTALLABLE, "tzdata")
    | {"opensuse": "timezone", "tumbleweed": "timezone"},
    # To build a module for the running kernel (DKMS): of the release's usual one
    "kernel-headers": {
        "debian": "linux-headers-amd64",
        "ubuntu": "linux-headers-generic",
        "fedora": "kernel-devel",
        "rhel": "kernel-devel",
        "amazonlinux": "kernel-devel",
        "arch": "linux-headers",
        "opensuse": "kernel-default-devel",
        "tumbleweed": "kernel-default-devel",
        "alpine": "linux-lts-dev",
        "void": "linux-headers",
    },
    "ca-certificates": dict.fromkeys(_INSTALLABLE, "ca-certificates"),
    # ALSA loads its plugins by name, from a directory of its own
    **{
        f"-lasound_module_{kind}_{own}": packages
        for own, packages in _ALSA_PLUGINS.items()
        for kind in ("pcm", "ctl", "conf")
    },
    "autoconf-archive": dict.fromkeys(_INSTALLABLE, "autoconf-archive"),
    # update-alternatives makes the plain name on Debian, and so does Fedora
    "bin:iptables": {
        "debian": "iptables",
        "ubuntu": "iptables",
        "fedora": "iptables-nft",
        "rhel": "iptables-nft",
        "rhel:8": "iptables",
    },
    # The file that a 32-bit build needs is in both, and only the 32-bit one helps
    "bits/libc-header-start.h": {"debian": "gcc-multilib", "ubuntu": "gcc-multilib"},
    "ruby.h": {
        "debian": "ruby-dev",
        "ubuntu": "ruby-dev",
        "fedora": "ruby-devel",
        "rhel": "ruby-devel",
        "opensuse": "ruby-devel",
        "tumbleweed": "ruby-devel",
        "alpine": "ruby-dev",
        "arch": "ruby",
        "void": "ruby-devel",
    },
    # Debian names them for the implementation, and update-alternatives makes the plain names
    **{
        f"bin:{program}": {
            "debian": "mpi-default-dev",
            "ubuntu": "mpi-default-dev",
        }
        for program in ("mpicc", "mpic++", "mpicxx", "mpif90", "mpifort")
    },
    **{
        f"bin:{program}": {"debian": package, "ubuntu": package}
        for program, package in (
            ("gofmt", "golang-go"),  # not GCC's Go
            ("x86_64-w64-mingw32-gcc", "gcc-mingw-w64-x86-64"),  # its files end in -posix, -win32
            ("x86_64-w64-mingw32-g++", "g++-mingw-w64-x86-64"),
            ("i686-w64-mingw32-gcc", "gcc-mingw-w64-i686"),
        )
    },
    "gfortran": {
        "debian": "gfortran",
        "ubuntu": "gfortran",
        "fedora": "gcc-gfortran",
        "rhel": "gcc-gfortran",
        "amazonlinux": "gcc-gfortran",
        "opensuse": "gcc-fortran",
        "tumbleweed": "gcc-fortran",
        "alpine": "gfortran",
        "arch": "gcc-fortran",
        "void": "gcc-fortran",
    },
    # Chosen among alternatives when it is installed, in most: no list of files has it
    "bin:java": {
        "debian": "default-jre-headless",
        "ubuntu": "default-jre-headless",
        "opensuse": "java-25-openjdk-headless",
        "opensuse:15.6": "java-21-openjdk-headless",
        "tumbleweed": "java-25-openjdk-headless",
        "fedora": "java-25-openjdk-headless",
        "rhel": "java-21-openjdk-headless",
        "amazonlinux": "java-25-amazon-corretto-headless",
    },
    "bin:javac": {
        "debian": "default-jdk-headless",
        "ubuntu": "default-jdk-headless",
        "opensuse": "java-25-openjdk-devel",
        "opensuse:15.6": "java-21-openjdk-devel",
        "fedora": "java-25-openjdk-devel",
        "rhel": "java-21-openjdk-devel",
        "amazonlinux": "java-25-amazon-corretto-devel",
        "arch": "jdk-openjdk",
    },
    # Chosen among alternatives too. The others have it in their lists
    "bin:mvn": {"debian": "maven", "ubuntu": "maven"},
    # In a folder of Erlang's own, where rebar3 and elixir_make look: bcrypt, exqlite
    "erl_nif.h": {"debian": "erlang-dev", "ubuntu": "erlang-dev"},
    # nodejs-common has only the wrapper that looks for them
    "bin:npm": {"opensuse": "npm-default", "tumbleweed": "npm-default"},
    "bin:npx": {"opensuse": "npm-default", "tumbleweed": "npm-default"},
    # psycopg2: on openSUSE pg_config is not with libpq's headers, but this requires them
    "pg_config": {"opensuse": "postgresql-server-devel", "tumbleweed": "postgresql-server-devel"},
    # R's units: "libudunits2.so was not found"; elsewhere only the runtime library is indexed
    "udunits2": {
        "fedora": "udunits2-devel",
        "rhel": "udunits2-devel@EPEL",
        "amazonlinux": "udunits2-devel",
        "opensuse": "udunits2-devel",
        "tumbleweed": "udunits2-devel",
        "alpine": "udunits-dev",
        "wolfi": "udunits-dev",
    },
    # Spec files that Fedora's gcc flags name (-specs=/usr/lib/rpm/redhat/redhat-hardened-cc1)
    "redhat-hardened-cc1": _REDHAT_RPM_CONFIG,
    "redhat-hardened-ld": _REDHAT_RPM_CONFIG,
    "redhat-annobin-cc1": _REDHAT_RPM_CONFIG,
    "redhat-hardened-ld-errors": _REDHAT_RPM_CONFIG,
    # mpi4py. Only where the MPI compilers land on the PATH: Fedora and openSUSE keep them in
    # their own directories, for environment modules, and the build would still fail.
    "mpi": {
        "debian": "mpi-default-dev",
        "ubuntu": "mpi-default-dev",
        "alpine": "openmpi-dev",
        "arch": "openmpi",
    },
    # FreeTDS's DB-Library, for pymssql
    "sqlfront": _FREETDS,
    "sybfront": _FREETDS,  # tiny_tds
    "sybdb": _FREETDS,
    "ltdl": {
        "debian": "libltdl-dev",
        "ubuntu": "libltdl-dev",
        "fedora": "libtool-ltdl-devel",
        "rhel": "libtool-ltdl-devel",
        "amazonlinux": "libtool-ltdl-devel",
        "opensuse": "libtool",
        "tumbleweed": "libtool",
        "alpine": "libtool",
        "void": "libltdl-devel",
    },
}

# Names a build tries one after another: any one of them will do, and their packages can
# conflict (mysql-devel and mariadb-connector-c-devel on Fedora).
_EITHER = (
    frozenset({"mysqlclient.pc", "mariadb.pc", "libmariadb.pc", "mysql_config", "mariadb_config"}),
    # readline-ext takes GNU readline or libedit, and one of the terminal libraries
    frozenset({"readline/readline.h", "editline/readline.h"}),
    frozenset({"-lncurses", "-ltinfo", "-ltermcap", "-lcurses"}),
    # mpi4py names each that it tried, and one MPI is enough
    frozenset({"libmpi.so", "libmpi.so.12", "libmpi.so.20", "libmpi.so.40", "-lmpi"}),
)


# Where dpkg is the package manager, so a build that runs its tools needs them
_DPKG_FAMILIES = frozenset({"debian", "ubuntu"})


def needed_on(name: str, distro: Distro) -> bool:
    """False for a Debian tool that a build elsewhere only tried: pygame runs dpkg-architecture
    to learn where Debian keeps libraries, and on Fedora goes on without it."""
    return not name.startswith("bin:dpkg-") or distro.name in _DPKG_FAMILIES


def one_of_each(names: Sequence[str], distro: Distro) -> list[str]:
    """The names this release needs, keeping only the first of a set of alternatives it has."""
    kept: list[str] = []
    for name in filter(lambda name: needed_on(name, distro), names):
        group = next((group for group in _EITHER if name in group), None)
        taken = group and any(other in group and provider(other, distro) for other in kept)
        if not taken:
            kept.append(name)
    return kept


def _stem(name: str) -> str:
    """ltdl for -lltdl, ltdl.h and libltdl.so; cairo-gobject for cairo/cairo-gobject.h."""
    if name.startswith("-l"):
        return name[2:]
    base = name.rpartition("/")[2]
    if base.startswith("lib") and base.endswith(".so"):
        return base[3:-3]
    return base.rpartition(".")[0] if base.endswith((".h", ".hpp")) else ""


# Headers that a build finds through its pkg-config -I, written without their directory
# CMake's own find modules, by what they look for
_CMAKE_MODULES = {
    "cmake:jni": "bin:javac",
    "cmake:java": "bin:javac",
    "cmake:mpi": "mpi.h",
    "cmake:mpi_c": "mpi.h",
    "cmake:mpi_cxx": "mpi.h",
    "cmake:python": "Python.h",
    "cmake:pythonlibs": "Python.h",
    "cmake:pythoninterp": "bin:python3",
    "cmake:numa": "numa.h",
    "cmake:pkgconfig": "bin:pkg-config",
    "cmake:doxygen": "bin:doxygen",
    "cmake:graphviz": "bin:dot",
    "cmake:swig": "bin:swig",
    "cmake:sphinx": "bin:sphinx-build",
    "cmake:glut": "GL/glut.h",
    "cmake:wxwidgets": "wx-config",
    "cmake:brotli": "libbrotlicommon.pc",
    "cmake:ffmpeg": "libavcodec.pc",
    "cmake:faad": "neaacdec.h",
    "cmake:httplib": "httplib.h",
    "cmake:osg": "openscenegraph.pc",
    "cmake:mpg123": "libmpg123.pc",
    "cmake:heif": "libheif.pc",
    "cmake:opencl": "-lOpenCL",
    # Those that CMake has a module of its own for, under a name that no package has
    "cmake:aspell": "aspell.h",
    "cmake:bison": "bin:bison",
    "cmake:blas": "-lblas",
    "cmake:curses": "curses.h",
    "cmake:devil": "IL/il.h",
    "cmake:flex": "bin:flex",
    "cmake:gettext": "bin:msgfmt",
    "cmake:gd": "gd.h",
    "cmake:gif": "-lgif",
    "cmake:git": "bin:git",
    "cmake:gnuplot": "bin:gnuplot",
    "cmake:gtk2": "gtk+-2.0.pc",
    "cmake:hg": "bin:hg",
    "cmake:hspell": "hspell.h",
    "cmake:icotool": "bin:icotool",
    "cmake:icu": "icu-uc.pc",
    "cmake:imagemagick": "Magick++.pc",
    "cmake:lapack": "-llapack",
    "cmake:latex": "bin:latex",
    "cmake:lttngust": "lttng-ust.pc",
    "cmake:lua51": "lua5.1.pc",
    "cmake:patch": "bin:patch",
    "cmake:perl": "bin:perl",
    "cmake:ruby": "ruby.h",
    "cmake:sdl_image": "SDL_image.pc",
    "cmake:sdl_mixer": "SDL_mixer.pc",
    "cmake:sdl_net": "SDL_net.h",
    "cmake:sdl_ttf": "SDL_ttf.pc",
    "cmake:subversion": "bin:svn",
    "cmake:tclsh": "bin:tclsh",
    "cmake:wget": "bin:wget",
    "cmake:wish": "bin:wish",
    "cmake:xalanc": "-lxalan-c",
    "cmake:xercesc": "xerces-c.pc",
}
# Meson too has names of its own, that it writes as those of pkg-config
_MESON_MODULES = {
    "curses.pc": "curses.h",
    "jdk.pc": "bin:javac",
    "jni.pc": "bin:javac",
    "llvm.pc": "cmake:LLVM",
    "mpi.pc": "mpi.h",
    "pcap.pc": "pcap.h",
    "qt5.pc": "Qt5Core.pc",
    "qt6.pc": "Qt6Core.pc",
    "wxwidgets.pc": "wx-config",
}
# The headers of the C library in net/. The kernel has others of its own there (net/gso.h), which
# no package brings to a program.
_LIBC_NET = re.compile(
    r"net/(?:ethernet|if|if_arp|if_packet|if_ppp|if_shaper|if_slip|ppp-comp|ppp_defs|route)\.h"
)
_KERNEL_ONLY = re.compile(
    r"net/.+|asm/unaligned\.h"
    r"|linux/(?:module|init|slab|device|interrupt|moduleparam|platform_device|uaccess|printk)\.h"
)
_IN_SUBDIRECTORY = {
    name: f"PCSC/{name}" for name in ("winscard.h", "wintypes.h", "pcsclite.h", "reader.h")
}
# Sundials' own sunlinsol_klu.h includes klu.h, and each distribution keeps them in a folder
_OF_SUITESPARSE = ("amd", "btf", "camd", "ccolamd", "cholmod", "colamd", "klu", "ldl", "umfpack")
_IN_SUBDIRECTORY |= {f"{name}.h": f"suitesparse/{name}.h" for name in _OF_SUITESPARSE}
_IN_SUBDIRECTORY["jni.h"] = "bin:javac"  # in a folder of the JDK, that no list of headers has


# Qt's modules have the same names in each version, and the index has them as pkg-config calls them.
# PySide has headers in folders of the same names too, and is not what a C++ project includes
_QT = re.compile(r"cmake:Qt(?P<version>[56])(?P<part>[A-Z]\w+)|Qt(?P<folder>[A-Z]\w+)/.+")


def _own(packages: Mapping[str, str] | None, distro: Distro) -> str | None:
    """The release's own entry, which can be empty, or else its family's."""
    return packages.get(distro.id, packages.get(distro.name)) if packages else None


# Headers of large projects that more than one package shares, or that are not where compilers look:
# no list of files says whose they are, and what CMake calls the project does
_PROJECTS = {
    "CGAL/": "cmake:CGAL",
    "opencv2/": "cmake:OpenCV",
    "H5Cpp.h": "cmake:HDF5",
    "cryptopp/": "-lcryptopp",
}


# Headers of glibc that musl does not have, in Alpine 3.24: those that a package of its own brings
_NOT_IN_MUSL = {
    "argp.h": "argp-standalone",
    "error.h": "musl-legacy-error",
    "fts.h": "musl-fts-dev",
    "libintl.h": "gettext-dev",
    "obstack.h": "musl-obstack-dev",
    "sys/cdefs.h": "bsd-compat-headers",
    "sys/queue.h": "bsd-compat-headers",
    "sys/tree.h": "bsd-compat-headers",
}
# And those that nothing brings: a source that asks for one was not written for this system
_NEVER_IN_MUSL = {
    "a.out.h", "aliases.h", "argz.h", "cdefs.h", "cloexec.h", "cmathcalls.h", "confname.h",
    "cpu-set.h", "envz.h", "execinfo.h", "features-time64.h", "fstab.h", "gconv.h",
    "gnu-versions.h", "gnu/lib-names-64.h", "gnu/lib-names.h", "gnu/libc-version.h",
    "gnu/stubs-64.h", "gnu/stubs.h", "gshadow.h", "ieee754.h", "libc-header-start.h",
    "libc-version.h", "mcheck.h", "netatalk/at.h", "netax25/ax25.h", "netinet/if_fddi.h",
    "netinet/if_tr.h", "nss.h", "printf.h", "proc_service.h", "re_comp.h", "regexp.h",
    "sgtty.h", "stab.h", "stdbit.h", "termio.h", "thread_db.h", "ttyent.h",
}  # fmt: skip


def provider(name: str, distro: Distro) -> str | None:
    """The package with this library. For GLIBC_2.38, the version the distro has if enough."""
    if (
        name in _NOT_IN_MUSL.keys() | _NEVER_IN_MUSL
        and distro.packages.get("pc:libc") == "musl-dev"
    ):
        return _NOT_IN_MUSL.get(name)
    # A plugin can have the name of a library: compiz-plugins has a libpng.so of its own
    linked = distro.packages.get(f"dev:{name}") if name.startswith("-l") else None
    if found := linked or _known(name, distro):
        return found
    # Before the lists of files, where the folder of a project can be of another version of it
    project = _PROJECTS.get(name) or _PROJECTS.get(name.partition("/")[0] + "/")
    if not project and re.fullmatch(r"vtk[A-Z]\w*\.h", name):
        project = "cmake:VTK"
    return (provider(project, distro) if project else None) or _in_files(name, distro)


def _in_files(name: str, distro: Distro) -> str | None:
    """The package whose list of files has this header, or the library that the linker looks for."""
    if name.startswith("-l") or not name.endswith((".h", ".hh", ".hpp", ".hxx", ".H")):
        return None
    if _KERNEL_ONLY.fullmatch(name):
        return None
    parts = name.split("/")
    names = [name, *("/".join(parts[:end]) + "/" for end in range(len(parts) - 1, 0, -1))]
    found = (distro.packages.get(f"dev:{one}") for one in names)
    return next(filter(None, found), None)


def _known(name: str, distro: Distro) -> str | None:
    if version := _VERSION.fullmatch(name):
        family, wanted = version.groups()
        offered = distro.versions.get(family)
        enough = offered and parse_version(offered) >= parse_version(wanted)
        return f"{family} {offered}" if enough else None
    if re.fullmatch(r"(?:-l|lib)boost_python-?(?:py)?\d*(?:\.so)?", name):
        return _own(_DEVELOPMENT["boost_python"], distro)
    if (qt := _QT.fullmatch(name)) and name not in distro.packages:
        part = qt["part"] or qt["folder"]
        found = (distro.packages.get(f"pc:Qt{v}{part}") for v in qt["version"] or "65")
        if (package := next(filter(None, found), None)) or qt["folder"]:
            return package
    if name.startswith("package:"):
        return _same_files(name.removeprefix("package:"), distro)
    if is_module(name):
        return _module_package(name, distro)
    if name.startswith("llvm:"):
        # To build with this version: Debian's llvm-22 has the programs, and llvm-22-dev the rest
        package = distro.packages.get(f"bin:llvm-config-{name[5:]}") or ""
        return f"{package}-dev" if package == f"llvm-{name[5:]}" else package or None
    # Programs that the index gives to a less usual package, or to none
    if name.startswith("bin:") and (chosen := _own(_DEVELOPMENT.get(name), distro)):
        return chosen
    if name in distro.packages:
        return distro.packages[name]
    if _KERNEL_ONLY.fullmatch(name) and not _LIBC_NET.fullmatch(name):
        # A build of a module, without the kernel's headers or for another version of the kernel
        return provider("kernel-headers", distro) if name.startswith("linux/") else None
    if name in _IN_SUBDIRECTORY:  # winscard.h for pcsclite, in /usr/include/PCSC
        return provider(_IN_SUBDIRECTORY[name], distro)
    by_distro = (
        _DEVELOPMENT.get(name)
        or _DEVELOPMENT.get(_stem(name))
        or _DEVELOPMENT.get(name.partition("/")[0] + "/", {})
    )
    if development := _own(by_distro, distro):
        return development
    if name.startswith("-l") and (linked := f"lib{name[2:]}.so") in distro.packages:
        return distro.packages[linked]  # the file the linker looks for, where the index has it
    if name.endswith(".so") and (library := distro.library_named(name[3:-3])):
        return distro.packages[library]
    if name.startswith("cmake:"):
        wanted = name.lower()
        if wanted in _CMAKE_MODULES:
            return provider(_CMAKE_MODULES[wanted], distro)
        module = _headers().get(wanted)
        # Not one of CMake's own: the package that has its configuration file
        if not module or f"pc:{module}" not in distro.packages:
            own = wanted.removeprefix("cmake:")
            configured = distro.packages.get(f"cmakepkg:{own}")
            # A project's own find module is mostly called as pkg-config calls the library
            configured = configured or distro.packages.get(f"pc:{own}")
            # Two Boosts do not install together: the release's own is the name with no version
            return re.sub(r"^(libboost-?[a-z-]*)[\d.]+-dev$", r"\1-dev", configured or "") or None
    else:
        module = name.removesuffix(".pc") if name.endswith(".pc") else _module_of(name)
        # cairo-gobject.h is cairo's on Debian, and cairo-gobject's own package on Fedora
        own = _stem(name)
        if module and own.startswith(f"{module}-") and f"pc:{own}" in distro.packages:
            module = own
    package = distro.packages.get(f"pc:{module}")
    if not package and name.lower() in _MESON_MODULES:
        return provider(_MESON_MODULES[name.lower()], distro)
    if not package and name.endswith(".pc") and not name.islower():  # Meson's OpenBLAS
        return provider(name.lower(), distro)
    if not package and name.startswith("-l"):  # -lhdf5, whose module is hdf5; -lpcre, libpcre
        own = name[2:]
        package = distro.packages.get(f"pc:{own}") or distro.packages.get(f"pc:lib{own}")
        # -lgdbm, which has neither: the package with the header of the same name
        package = package or (provider(f"{own}.h", distro) if own.isidentifier() else None)
    return package if package or _is_library(name) else distro.packages.get(f"bin:{name}")


def _module_package(name: str, distro: Distro) -> str | None:
    if found := distro.packages.get(name):
        return found
    if name.startswith("typelib:") and "-" not in name:  # the import did not ask for a version
        versions = names_starting_with(distro.packages, f"{name}-")
        numbers = [version for version in versions if re.fullmatch(r".*-[\d.]+", version)]
        newest = max(numbers, key=lambda n: parse_version(n.rpartition("-")[2]), default=None)
        return distro.packages[newest] if newest else None
    return None


@dataclass(frozen=True)
class WrongVersion:
    """A library that is installed, with a version that the build does not take."""

    name: str
    needs: str
    found: str
    """Empty when the message does not tell it."""
    cure: str = ""

    @property
    def advice(self) -> str:
        if self.cure:
            return self.cure
        has = f"{self.found} is installed" if self.found else "another version is installed"
        accepts = self.found or "the installed one"
        return (
            f"This build needs {self.name} {self.needs}, and {has}. Installing its package again"
            " changes nothing unless the release has an update. Otherwise build a version of the"
            f" project that accepts {accepts}, use a release with a {self.name} that fits, or"
            f" build {self.name} from source."
        )


# pip reports success, and the import fails: seen on Debian 13 with all six projects installed
_TWO_LIBXML2 = re.compile(r"lxml & xmlsec libxml2 library version mismatch")
TWO_LIBXML2 = (
    "lxml's wheel brings its own libxml2, and xmlsec was compiled with the system's: no package is"
    " missing. Compile both with the system's one. Install the packages that"
    " `pkgpls needs lxml xmlsec` names, then run: pip install --force-reinstall --no-binary"
    " lxml --no-binary xmlsec lxml xmlsec"
)


# OpenSSL 4 no longer shows what is inside ASN1_STRING. Seen with yara-python on Fedora 45, where
# this cure compiled it, and it loaded beside a Python that uses OpenSSL 4
_OPENSSL_4 = re.compile(r"incomplete (?:typedef|type|definition of type)[^\n]{0,80}asn1_string_st")
OPENSSL_4 = (
    "This code is written for OpenSSL 3, and OpenSSL 4 is installed: no package is missing. Fedora"
    " 45 also has the headers of OpenSSL 3, in place of the others: dnf install --allowerasing"
    " openssl3-devel. Programs already installed keep their OpenSSL 4. Elsewhere, look for a newer"
    " version of the project."
)


def wrong_versions(text: str) -> list[WrongVersion]:
    """The libraries that error messages say are there with the wrong version."""
    found = [
        WrongVersion(
            match["name"],
            needs.format(match["needs"].replace("'", "")),
            match.groupdict().get("found") or "",
        )
        for error, needs in _WRONG_VERSIONS
        for match in error.finditer(text)
    ]
    if _TWO_LIBXML2.search(text):
        found.append(WrongVersion("libxml2", "", "", TWO_LIBXML2))
    if _OPENSSL_4.search(text):
        found.append(WrongVersion("OpenSSL", "", "", OPENSSL_4))
    return list({wrong.name: wrong for wrong in reversed(found)}.values())[::-1]


@dataclass(frozen=True)
class Instead:
    """The version of a library that a release ships, such as libssl.so.3 for libssl.so.1.1."""

    library: str
    package: str
    built_for: str
    """"an older" or "a newer" release than this one."""


# Releases that took their package names from one another
_KIN = ({"debian", "ubuntu"}, {"fedora", "rhel", "amazonlinux"}, {"opensuse", "tumbleweed"})


# Packages that were empty in every release we map: they only pulled in the ones with the files
_EMPTY = {"libgl1-mesa-glx": ("libGL.so.1",), "libegl1-mesa": ("libEGL.so.1",)}


@lru_cache(maxsize=64)
def _files_by_release(package: str, _data: Path) -> dict[str, tuple[str, ...]]:
    releases = (find_distro(release) for release in supported())
    return {distro.name: files for distro in releases if (files := distro.files_of(package))}


def _files_of(package: str, name: str) -> tuple[str, ...]:
    """What a package has in another release, one of the same kin as `name` if any."""
    if package in _EMPTY:
        return _EMPTY[package]
    found = _files_by_release(package, distro_module.DATA)
    kin = next((family for family in _KIN if name in family), {name})
    return next((files for own, files in found.items() if own in kin), None) or next(
        iter(found.values()), ()
    )


def _same_files(package: str, distro: Distro) -> str | None:
    """The package here with what `package` has in another release, or itself if it is here."""
    if distro.files_of(package):
        return package
    files = _files_of(package, distro.name)
    # Most of a package says more than a file that moved elsewhere
    found = Counter(there for file in files if (there := distro.packages.get(file)))
    return found.most_common(1)[0][0] if found else _proven_same(package, distro)


def _proven_same(package: str, distro: Distro) -> str | None:
    """For Debian's packages with nothing in the maps: found by all their headers, when built."""
    pairs = (pair.split("=") for pair in (_names().get(package) or "").split())
    return dict(pairs).get(distro.id)


def instead(library: str, distro: Distro) -> Instead | None:
    if library.startswith("package:"):
        files = _files_of(library.removeprefix("package:"), distro.name)
        others = (instead(file, distro) for file in files if ".so." in file)
        return next((other for other in others if other), None)
    if package := distro.packages.get(f"{library}t64"):  # Debian's change to 64-bit time
        return Instead(f"{library}t64", package, "an older")
    stem, dot, wanted = library.partition(".so.")
    found = distro.library_named(stem[3:]) if dot and stem.startswith("lib") else None
    if not found or found == library:
        return None
    try:
        older = parse_version(wanted) < parse_version(found.partition(".so.")[2])
    except ValueError:
        return None
    return Instead(found, distro.packages[found], "an older" if older else "a newer")


def pip_packages(library: str) -> list[str]:
    """PyPI projects that ship this library, such as nvidia-cudnn-cu12, one per CUDA release."""
    packages = _pypi().get(library)
    return packages.split() if packages else []


def from_driver(library: str) -> bool:
    return DRIVER_LIBRARY.fullmatch(library) is not None


def _module_of(name: str) -> str | None:
    """The pkg-config module with this header, from the entry for it or for its directory."""
    table = _headers()
    parts = name.split("/")
    entries = [name, *("/".join(parts[:end]) + "/" for end in range(len(parts) - 1, 0, -1))]
    return next((table[entry] for entry in entries if entry in table), None)


@lru_cache(maxsize=1)
def _names() -> Table:
    return read_table(NAMES, NAMED)[0] if NAMES.exists() else Table(b"\n")


@lru_cache(maxsize=1)
def _pypi() -> Table:
    return read_table(PYPI, PACKAGES)[0]


@lru_cache(maxsize=1)
def _headers() -> Table:
    return read_table(HEADERS)[0]


def survey(
    paths: Sequence[Path], distros: Iterable[Distro], *, arch: str, ignore: Sequence[str]
) -> tuple[dict[str, ScanResult], list[Verdict]]:
    results = {libc: scan(paths, arch=arch, libc=libc, ignore=ignore) for libc in ("glibc", "musl")}
    return results, [_judge(results[distro.libc], distro) for distro in distros]


def _judge(result: ScanResult, distro: Distro) -> Verdict:
    if result.wrong_libc:
        other = "musl" if distro.libc == "glibc" else "glibc"
        return Verdict(distro, [], [], f"built for {other}")
    needs = [library for library in result.needs if not distro.is_libc_package(library)]
    driver = any(from_driver(library) for library in needs)
    needs = [library for library in needs if not from_driver(library)]
    too_new = find_too_new(result.versions, distro.versions)
    obstacle = None
    if too_new:
        newest = max(too_new, key=lambda name: parse_version(name.partition("_")[2]))
        family = newest.partition("_")[0]
        obstacle = f"needs {newest}, has {distro.versions[family]}"
    return Verdict(
        distro,
        packages=sorted({package for lib in needs if (package := distro.package(lib))}),
        unpackaged=[library for library in needs if library not in distro.packages],
        obstacle=obstacle,
        driver=driver,
    )
