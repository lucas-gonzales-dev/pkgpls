"""An older release, of a package of CRAN, CPAN or rubygems.org whose newest does not get in.

When the newest wants a newer R, Perl or Ruby than this system has, it is the last one that does
not. When it does not compile, it is the last one of the series before it, for the releases of one
series mostly want the same of the system's libraries. In CPAN, whose versions have no series, it
is the release before. That is a guess: it is tried once, and said.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import tarfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from http.client import HTTPException
from urllib.parse import quote

from .sources import MAX_SOURCE, fetched
from .upstream import CRAN

_METACPAN = "https://fastapi.metacpan.org/v1/"
_CPAN = "https://cpan.metacpan.org/authors/id/"
MAX_READ = 8  # sources of CRAN, one for each release, to know which R it wants
_R_FIELD = re.compile(r"^(Depends|Imports|LinkingTo): (.*(?:\n[ \t].*)*)", re.M)
_NAME = re.compile(r"(?:^|,)\s*([A-Za-z][\w.]*)")
_VERSION = r"[0-9][0-9A-Za-z.-]*"


@dataclass
class Older:
    version: str
    instead_of: str  # the newest
    why: str
    address: str = ""
    brings: list[str] = field(default_factory=list)


def older(kind: str, name: str, here: str, get: Callable[[str], bytes] = fetched) -> Older | None:
    """One to try in the place of the newest, for the R, the Perl or the Ruby of this version."""
    try:
        if kind == "cran":
            return _of_cran(name, here, get)
        if kind == "cpan":
            return _of_cpan(name, here, get)
        if kind == "gem":
            return _of_gem(name, here, get)
    except (OSError, EOFError, HTTPException, ValueError, KeyError, TypeError, tarfile.TarError):
        pass
    return None


def numbers(version: str) -> list[int]:
    return [int(part) for part in re.findall(r"\d+", version)]


def _up_to(near: re.Match[str]) -> str:
    """`~> 4.1` of a gem is from 4.1 to before 5, and `~> 4.1.2` to before 4.2."""
    first = numbers(near[1])[:-1] or numbers(near[1])
    return f">= {near[1]}, < {'.'.join(map(str, [*first[:-1], first[-1] + 1]))}"


def allows(asked: str, here: str) -> bool:
    """Whether `>= 3.1, < 5.dev` takes this version. What is not understood does."""
    asked = re.sub(r"~>\s*([\d.]+)", _up_to, asked)
    ours = numbers(here)
    for sign, wanted in re.findall(r"(>=|<=|<|>)\s*([\d.]+)", asked):
        size = max(len(ours), len(numbers(wanted)))
        mine, its = (n + [0] * (size - len(n)) for n in (ours, numbers(wanted)))
        if not {">=": mine >= its, "<=": mine <= its, "<": mine < its, ">": mine > its}[sign]:
            return False
    return True


def _before(newest: str, versions: Sequence[str]) -> list[str]:
    """The older ones, the last of the series before it first."""
    past = sorted({v for v in versions if numbers(v) < numbers(newest)}, key=numbers, reverse=True)
    # sorted() is stable
    return sorted(past, key=lambda version: _series(version) == _series(newest))


def _series(version: str) -> list[int]:
    """2.3 of 2.3.1-1, and 5 of the 5-6 of rjags, whose 5-5 wants the same JAGS 5."""
    return numbers(version.rpartition("-")[0] or version)[:2]


def _of_gem(name: str, here: str, get: Callable[[str], bytes]) -> Older | None:
    releases = {
        one["number"]: str(one.get("ruby_version") or "")
        for one in json.loads(get(f"https://rubygems.org/api/v1/versions/{name}.json"))
        if one["platform"] == "ruby" and not one["prerelease"]
    }
    newest = max(releases, key=numbers)
    if not allows(releases[newest], here):
        fit = [v for v, asks in releases.items() if allows(asks, here)]
        return Older(max(fit, key=numbers), newest, f"{newest} wants Ruby {releases[newest]}")
    for version in _before(newest, list(releases)):
        if allows(releases[version], here):
            return Older(version, newest, f"{newest} does not build here")
    return None


def gems_of_its_time(
    name: str, built: Mapping[str, str], here: str, get: Callable[[str], bytes] = fetched
) -> list[tuple[str, str]]:
    """What there was of the gems that this one was built with, on the day that it was released.
    taglib-simple takes any rice, and its C++ is of the rice of January 2025."""
    try:
        about = json.loads(get(f"https://rubygems.org/api/v1/gems/{name}.json"))
        asked = {one["name"]: one["requirements"] for one in about["dependencies"]["runtime"]}
        day = str(about["version_created_at"])
        found = []
        for other in [other for other in built if other in asked]:
            past = [
                one["number"]
                for one in json.loads(get(f"https://rubygems.org/api/v1/versions/{other}.json"))
                if one["platform"] == "ruby"
                and not one["prerelease"]
                and re.fullmatch(r"[\d.]+", one["number"])
                and str(one["created_at"]) <= day
                and allows(str(one.get("ruby_version") or ""), here)
                and allows(asked[other], one["number"])
            ]
            last = max(past, key=numbers, default="")
            if last and numbers(last) < numbers(built[other]):
                found.append((other, last))
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return []
    return found


def perl_numbers(version: str) -> list[int]:
    """5.036001 is 5.36.1, and v5.36 is 5.36.0."""
    whole, _, rest = version.partition(".")
    if version.startswith("v") or "." in rest:
        found = numbers(version)
    else:
        rest = rest.replace("_", "").ljust(6, "0")
        found = [*numbers(whole), int(rest[:3]), int(rest[3:6])]
    return [*found, 0, 0][:3]


def _of_cpan(name: str, here: str, get: Callable[[str], bytes]) -> Older | None:
    where = json.loads(get(f"{_METACPAN}download_url/{name}"))["distribution"]
    asked = quote(f'distribution:"{where}" AND maturity:released')
    fields = "version,status,download_url,dependency"
    said = get(f"{_METACPAN}release/_search?q={asked}&size=50&sort=date:desc&_source={fields}")
    releases = [one["_source"] for one in json.loads(said)["hits"]["hits"]]
    # What its author took away is not in the mirrors
    releases = [one for one in releases if one["status"] in ("latest", "cpan")]
    wants = [_perl_of(one["dependency"]) for one in releases]
    fits = [perl_numbers(asked) <= perl_numbers(here) for asked in wants]
    newest = releases[0]["version"]
    why = f"{newest} " + ("does not build here" if fits[0] else f"wants Perl {wants[0]}")
    for one, fit in list(zip(releases, fits, strict=True))[1:]:
        if fit and one["version"] != newest and one["download_url"].startswith(_CPAN):
            return Older(one["version"], newest, why, one["download_url"])
    return None


def _perl_of(dependencies: Sequence[dict[str, str]]) -> str:
    asked = [
        found[0]
        for one in dependencies
        if one["module"] == "perl" and one["relationship"] == "requires"
        if (found := re.search(r"v?\d[\d._]*", str(one["version"])))
    ]
    return max(asked, key=perl_numbers, default="0")


def _of_cran(name: str, here: str, get: Callable[[str], bytes]) -> Older | None:
    listed = get(f"{CRAN}/src/contrib/Archive/{name}/").decode(errors="replace")
    versions = re.findall(rf'href="{re.escape(name)}_({_VERSION})\.tar\.gz"', listed)
    index = gzip.decompress(get(f"{CRAN}/src/contrib/PACKAGES.gz")).decode(errors="replace")
    record = re.search(rf"^Package: {re.escape(name)}\n(?:.+\n?)*", index, re.M)
    said = record[0] if record else ""
    now = re.search(rf"^Version: ({_VERSION})", said, re.M)
    if not now:  # CRAN took it away, and has its releases still
        past = sorted(versions, key=numbers, reverse=True)
        why, newest = "CRAN has only older releases of it", ""
    elif allows(wanted := _r_of(said), here):
        past, newest = _before(now[1], versions), now[1]
        why = f"{newest} does not build here"
    else:
        past, newest = sorted(versions, key=numbers, reverse=True), now[1]
        why = f"{newest} wants R {wanted}"
    for version in past[:MAX_READ]:
        address = f"{CRAN}/src/contrib/Archive/{name}/{name}_{version}.tar.gz"
        about = _description(get(address), name)
        if allows(_r_of(about), here):
            fields = ",".join(names for _, names in _R_FIELD.findall(about))
            brings = _NAME.findall(re.sub(r"\([^)]*\)", "", fields))
            others = list(dict.fromkeys(other for other in brings if other != "R"))
            return Older(version, newest, why, address, others)
    return None


def _r_of(description: str) -> str:
    depends = "".join(names for key, names in _R_FIELD.findall(description) if key == "Depends")
    found = re.search(r"(?:^|[\s,])R\s*\(([^)]*)\)", depends)
    return found[1].strip() if found else ""


def _description(archive: bytes, name: str) -> str:
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        file = files.extractfile(f"{name}/DESCRIPTION")
        return file.read(MAX_SOURCE).decode(errors="replace") if file else ""
