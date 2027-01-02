"""Builds that share their places."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from pkgpls.places import places, shares


@pytest.mark.parametrize(
    ("said", "can"),
    [("GNU Make 4.4.1", True), ("GNU Make 4.3", False), ("GNU Make 5.0", True), ("bmake", False)],
)
def test_only_a_make_that_takes_a_pipe_is_given_one(tmp_path, said, can):
    program = tmp_path / "make"
    program.write_text(f"#!/bin/sh\necho '{said}'\n")
    program.chmod(0o755)
    assert shares(str(program)) is can
    assert shares(str(tmp_path / "none")) is False


def test_no_more_at_a_time_than_there_are_places(tmp_path):
    now, most = [], []
    with places(str(tmp_path), 2, shared=True) as at, ThreadPoolExecutor(4) as pool:
        assert at.flags == f"-j2 --jobserver-auth=fifo:{tmp_path}/places"

        def work(number):
            with at.one():
                now.append(number)
                most.append(len(now))
                time.sleep(0.02)
                now.remove(number)

        list(pool.map(work, range(8)))
        assert max(most) == 2
        # What a make has taken is not there for the others, and all comes back
        pipe = os.open(tmp_path / "places", os.O_RDWR | os.O_NONBLOCK)
        assert os.read(pipe, 9) == b"++"
        with at.one(patience=0.01):  # and what was lost with one that was killed stops nobody
            pass
        os.close(pipe)


def test_without_places_each_build_has_one_file_at_a_time(tmp_path):
    for many, shared in ((4, False), (1, True)):
        with places(str(tmp_path), many, shared=shared) as at:
            assert at is None
    assert not list(Path(tmp_path).iterdir())
