"""What packages of CRAN, CPAN, rubygems.org and PyPI ask the system for, before any is compiled.

Each index says where the source is and what it depends on. The source is read in memory and nothing
of it is run. All of it is only to know more: with no answer, the failures of the build say it.
"""

from __future__ import annotations

import gzip
import io
import json
import platform
import re
import sys
import tarfile
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.client import HTTPException
from typing import TypeVar
from urllib.error import HTTPError

from .distro import Distro
from .needs import named, needs_of
from .runner import forecast_of
from .sources import (
    COMPILED,
    MAX_SOURCE,
    asked_by_alien,
    asked_of_system,
    calls_of_r,
    description_of,
    fetched,
    names_of_source,
)
from .survey import provider

CRAN = "https://cloud.r-project.org"
_GEMS = "https://rubygems.org/"
_METACPAN = "https://fastapi.metacpan.org/v1/"
_CPAN = "https://cpan.metacpan.org/"
_PYPI, _FILES = "https://pypi.org/pypi/", "https://files.pythonhosted.org/"
_R_FIELDS = ("Depends", "Imports", "LinkingTo")
_R_NAME = re.compile(r"(?:^|,)\s*([A-Za-z][\w.]*)")
_WORDS = 8  # sources that are read at the same time

_R_FIELD = re.compile(r"^(\w+): (.*(?:\n[ \t].*)*)", re.M)

Get = Callable[[str], bytes]
T = TypeVar("T")


@dataclass
class Source:
    asks: list[str] = field(default_factory=list)  # as sources.names_of_source says it
    brings: list[tuple[str, str]] = field(default_factory=list)  # (kind, name) that it depends on
    # Packages of R that it calls and only suggests, and that bring nothing that it does not
    uses: list[str] = field(default_factory=list)
    ready: bool = False  # its own index has it compiled
    unread: str = ""  # why nothing is known of it
    versions: dict[str, str] = field(default_factory=dict)  # of CRAN: its own, and what it brings
    declares: list[str] = field(default_factory=list)  # what its author says that it needs


def _unread(why: str) -> Source:
    """It can have to be compiled, and the tools for that cost less than a second build."""
    return Source([COMPILED], unread=why)


_BROKEN = (OSError, EOFError, HTTPException)


def read_all(ones: Sequence[tuple[str, str]], get: Get = fetched) -> dict[tuple[str, str], Source]:
    """Each (kind, name) with what could be known of it."""
    readers = {"cran": _of_cran, "gem": _of_gem, "cpan": _of_cpan, "pypi": _of_pypi}
    shared: dict[str, dict[str, dict[str, str]]] = {}
    if any(kind == "cran" for kind, _ in ones):
        shared["cran"] = _known(lambda: _index_of_cran(get), lambda why: {})

    def read(one: tuple[str, str]) -> Source:
        kind, name = one
        return _known(lambda: readers[kind](name, get, shared.get(kind, {})), _unread)

    with ThreadPoolExecutor(_WORDS) as pool:
        return dict(zip(ones, pool.map(read, ones), strict=True))


def _known(find: Callable[[], T], unknown: Callable[[str], T]) -> T:
    """What it finds. A connection that broke is tried once more: when CRAN's index did not come,
    simStateSpace was built without gfortran, and then again, in 138 s and not 92."""
    why = ""
    for wait in (0.5, 0):
        try:
            return find()
        except _BROKEN as error:
            why = f"{type(error).__name__}: {error}"
            if isinstance(error, HTTPError) and error.code < 500:
                break  # the answer is that it does not have it
            time.sleep(wait)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            return unknown(f"{type(error).__name__}: {error}")
    return unknown(why)


def _index_of_cran(get: Get) -> dict[str, dict[str, str]]:
    text = gzip.decompress(get(f"{CRAN}/src/contrib/PACKAGES.gz")).decode(errors="replace")
    records = (dict(_R_FIELD.findall(record)) for record in text.split("\n\n"))
    return {record["Package"]: record for record in records if "Package" in record}


def _of_cran(name: str, get: Get, index: dict[str, dict[str, str]]) -> Source:
    others = _all_that(name, index)
    source = Source(brings=[("cran", other) for other in others])
    source.versions = {each: index[each]["Version"] for each in (name, *others)}
    if index[name].get("NeedsCompilation") == "yes":
        archive = get(f"{CRAN}/src/contrib/{name}_{index[name]['Version']}.tar.gz")
        source.declares = asked_of_system(description_of(archive))
        source.asks = [*names_of_source(archive), COMPILED]
        suggested = set(_named(index[name].get("Suggests", ""))) & index.keys()
        source.uses = [
            other
            for other in sorted(suggested & calls_of_r(archive) - {name, *others})
            if set(_all_that(other, index)) <= set(others)
        ]
    return source


def _named(field_of_it: str) -> list[str]:
    return _R_NAME.findall(re.sub(r"\([^)]*\)", "", field_of_it))


def _all_that(name: str, index: dict[str, dict[str, str]]) -> list[str]:
    """What it depends on, and what those do. R's own packages are not in the index."""
    found: dict[str, None] = {}
    left = [name]
    while left:
        record = index[left.pop()]
        for key in _R_FIELDS:
            for other in _named(record.get(key, "")):
                if other in index and other not in found and other != name:
                    found[other] = None
                    left.append(other)
    return list(found)


def _of_gem(name: str, get: Get, _: object) -> Source:
    about = json.loads(get(f"{_GEMS}api/v1/gems/{name}.json"))
    needs = [other["name"] for other in about["dependencies"]["runtime"]]
    source = Source(brings=[("gem", other) for other in needs])
    if about["gem_uri"].startswith(_GEMS):
        source.asks = names_of_source(_inside(get(about["gem_uri"])))
    return source


def _inside(gem: bytes) -> bytes:
    """The archive of its files, in a folder as those of the other languages are."""
    with tarfile.open(fileobj=io.BytesIO(gem)) as outer:
        data = outer.extractfile("data.tar.gz")
        inner = gzip.decompress(data.read(MAX_SOURCE)) if data else b""
    made = io.BytesIO()
    with (
        tarfile.open(fileobj=io.BytesIO(inner)) as files,
        tarfile.open(fileobj=made, mode="w") as new,
    ):
        for member in files:
            if member.isfile() and (file := files.extractfile(member)):
                member.name = f"gem/{member.name}"
                new.addfile(member, file)
    return made.getvalue()


def _of_cpan(name: str, get: Get, _: object) -> Source:
    where = json.loads(get(f"{_METACPAN}download_url/{name}"))
    about = json.loads(get(f"{_METACPAN}release/{where['distribution']}"))
    needs = [
        other["module"]
        for other in about.get("release", about)["dependency"]
        if other["relationship"] == "requires"
        and other["phase"] in ("configure", "build", "runtime")
    ]
    source = Source(brings=[("cpan", other) for other in needs if other != "perl"])
    if where["download_url"].startswith(_CPAN):
        archive = get(where["download_url"])
        source.asks, source.declares = names_of_source(archive), asked_by_alien(archive)
        if "perl.h" in source.asks:  # it has C, and Perl can go on without it only at times
            source.asks.append(COMPILED)
    return source


def _of_pypi(name: str, get: Get, _: object) -> Source:
    files = json.loads(get(f"{_PYPI}{name}/json"))["urls"]
    if any(_runs_here(file["filename"]) for file in files):
        return Source(ready=True)
    for file in files:
        if file["packagetype"] == "sdist" and file["url"].startswith(_FILES):
            return Source([*names_of_source(get(file["url"])), COMPILED])
    return Source()


def _runs_here(wheel: str) -> bool:
    """Near enough: a wrong guess costs a few packages, or one more try of the build."""
    if not wheel.endswith(".whl"):
        return False
    _, python, abi, system = wheel.removesuffix(".whl").rsplit("-", 3)
    if system == "any":
        return True
    own = f"cp{sys.version_info[0]}{sys.version_info[1]}"
    return "linux" in system and platform.machine() in system and (own in python or abi == "abi3")


def packages_for(kind: str, name: str, source: Source, distro: Distro) -> set[str]:
    """Those that its source both includes a header of and links with, or that its recipe has and
    the source speaks of: one word alone is often of an optional part, or of another system. What
    its author declares is enough alone."""
    recipe = {} if source.ready else needs_of([named(f"{kind}:{name}")], distro)
    needs = next(iter(recipe.values()), {})
    declared = {package for name in source.declares if (package := provider(name, distro))}
    return declared | (forecast_of(needs, source.asks, distro) if source.asks else set())
