"""What modules of CPAN depend on, so that those that do not wait for each other build together.

cpanm builds one distribution after another: Punk::OAuth2 brings 25, and on four processors they
took seven minutes. This only goes before it. What is not known here, or fails, cpanm does after
it as ever, and what is there already it leaves alone.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from http.client import HTTPException

from .sources import once

_AT = "https://fastapi.metacpan.org/v1/"
_MODULE = re.compile(r"[A-Za-z_]\w*(?:::\w+)*")
_PHASES = ("configure", "build", "runtime")
MOST = 80  # distributions; with more it is not worth the questions
_AT_ONCE = 8
# Which of these are not here, or are older than what is asked for. Nothing of them is run
_LACKS = """use Module::Metadata; use version; my @all = @ARGV;
while (my ($name, $asked) = splice @all, 0, 2) {
  my $here = $name eq "perl" ? undef : Module::Metadata->new_from_module($name);
  my $ok = $name eq "perl" || ($here && eval {
    version->parse($here->version // 0) >= version->parse($asked) });
  print "$name\\n" unless $ok
}"""


def lacking(asked: Mapping[str, str]) -> set[str]:
    words = [word for one in asked.items() for word in one]
    try:
        done = subprocess.run(  # noqa: S603  # a fixed script, with names that passed the check
            ["perl", "-e", _LACKS, *words],  # noqa: S607  # the one that cpanm runs with
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return set(done.stdout.split()) if not done.returncode else set()


def _asks(module: str, get: Callable[[str], bytes]) -> tuple[str, dict[str, str]]:
    """The distribution that it is in, and the modules that this one wants, with their versions."""
    where = json.loads(get(f"{_AT}download_url/{module}"))["distribution"]
    about = json.loads(get(f"{_AT}release/{where}"))
    wanted = {
        other["module"]: re.sub(r"[^\d._v]", "", str(other.get("version") or "")) or "0"
        for other in about.get("release", about)["dependency"]
        if other["relationship"] == "requires"
        and other["phase"] in _PHASES
        and _MODULE.fullmatch(other["module"])
        # Almost each one asks for a perl, and that is the one that runs here. Taken for a module,
        # 20 MB of its source were brought in, to read what they need
        and other["module"] != "perl"
    }
    return str(where), wanted


def graph(
    names: Sequence[str],
    get: Callable[[str], bytes] = once,
    lacks: Callable[[Mapping[str, str]], set[str]] = lacking,
) -> dict[str, set[str]]:
    """One module of each distribution to build, and those of the others that go before it.
    Nothing if any of it is not known."""
    of: dict[str, str] = {}  # module -> its distribution
    first: dict[str, str] = {}  # distribution -> the module that names it here
    wants: dict[str, set[str]] = {}  # distribution -> modules
    left = list(dict.fromkeys(names))
    try:
        with ThreadPoolExecutor(_AT_ONCE) as pool:
            while left:
                asked: dict[str, str] = {}
                answers = pool.map(lambda name: _asks(name, get), left)
                for module, (where, its) in zip(left, answers, strict=True):
                    of[module] = where
                    first.setdefault(where, module)
                    wants.setdefault(where, set(its))
                    asked |= its
                if len(first) > MOST:
                    return {}
                absent = lacks(asked) if asked else set()
                for where in {of[module] for module in left}:
                    wants[where] &= absent | set(of)
                left = sorted(absent - set(of))
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return {}
    return {
        first[where]: {first[of[m]] for m in its if m in of and of[m] != where}
        for where, its in wants.items()
    }


def _holds(needs: Mapping[str, Iterable[str]]) -> dict[str, int]:
    """How many are, one after another, behind each."""
    behind: dict[str, set[str]] = {name: set() for name in needs}
    for name, others in needs.items():
        for other in others:
            behind.setdefault(other, set()).add(name)
    deep = dict.fromkeys(behind, 0)
    for _ in behind:  # in a circle it would not end
        new = {n: max((deep[b] + 1 for b in after), default=0) for n, after in behind.items()}
        if new == deep:
            break
        deep = new
    return deep


def in_order(needs: Mapping[str, Iterable[str]], build: Callable[[str], object], most: int) -> None:
    """Each one as soon as those that it needs are done. In a circle none begins, and cpanm, that
    comes after this, breaks it."""
    left = {name: set(others) for name, others in needs.items()}
    held = _holds(left)
    running: dict[Future[object], str] = {}
    with ThreadPoolExecutor(most) as pool:
        while True:
            # The one that the longest chain waits for goes first
            free = [name for name, others in left.items() if not others]
            for name in sorted(free, key=lambda one: -held[one]):
                del left[name]
                running[pool.submit(build, name)] = name
            if not running:
                return
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for one in done:
                name = running.pop(one)
                for others in left.values():
                    others.discard(name)
