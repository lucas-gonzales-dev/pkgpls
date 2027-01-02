"""The data that a library is there for, and that nothing installs: Text::Hunspell loads without a
dictionary and does no work without one. Four models of six found that out alone, after `get`."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable, Sequence

_FIELDS = ("Package", "db:Status-Abbrev", "Section", "Depends", "Recommends", "Provides")
_FORMAT = "\\t".join(f"${{{name}}}" for name in _FIELDS) + "\\n"
_INSTALLED = ["dpkg-query", "-W", f"-f={_FORMAT}"]
_SHOW = ["apt-cache", "show", "--no-all-versions"]
MAX_WAIT = 20  # seconds
SMALL = 2_000_000  # bytes to download. A dictionary of hunspell has 280 thousand
# What nobody asked for must not begin to run on a system: redis-server and nginx do as they come
_STARTS = re.compile(
    r"^(?:Pre-)?Depends:.*\b(?:init-system-helpers|adduser|lsb-base|systemd)\b"
    r"|^Section: (?:\S+/)?(?:net|httpd|database|mail|news|comm|web)$",
    re.M,
)


def _said(command: Sequence[str]) -> str:
    try:
        done = subprocess.run(  # noqa: S603  # no shell, and names of the package manager
            command, capture_output=True, text=True, errors="replace", timeout=MAX_WAIT
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def _names(field: str) -> list[list[str]]:
    """`a (>= 1) | b, c:any` is one of a and b, and c."""
    return [
        [name for one in group.split("|") if (name := re.sub(r"[\s(:].*", "", one.strip()))]
        for group in field.split(",")
        if group.strip()
    ]


def left_out(
    packages: Iterable[str], ask: Callable[[Sequence[str]], str] = _said
) -> dict[str, str]:
    """What the libraries of these recommend and is not here, with the library that wants it: what
    is the same for every processor, so data and no program, and what must be of the very version of
    the library, so a part of it. URPM has librpm10 read rpmrc, which is in rpm-common. Only Debian
    and its like say it so."""
    here: dict[str, list[str]] = {}
    given: set[str] = set()
    for line in ask(_INSTALLED).splitlines():
        package, *fields = line.split("\t")
        if len(fields) == len(_FIELDS) - 1 and fields[0].startswith("ii"):
            here[package] = fields[1:]
            given |= {package, *(name for group in _names(fields[4]) for name in group)}
    wanted: dict[str, str] = {}
    parts: set[str] = set()
    for package in packages:
        if package not in here:
            continue
        for library in (name for group in _names(here[package][1]) for name in group):
            section, _, recommends, _ = here.get(library, ["", "", "", ""])
            if section.rpartition("/")[2] != "libs":
                continue
            for group in _names(recommends):
                if group and not given & set(group):
                    wanted.setdefault(group[0], library)
            parts |= set(re.findall(r"([a-z0-9][a-z0-9.+-]*)(?::\w+)? \(= ", recommends))
    if not wanted:
        return {}
    data = set()
    for record in ask([*_SHOW, *wanted]).split("\n\n"):
        name = re.search(r"^Package: (\S+)$", record, re.M)
        if name and (name[1] in parts or re.search(r"^Architecture: all$", record, re.M)):
            data.add(name[1])
    return {name: library for name, library in wanted.items() if name in data}


def small(packages: Iterable[str], ask: Callable[[Sequence[str]], str] = _said) -> list[str]:
    """Those of them that cost next to nothing, and that begin nothing on the system. Every model
    installed the dictionary by hand."""
    names = sorted(packages)
    found = []
    for record in ask([*_SHOW, *names]).split("\n\n") if names else ():
        name = re.search(r"^Package: (\S+)$", record, re.M)
        size = re.search(r"^Size: (\d+)$", record, re.M)
        if not (name and size) or _STARTS.search(record):
            continue
        if name[1] in names and int(size[1]) <= SMALL:
            found.append(name[1])
    return found
