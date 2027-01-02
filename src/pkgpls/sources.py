"""What the source of a project asks the system for, read before anything is built.

A recipe of another distribution can be of a program that only shares the name, and it builds what
is optional. The source itself says which headers it includes, which modules it asks pkg-config or
CMake for and what it links with. Nothing of it is run.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import sys
import tarfile
import urllib.request
import zipfile
import zlib
from collections.abc import Callable, Iterable, Iterator
from datetime import date
from functools import lru_cache
from pathlib import Path, PurePosixPath

PYPI = "https://pypi.org/pypi/"
FILES = "https://files.pythonhosted.org/"
MAX_SOURCE = 20 * 1024 * 1024
TIMEOUT = 20  # seconds
MAX_RELEASES = 12  # that are read, to find one that is not too new for a library

NO_CONFIGURE = "configure.ac"  # its source has this and not the script that it becomes
MAX_FILE = 2 * 1024 * 1024
MAX_FILES = 20_000
_CODE = {
    ".xs",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".pyx",
    ".pxd",
    ".pxi",
    ".i",
}
_BUILD = {"setup.py", "meson.build", "CMakeLists.txt", "setup.cfg", "pyproject.toml", "build.py"}
_BUILD.add("Cargo.lock")
# What says it for the packages of R, Ruby and Perl
_OF_OTHERS = {"Makevars", "Makevars.in", "configure", "configure.ac", "extconf.rb"}
_OF_OTHERS |= {"Makefile.PL", "Build.PL"}
_ASKED_BY_RUBY = re.compile(
    r"\b(?:have|find)_library\(?\s*['\"]([\w+.-]{1,40})['\"]"
    r"|\b(?:pkg_config|PKGConfig\.\w+)\(?\s*['\"]([\w+.-]{1,40})"
)
# rroonga: package_name = "groonga", and then PKGConfig.have_package(package_name, ...). Without it
# there the build downloads groonga and compiles it
_ASKED_BY_VARIABLE = re.compile(r"\bPKGConfig\.have_package\(?\s*([a-z_]\w{0,40})\b")
# Net::LibAsyncNS: `$build->use_pkgconfig( "libasyncns", ...`. Without it there the build compiles a
# copy, and twelve distributions of CPAN that do that, in 26 s and not 3
_ASKED_BY_PERL = re.compile(
    r"(?:->\s*use_pkgconfig|\bPkgConfig->\w+)\s*\(\s*['\"]([A-Za-z][\w+.-]{0,59})(?:['\"]|\s*[<>=])"
)
# Net::Libwebsockets: my $PKG = 'libwebsockets'; and then ExtUtils::PkgConfig->exists($PKG)
_ASKED_BY_SCALAR = re.compile(r"\bPkgConfig->\w+\(\s*\$([A-Za-z_]\w{0,40})\b")
# The alienfile of Alien::sqlite: plugin 'PkgConfig' => ( pkg_name => 'sqlite3', ...), and then
# plugin 'Probe::CommandLine' => ( command => 'sqlite3', ...). Without both of them there it
# downloads SQLite and compiles it, for 100 s
_OF_ALIEN = re.compile(
    r"\bplugin\s*\(?\s*['\"]PkgConfig['\"]\s*(?:=>|,)\s*\(?\s*(?:pkg_name\s*=>\s*)?"
    r"(\[[^\]]{1,200}\]|['\"][\w+.-]{1,60}['\"])"
)
_RUN_BY_ALIEN = re.compile(
    r"\bplugin\s*\(?\s*['\"]Probe::CommandLine['\"]\s*(?:=>|,)\s*\(?\s*command\s*=>\s*"
    r"['\"]([\w+.-]{1,40})['\"]"
)
# Alien::cmake3: my $old_cmake = which 'cmake'; in its probe. Without it there it downloads CMake,
# and for that it builds Net::SSLeay and IO::Socket::SSL first
_LOOKED_FOR_BY_ALIEN = re.compile(r"\bwhich\s*\(?\s*['\"]([\w+.-]{1,40})['\"]")
# X11::Xlib: check_lib_or_exit( lib => 'X11', header => [...] ), with Devel::CheckLib
_LIB_BY_PERL = re.compile(r"\blibs?\s*=>\s*(\[[^\]]{1,200}\]|['\"][\w+.-]{1,40}['\"])")
_LINKED_BY_OTHERS = re.compile(
    r"(?<![\w-])-l([A-Za-z][\w+.-]{0,39})|\bAC_(?:CHECK_LIB|SEARCH_LIBS)\(\[?\s*([\w+.-]{1,40})"
)
_ASKED_BY_AUTOCONF = re.compile(r"\bPKG_CHECK_MODULES\(\[?\s*\w+\]?\s*,\s*\[?\s*([\w+.-]{1,60})")
# A configure written by hand: "${PKG_CONFIG}" --cflags grpc++ protobuf
_ASKED_BY_HAND = re.compile(
    r"\bPKG_CONFIG\b[}\"')]{0,3}((?:\s+--[\w-]+)*\s+--(?:cflags|libs|exists|modversion)\b[^\n;|&)`<>]{1,200})"
)
# RDieHarder asks for gsl-config and for nothing else of GSL. In a script that Autoconf made, the
# name comes after "set dummy". pkg-config is not one of a library, and curl-config is in a package
# of Debian that is not the one of -lcurl, and they conflict
_CONFIG_PROGRAM = re.compile(
    r"(?:\bAC_(?:PATH|CHECK)_(?:PROGS?|TOOL)\(\s*\[?\w+\]?\s*,\s*\[?|\bset dummy )"
    r"(?!curl-|\S*pkg-?config)([a-z][\w.+-]{0,40}-config)\b"
)
_OF_PKG_CONFIG = re.compile(r"[A-Za-z][\w+.-]{0,59}")
# rbsecp256k1 builds a library of its own, and the recipe of that is beside its extconf.rb
_RUNS_AUTOTOOLS = re.compile(r"(?<![\w-])(?:autogen\.sh|autoreconf)(?![\w-])")
TOGETHER = "together:"  # modules of one question: without one of them the others are not used
# Not what an install compiles
_ASIDE = re.compile(
    r"(?:^|/)(?:tests?|testing|docs?|examples?|samples?|benchmarks?|demos?|tutorials?|contrib)/",
    re.I,
)
_INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*[<"]([\w./+-]{1,120})[>"]', re.M)
_EXTERN = re.compile(r'\bextern[ \t]+from[ \t]+["\']<?([\w./+-]{1,120}\.h\w*)>?["\']')
_WORD = r"[\w.+-]{1,60}"
_MODULE = re.compile(
    rf"\bdependency\(\s*['\"]({_WORD})['\"]"
    rf"|pkg-config[^\n]{{0,80}}?\s--(?:cflags|libs|exists)[^\n\w]{{1,8}}({_WORD})"
    rf"|pkgconfig\.\w+\(\s*['\"]({_WORD})['\"]"
    rf"|pkg_(?:check|search)_module[s]?\(\s*\w+\s+(?:(?:REQUIRED|QUIET|IMPORTED_TARGET)\s+)*({_WORD})"
)
# PyQt's own way to build: it runs qmake, which each distribution names in its way
_PYQT_BUILD = re.compile(r"^\s*requires\s*=.*\bPyQt-builder\b", re.M | re.I)
QMAKE = "qmake:"  # and the version of Qt
_CMAKE = re.compile(rf"^\s*find_package\s*\(\s*({_WORD})", re.M | re.I)
_LIBRARIES = re.compile(
    r"\blibraries\b\s*(?:=|\+=|:|\.extend\(|\.append\()\s*[\[(]?([^\])\n]{1,300})"
)
_LINK = re.compile(r"['\"]-l([\w+.-]{1,40})['\"]")
_CRATE = re.compile(r'^name = "([\w-]{1,60})"', re.M)
# Programs that a build runs and that a failure does not always name: CMake only says that there is
# "no such file or directory"
_PROGRAM = re.compile(
    r"(?<![\w./-])(autoreconf|autoconf|automake|libtoolize|aclocal|bison|flex|swig|nasm|yasm|gperf"
    r"|gfortran|protoc|makeinfo|xxd|patch|git|m4)(?![\w/=.-])"
)
# The same, called by the project's own setup.py: the build stops without them
RUNS = "runs:"
TAKES_SYSTEM = "takes:--use-system-libraries"  # an option of a gem, instead of a copy of its own
_CALL = r"(?:\bwhich|\b(?:run|call|check_call|check_output|Popen|system))\(\s*[\[(]?\s*f?['\"]"
_FIRST = r"\[\s*['\"](?=\w+['\"],\s*(?:['\"]-|[a-z_]))"  # and options, or a variable
_RUNS = re.compile(rf"(?:{_CALL}|{_FIRST})(cmake|msgfmt)(?=['\" ])")
# With as many files to compile, to begin a build again takes minutes, whatever builds it
MANY_FILES = "many-files"
_MANY = 8
_ONE_BY_ONE = (".c", ".cc", ".cpp", ".cxx", ".C", ".pyx")
COMPILED = "compiled"  # its setup.py has modules to compile, and can go on without them
_EXTENSION = re.compile(r"\bExtension\(")
# Its setup.py calls another build system for each module, mostly in one folder for all of them: two
# at the same time write over each other there (spt3g)
ONE_BY_ONE = "one-by-one"
_CALLS_BUILD = re.compile(r"\bCMake(?:Build|Extension)\b|['\"](?:cmake|ninja|make)['\"]")
_REQUIRES = re.compile(r"requires\w*['\"]?\s*[=:]\s*\[([^\]]*)\]")  # pip brings these as wheels
# What CMake is asked for and pip brings for the build: the files are in the wheel, where CMake
# does not look by itself. Seen with deepmd-gnn: it asks for torch and says find_package(Torch)
IN_WHEEL = "cmake-in-wheel:"
WITH_TORCH = "with-torch"  # it asks for PyTorch, to be built or to run
_TORCH = re.compile(r"['\"]torch\s*(?:[<>=!~;\[][^'\"]*)?['\"]")
REQUIREMENT = re.compile(r"\w[\w.-]*(?:\[[\w,. -]+\])?\s*(?:\(?[<>=!~][^;@/]*)?(?:;[^@/]*)?")
_UNREADABLE = (OSError, EOFError, ValueError, tarfile.TarError, zipfile.BadZipFile, zlib.error)
_REQUIRED = re.compile(r"['\"]([\w.-]{1,60})")
_QUOTED = re.compile(r"['\"]([\w+.-]{1,40})['\"]")


def source_of(project: str, version: str = "") -> bytes:
    """The source archive on PyPI that pip would build, or nothing: it is only to know more."""
    wanted = f"{project}/{version}" if version else project
    try:
        found = json.loads(fetched(f"{PYPI}{wanted}/json"))
        for file in found["urls"]:
            if file["packagetype"] == "sdist" and file["size"] <= MAX_SOURCE:
                data = fetched(file["url"]) if file["url"].startswith(FILES) else b""
                if hashlib.sha256(data).hexdigest() == file["digests"]["sha256"]:
                    return data
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return b""


def released(project: str, version: str = "") -> str:
    """The day that PyPI got this source, as 2025-12-04, or nothing if it does not say."""
    wanted = f"{project}/{version}" if version else project
    try:
        for file in json.loads(fetched(f"{PYPI}{wanted}/json"))["urls"]:
            if file["packagetype"] == "sdist":
                return str(date.fromisoformat(file["upload_time"][:10]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return ""


_REPOSITORY = re.compile(r"https?://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?")
TAGS = "https://codeload.github.com/{}/{}/tar.gz/refs/tags/{}"


def tag_with(project: str, version: str, files: Iterable[str]) -> tuple[str, str, str]:
    """Of a source that PyPI has without one of its own files: that file, the version, and what pip
    can take in its place, the same release in the repository that the project names."""
    try:
        info = json.loads(fetched(f"{PYPI}{project}{f'/{version}' if version else ''}/json"))[
            "info"
        ]
        version = info["version"]
        there = _paths(source_of(project, version))
        lacking = [file for file in files if there and not _has(there, file)]
        links = [*(info["project_urls"] or {}).values(), info["home_page"] or ""]
        found = [match for link in links if (match := _REPOSITORY.fullmatch(link))]
        for tag in (version, f"v{version}") if lacking and found else ():
            with contextlib.suppress(OSError):  # no such tag
                tagged = _paths(fetched(TAGS.format(found[0][1], found[0][2], tag)))
                folder = _project_in(tagged)
                for file in lacking:
                    if folder is not None and _has(tagged, file):
                        at = f"git+https://github.com/{found[0][1]}/{found[0][2]}@{tag}"
                        return file, version, at + (f"#subdirectory={folder}" if folder else "")
    except (*_UNREADABLE, KeyError, TypeError, AttributeError):
        pass
    return "", "", ""


def _project_in(paths: set[str]) -> str | None:
    """The folder of a repository that pip can build, "" for the whole, or None if it is not
    certain: cryptoauthlib is C, with its Python project in python/."""
    folders = {
        path.rpartition("/")[0]
        for path in paths
        if path.rpartition("/")[2] in ("setup.py", "pyproject.toml")
    }
    if "" in folders:
        return ""
    only = folders.pop() if len(folders) == 1 else ""
    return only if re.fullmatch(r"[\w./-]+", only) else None


def _paths(archive: bytes) -> set[str]:
    """Each file, without the folder that all are in."""
    return {name.partition("/")[2] for name, _ in _members(archive)} if archive else set()


def _has(paths: set[str], file: str) -> bool:
    """Whether this file or folder is there. A build names it from the folder it is in."""
    return any(f"/{file}/" in f"/{path}/" for path in paths)


def unpacked(archive: bytes, folder: Path) -> Path | None:
    """The source in this folder, or nothing if this Python cannot unpack it with care."""
    if not archive or not hasattr(tarfile, "data_filter"):
        return None
    try:
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            files.extractall(folder.parent / "archive", filter="data")
        only = list((folder.parent / "archive").iterdir())
        return only[0].rename(folder) if len(only) == 1 and only[0].is_dir() else None
    except _UNREADABLE:
        return None


def releases_of(project: str) -> list[str]:
    """The versions of a project that PyPI has with their source."""
    try:
        found = json.loads(fetched(f"{PYPI}{project}/json"))["releases"]
        return [v for v, files in found.items() if any(f["packagetype"] == "sdist" for f in files)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def release_without(project: str, word: str) -> str:
    """The newest release whose source does not use this name, if the last one does: a library that
    is too old for the last can be the one that this other was written for."""

    def numbers(version: str) -> list[int]:
        return [int(number) for number in version.split(".")]

    plain = [r for r in releases_of(project) if re.fullmatch(r"\d+(\.\d+)*", r)]
    whole = re.compile(rb"(?<!\w)" + re.escape(word.encode()) + rb"(?!\w)")
    for place, version in enumerate(sorted(plain, key=numbers, reverse=True)[:MAX_RELEASES]):
        archive = source_of(project, version)
        try:
            uses = any(
                whole.search(read())
                for name, read in _members(archive)
                if PurePosixPath(name).suffix in _CODE | {".py", ".rs"}
            )
        except (OSError, EOFError, ValueError, tarfile.TarError, zipfile.BadZipFile, zlib.error):
            return ""
        if not uses:
            return version if place else ""  # not a name of this project, if not in the last
    return ""


def declared_by(archive: bytes) -> list[str]:
    """What the pyproject.toml of this source says that its build needs."""
    if sys.version_info < (3, 11):
        return []
    import tomllib

    found: list[str] = []
    try:
        for name, read in _members(archive):
            if PurePosixPath(name).parts[1:] == ("pyproject.toml",):
                found = tomllib.loads(read().decode())["build-system"]["requires"]
                break
    except (*_UNREADABLE, KeyError, TypeError):
        return []
    # Names and versions only: not an address, nor an option for pip
    return [one for one in found if isinstance(one, str) and REQUIREMENT.fullmatch(one.strip())]


def fetched(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=TIMEOUT) as reply:  # noqa: S310 the two above, https
        data: bytes = reply.read(MAX_SOURCE + 1)
    return data


@lru_cache(4 * 80)
def _kept(url: str) -> bytes:
    return fetched(url)


def once(url: str) -> bytes:
    """What MetaCPAN says of a module is asked two and three times in a `get`, a second for each:
    for its source, for what it brings, and for what is left of that after an install."""
    return _kept(url) if url.startswith("https://fastapi.metacpan.org/") else fetched(url)


OLD_CYTHON = "c-of-cython-0"  # it comes with C that an old Cython wrote, and with its .pyx
_BY_CYTHON_0 = "/* Generated by Cython 0."


_CALLS_R = re.compile(r"^[^#\n]*?\b([A-Za-z][\w.]*):::?[\w.]", re.M)


def calls_of_r(archive: bytes) -> set[str]:
    """The packages that its own functions call by name: jqr prints with jsonlite::prettify."""
    found: set[str] = set()
    try:
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            for member in files:
                path = PurePosixPath(member.name)
                if (
                    path.parts[1:2] == ("R",)
                    and path.suffix.lower() == ".r"
                    and (
                        member.isfile()
                        and member.size < MAX_FILE
                        and (it := files.extractfile(member))
                    )
                ):
                    found.update(_CALLS_R.findall(it.read().decode(errors="replace")))
    except (OSError, EOFError, ValueError, tarfile.TarError, zlib.error):
        return set()
    return found


_SYSTEM_ASKED = re.compile(r"^SystemRequirements:(.*(?:\n[ \t].*)*)", re.M)
_NOT_ALWAYS = re.compile(
    r"\b(?:optional\w*|suggest\w*|recommend\w*|vignettes?|tests?|if|for|without|or cargo)\b", re.I
)
# libglpk-dev (deb), protobuf-compiler: a name that only a package of Debian has
_OF_DEB = re.compile(r"(?<![\w./+-])([a-z0-9][a-z0-9+.-]*(?:-dev|-compiler))(?![\w/+-])")
# "Cargo (Rust's package manager), rustc >= 1.80" is of 100 packages and more
_PROGRAM_ALONE = re.compile(
    r"\s*(cmake|cargo|rustc|protoc|pkg-config|autoconf|automake)(?=\s*(?:$|\(|[<>=]))", re.I
)
_CALLED = {"rustc": "cargo"}
_LIBRARY_ALONE = re.compile(r"\s*lib([a-z][\w+-]*)\s*(?:\([<>= \d.]+\)\s*)?")


def asked_of_system(description: str) -> list[str]:
    """What the DESCRIPTION of a package of R says that it needs, where it leaves no doubt. That of
    otelsdk says protobuf-compiler, that nothing else in it names before its build stops."""
    found = _SYSTEM_ASKED.search(description)
    names: dict[str, None] = {}
    for item in re.split(r"[,;](?![^()]*\))", " ".join(found[1].split())) if found else []:
        if _NOT_ALWAYS.search(item):
            continue
        names |= {f"package:{name}": None for name in _OF_DEB.findall(item)}
        if program := _PROGRAM_ALONE.match(item):
            names[f"bin:{_CALLED.get(program[1].lower(), program[1].lower())}"] = None
        library = _LIBRARY_ALONE.fullmatch(item)
        if library and not library[1].endswith(("-dev", "-devel")):
            names[f"-l{library[1]}"] = None
    return list(names)


def description_of(archive: bytes) -> str:
    try:
        for name, read in _members(archive):
            if PurePosixPath(name).parts[1:] == ("DESCRIPTION",):
                return read().decode(errors="replace")
    except _UNREADABLE:
        pass
    return ""


def asked_by_alien(archive: bytes) -> list[str]:
    """The library and the programs that an Alien takes from the system, if all are there."""
    names: dict[str, None] = {}
    try:
        for name, read in _members(archive):
            if PurePosixPath(name).parts[1:] == ("alienfile",):
                text = read().decode(errors="replace")
                for words in _OF_ALIEN.findall(text):
                    found = re.findall(r"['\"]([A-Za-z][\w+.-]{0,59})['\"]", words)
                    names |= {f"pc:{module}": None for module in found}
                programs = _RUN_BY_ALIEN.findall(text)
                programs += _LOOKED_FOR_BY_ALIEN.findall(re.split(r"^share\b", text, flags=re.M)[0])
                names |= {f"bin:{program}": None for program in programs}
    except _UNREADABLE:
        pass
    return list(names)


def names_of_source(archive: bytes) -> list[str]:
    """zlib.h, pc:libpq, cmake:OpenSSL, -lpq: in the words survey.provider takes; and crate:x."""
    try:
        texts, there = _read(archive)
    except (OSError, EOFError, ValueError, tarfile.TarError, zipfile.BadZipFile, zlib.error):
        return []
    ends = {"/".join(path.parts[-n:]) for path in there for n in (1, 2, 3, 4)}
    files = set(there)
    names: dict[str, None] = {}
    runs: set[str] = set()
    brought = ""
    for path, text in texts:
        if path.name == "Cargo.lock":
            names |= {f"crate:{name}": None for name in _CRATE.findall(text)}
        elif path.name in _BUILD or path.suffix in (".cmake", ".py"):
            for match in _MODULE.finditer(text):
                names[f"pc:{next(filter(None, match.groups()))}"] = None
            if path.name == "CMakeLists.txt" or path.suffix == ".cmake":
                names |= {f"cmake:{name}": None for name in _CMAKE.findall(text)}
            names |= {f"bin:{name}": None for name in _PROGRAM.findall(text)}
            if path.name in ("pyproject.toml", "setup.py") and _TORCH.search(text):
                names[WITH_TORCH] = None
            brought += " ".join(_REQUIRES.findall(text))
            if path.suffix == ".py":
                runs.update(_RUNS.findall(text))
                if path.name == "setup.py" and len(path.parts) == 2:
                    if _EXTENSION.search(text):
                        names[COMPILED] = None
                    if "build_ext" in text and _CALLS_BUILD.search(text):
                        names[ONE_BY_ONE] = None
            if path.name == "pyproject.toml" and _PYQT_BUILD.search(text):
                names[f"{QMAKE}{6 if re.search('PyQt6', text, re.I) else 5}"] = None
            for words in _LIBRARIES.findall(text):
                names |= {f"-l{name}": None for name in _QUOTED.findall(words)}
            names |= {f"-l{name}": None for name in _LINK.findall(text)}
        elif path.name in _OF_OTHERS:
            names |= {f"-l{a or b}": None for a, b in _LINKED_BY_OTHERS.findall(text)}
            names |= {f"pc:{name}": None for name in _ASKED_BY_AUTOCONF.findall(text)}
            names |= {f"pc:{next(filter(None, m.groups()))}": None for m in _MODULE.finditer(text)}
            names |= {f"bin:{name}": None for name in _CONFIG_PROGRAM.findall(text)}
            for question in _ASKED_BY_HAND.findall(text):
                words = [word.strip("\\\"'") for word in question.split()]
                modules = [word for word in words if _OF_PKG_CONFIG.fullmatch(word)]
                names |= {f"pc:{module}": None for module in modules}
                if len(modules) > 1:
                    names[TOGETHER + " ".join(modules)] = None
            for library, module in _ASKED_BY_RUBY.findall(text):
                names[f"-l{library}" if library else f"pc:{module}"] = None
            names |= {f"pc:{name}": None for name in _ASKED_BY_PERL.findall(text)}
            for variable in dict.fromkeys(_ASKED_BY_SCALAR.findall(text)):
                value = (
                    rf"^\s*(?:my|our)\s+\${variable}\s*=\s*['\"]([A-Za-z][\w+.-]{{0,59}})['\"]\s*;"
                )
                names |= {f"pc:{module}": None for module in re.findall(value, text, re.M)}
            if "CheckLib" in text:
                for words in _LIB_BY_PERL.findall(text):
                    found = re.findall(r"['\"]([A-Za-z][\w+.-]{0,39})['\"]", words)
                    names |= {f"-l{name}": None for name in found}
            for variable in dict.fromkeys(_ASKED_BY_VARIABLE.findall(text)):
                value = rf"^\s*{variable}\s*=\s*['\"]([\w+.-]{{1,40}})['\"]\s*$"
                names |= {f"pc:{module}": None for module in re.findall(value, text, re.M)}
            if not path.name.startswith("configure"):  # it speaks of all that Autoconf knows
                names |= {f"bin:{name}": None for name in _PROGRAM.findall(text)}
        if path.suffix == ".rb" and _RUNS_AUTOTOOLS.search(text):
            names["bin:autoreconf"] = None
        # The gem libdeflate names CMake only so, and its build stopped at the first try
        # It can also be linked with the library of the system, and then runs no CMake
        if path.suffix == ".rb" and "--use-system-libraries" in text:
            names[TAKES_SYSTEM] = None
        elif path.suffix == ".rb" and "MiniPortileCMake.new" in text:
            runs.add("cmake")
        if text.startswith(_BY_CYTHON_0) and path.with_suffix(".pyx") in files:
            names[OLD_CYTHON] = None
        if path.suffix in _CODE:
            for header in _INCLUDE.findall(text) + _EXTERN.findall(text):
                if header.lstrip("./") not in ends:
                    names[header] = None
    code = [p for p in there if p.suffix in _ONE_BY_ONE]
    code = [p for p in code if not _ASIDE.search("/".join(p.parts[1:]))]
    if len(code) >= _MANY:
        names[MANY_FILES] = None
    names |= {f"{RUNS}{name}": None for name in sorted(runs) if name not in brought}
    wheels = {name.lower() for name in _REQUIRED.findall(brought)}
    asked = [name.partition(":")[2].lower() for name in names if name.startswith("cmake:")]
    names |= {f"{IN_WHEEL}{name}": None for name in asked if name in wheels}
    if "bin:autoreconf" in names:  # which runs these two
        names |= {"bin:automake": None, "bin:libtoolize": None}
        # Without the configure that it makes, the build cannot do without it
        makes = {path.parent for path in there if path.name in ("configure.ac", "configure.in")}
        if makes - {path.parent for path in there if path.name == "configure"}:
            names[NO_CONFIGURE] = None
    return list(names)


def _read(archive: bytes) -> tuple[list[tuple[PurePosixPath, str]], list[PurePosixPath]]:
    """The texts worth reading, and the path of every file."""
    texts, there = [], []
    for name, read in _members(archive):
        path = PurePosixPath(name)
        there.append(path)
        inside = "/".join(path.parts[1:])
        wanted = path.suffix in _CODE or path.name in _BUILD | _OF_OTHERS
        wanted = wanted or path.suffix == ".cmake"
        wanted = wanted or (path.suffix == ".py" and "setup" in path.name.lower())
        wanted = wanted or (path.suffix == ".rb" and "ext" in path.parts)
        if wanted and not _ASIDE.search(inside):
            texts.append((path, read().decode(errors="replace")))
    return texts, there


def _members(archive: bytes) -> Iterator[tuple[str, Callable[[], bytes]]]:
    """Each file and how to read it. Nothing is written to the disk."""
    if archive.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(archive)) as opened:
            for item in opened.infolist()[:MAX_FILES]:
                if not item.is_dir():
                    with opened.open(item) as entry:
                        yield item.filename, lambda entry=entry: entry.read(MAX_FILE)  # type: ignore[misc]
        return
    with tarfile.open(fileobj=io.BytesIO(archive)) as packed:
        for count, member in enumerate(packed):
            if count >= MAX_FILES:
                return
            if member.isfile() and (file := packed.extractfile(member)):
                yield member.name, lambda file=file: file.read(MAX_FILE)  # type: ignore[misc]
