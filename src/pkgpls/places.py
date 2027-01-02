"""Places that several builds share, so that the last one of them has all of them.

Each distribution of CPAN was built with one file at a time, for four are built beside each other.
Gtk2 took 191 s so, and for most of them nothing else was being built. GNU make 4.4 takes its
places from a named pipe with one character for each: whoever reads one may begin a file, and
writes it back at the end. What runs make takes one too, for the file that make begins unasked.
"""

from __future__ import annotations

import contextlib
import os
import re
import select
import subprocess
from collections.abc import Iterator
from pathlib import Path

MAX_WAIT = 120  # seconds. A make that was killed does not give back what it had


def shares(program: str = "make") -> bool:
    """Whether this make takes its places from a named pipe. Before 4.4 it stops at one."""
    try:
        said = subprocess.run(  # noqa: S603  # fixed words
            [program, "--version"], capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    found = re.match(r"GNU Make (\d+)\.(\d+)", said)
    return found is not None and (int(found[1]), int(found[2])) >= (4, 4)


class Places:
    def __init__(self, pipe: Path, many: int) -> None:
        os.mkfifo(pipe)
        self.flags = f"-j{many} --jobserver-auth=fifo:{pipe}"
        self._pipe = os.open(pipe, os.O_RDWR)  # open at both ends, or what is in it is lost
        os.write(self._pipe, b"+" * many)
        os.set_blocking(self._pipe, False)

    @contextlib.contextmanager
    def one(self, patience: float = MAX_WAIT) -> Iterator[None]:
        taken = self._take(patience)
        try:
            yield
        finally:
            if taken:
                os.write(self._pipe, b"+")

    def _take(self, patience: float) -> bool:
        while select.select([self._pipe], [], [], patience)[0]:
            with contextlib.suppress(BlockingIOError):  # another one was faster
                return bool(os.read(self._pipe, 1))
        return False

    def close(self) -> None:
        os.close(self._pipe)


@contextlib.contextmanager
def places(folder: str, many: int, *, shared: bool) -> Iterator[Places | None]:
    """None where each build has to do with one file at a time."""
    if many < 2 or not shared:
        yield None
        return
    these = Places(Path(folder, "places"), many)
    try:
        yield these
    finally:
        these.close()
