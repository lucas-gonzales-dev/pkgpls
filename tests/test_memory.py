"""The memory that builds take, and what is done just before it ends."""

import os
import shutil
import signal
import subprocess
import sys
import time

import pytest

from pkgpls import memory
from pkgpls.memory import Process, Room

MB = 1024 * 1024
LINUX = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="it reads /proc")


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """8 GB of which 5 are free, 1 GB of free swap, and the groups that are written in it."""
    proc, groups = tmp_path / "proc", tmp_path / "cgroup"
    (proc / "self").mkdir(parents=True)
    groups.mkdir()
    lines = ("MemTotal: 8388608 kB", "MemAvailable: 5242880 kB", "SwapFree: 1048576 kB")
    (proc / "meminfo").write_text("\n".join(lines))
    (proc / "self/cgroup").write_text("0::/\n")
    monkeypatch.setattr(memory, "PROC", proc)
    monkeypatch.setattr(memory, "GROUPS", groups)

    def group(name, limit, used, files, swap="max"):
        folder = groups / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "memory.max").write_text(f"{limit}\n")
        (folder / "memory.current").write_text(f"{used}\n")
        (folder / "memory.stat").write_text(f"anon 7\nfile {files}\nfile_mapped 3\n")
        (folder / "memory.swap.max").write_text(f"{swap}\n")
        (folder / "memory.swap.current").write_text("0\n")

    group.proc = proc
    return group


def test_what_is_free_is_that_of_the_machine_without_a_limit(machine):
    machine("", "max", 4000 * MB, 100 * MB)
    assert memory.free() == 5120 * MB and not memory.is_short()


def test_a_copy_of_a_file_is_free_memory(machine):
    machine("", 3600 * MB, 3500 * MB, 2000 * MB, swap=0)
    assert memory.free() == 2100 * MB and not memory.is_short()


def test_the_stall_that_was_measured_is_short(machine):
    machine("", 3774873600, 3774812160, 62369792, swap=0)
    assert memory.is_short()
    machine("", 3774873600, 3774812160, 62369792)  # and with a GB of swap it is not
    assert not memory.is_short()


def test_the_limit_can_be_of_a_group_above(machine):
    (machine.proc / "self/cgroup").write_text("0::/a.slice/b.scope\n")
    machine("a.slice", 1000 * MB, 990 * MB, 0, swap=0)
    machine("a.slice/b.scope", "max", 5 * MB, 0)
    assert memory.free() == 10 * MB and memory.is_short()


def test_a_small_machine_is_short_with_less(machine):
    machine("", 1000 * MB, 850 * MB, 0, swap=0)
    assert not memory.is_short()


def test_a_system_that_does_not_say_it_is_never_short(monkeypatch, tmp_path):
    monkeypatch.setattr(memory, "PROC", tmp_path)
    monkeypatch.setattr(memory, "GROUPS", tmp_path / "none")
    assert memory.rooms() == [] and memory.free() == 0 and not memory.is_short()


@LINUX
def test_only_what_this_process_started_is_seen():
    before = set(memory.descendants(os.getpid()))
    with subprocess.Popen(["/bin/sh", "-c", "sleep 30 & echo $!; wait"], stdout=-1) as shell:
        sleep = int(shell.stdout.readline())
        mine = memory.descendants(os.getpid())
        assert set(mine) - before == {shell.pid, sleep} and mine[sleep].name == "sleep"
        assert os.getpid() not in mine and 1 not in mine
        os.kill(sleep, signal.SIGKILL)


def test_the_largest_compiler_is_the_one_to_stop(monkeypatch):
    stopped = []
    monkeypatch.setattr(memory.os, "kill", lambda pid, _: stopped.append(pid))
    running = {
        1: Process("ninja", 900 * MB),
        2: Process("cc1plus", 911 * MB),
        3: Process("cc1plus", 850 * MB),
        4: Process("python3", 2000 * MB),
    }
    monkeypatch.setattr(memory, "descendants", lambda root: running)
    assert memory.stop_largest(9) == running[2] and stopped == [2]
    del running[2], running[3]
    running[5] = Process("cc1", 20 * MB)
    assert memory.stop_largest(9) is None and stopped == [2]


@LINUX
@pytest.mark.parametrize("name, stopped", [("cc1plus", True), ("pip", False)])
def test_a_compiler_is_stopped_before_the_memory_ends(monkeypatch, tmp_path, name, stopped):
    program = shutil.copy(shutil.which("sleep"), tmp_path / name)
    monkeypatch.setattr(memory, "MIN_SIZE", 0)
    monkeypatch.setattr(memory, "rooms", lambda swap=False: [Room(10 * MB, 8000 * MB)])
    said = []
    with subprocess.Popen([program, "30"]) as one:
        with memory.watched(said.append, every=0.05):
            until = time.monotonic() + (20 if stopped else 1)
            while one.poll() is None and time.monotonic() < until:
                time.sleep(0.05)
        assert (one.poll() == -signal.SIGKILL) is stopped and len(said) == stopped
        one.kill()


def test_a_moment_without_memory_stops_nothing(monkeypatch):
    looks, stopped = iter([True, False, True, False]), []
    monkeypatch.setattr(memory, "is_short", lambda: next(looks, False))
    monkeypatch.setattr(memory, "stop_largest", stopped.append)
    with memory.watched(print, every=0.01):
        until = time.monotonic() + 20
        while next(looks, None) is not None and time.monotonic() < until:
            time.sleep(0.05)
    assert not stopped


def test_an_error_in_the_build_goes_out_of_the_watch():
    with pytest.raises(ValueError), memory.watched(print):
        raise ValueError


@pytest.fixture
def compilers(monkeypatch):
    """Two compilers, of which one waits for its linker, and what is sent to them."""
    running = {
        1: Process("ninja", 5 * MB),
        2: Process("cc1plus", 900 * MB, 1, 10),
        3: Process("rustc", 500 * MB, 1, 10),
        4: Process("cc", 2 * MB, 3),
        5: Process("ld", 90 * MB, 4),
        6: Process("cc1", 20 * MB, 1),
    }
    sent = []
    monkeypatch.setattr(memory, "descendants", lambda root: running)
    monkeypatch.setattr(memory.os, "kill", lambda pid, what: sent.append((pid, what)))
    return running, sent


def test_a_compiler_waits_with_all_that_it_started_until_there_is_room(compilers):
    _, sent = compilers
    turns = memory.Turns()
    assert turns.look(True, 0) and sent == [(pid, signal.SIGSTOP) for pid in (3, 4, 5)]
    assert not turns.look(True, 1) and len(sent) == 3  # the largest is never made to wait
    assert not turns.look(False, 2) and sent[3:] == [(pid, signal.SIGCONT) for pid in (3, 4, 5)]
    assert not turns.waiting


def test_what_waits_goes_on_when_the_largest_ends(compilers):
    running, sent = compilers
    turns = memory.Turns()
    turns.look(True, 0)
    del running[2]
    turns.look(True, 1)
    assert not turns.waiting and sent[-1] == (5, signal.SIGCONT)


def test_nothing_waits_for_one_that_does_not_work(compilers):
    _, sent = compilers
    turns = memory.Turns()
    for now in (0, 1, 2 + memory.STUCK):
        turns.look(True, now)
    assert not turns.waiting and sent[-1] == (5, signal.SIGCONT)
    assert not turns.look(True, 100 + memory.STUCK) and not turns.waiting


def test_the_pressure_is_the_most_of_the_machine_and_of_the_groups(machine):
    assert memory.pressure() == 0  # a kernel that does not say it
    (machine.proc / "pressure").mkdir()
    said = "some avg10=70.00 avg60=1.00 avg300=1.00 total=9\nfull avg10={} avg60=1.00 total=9\n"
    (machine.proc / "pressure/memory").write_text(said.format("3.50"))
    assert memory.pressure() == 3.5
    machine("", "max", 4000 * MB, 100 * MB)
    (memory.GROUPS / "memory.pressure").write_text(said.format("61.97"))
    assert memory.pressure() == 61.97


def test_one_is_stopped_for_the_pressure_and_the_next_only_after_a_while(monkeypatch):
    """systemd-oomd killed a whole trial at 61.97%, with 34 minutes of builds."""
    stopped = []
    monkeypatch.setattr(memory, "is_short", lambda: False)
    monkeypatch.setattr(memory, "is_tight", lambda: False)
    monkeypatch.setattr(memory, "descendants", lambda root: {})
    monkeypatch.setattr(memory, "pressure", lambda: 45.0)
    one = Process("cc1plus", 900 * MB)
    monkeypatch.setattr(memory, "stop_largest", lambda root: stopped.append(root) or one)
    with memory.watched(lambda said: None, every=0.01):
        time.sleep(0.5)
    assert len(stopped) == 1
    monkeypatch.setattr(memory, "CALM", 0)
    with memory.watched(lambda said: None, every=0.01):
        time.sleep(0.5)
    assert len(stopped) > 2


def test_with_some_pressure_they_only_wait(monkeypatch):
    looks = []
    monkeypatch.setattr(memory, "is_short", lambda: False)
    monkeypatch.setattr(memory, "is_tight", lambda: False)
    monkeypatch.setattr(memory, "pressure", lambda: 25.0)
    monkeypatch.setattr(memory, "stop_largest", lambda root: pytest.fail("it was stopped"))
    monkeypatch.setattr(memory.Turns, "look", lambda self, tight, now: looks.append(tight))
    with memory.watched(print, every=0.01):
        time.sleep(0.2)
    assert looks and all(looks)


def test_builds_beside_each_other_have_one_watch(monkeypatch):
    made = []
    real = memory._watch
    monkeypatch.setattr(memory, "_watch", lambda *of: made.append(of) or real(*of))
    with memory.watched(print):
        with memory.watched(print), memory.watched(print):
            pass
        assert len(made) == 1 and memory._inside == 1
    assert not memory._watches
    with memory.watched(print):  # and the next one begins again
        assert len(made) == 2
