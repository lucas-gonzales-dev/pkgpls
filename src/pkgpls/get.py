"""`pkgpls get cran:RCurl cpan:DBD::Pg gem:pg`: what is wanted, and not how to get it.

What the distribution has compiled is taken from it, in one transaction for all of them. The rest
is installed from CRAN, CPAN, rubygems.org or PyPI with what its build needs. Then each one is
loaded: only that counts, for a package of the distribution can lack something too, as the
RcppParallel of Debian 13, which runs dpkg-architecture and does not depend on it.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import IO

from . import cpan, kept, posit
from .data import left_out, small
from .distro import Distro
from .memory import free, watched
from .named import as_called
from .older import Older, gems_of_its_time, older
from .places import Places, places, shares
from .runner import (
    HEADERS_OF_R,
    MAX_LOAD,
    Report,
    checked,
    execute_in,
    install_line,
    links_unsaid,
    load_of_python,
    of_older_c,
    run,
    say,
    tail,
)
from .sources import COMPILED, TAKES_SYSTEM
from .survey import names_in, one_of_each, provider
from .tried import (
    RUBY_LOADS,
    how_to_use,
    of_screen,
    of_server,
    parts_lack,
    skipped_for,
    tried,
    undeclared,
    usage,
    without_screen,
)
from .turns import WAIT
from .upstream import CRAN, Source, packages_for, read_all
from .verify import OFFICIAL, Check, one_index, verify

KINDS = {"cran": "CRAN", "cpan": "CPAN", "gem": "rubygems.org", "pypi": "PyPI"}
_NAMES = {
    "cran": re.compile(r"[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]"),
    "cpan": re.compile(r"[A-Za-z_]\w*(?:(?:::|-)\w+)*"),
    "gem": re.compile(r"[A-Za-z0-9][\w.-]*"),
    "pypi": re.compile(r"[A-Za-z0-9](?:[\w.-]*[A-Za-z0-9])?"),
}
MAX_PARTS_WANT = 4
WAITS = r" did nothing, for they want "  # the examples of RMySQL, with no server
_NO_PROOF = rf" stops, | fails$|{WAITS}"
_PROGRAMS = {"cran": "Rscript", "cpan": "perl", "gem": "ruby", "pypi": "python3"}
_INSTALLERS = {"cran": ("bin:Rscript",), "cpan": ("bin:cpanm",), "gem": ("bin:gem",), "pypi": ()}
_COMPILERS = ("bin:gcc", "bin:g++", "bin:make", "bin:pkg-config")
_COMPILERS_OF = {
    "cran": ("bin:gfortran", "-lblas", "-llapack"),
    "gem": ("ruby.h",),
    "pypi": ("Python.h",),
}
# The work of these packages of R is to compile what their user writes. RcppGSL came ready from
# Debian and loaded, and the first function of Sonnet 5.6 stopped for -lgfortran, -lblas, -llapack
COMPILE_FOR_THEIR_USER = {
    "cpp11",
    "inline",
    "Rcpp",
    "RcppArmadillo",
    "RcppEigen",
    "RcppGSL",
    "rstan",
    "TMB",
}
MEMORY_OF_A_LANGUAGE = 640 * 1024 * 1024
# A file of C++ with Eigen took 469 MB without debugging symbols, and one of C 114. What does not
# fit is stopped by the guard and built again alone
MEMORY_OF_A_FILE = 520 * 1024 * 1024
TRIES_AT_ONCE = 3
WORTH_ANOTHER = 300  # seconds; what takes longer to fail is not tried in another release
_SAYS_VERSION = {
    "cran": ["Rscript", "-e", "cat(as.character(getRversion()))"],
    "cpan": ["perl", "-e", "printf '%vd', $^V"],
    "gem": ["ruby", "-e", "print RUBY_VERSION"],
}
AT_ONCE = 60  # packages in one question to the package manager
# /var/lib/gems/3.3.0/gems/rice-4.12.0/include
_BUILT_WITH = re.compile(r"(/[^\s:'\"]{1,200}/gems)/([\w-]{1,80})-(\d[\d.]{0,20})/")
# Successfully installed ed-precompiled_bcrypt_pbkdf-1.1.1-x86_64-linux: it was not compiled here
_CAME_BUILT = re.compile(
    r"^Successfully installed ([\w-]{1,80}?)-(\d[\w.]{0,30})-((?:x86_64|aarch64|arm|i\d86)[\w-]*)$",
    re.M,
)
_NO_LIBRARY = re.compile(r"(lib[\w.+-]+): cannot open shared object file")
MAX_BACK = 3  # dependencies of a package of CRAN that go back a release
BESIDE = 1  # file at the same time, of a second build of R beside the first
MAX_READ = 40  # sources of what others bring
_OF_SYSTEM = ("/usr/bin/", "/bin/", "/usr/sbin/")

# How each distribution names them: {} as it is written, {low} in small letters, {dash} without the
# :: and _ of the language. A name is only used if the index of the system has it, and if it loads.
_PATTERNS = {
    "debian": {"cran": "r-cran-{low}", "cpan": "lib{dash}-perl", "gem": "ruby-{dash}"},
    "fedora": {"cran": "R-{}", "cpan": "perl-{Dash}", "gem": "rubygem-{}"},
    "opensuse": {"cran": "R-{}", "cpan": "perl-{Dash}"},
    "alpine": {"cpan": "perl-{dash}", "gem": "ruby-{low}"},
    "arch": {"cpan": "perl-{dash}", "gem": "ruby-{low}"},
    "void": {"cpan": "perl-{Dash}"},
}
_PYTHONS = {"debian": "python3-{bare}", "fedora": "python3-{low}", "alpine": "py3-{bare}"}
_PYTHONS |= {"arch": "python-{bare}", "void": "python3-{}"}
_LIKE = {"ubuntu": "debian", "rhel": "fedora", "amazonlinux": "fedora", "tumbleweed": "opensuse"}

_R_LOADS = 'library({0}); cat("version", as.character(packageVersion("{0}")), "\\n")'
_PERL_LOADS = 'print "version ", {0}->VERSION // "", "\\n"'
# A user that cannot write in the library of the system has one, that R makes only when it can ask
_R_GETS = (
    "if (file.access(.libPaths()[1], 2)) {{ l <- Sys.getenv('R_LIBS_USER');"
    ' dir.create(l, FALSE, TRUE); .libPaths(l) }}; install.packages(c({}), repos="{}"{})'
)


class NotAName(ValueError):
    pass


@dataclass
class Wanted:
    kind: str
    name: str
    origin: str = ""
    version: str = ""
    error: str = ""  # why it does not load, and nothing if it does
    lacks: str = ""  # it loads, and says itself that a part of it is not there
    tried: str = ""  # what of its own was run, and how it ended
    usage: list[str] = field(default_factory=list)  # a few lines of its own manual
    manual: str = ""  # the file that says how it is used, of one that brings nothing to run
    calls: str = ""  # what it uses of another project, and does not declare

    def __str__(self) -> str:
        return f"{self.kind}:{self.name}"


@dataclass
class Got:
    wanted: list[Wanted]
    log: Path
    seconds: float = 0
    installed: list[str] = field(default_factory=list)
    why: dict[str, str] = field(default_factory=dict)  # what asked for a package
    unasked: set[str] = field(default_factory=set)  # that no project speaks of
    data: dict[str, str] = field(default_factory=dict)  # not installed, and the library for it
    refused: list[Check] = field(default_factory=list)
    reports: list[Report] = field(default_factory=list)  # of what was compiled and failed
    stages: dict[str, float] = field(default_factory=dict)  # seconds of each, for a slow run

    @contextlib.contextmanager
    def timed(self, stage: str) -> Iterator[None]:
        start = time.monotonic()
        try:
            yield
        finally:
            self.stages[stage] = self.stages.get(stage, 0) + time.monotonic() - start


def read_name(text: str) -> Wanted:
    kind, _, name = text.partition(":")
    if kind not in KINDS or not _NAMES[kind].fullmatch(name):
        raise NotAName(f"{text}: write it as cran:RCurl, cpan:DBD::Pg, gem:pg or pypi:lxml")
    return Wanted(kind, name.replace("-", "::") if kind == "cpan" else name)


def is_named(one: tuple[str, str]) -> bool:
    """What an index says is not taken as it comes either."""
    return bool(_NAMES[one[0]].fullmatch(one[1]))


def ready_name(wanted: Wanted, distro: Distro) -> str:
    """What the distribution would call it. Whether it has it, its package manager says."""
    if wanted.kind == "cpan" and (package := provider(f"perl:{wanted.name}", distro)):
        return package
    family = _LIKE.get(distro.name, distro.name)
    patterns = _PATTERNS.get(family, {}) | (
        {"pypi": _PYTHONS[family]} if family in _PYTHONS else {}
    )
    if not (pattern := patterns.get(wanted.kind, "")):
        return ""
    dashed = re.sub(r"::|_", "-", wanted.name)
    low = dashed.lower() if wanted.kind == "pypi" else wanted.name.lower()
    bare = low.removeprefix("python-")
    return pattern.format(wanted.name, low=low, dash=dashed.lower(), Dash=dashed, bare=bare)


def loading(wanted: Wanted, python: str = "") -> list[str]:
    """The command that loads it, and says its version."""
    if wanted.kind == "cran":
        return ["Rscript", "-e", _R_LOADS.format(wanted.name)]
    if wanted.kind == "cpan":
        first = ["-MPrima::noX11"] if without_screen(wanted.name) else []
        return ["perl", *first, f"-M{wanted.name}", "-e", _PERL_LOADS.format(wanted.name)]
    if wanted.kind == "gem":
        return ["ruby", "-e", RUBY_LOADS.format(wanted.name)]
    return [python or "python3", "-c", _PYTHON_VERSION, wanted.name]


_PYTHON_VERSION = "import sys, importlib.metadata as m; print('version', m.version(sys.argv[1]))"


# rgrpc: "was installed without gRPC C++; its functions will error"
_LACKS = re.compile(
    r"^.*\b(?:without|will (?:error|fail)|stub|unavailable|disabled"
    r"|not (?:available|supported|(?:built|compiled|installed) with)).*$",
    re.M | re.I,
)


# R says it of each class with methods where it has no codetools, which only checks the code of
# whoever writes one. In set 19 vcfppR was left untried for it, and seven agents of eight brought it
_OF_CODETOOLS = re.compile(r"^.*recommended package .codetools. not available.*$", re.M)
_WITH_R = {"r-base-core": "r-cran-codetools"}


def lacks(said: str) -> str:
    found = _LACKS.search(_OF_CODETOOLS.sub("", said))
    return found[0].strip()[:300] if found else ""


def _load(wanted: Wanted, python: str) -> tuple[str, str]:
    """Its version, and why it does not load."""
    try:
        done = subprocess.run(  # noqa: S603  # a fixed script, with a name that passed the check
            loading(wanted, python),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=MAX_LOAD,
        )
    except subprocess.TimeoutExpired:
        return "", f"it did not load in {MAX_LOAD} seconds"
    except OSError as error:
        return "", f"{_PROGRAMS[wanted.kind]}: {error.strerror}"
    said = re.search(r"^version ?(\S*)", done.stdout, re.M)
    if done.returncode or not said:
        why = done.stderr
        if wanted.kind == "gem":  # where it was called from comes last, and hides why
            why = "".join(x for x in why.splitlines(True) if not x.startswith("\tfrom "))
        return "", (why.strip() or done.stdout.strip() or "it does not load")[-2000:]
    wanted.lacks = lacks(done.stderr)
    if wanted.kind == "pypi" and (why := load_of_python(python or "python3", wanted.name)):
        return said[1], why
    return said[1], ""


@one_index()
def get(
    names: Sequence[str],
    distro: Distro,
    *,
    python: str = "",
    newest: bool = False,
    execute: Callable[[Sequence[str], IO[bytes]], int] = execute_in,
    check: Callable[[Sequence[str]], list[Check]] = verify,
    load: Callable[[Wanted, str], tuple[str, str]] = _load,
    build: Callable[..., Report] = run,
    read: Callable[[Sequence[tuple[str, str]]], dict[tuple[str, str], Source]] = read_all,
    where: Callable[[str], str | None] = shutil.which,
    unsaid: Callable[[float], Mapping[str, str]] = links_unsaid,
    use: Callable[[str, str], str] = tried,
    learn: Callable[[str, str], str] = how_to_use,
    show: Callable[[str, str], list[str]] = usage,
    owes: Callable[[str], str] = undeclared,
    tree: Callable[..., dict[str, set[str]]] = cpan.graph,
    past: Callable[[str, str, str], Older | None] = older,
    of_its_time: Callable[..., list[tuple[str, str]]] = gems_of_its_time,
    compiled_by_posit: Callable[[str, Mapping[str, str], str], set[str]] = posit.compiled,
    lacking_data: Callable[[Iterable[str]], dict[str, str]] = left_out,
    light: Callable[[Iterable[str]], list[str]] = small,
    skips: Callable[[str], list[str]] = skipped_for,
    lack: Callable[[str], tuple[list[str], dict[str, str]]] = parts_lack,
    share: Callable[[], bool] = shares,
    no_posit: bool = False,
    cache: Path | None = None,  # of what other runs compiled
    progress: IO[str] | None = None,
    wide: int = 0,  # builds at the same time, or as many as this machine takes
) -> Got:
    start, began = time.monotonic(), time.time()
    waited = waits()
    descriptor, path = tempfile.mkstemp(prefix="pkgpls-get-", suffix=".log")
    wanted = list({str(one): one for one in map(read_name, names)}.values())
    got = Got(wanted, Path(path))
    fresh = False  # the index of the package manager
    known: dict[tuple[str, str], Source] = {}
    at_posit: set[str] = set()  # packages of CRAN that need no compiler here

    reading: Future[None] | None = None

    def not_here(asked: Mapping[str, str]) -> set[str]:
        """The modules of Perl that the distribution does not have."""
        return {name for name in asked if not provider(f"perl:{name}", distro)}

    def read_ahead(ones: Sequence[Wanted]) -> None:
        """The sources, and those of what CPAN brings, while the package manager brings its index.
        One after the other, nothing was installed in the first 15 s of a `get`."""
        known.update(read([(one.kind, one.name) for one in ones]))
        names = [one.name for one in ones if one.kind == "cpan"]
        if names and not newest and is_of_system("cpan"):
            brought = sorted(set(tree(names, lacks=not_here)) - set(names))
            known.update(read([("cpan", name) for name in brought[:MAX_READ]]))

    def sources_of(ones: Sequence[tuple[str, str]]) -> dict[tuple[str, str], Source]:
        with got.timed("reading sources"):
            if reading:
                wait([reading])
            known.update(read(unread) if (unread := [o for o in ones if o not in known]) else {})
        return {one: known[one] for one in ones}

    announced: set[str] = set()

    def look(ones: Iterable[Wanted], origin: str) -> list[Wanted]:
        """Those that do not load."""
        for one in ones:
            one.lacks = ""
            one.version, one.error = load(one, python)
            one.origin = "" if one.error else origin
        ready_now = [str(one) for one in ones if not one.error and str(one) not in announced]
        if ready_now and len(announced) + len(ready_now) < len(wanted):  # the last ones are at once
            say(progress, f"{' '.join(ready_now)} can be used now, the report will show how")
        announced.update(ready_now)
        return [one for one in ones if one.error]

    def is_of_system(kind: str) -> bool:
        """Whether what the distribution installs is seen by the program that is used here."""
        at = python if kind == "pypi" and python else where(_PROGRAMS[kind])
        return not at or at.startswith(_OF_SYSTEM)

    watch = watched(lambda said: say(progress, said))
    with os.fdopen(descriptor, "wb") as log, watch:

        def install(packages: Iterable[str | None]) -> set[str]:
            """Those of them that are here afterwards."""
            since = time.time()
            asked = sorted({p for p in packages if p})
            for beside in [_WITH_R[p] for p in asked if p in _WITH_R]:
                asked.append(beside)
                got.why[beside] = (
                    "R says of many packages that it is not there, and is quiet with it"
                )
            if not asked:
                return set()
            checks = look_up(asked)
            here = {c.package for c in checks if c.verdict == OFFICIAL and c.installed}
            offered = [c.package for c in checks if c.verdict == OFFICIAL and not c.installed]
            got.refused += [c for c in checks if c.verdict not in (OFFICIAL, "not found")]
            if not offered:
                return here
            say(progress, f"installing {' '.join(offered)}")

            def enters(some: Sequence[str]) -> bool:
                line = distro.install_command(some, unattended=True)
                with got.timed("installing packages"):
                    return not install_line(line, execute, log)

            if not enters(offered):  # one that conflicts must not keep the others out
                offered = [p for p in offered if len(offered) > 1 and enters([p])]
            got.installed += offered
            more = set()
            for name, file in unsaid(since).items() if offered else ():
                package = provider(name, distro)
                if package and package not in got.installed:
                    more.add(package)
                    got.unasked.add(package)
                    got.why[package] = f"{name}, asked by {file}"
            return here | set(offered) | install(more)

        def make(command: list[str]) -> Report:
            """The build of these, as `pkgpls run --install` does it."""
            report = build(command, distro, install=True, progress=io.StringIO())
            got.installed += report.installed
            got.refused += report.refused
            got.why |= report.why
            got.unasked |= set(report.why)
            return report

        def repaired(kind: str, ones: Sequence[Wanted]) -> None:
            say(progress, f"from {KINDS[kind]}: {' '.join(one.name for one in ones)}")
            began = time.monotonic()
            report = make(building(kind, [one.name for one in ones], python))
            failed = look(ones, KINDS[kind])
            took = time.monotonic() - began
            if kind == "gem" and failed and took < WORTH_ANOTHER:
                said = report.log.read_text(errors="replace")
                for one in failed:
                    report = from_its_source(one, said) or report
                failed = [one for one in failed if one.error]
            if kind == "cran" and failed:
                failed = without_newest(failed, report.log.read_text(errors="replace"))
            if failed and kind in _LAST_FLAGS:
                said = report.log.read_text(errors="replace")
                failed = [one for one in failed if not with_older_c(one, said)]
            if kind == "gem" and failed and took < WORTH_ANOTHER:
                said = report.log.read_text(errors="replace")
                failed = [one for one in failed if not with_what_it_knew(one, said)]
            if failed and took < WORTH_ANOTHER:
                failed = [one for one in failed if not from_the_past(one)]
            if failed:
                got.reports.append(report)
            completed(kind, ones, report.log.read_text(errors="replace"))

        def without_newest(ones: list[Wanted], said: str) -> list[Wanted]:
            """Those that do not load still, when what they depend on goes back a release: neojags
            is fine on Debian 13, and the rjags of today asks for a JAGS that is not there."""
            back: dict[str, Older] = {}
            here = own_version("cran")
            while here and len(back) < MAX_BACK:
                waiting = [one for one in ones if waits_for_another(one.name, said)]
                guilty = [name for name in failed_alone(said) if name not in back]
                guilty = [name for name in guilty if name not in {one.name for one in ones}]
                # runjags asked for the rjags of today, and the one of Debian is there. R did begin
                # with both, so neither waited for the other: they go back in one round
                there = {
                    n for n in guilty if ready_name(Wanted("cran", n), distro) in got.installed
                }
                turn_of = [name for name in guilty if name not in there] or guilty
                gone = 0
                for name in turn_of[: MAX_BACK - len(back)] if waiting else []:
                    if not (release := past("cran", name, here)):
                        break
                    back[name] = release
                    gone += 1
                    say(progress, f"{name}: {release.why}, trying {release.version}")
                    make(building_older(Wanted("cran", name), release, repository or CRAN))
                if not gone:
                    break
                report = make(building("cran", [one.name for one in waiting], python))
                said = report.log.read_text(errors="replace")
                look(waiting, KINDS["cran"])
                for one in waiting:
                    if not one.error:
                        older_ones = (
                            f"{name} {r.version}, for {r.why}" for name, r in back.items()
                        )
                        one.origin += f", with {', '.join(older_ones)}"
                ones = [one for one in ones if one.error]
            return ones

        def with_older_c(one: Wanted, said: str) -> bool:
            """Whether it loads when its C is read as it was when it was written. Of 124 commands
            that four models ran after a `get`, 101 were for one function of ruby-pcap."""
            error, flags, reads = one.error, [], []
            for _ in range(MAX_OLDER_C):
                more, says = of_older_c(said)
                if not (new := [flag for flag in more if flag not in flags]):
                    break
                flags += new
                reads += [line for line in says if line not in reads]
                say(progress, f"{one}: its C is older than this compiler, trying {' '.join(flags)}")
                value = "\\ ".join(["-g0", *flags])
                own = f"MAKEFLAGS=-j{wide or room()} -- {_LAST_FLAGS[one.kind]}={value}"
                with tempfile.TemporaryFile() as part:
                    execute(["env", own, *building(one.kind, [one.name], again=True)], part)
                    part.seek(0)
                    log.write(output := part.read())
                said = output.decode(errors="replace")
                if not look([one], KINDS[one.kind]):
                    one.origin += (
                        f", built with {' '.join(flags)}, for its C is older than this compiler"
                    )
                    one.origin += f" ({'; '.join(reads[:3])})" if reads else ""
                    return True
            one.error = error
            return False

        def from_its_source(one: Wanted, said: str) -> Report | None:
            """The build of a gem that came compiled and does not load: bcrypt_pbkdf looks for
            libruby.so.3.3, and Debian calls it libruby-3.3.so.3.3. All of set 28 met it."""
            came = {name: (version, of) for name, version, of in _CAME_BUILT.findall(said)}
            if one.name not in came:
                return None
            version, of = came[one.name]
            lost = _NO_LIBRARY.findall(one.error)  # the last is the first that it looked for
            why = f"looks for {lost[-1]}, that is not here" if lost else "does not load here"
            say(progress, f"{one} came compiled and {why}: compiling it from its source")
            # Ruby takes the compiled one while it is there. This release is the one just installed
            gone = ["gem", "uninstall", one.name, "-v", version, f"--platform={of}", "-x", "-I"]
            execute(gone, log)
            report = make([*building("gem", [one.name]), "-v", version, "--platform=ruby"])
            if not look([one], KINDS["gem"]):
                one.origin += f", compiled from its source, for the one that comes compiled {why}"
            return report

        def with_what_it_knew(one: Wanted, said: str) -> bool:
            """Whether this gem is built with the gems of the day it was released. They are only
            put before the newer ones while it is built, and the newer ones stay."""
            where = {name: (at, version) for at, name, version in _BUILT_WITH.findall(said)}
            built = {name: version for name, (_, version) in where.items()}
            if not built or not (here := own_version("gem")):
                return False
            if not (others := of_its_time(one.name, built, here)):
                return False
            error, named = one.error, ", ".join(f"{name} {version}" for name, version in others)
            say(progress, f"{one} does not build with what it asks for, trying {named}")
            for name, version in others:
                execute([*building("gem", [name]), "-v", version], log)
            first = ":".join(f"{where[name][0]}/{name}-{version}/lib" for name, version in others)
            flags = f"MAKEFLAGS=-j{wide or room()} -- debugflags=-g0"
            execute(["env", f"RUBYLIB={first}", flags, *building("gem", [one.name])], log)
            if look([one], KINDS["gem"]):
                one.error = error
                return False
            newer = ", ".join(f"{name} {built[name]}" for name, _ in others)
            one.origin += f", built with {named}, of its time, for it does not build with {newer}"
            return True

        def from_the_past(one: Wanted) -> bool:
            """Whether an older release loads, where the newest does not."""
            error = one.error
            if one.kind not in _SAYS_VERSION or not (here := own_version(one.kind)):
                return False
            if not (release := past(one.kind, one.name, here)):
                return False
            say(progress, f"{one}: {release.why}, trying {release.version}")
            make(building_older(one, release, repository or CRAN))
            if look([one], KINDS[one.kind]):
                one.error = error  # of the newest, that is what was asked for
                return False
            one.origin += f", an older release: {release.why}"
            return True

        def completed(kind: str, ones: Sequence[Wanted], said: str) -> None:
            """What loads and says that a part of it is not there is built again with what its own
            build named: agents trust `loads`, and three models of six stopped at an rgrpc whose
            functions all fail."""
            for one in ones:
                if not one.lacks or kind == "pypi":
                    continue
                names = one_of_each(names_in(of_one(one, said)), distro)
                before = len(got.installed)
                named_by = {p: name for name in names if (p := provider(name, distro))}
                install(named_by)
                for package in set(named_by) & set(got.installed[before:]):
                    got.unasked.add(package)
                    got.why[package] = f"{named_by[package]}, named by the build of {one}"
                if len(got.installed) > before:
                    say(progress, f"{one} is incomplete, once more with what it named")
                    execute(building(kind, [one.name], again=True), log)
                    look([one], KINDS[kind])

        def keep_all(place: Path, ones: Sequence[Wanted]) -> None:
            """What was compiled now, for the next one that wants it."""
            for kind in ("cran", "cpan", "gem"):
                loads = [one.name for one in ones if one.kind == kind and not one.error]
                if loads and is_of_system(kind):
                    with got.timed("keeping what was compiled"):
                        kept.keep(place, distro, kind, loads, began, got.installed)

        turn = threading.Lock()  # of the package manager

        def cpan_together(names: Sequence[str], jobs: int, folder: str) -> None:
            """What they bring, as many at a time as there is room for. cpanm goes after it."""
            with got.timed("reading what CPAN's bring"):
                needs = tree(names)
            if len(needs) - len(names) < 2:
                return

            spent: list[tuple[float, float, str]] = []

            def one_of_them(name: str, at: Places | None) -> None:
                # Its log and its sources, apart from the others'. Those of what was asked for stay
                # where cpanm keeps them, for their own tests are run from there
                home = tempfile.mkdtemp(dir=folder)
                own = [f"MAKEFLAGS={at.flags if at else ''}{_WITHOUT_DEBUG['cpan']}"]
                own += [] if name in names else [f"PERL_CPANM_HOME={home}"]
                place = at.one() if at else contextlib.nullcontext()
                with place, Path(home, "said").open("wb") as said:
                    since = time.monotonic()
                    execute(["env", *own, *building("cpan", [name])], said)
                spent.append((since - start, time.monotonic() - since, name))

            say(progress, f"{len(needs)} distributions of CPAN, {jobs} at a time")
            with places(folder, jobs, shared=share()) as at:
                cpan.in_order(needs, lambda name: one_of_them(name, at), jobs)
            for since, seconds, name in sorted(spent):  # which one holds the others
                after = " ".join(sorted(needs[name]))
                log.write(f"# at {since:.0f} s, {seconds:.0f} s: {name}, after {after}\n".encode())

        def apart(mine: Sequence[Wanted]) -> list[list[Wanted]]:
            """Those of R that bring nothing in common that is still to be built, the one with the
            most to read first. R ends with its slowest: neojags failed in 5 s, and what repairs
            it waited 160 s for otelsdk."""
            groups: list[tuple[set[str], list[Wanted]]] = []
            for one in mine:
                brings = {b[1] for b in known.get((one.kind, one.name), Source()).brings}
                ready_ones = {n: ready_name(Wanted("cran", n), distro) for n in brings}
                names = {n for n in brings if ready_ones[n] not in got.installed} | {one.name}
                ones = [one]
                for group in [g for g in groups if g[0] & names]:
                    groups.remove(group)
                    names |= group[0]
                    ones = [*group[1], *ones]
                groups.append((names, ones))

            def to_read(group: tuple[set[str], list[Wanted]]) -> int:
                return sum(len(known.get((o.kind, o.name), Source()).asks) for o in group[1])

            return [ones for _, ones in sorted(groups, key=to_read, reverse=True)]

        def compiled(kind: str, mine: Sequence[Wanted]) -> bytes:
            """Those of R that have nothing in common do not wait for each other either, within
            the memory of one build: a compiler killed for lack of it cost 150 s, to gain 21."""
            jobs = wide or room()
            groups = apart(mine) if kind == "cran" and jobs > BESIDE else [list(mine)]
            if len(groups) == 1:
                return compiled_at_once(kind, mine, jobs)
            rest = [one for group in groups[1:] for one in group]
            if not wide and files_in_memory() < jobs + BESIDE:
                jobs -= BESIDE  # no more files at the same time than of one build
            with ThreadPoolExecutor(1) as beside_it:
                others = beside_it.submit(compiled_at_once, kind, rest, BESIDE)
                return compiled_at_once(kind, groups[0], jobs) + others.result()

        def compiled_at_once(kind: str, mine: Sequence[Wanted], jobs: int) -> bytes:
            """What does not load after its build is built with repairs while the others go on, one
            language at a time, for only these use the package manager."""
            with (
                tempfile.TemporaryFile() as part,
                tempfile.TemporaryDirectory(prefix="pkgpls-get-") as folder,
            ):
                ready_made = kind == "cran" and any(one.name in at_posit for one in mine)
                at = repository if ready_made else CRAN
                # libdeflate took 16 s with a copy of its own library, and 2 with the system's, that
                # is there. If it does not build or load so, it is built the other way after this
                linked = [
                    one.name
                    for one in mine
                    if kind == "gem" and TAKES_SYSTEM in known.get((kind, one.name), Source()).asks
                ]
                if linked:
                    option = TAKES_SYSTEM.partition(":")[2]
                    line = [*building(kind, linked), "--", option]
                    execute([*quicker(kind, jobs, folder), *line], part)
                others = [one.name for one in mine if one.name not in linked]
                line = building(kind, others, python, jobs=jobs, at=at)
                if kind == "cpan" and jobs > 1:
                    cpan_together([one.name for one in mine], jobs, folder)
                if others:
                    execute([*quicker(kind, jobs, folder), *line], part)
                part.seek(0)
                said = part.read()
            failed = look(mine, KINDS[kind])
            of_posit = [one for one in mine if kind == "cran" and one.name in at_posit]
            for one in of_posit:
                if (
                    one.error
                ):  # a library of the system that it was linked with, and the load says it
                    with turn:
                        make(loading(one, python))
                        look([one], "")
                one.origin = "" if one.error else posit.NAME
            if failed := [one for one in failed if one.error]:
                with turn:
                    repaired(kind, failed)
            if whole := [one for one in mine if one.lacks and one not in failed]:
                with turn:
                    completed(kind, whole, said.decode(errors="replace"))
            if kind == "cran":
                # R is ready long before CPAN, so its examples run meanwhile. What they ask for
                # that is only suggested is not built: it took 30 s from everyone, 166 s without it
                for one in mine:
                    if not one.error and not one.lacks:
                        tries(one)
            return said

        def tries(one: Wanted) -> None:
            one.tried = "" if one.lacks else use(one.kind, one.name)
            one.manual = "" if one.tried else learn(one.kind, one.name)
            one.usage = [] if one.lacks else show(one.kind, one.name)
            if one.kind == "gem" and not one.lacks:
                one.calls = owes(one.name)

        def with_all_parts(one: Wanted) -> None:
            """Brings what the other modules of it want and nothing declares."""
            brought: list[str] = []
            for _ in range(3):  # what comes can show the next one
                wants, choices = lack(one.name)
                wants = [name for name in wants if name not in brought][:MAX_PARTS_WANT]
                if not wants:
                    break
                named = {name: provider(f"perl:{name}", distro) for name in wants}
                here = install(named.values())
                if rest := [name for name in wants if named[name] not in here]:
                    say(progress, f"from CPAN, for {one}: {' '.join(rest)}")
                    make(building("cpan", rest))
                brought += wants
            else:
                wants, choices = lack(one.name)
            left = [name for name in brought if name in wants]
            came = [name for name in brought if name not in wants]
            said = []
            if came:
                said.append(f"wants {' '.join(came)} and does not declare it: it is here now")
            if left:
                said.append(f"wants {' '.join(left)}, that could not be installed")
            if choices:
                every = ", ".join(f"{part} with {name}" for name, part in choices.items())
                said.append(
                    f"has parts for what is not here, `pkgpls get cpan:` brings it: {every}"
                )
            one.calls = "; it ".join(said)

        def these_first(ones: Sequence[Wanted]) -> Future[bytes]:
            """What takes the longest to compile has its packages installed first, and compiles
            while those of the others are. gpt-6.3-astra did so alone, with R."""
            kinds = list(dict.fromkeys(one.kind for one in ones))
            tools = {f"bin:{_PROGRAMS[kind]}" for kind in kinds}
            packages = ahead(ones, tools)
            lacking = [name for name in tools if not where(name.partition(":")[2])]
            install([*packages, *(provider(name, distro) for name in lacking)])
            say(progress, f"compiling while the rest is installed: {' '.join(map(str, ones))}")

            def build_them() -> bytes:
                def of(kind: str) -> bytes:
                    return compiled(kind, [one for one in ones if one.kind == kind])

                with (
                    got.timed("builds beside the rest"),
                    ThreadPoolExecutor(len(kinds)) as builders,
                ):
                    return b"".join(builders.map(of, kinds))

            pool = ThreadPoolExecutor(1)
            building_them = pool.submit(build_them)
            pool.shutdown(wait=False)
            return building_them

        def together(ones: Sequence[Wanted], most: int) -> None:
            """The languages do not wait for each other: R, Perl and Ruby compile at the same time,
            first as they are."""

            def one_language(kind: str) -> bytes:
                return compiled(kind, [one for one in ones if one.kind == kind])

            say(progress, f"{most} builds at the same time: {' '.join(map(str, ones))}")
            with ThreadPoolExecutor(most) as pool:
                for said in pool.map(one_language, dict.fromkeys(one.kind for one in ones)):
                    log.write(said)

        def deeper(names: Sequence[str]) -> tuple[set[tuple[str, str]], set[str]]:
            """The modules of the distribution that these bring, at any depth: DBI was compiled for
            Punk::OAuth2, that brings Punk, that brings DBIx::Loop, that brings it. And those that
            have to be built, one of each distribution."""
            offered: set[tuple[str, str]] = set()
            built: set[str] = set()

            def not_offered(asked: Mapping[str, str]) -> set[str]:
                absent = not_here(asked)
                offered.update(("cpan", name) for name in asked if name not in absent)
                return absent

            if names:
                with got.timed("reading what CPAN's bring"):
                    built.update(tree(names, lacks=not_offered))
            return offered, built - set(names)

        def they_call(read: Mapping[tuple[str, str], Source], rest: Sequence[Wanted]) -> set[str]:
            """What the packages of R call and only suggest, if the distribution has it ready."""
            by = {
                ready_name(Wanted("cran", other), distro): one
                for one in rest
                if one.kind == "cran" and not newest and is_of_system("cran")
                for other in read.get((one.kind, one.name), Source()).uses
            }
            few = set(
                light(sorted({c.package for c in look_up(sorted(by)) if c.verdict == OFFICIAL}))
            )
            for package in few:
                got.unasked.add(package)
                got.why[package] = f"{by[package]} calls it, and only suggests it"
            return few

        def ahead(rest: Sequence[Wanted], needs: set[str]) -> set[str]:
            """The packages that their sources ask for, and what the distribution has of what they
            depend on. What their installers are goes to `needs`."""
            for one in rest:
                needs.update(_INSTALLERS[one.kind])
                if one.kind == "gem":  # mini_portile2 changes the library that it builds with it
                    needs.add("bin:patch")
                if one.kind == "cpan":  # each of them has a Makefile, also one without C
                    needs.add("bin:make")
            sources = sources_of([(one.kind, one.name) for one in rest])
            brought = {b for source in sources.values() for b in source.brings if is_named(b)}
            built: set[str] = set()
            if not newest and is_of_system("cpan"):
                offered, built = deeper([one.name for one in rest if one.kind == "cpan"])
                brought |= offered
            brought -= set(sources)
            names = {}
            if not newest:
                names = {b: ready_name(Wanted(*b), distro) for b in brought if is_of_system(b[0])}
            asked = sorted({name for name in names.values() if name})
            checks = look_up(asked)
            there = {c.package for c in checks if c.verdict == OFFICIAL}
            # What R brings itself is compiled too. Of the others only the first level is known
            more = [b for b in brought if b[0] == "cran" and names.get(b) not in there]
            # Fetch, that Punk::OAuth2 brings, wants the headers of OpenSSL: it was built twice
            more += [("cpan", name) for name in sorted(built)]
            sources |= sources_of(more[:MAX_READ])
            # What a module of CPAN brings can be C where the module is not
            if any(b[0] == "cpan" and names.get(b) not in there for b in brought):
                needs.update(_COMPILERS)
            packages = {name for name in names.values() if name in there}
            packages |= they_call(sources, rest)
            got.why |= {name: f"{b[0]}:{b[1]}" for b, name in names.items() if name in there}
            for (kind, name), source in sources.items():
                if source.declares and kind == "cran" and name in at_posit:
                    # It is compiled: it loads with its libraries, and builds with no tool
                    libraries = [one for one in source.declares if one.startswith("-l")]
                    source = replace(source, declares=libraries)
                if source.unread:
                    log.write(f"# {kind}:{name} was not read, {source.unread}\n".encode())
                for package in packages_for(kind, name, source, distro):
                    packages.add(package)
                    said_by = [*source.declares, *source.asks]
                    words = [w for w in said_by if provider(w, distro) == package]
                    said = f"{words[0]}, in " if words else ""
                    got.why.setdefault(package, f"{said}the source of {kind}:{name}")
                if kind == "cran" and name in at_posit:
                    continue
                if not source.ready and (COMPILED in source.asks or kind == "gem"):
                    needs.update(_COMPILERS)
                    needs.update(_COMPILERS_OF.get(kind, ()))
                    if kind == "cran":
                        packages |= {HEADERS_OF_R.get(distro.name, "")}
            return packages

        looked_at: set[str] = set()

        def with_their_data() -> None:
            """What the libraries of the projects recommend and is only data. Of the projects, for
            a compiler and its like have libraries that nobody asked about."""
            theirs = [
                p
                for p in dict.fromkeys(got.installed)
                if (p in offers or p in got.why) and p not in looked_at
            ]
            looked_at.update(theirs)
            if not theirs:
                return
            with got.timed("looking for data that is not here"):
                data = lacking_data(theirs)
                few = light(data)
            for package in install(few) & set(few):
                got.unasked.add(package)
                got.why[package] = f"data that {data.pop(package)} recommends"
                looked_at.add(package)
            got.data |= data

        def look_up(names: Sequence[str]) -> list[Check]:
            """What the package manager says of them. Its index is brought once: a name that is
            not there after that is not there."""
            nonlocal fresh
            checks: list[Check] = []
            for i in range(0, len(names), AT_ONCE):
                part = names[i : i + AT_ONCE]
                with got.timed("asking the package manager"):
                    checks += checked(part, distro, check, None if fresh else execute, log)
                fresh = fresh or any(c.verdict != OFFICIAL for c in checks)
            return checks

        say(progress, as_called(WAIT))
        left = look([one for one in wanted if where(_PROGRAMS[one.kind])], "already here")
        left += [one for one in wanted if one not in left and not one.origin]
        if of_source := [one for one in left if one.kind != "pypi"]:
            reader = ThreadPoolExecutor(1)
            reading = reader.submit(read_ahead, of_source)
            reader.shutdown(wait=False)
        ready = (
            {}
            if newest
            else {
                str(one): name
                for one in left
                if is_of_system(one.kind) and (name := ready_name(one, distro))
            }
        )
        # What the others are compiled with comes in the same transaction: each one takes seconds
        of_r = [one for one in left if one.kind == "cran"]
        repository = "" if no_posit or not is_of_system("cran") else posit.repository(distro)
        r = provider(f"bin:{_PROGRAMS['cran']}", distro) if of_r and repository else None
        offered = look_up(sorted({*ready.values(), *([r] if r else [])}))
        version_of_r = next((c.installed or c.version for c in offered if c.package == r), "")
        offers = {c.package for c in offered if c.verdict == OFFICIAL and c.package != r}
        rest = [one for one in left if ready.get(str(one)) not in offers]
        rest = [one for one in rest if one.kind != "pypi" or python]
        needs = {f"bin:{_PROGRAMS[one.kind]}" for one in left if not where(_PROGRAMS[one.kind])}
        for_users = is_of_system("cran") and any(
            one.kind == "cran" and one.name in COMPILE_FOR_THEIR_USER for one in left
        )
        if for_users:
            needs.update((*_COMPILERS, *_COMPILERS_OF["cran"]))
        bundles: list[kept.Bundle] = []
        for kind in dict.fromkeys(one.kind for one in rest):
            named = [one.name for one in rest if one.kind == kind]
            if not cache or newest or not is_of_system(kind):
                continue
            if bundle := kept.find(cache, distro, kind, named):
                bundles.append(bundle)
        of_bundles = {bundle.kind for bundle in bundles}
        rest = [one for one in rest if one.kind not in of_bundles]
        packed = {package for bundle in bundles for package in bundle.packages}
        of_r = [one for one in of_r if one in rest]
        others = [one for one in left if one.kind != "cran"]
        versions: dict[str, str] = {}
        if of_r and version_of_r:
            for source in sources_of([(one.kind, one.name) for one in of_r]).values():
                versions |= source.versions
            with got.timed("asking Posit"):
                at_posit |= compiled_by_posit(repository, versions, version_of_r)
        slow = [one for one in of_r if {one.name, *versions} - at_posit]
        beside = None
        several = (wide or min(languages_at_once(), room())) > 1
        first = of_r if slow and others else []
        # R brings 50 s of packages, and what CPAN has to compile waited for them: set 17 took 87 s
        # and not 93 so, in six runs of each
        of_cpan = [one.name for one in rest if one.kind == "cpan"]
        waits_for_r = f"bin:{_PROGRAMS['cran']}" in needs
        if several and waits_for_r and of_cpan:
            first = [one for one in rest if one.kind in ("cpan", "gem")]
        if several and first:
            beside = these_first(first)
            rest = [one for one in rest if one not in first]
        with turn:
            before = ahead(rest, needs) if rest else set()
            if for_users:
                before.add(HEADERS_OF_R.get(distro.name, ""))
            lacking = (name for name in needs if not where(name.partition(":")[2]))
            tools = (provider(name, distro) for name in lacking)
            entered = install([*offers, *packed, *before, *tools])
            with_their_data()
        for bundle in bundles:
            day = time.strftime("%Y-%m-%d", time.localtime(bundle.made))
            ones = [one for one in left if one.kind == bundle.kind and one.name in bundle.names]
            if kept.unpack(bundle):
                look(ones, f"{KINDS[bundle.kind]}, compiled here on {day}")
        here = [one for one in left if ready.get(str(one)) in entered]
        for one in look(here, f"{distro.id}, ready"):
            # A package of the distribution can forget what it needs, and the load says it
            make(loading(one, python))
            look([one], f"{distro.id}, ready")
        left = [one for one in left if one.error or not one.origin]
        left = [one for one in left if not beside or one not in first]
        if not python:
            for one in left:
                if one.kind == "pypi":
                    one.error = (
                        f"{distro.id} does not have it ready. For PyPI's, give the Python of a"
                        " virtual environment: pkgpls get --python /venv/bin/python ..."
                    )
            left = [one for one in left if one.kind != "pypi"]
        kinds = [kind for kind in KINDS if any(one.kind == kind for one in left)]
        most = min(wide or languages_at_once(), len(kinds))
        with got.timed("builds, with what they brought"):
            if most > 1 or (left and (beside or at_posit or (wide or room()) > 1)):
                together(left, most)
            else:
                for kind in kinds:
                    with turn:
                        repaired(kind, [one for one in left if one.kind == kind])
            if beside:
                log.write(beside.result())
        if cache:
            ones = [
                one for one in wanted if one.origin.partition(", an older")[0] in KINDS.values()
            ]
            keep_all(cache, ones)
        with got.timed("loading every module"):
            for one in wanted:
                if one.kind == "cpan" and not one.error:
                    with_all_parts(one)
        with got.timed("trying them"), ThreadPoolExecutor(TRIES_AT_ONCE) as pool:
            list(pool.map(tries, [one for one in wanted if not one.error and not one.tried]))
            # Five models installed DBD::SQLite by hand, to run the tests that skip without it
            again = []
            for one in wanted:
                if one.error or not (one.kind == "gem" or (one.kind == "cpan" and one.tried)):
                    continue
                named_by = {}
                for name in skips(one.name):
                    of_gem = one.kind == "gem"  # ruby-rspec
                    package = (
                        ready_name(Wanted("gem", name), distro)
                        if of_gem
                        else provider(name if name.startswith("bin:") else f"perl:{name}", distro)
                    )
                    if package:
                        named_by[package] = name.removeprefix("bin:")
                few = light(named_by)
                for package in install(few) & set(few) & set(got.installed):
                    got.unasked.add(package)
                    got.why.setdefault(package, f"{named_by[package]}, for tests of {one}")
                    again += [one] * (one not in again)
            list(pool.map(tries, again))
        with_their_data()  # of what came after the first look
        for package in dict.fromkeys(got.installed):
            log.write(f"# {package}: {got.why.get(package, 'asked for, or a tool')}\n".encode())
        spent = ", ".join(f"{stage} {seconds:.0f} s" for stage, seconds in got.stages.items())
        whole = time.monotonic() - start
        held = [f"{what} {waits()[what] - before:.0f} s" for what, before in waited.items()]
        if held:  # one get took 381 s, and nothing said what the machine was doing
            log.write(f"\n# programs of this machine waited for: {', '.join(held)}\n".encode())
        if not any(one.error for one in wanted):
            log.write(b"# every one loads: an error above is of a try that was repaired\n")
        log.write(f"# {spent}; all of it {whole:.0f} s\n".encode())
    got.seconds = time.monotonic() - start
    return got


def quicker(kind: str, most: int, folder: str) -> list[str]:
    """What a build of many files begins with. R has most of the work, and with one file after
    another it left three processors of four with nothing to do."""
    if most < 2:
        return []
    said = [f"MAKEFLAGS=-j{most}{_WITHOUT_DEBUG.get(kind, '')}"] if kind != "pypi" else []
    if "CMAKE_BUILD_PARALLEL_LEVEL" not in os.environ:  # what builds with CMake does not read them
        said.append(f"CMAKE_BUILD_PARALLEL_LEVEL={most}")
    own = "R_MAKEVARS_USER" in os.environ or (Path.home() / ".R/Makevars").exists()
    if kind == "cran" and not own:
        flags = Path(folder, "Makevars")
        flags.write_text(_NO_DEBUG)
        said.append(f"R_MAKEVARS_USER={flags}")
    return ["env", *said]


# Debian's Perl compiles with -g too, and Ruby with -ggdb3. PERLTYPE is empty, and comes after the
# flags that a module chooses for itself, which stay as they are; so does what a gem adds to CFLAGS
_WITHOUT_DEBUG = {"cpan": " -- PERLTYPE=-g0", "gem": " -- debugflags=-g0"}
# What comes last of what the compiler is given, and no Makefile.PL or extconf.rb sets
_LAST_FLAGS = {"cpan": "PERLTYPE", "gem": "ARCH_FLAG"}
MAX_OLDER_C = 3  # a build can stop at its first file, and the next has another kind of error
# R of Debian compiles with -g, and that is a third of the time and the memory of a file of C++
_NO_DEBUG = "".join(
    f"{flags} += -g0\n"
    for flags in ("CFLAGS", "CXXFLAGS", *(f"CXX{year}FLAGS" for year in (11, 14, 17, 20, 23)))
)


def room() -> int:
    """How many files of C++ this machine takes at the same time."""
    return max(1, min(os.cpu_count() or 1, files_in_memory()))


def files_in_memory() -> int:
    return free() // MEMORY_OF_A_FILE


def languages_at_once() -> int:
    """A project of R, Perl or Ruby is mostly C, one file after another, and takes much less memory
    than one of Python or Rust can. One that is stopped for lack of it is built again, alone."""
    return max(1, min(os.cpu_count() or 1, free() // MEMORY_OF_A_LANGUAGE))


def of_one(one: Wanted, said: str) -> str:
    """The part of the output that is of this project, where R says which one it is."""
    name = re.escape(one.name)
    part = re.search(rf"^\* installing \*source\* package .{name}. .*?^\* DONE", said, re.M | re.S)
    return part[0] if part else said


def building(
    kind: str,
    names: Sequence[str],
    python: str = "",
    *,
    again: bool = False,
    jobs: int = 1,
    at: str = CRAN,
) -> list[str]:
    if kind == "cran":
        # Its packages, and the files of each, then share so many places between them
        many = f", Ncpus = {jobs}" if jobs > 1 else ""
        listed = ", ".join(f'"{name}"' for name in names)
        says = "" if at == CRAN else posit.SAYS_WHAT_IT_IS
        return ["Rscript", "-e", says + _R_GETS.format(listed, at, many)]
    if kind == "cpan":
        # Its tests can take longer than all the rest, and that it loads is seen afterwards
        root = [] if os.geteuid() == 0 else ["--sudo"]
        return ["cpanm", "--notest", *["--reinstall"] * again, *root, *names]
    if kind == "gem":
        return ["gem", "install", "--no-document", *names]
    return [python, "-m", "pip", "install", *names]


def waits(pressure: Path = Path("/proc/pressure")) -> dict[str, float]:
    """The seconds, since the machine began, in which some program of it waited for each."""
    said = {}
    for what, file in (("processors", "cpu"), ("disk", "io"), ("memory", "memory")):
        with contextlib.suppress(OSError):
            if found := re.search(r"^some .*total=(\d+)", (pressure / file).read_text(), re.M):
                said[what] = int(found[1]) / 1_000_000
    return said


def own_version(kind: str) -> str:
    """Of the R, the Perl or the Ruby that is used here."""
    try:
        done = subprocess.run(  # noqa: S603  # fixed words
            _SAYS_VERSION[kind], capture_output=True, text=True, timeout=MAX_LOAD
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if re.fullmatch(r"[\d.]+", done.stdout.strip()) else ""


def failed_alone(said: str) -> list[str]:
    """The packages that R could not build for a reason of their own, in the order it tried."""
    found = re.findall(r"^ERROR: [a-z ]+ failed for package .([\w.]+).$", said, re.M)
    return list(dict.fromkeys(found))


def waits_for_another(name: str, said: str) -> bool:
    """Whether R did not try to build this one, for what it depends on is not there."""
    return bool(
        re.search(
            rf"^ERROR: dependenc.* not available for package .{re.escape(name)}.$", said, re.M
        )
    )


def building_older(one: Wanted, release: Older, at: str = CRAN) -> list[str]:
    if one.kind == "gem":
        return ["gem", "install", "--no-document", one.name, "-v", release.version]
    if one.kind == "cpan":
        return building("cpan", [release.address])
    # From an address R does not bring what it depends on
    needs = ", ".join(f'"{name}"' for name in release.brings)
    first = _R_GETS.format("", at, "").partition("install.packages")[0]
    says = "" if at == CRAN else posit.SAYS_WHAT_IT_IS
    others = (
        f"n <- setdiff(c({needs}), rownames(installed.packages()));"
        f' if (length(n)) install.packages(n, repos="{at}"); '
    )
    own = f'install.packages("{release.address}", repos=NULL, type="source")'
    return ["Rscript", "-e", says + first + (others if needs else "") + own]


def told(got: Got) -> list[str]:
    """One line for each, and what the ones that failed say."""
    wide = max(len(str(one)) for one in got.wanted)
    lines = [
        f"{one!s:{wide}}  "
        + ("does not load" if one.error else f"loads, {one.version or 'no version'}, {one.origin}")
        + (f"; {one.tried}" if one.tried else "")
        + (f"; not tried, how to use it: {one.manual}" if one.manual else "")
        for one in got.wanted
    ]
    right = sum(not one.error for one in got.wanted)
    count = f"all {right}" if right == len(got.wanted) else f"{right} of {len(got.wanted)}"
    lines.append(f"{count} loaded just now, {got.seconds:.0f} s, log {got.log}")
    # Haiku 5.5 tried again, in 24 commands, what the lines above say that ran
    ran = [
        str(one)
        for one in got.wanted
        if one.tried and not (one.error or one.lacks or re.search(_NO_PROOF, one.tried))
    ]
    left = [
        str(one)
        for one in got.wanted
        if not one.error and (one.manual or re.search(WAITS, one.tried))
    ]
    if ran and left:
        lines.append(
            f"{' '.join(ran)} did their own work just now, as said above."
            f" Only {' '.join(left)} {'is' if len(left) == 1 else 'are'} left to try"
        )
    elif ran and len(ran) == len(got.wanted):
        lines.append("each of them did its own work just now, as said above: none is left to try")
    for one in got.wanted:
        if one.usage:
            lines += [f"{one}, from its own manual:", *(f"  | {line}" for line in one.usage)]
    lines += [
        f"{one} {says}"
        for one in got.wanted
        if not one.error and (says := of_server(one.name, was_tried=bool(one.tried)))
    ]
    lines += [
        f"{one} {says}"
        for one in got.wanted
        if not one.error
        and (not one.tried or (one.kind == "cpan" and without_screen(one.name)))
        and (says := of_screen(one.kind, one.name, one.usage))
    ]
    lines += [f"{one} {one.calls}" for one in got.wanted if one.calls and not one.error]
    lines += [f"{one} is incomplete, it says: {one.lacks}" for one in got.wanted if one.lacks]
    if got.installed:
        lines.append(f"installed: {' '.join(dict.fromkeys(got.installed))}")
    lines += [f"  {package}: {got.why[package]}" for package in sorted(got.unasked)]
    lines += [
        f"not installed: {package}, data that {library} recommends, and nothing here asked for it"
        for package, library in got.data.items()
    ]
    for one in got.wanted:
        if one.error:
            said = one.error.expandtabs(1).splitlines()
            lines += ["", f"{one} says:", *(f"  {line}" for line in said[-4:])]
    for report in got.reports:
        lines += ["", f"The build, log {report.log}:", *tail(report), *report.advice]
    for check in got.refused:
        lines.append(f"not installed, {check.verdict}: {check.package} {check.detail}")
    return lines
