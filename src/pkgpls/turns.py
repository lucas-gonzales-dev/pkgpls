"""One `pkgpls run --install` at a time, and the second one tells what the first is doing.

An agent whose tool gave up waiting starts the same command again. Two of them build everything
twice, with half of the memory each, and two package managers wait for each other. So the second
follows the first: it shows what was said so far, and ends with the same report and code.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import stat
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO, Any

INSIDE = "PKGPLS_RUNNING"  # a command of a run can be another run, and it must not wait for itself
LOOK = 1.0  # seconds between two looks at the one that is running
MAX_SAID = 1024 * 1024
GIVEN = 120.0  # seconds in which a report that one `pkgpls wait` gave is not given to another
# What an agent reads first. Told only not to look at the log, one read our source to know why
WAIT = (
    "this can take minutes, and its report is printed here at the end. If your tool comes back"
    " before that, run `pkgpls wait`: it ends when this ends, with the same report"
)


def in_turn(words: Sequence[str], work: Callable[[], int]) -> int:
    place = None if os.environ.get(INSIDE) else _place()
    if not place:
        return work()
    mine = [str(Path.cwd()), *words]
    with _opened(place / "lock") as lock:
        if not _taken(lock):
            code = _follow(lock, place, mine)
            if code is not None:
                return code
        state: dict[str, Any] = {"command": mine, "pid": os.getpid(), "since": time.time()}
        with _opened(place / "said") as said, _opened(place / "report") as report:
            said.truncate(0)
            report.truncate(0)
            _write(place, state)
            out, err = sys.stdout, sys.stderr
            os.environ[INSIDE] = "1"
            try:
                with (
                    contextlib.redirect_stdout(_Both(out, said, report)),
                    contextlib.redirect_stderr(_Both(err, said)),
                ):
                    state["code"] = work()
            finally:
                del os.environ[INSIDE]
        _write(place, state)
        return int(state["code"])


class _Both:
    """What goes to the user, kept for who asks for the same."""

    def __init__(self, shown: IO[str], *kept: IO[str]) -> None:
        self.shown, self.kept = shown, kept

    def write(self, text: str) -> int:
        for kept in self.kept:
            with contextlib.suppress(OSError):  # a full disk
                kept.write(text)
                kept.flush()
        return self.shown.write(text)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.shown, name)


def _place() -> Path | None:
    """A folder of this user alone: others can write beside it, and its name is known."""
    place = Path(tempfile.gettempdir(), f"pkgpls-{os.getuid()}")
    try:
        place.mkdir(mode=0o700, exist_ok=True)
        found = place.lstat()
    except OSError:
        return None
    safe = stat.S_ISDIR(found.st_mode) and found.st_uid == os.getuid() and not found.st_mode & 0o077
    return place if safe else None


def _opened(path: Path) -> IO[str]:
    return path.open("a+", encoding="utf-8", errors="replace")


def _taken(lock: IO[str]) -> bool:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _write(place: Path, state: dict[str, Any]) -> None:
    new = place / f"state.{os.getpid()}"
    with contextlib.suppress(OSError):
        new.write_text(json.dumps(state))
        new.replace(place / "state")


def _state(place: Path) -> dict[str, Any]:
    try:
        state = json.loads((place / "state").read_text())
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _follow(lock: IO[str], place: Path, mine: list[str]) -> int | None:
    """Wait for the one that runs. Its code if it did what is asked here, None if it did not."""
    state = _state(place)
    same = state.get("command") == mine
    minutes = (time.time() - state.get("since", time.time())) / 60
    then = "this is what it says" if same else "waiting for it to end"
    print(
        f"pkgpls: another pkgpls run ({state.get('pid', '?')}) is at work"
        f"{' on the same command' if same else ''} for {minutes:.0f} min, {then}:",
        file=sys.stderr,
        flush=True,
    )
    at = 0
    while True:
        done = _taken(lock)
        if same:
            at = _show(place / "said", at)
        if done:
            break
        time.sleep(LOOK)
    ended = _state(place)
    code = ended.get("code")
    # Stopped before its end, or it is a later one that ended: then this one does it
    return code if same and ended.get("since") == state.get("since") else None


def wait() -> int:
    """The report of the one that runs, when it ends, or of the last one. Without its progress:
    who waits reads it all at once, and an agent pays for each line."""
    place = _place()
    if not place or not (place / "state").exists():
        print("pkgpls: none is at work, and none was before", file=sys.stderr)
        return 2
    with _opened(place / "lock") as lock:
        while not _taken(lock):
            time.sleep(LOOK)
        state = _state(place)
        # gpt-6-luna asked three times at once, and paid for four copies at each step that followed
        ago = time.time() - float(state.get("given", 0))
        if "code" in state and 0 <= ago < GIVEN:
            print(
                f"pkgpls: it ended with code {state['code']}, and another `pkgpls wait` gave its"
                f" report {ago:.0f} s ago. If you do not have it: cat {place / 'report'}"
            )
        else:
            _show(place / "report", 0)
            _write(place, {**state, "given": time.time()})
    if "code" not in state:
        print("pkgpls: it was stopped before its end: run it again", file=sys.stderr)
        return 1
    return int(state["code"])


def at_work() -> tuple[int, float] | None:
    """Which one is running now, and since when."""
    place = _place()
    if not place or not (place / "lock").exists():
        return None
    with _opened(place / "lock") as lock:
        if _taken(lock):
            return None
    state = _state(place)
    return int(state.get("pid", 0)), float(state.get("since", time.time()))


def leave_out(failed: Sequence[str], brought: Sequence[str]) -> None:
    """Kept after a `get`: what it could not bring, for the hook not to offer the same again."""
    place = _place()
    if not place:
        return
    names = (left_out() | set(failed)) - set(brought)
    with contextlib.suppress(OSError):
        (place / "left").write_text(json.dumps(sorted(names)))


def left_out() -> set[str]:
    place = _place()
    try:
        names = json.loads((place / "left").read_text()) if place else []
    except (OSError, ValueError):
        return set()
    return {name for name in names if isinstance(name, str)} if isinstance(names, list) else set()


def _show(said: Path, at: int) -> int:
    with contextlib.suppress(OSError), said.open("rb") as file:
        file.seek(at)
        text = file.read(MAX_SAID)
        sys.stdout.write(text.decode(errors="replace"))
        sys.stdout.flush()
        return at + len(text)
    return at
