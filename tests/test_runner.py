import io
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path
from threading import Event

import pytest

from pkgpls import runner
from pkgpls.distro import find_distro
from pkgpls.survey import provider
from pkgpls.verify import NOT_FOUND, OFFICIAL, THIRD_PARTY, Check

DEBIAN = find_distro("debian:13")
PIP = ["pip", "install", "--no-binary", "psycopg2", "psycopg2"]


@pytest.fixture(autouse=True)
def _memory(monkeypatch):
    """How many builds run at the same time does not depend on what else this machine does."""
    monkeypatch.setattr(runner, "_free", lambda: 64 << 30)


class Machine:
    """A system that lacks packages, and says so one at a time as builds do."""

    def __init__(self, lacks, verdict=OFFICIAL):
        self.lacks, self.verdict, self.calls = dict(lacks), verdict, []
        self.loads = {}
        self.sources = {}

    def execute(self, argv, log):
        self.calls.append(list(argv))
        if "apt-get" in argv:
            self.lacks = {p: e for p, e in self.lacks.items() if p not in argv}
            return 0
        if self.lacks:
            log.write(next(iter(self.lacks.values())).encode() + b"\n")
            log.flush()
            return 1
        return 0

    def check(self, names):
        return [Check(name, self.verdict) for name in names]

    def run(self, command, install=True):
        return runner.run(
            command,
            DEBIAN,
            install=install,
            execute=self.execute,
            check=self.check,
            read=lambda command: self.sources,
            load=lambda python, project: self.loads.pop(project, "") if self.loads else "",
        )

    @property
    def installs(self):
        return [call for call in self.calls if "install" in call and "apt-get" in call]


ZLIB = {"zlib1g-dev": "fatal error: zlib.h: No such file or directory"}
CURL = {"libgsl-dev": "fatal error: gsl/gsl_math.h: No such file or directory"}


@pytest.fixture(autouse=True)
def _root(monkeypatch):
    monkeypatch.setattr(runner, "is_root", lambda: True)
    monkeypatch.setattr(runner, "source_of", lambda name, version: b"")
    monkeypatch.setattr(
        runner, "width_of_machine", lambda: 1
    )  # and two or more where a test is about it
    monkeypatch.setattr(runner, "_ccache", lambda: "")
    monkeypatch.setattr(runner, "_is_here", lambda program: True)
    monkeypatch.setattr(runner.processor, "small_index", lambda command: "")


def test_it_installs_what_each_failure_lacks_until_the_command_works():
    machine = Machine(ZLIB | CURL)
    report = machine.run(["make"])
    assert (report.code, report.rounds) == (0, 3)
    assert report.installed == ["zlib1g-dev", "libgsl-dev"]


def test_without_install_nothing_is_installed():
    machine = Machine(ZLIB)
    report = machine.run(["make"], install=False)
    assert report.code == 1 and report.wanted == ["zlib1g-dev"]
    assert machine.calls == [["make"]]


@pytest.mark.parametrize("verdict", [THIRD_PARTY, NOT_FOUND])
def test_only_the_distributions_own_packages_are_installed(verdict):
    machine = Machine(ZLIB, verdict)
    report = machine.run(["make"])
    assert report.code == 1 and not machine.installs
    assert [check.package for check in report.refused] == ["zlib1g-dev"]


def test_it_stops_when_the_package_does_not_help():
    machine = Machine({"another": ZLIB["zlib1g-dev"]})
    report = machine.run(["make"])
    assert report.code == 1 and report.rounds == 2 and len(machine.installs) == 1


def test_a_failed_install_is_told_and_the_command_still_gets_its_try(monkeypatch):
    machine = Machine({"none": "assertion failed"})
    monkeypatch.setattr(runner, "install_line", lambda *_: 100)
    report = machine.run(PIP)
    assert (report.code, report.rounds) == (1, 1)
    assert "package manager failed" in report.stopped and not report.installed


def test_a_failure_that_lacks_nothing_is_not_repeated():
    machine = Machine({"none": "assertion failed: 1 == 2"})
    assert machine.run(["make"]).rounds == 1


def test_pip_from_source_gets_its_packages_before_the_first_try():
    machine = Machine({"libpq-dev": "Error: pg_config executable not found."})
    report = machine.run(PIP)
    assert (report.code, report.rounds) == (0, 1) and "libpq-dev" in report.installed


@pytest.mark.parametrize(
    ("command", "projects"),
    [
        (PIP, ["pypi:psycopg2"]),
        (["python3", "-m", "pip", "install", "--no-binary=:all:", "lxml==5.1"], ["pypi:lxml"]),
        (["/v/bin/pip", "install", "--no-binary", "a", "-i", "x", "Pillow[xmp]"], ["pypi:pillow"]),
        (["pip", "install", "psycopg2"], []),  # a wheel, if there is one
        (["make", "install"], []),
    ],
)
def test_what_pip_builds_is_read_from_its_command(command, projects):
    assert runner.projects_of(command) == projects


def test_without_root_sudo_never_waits_for_a_password(monkeypatch):
    monkeypatch.setattr(runner, "is_root", lambda: False)
    machine = Machine(ZLIB)
    machine.run(["make"])
    assert machine.installs[0][:2] == ["sudo", "-n"]


def test_the_command_line(capsys, monkeypatch):
    from pkgpls import cli

    monkeypatch.setattr(cli, "host_distro_id", lambda: "debian:13")
    assert cli.main(["run", "--", "sh", "-c", "exit 0"]) == 0
    assert "worked after 1 rounds" in capsys.readouterr().out
    assert cli.main(["run", "--", "sh", "-c", "echo broken; exit 3"]) == 3
    out = capsys.readouterr().out
    assert "broken" in out and "failed with 3" in out


def test_one_project_that_cannot_be_built_does_not_stop_the_others():
    class Pip(Machine):
        def execute(self, argv, log):
            self.calls.append(list(argv))
            return 1 if "pyhdf" in argv else 0

    machine = Pip({})
    report = machine.run(["pip", "install", "--no-binary", "sdbus,pyhdf", "sdbus", "pyhdf", "-q"])
    assert report.worked == ["pypi:sdbus"] and list(report.failed) == ["pypi:pyhdf"]
    assert report.code == 1
    assert machine.calls[-2:] == [
        ["pip", "install", "--no-binary", "sdbus,pyhdf", "sdbus", "-q"],
        ["pip", "install", "--no-binary", "sdbus,pyhdf", "pyhdf", "-q"],
    ]


def test_what_this_release_does_not_package_is_told_for_what_failed():
    leap = find_distro("opensuse:16.0")
    report = runner.run(
        ["pip", "install", "--no-binary", ":all:", "pyhdf"],
        leap,
        install=False,
        execute=lambda argv, log: 1,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
    )
    assert report.not_packaged == {"pypi:pyhdf": ["libhdf4-alt-dev"]}


def test_what_was_built_must_also_load():
    machine = Machine({})
    machine.loads = {"psycopg2": "ImportError: libzbar.so.0: cannot open shared object file"}
    report = machine.run(["/usr/bin/python3", "-m", *PIP])
    assert "libzbar0t64" in report.installed and not report.not_loading

    machine.loads = {"psycopg2": "ModuleNotFoundError: No module named 'sesame'"}
    report = machine.run(["/usr/bin/python3", "-m", *PIP])
    assert "sesame" in report.not_loading["pypi:psycopg2"]


def test_a_missing_python_project_is_not_blamed_on_the_system():
    leap = find_distro("opensuse:16.0")

    def report(error):
        return runner.run(
            ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", ":all:", "pybigwig"],
            leap,
            install=False,
            execute=lambda argv, log: 0,
            check=lambda names: [Check(name, OFFICIAL) for name in names],
            load=lambda python, project: error,
        )

    assert not report("ModuleNotFoundError: No module named 'numpy'").not_packaged
    assert report("OSError: libBigWig is not here").not_packaged


def test_loading_imports_what_the_project_installed(tmp_path):
    import sys

    assert runner.load_of_python(sys.executable, "pytest") == ""
    assert "PackageNotFoundError" in runner.load_of_python(sys.executable, "no-such-project")
    assert runner.load_of_python(str(tmp_path / "python"), "pytest") == ""


@pytest.mark.parametrize(
    ("command", "python"),
    [
        (["/usr/bin/python3", "-m", "pip"], "/usr/bin/python3"),
        (["pip", "install"], ""),  # some Python of the PATH
        (["/nowhere/bin/pip", "install"], ""),
        (["make"], ""),
    ],
)
def test_the_python_of_a_pip_is_the_one_beside_it(command, python):
    assert runner._python_of(command) == python


def test_how_to_make_it_load_is_told_only_if_it_does_not():
    command = ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", ":all:", "xmlsec"]
    assert not Machine({}).run(command).advice

    machine = Machine({})
    machine.loads = {"xmlsec": "InternalError: lxml & xmlsec libxml2 library version mismatch"}
    assert "same libxml2" in " ".join(machine.run(command).advice)
    # Nobody could look: the Python of this pip is not known
    assert "same libxml2" in " ".join(Machine({}).run(["pip", *command[3:]]).advice)


@pytest.mark.parametrize(
    ("top", "inner", "error"),
    [
        ("", "", ""),
        ("", "import tkinter", ""),  # Pillow's module for Tk windows, if it is not there
        ("", "import other_absent", "wants: proj._native needs the Python module other_absent"),
        ("import numpy_absent", "", "No module named 'numpy_absent'"),
        ("", "raise ImportError('libz.so.9: cannot open')", "libz.so.9"),
    ],
)
def test_an_optional_inner_module_is_not_a_failure(tmp_path, top, inner, error):
    import subprocess
    import sys

    package = tmp_path / "proj"
    package.mkdir()
    (package / "__init__.py").write_text(top)
    # The script goes by the installed files; Python does not load a .so of another ABI, so that
    # what is imported is the module beside it
    (package / "_native.other-abi.so").touch()
    (package / "_native.py").write_text(inner)
    info = tmp_path / "proj-1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: proj\nVersion: 1\n")
    (info / "RECORD").write_text("proj/__init__.py,,\nproj/_native.other-abi.so,,\n")
    script = f"import sys; sys.path.insert(0, {str(tmp_path)!r})\n" + runner._IMPORTS
    done = subprocess.run(
        [sys.executable, "-c", script, "proj"], capture_output=True, text=True, check=False
    )
    assert bool(done.returncode) == bool(error) and error in done.stderr


PIP_SAYS = """\
Collecting pyzoltan
  Preparing metadata (pyproject.toml): started
  Preparing metadata (pyproject.toml): finished with status 'error'
  error: subprocess-exited-with-error

  CROSS Preparing metadata (pyproject.toml) did not run successfully.
  │ exit code: 1
  ╰─> [21 lines of output]
      Zoltan Environment variable not set, not using ZOLTAN!
      Traceback (most recent call last):
        File "/v/lib/python3.13/site-packages/pip/_vendor/pyproject_hooks/_in_process.py", line 3
          main()
          ~~~~^^
        File "/tmp/pip-build-env-5zg/overlay/lib/setuptools/build_meta.py", line 317, in run_setup
          exec(code, locals())
          ~~~~^^^^^^^^^^^^^^^^
        File "<string>", line 375, in setup_package
      RuntimeError: There are no extension modules, Nothing to do!
      [end of output]

  note: This error originates from a subprocess, and is likely not a problem with pip.
error: metadata-generation-failed

CROSS Encountered error while generating package metadata.
╰─> See above for output.

note: This is an issue with the package mentioned above, not pip.
hint: See above for details.
""".replace("CROSS", "\u00d7")


def test_a_failure_is_shown_without_what_pip_says_around_it():
    assert [line.strip() for line in runner.telling(PIP_SAYS, 6)] == [
        "Zoltan Environment variable not set, not using ZOLTAN!",
        'File "<string>", line 375, in setup_package',
        "RuntimeError: There are no extension modules, Nothing to do!",
    ]


def test_the_first_error_is_shown_even_if_many_follow():
    text = "cc -c a.c\na.c:1:10: fatal error: hdf.h: No such file\n" + "more\n" * 50 + "gave up\n"
    lines = runner.telling(text, 4)
    assert "hdf.h" in lines[0] and lines[-1] == "gave up" and len(lines) == 4


def test_a_failure_that_is_all_noise_is_shown_as_it_is():
    assert runner.telling("Failed to build x\n", 4) == ["Failed to build x"]


@pytest.mark.parametrize(
    ("before", "cause"),
    [
        ("*** scikit-build-core 1.2.1 using CMake 4.5.1 (wheel)", "a.c:1:2: fatal error: x.h: No"),
        ("*** Configuring CMake...", "CMake Error at a.cmake:9 (message):\n  Could NOT find FFTW"),
        (
            "#   AttributeError: 'module' object has no attribute 'a'",
            "  a/b.pyx:4:8: 'c.pxd' not found",
        ),
        (
            "ERROR:py_build_cmake.common:Subprocess failed",
            "./build.sh: line 5: patch: command not found",
        ),
        (
            "{standard input}:9: Error: no such instruction: `_zn`",
            "c++: fatal error: Killed signal",
        ),
        (
            "error: failed to run custom build command",
            "thread 'main' (6) panicked at a.rs:1:2:\nNo clang",
        ),
    ],
)
def test_the_first_error_is_the_one_that_decides(before, cause):
    after = "\n".join(f"and then {i}" for i in range(20))
    shown = "\n".join(runner.telling(f"{before}\n{cause}\n{after}", 6))
    assert cause in shown and before not in shown and "and then 19" in shown


def test_less_of_the_output_is_shown_when_the_cause_is_known(tmp_path):
    log = tmp_path / "log"
    log.write_text("line\n" * 100)
    assert len(runner.tail(runner.Report(1, log))) == runner.TAIL
    assert len(runner.tail(runner.Report(1, log, advice=["known"]))) == runner.TAIL_OF_EACH


class Conflict(Machine):
    """A package manager that does not take some packages, alone or among others."""

    refuses: tuple[str, ...] = ()

    def execute(self, argv, log):
        self.calls.append(list(argv))
        if "apt-get" in argv:
            return 100 if any(name in argv for name in self.refuses) else 0
        return 0


def test_one_package_in_conflict_does_not_keep_the_others_out():
    command = ["pip", "install", "--no-binary", ":all:", "lxml", "pygit2", "rasterio"]
    names = Machine({}).run(command).installed
    machine = Conflict({})
    machine.refuses = (names[0],)
    report = machine.run(command)
    assert report.conflicts == [names[0]] and report.installed == names[1:]
    assert not report.stopped


def test_a_package_manager_that_takes_nothing_is_not_asked_for_each():
    machine = Conflict({})
    machine.refuses = ("install",)
    report = machine.run(["pip", "install", "--no-binary", ":all:", "lxml", "pygit2", "rasterio"])
    assert report.stopped and not report.installed
    assert sum("apt-get" in call for call in machine.calls) <= 1 + runner.MAX_REFUSED + 1


def test_what_the_source_does_not_ask_for_is_not_installed():
    machine = Machine({})
    machine.sources = {"pypi:pillow": ["zlib.h", "-lz", "jpeglib.h", "Python.h"]}
    report = machine.run(["pip", "install", "--no-binary", "pillow", "pillow"])
    assert "zlib1g-dev" in report.installed and "libjpeg62-turbo-dev" in report.installed
    assert not {"libtiff-dev", "tcl-dev", "tk-dev", "libwebp-dev"} & set(report.installed)


def test_what_was_left_out_comes_when_the_failure_speaks_of_it():
    machine = Machine({"libtiff-dev": "RequiredDependencyException: tiff"})
    machine.sources = {"pypi:pillow": ["zlib.h"]}
    report = machine.run(["pip", "install", "--no-binary", "pillow", "pillow"])
    assert report.code == 0 and "libtiff-dev" in report.installed


def test_a_project_no_distribution_builds_gets_what_its_source_includes_and_links():
    machine = Machine({})
    machine.sources = {"pypi:nobody-has-it": ["gsl/gsl_math.h", "-lgsl", "curl/curl.h"]}
    report = machine.run(["pip", "install", "--no-binary", "nobody-has-it", "nobody-has-it"])
    assert "libgsl-dev" in report.installed  # curl.h alone can be for another system
    assert not [name for name in report.installed if "curl" in name]


def test_crates_that_a_source_locks_count_as_what_it_asks_for():
    asked = ["crate:openssl-sys"]
    forecast = runner._forecast({"libssl-dev": "libssl-dev"}, asked, DEBIAN)
    assert forecast.now == {"libssl-dev"}


def test_the_version_that_is_pinned_is_the_one_that_is_read(monkeypatch):
    asked = []
    monkeypatch.setattr(runner, "source_of", lambda name, version: asked.append((name, version)))
    command = ["pip", "install", "--no-binary", ":all:", "psycopg2==2.9.9", "lxml>=5"]
    assert runner.read_sources(command) == {}
    assert sorted(asked) == [("lxml", ""), ("psycopg2", "2.9.9")]
    asked.clear()
    assert runner.read_sources([*command, "--index-url=https://example.org/simple"]) == {}
    assert not asked  # another index has its own project under that name


def test_a_plain_library_and_an_example_are_not_failures_to_load(tmp_path):
    code = runner._IMPORTS.replace("importlib.metadata.files(sys.argv[1])", "FILES")
    for name in ("real", "example"):
        (tmp_path / f"{name}.py").write_text("import nowhere\n" if name == "example" else "")
    start = f"import sys; sys.path.insert(0, {str(tmp_path)!r})\nfrom pathlib import Path\n"

    def imports(*files):
        argv = [sys.executable, "-c", f"{start}FILES = [Path(f) for f in {files!r}]\n{code}"]
        return subprocess.run(argv, capture_output=True, text=True, check=False).stderr.strip()

    assert imports("example.py", "real.py") == ""
    assert "No module named 'nowhere'" in imports("example.py")
    # libzim.abi3.so is the module, and the folder beside it has the library that it links with
    (tmp_path / "zim").mkdir()
    (tmp_path / "zim" / "zim.so").write_text("not a module")
    assert "import zim.zim: ImportError" in imports("zim/zim.so")
    (tmp_path / "zim.py").write_text(f"__path__ = [{str(tmp_path / 'zim')!r}]\n")
    assert imports("zim.py", "zim/zim.so") == ""
    said = "the psycopg package should be imported before psycopg_c"
    (tmp_path / "half.py").write_text(f"raise ImportError({said!r})\n")
    assert imports("half.py") == ""


@pytest.mark.parametrize("word", ["librsync.h", "-lrsync", "pc:rsync", "librsync-dev"])
def test_one_word_for_a_library_however_it_is_called(word):
    assert runner._stem(word) == "rsync"
    assert runner._stem("-lz") == ""


def test_the_name_of_a_project_is_no_hint_while_others_are_built_with_it():
    machine = Machine({})
    machine.sources = {"pypi:hiredis": ["Python.h"], "pypi:broken": []}

    def execute(argv, log):
        machine.calls.append(list(argv))
        if "apt-get" in argv or argv[-1] == "hiredis":
            return 0
        log.write(b"syntax error\nFailed to build broken\nSuccessfully built hiredis\n")
        return 1

    machine.execute = execute
    report = machine.run(["pip", "install", "--no-binary", ":all:", "hiredis", "broken"])
    assert report.worked == ["pypi:hiredis"] and list(report.failed) == ["pypi:broken"]
    assert "libhiredis-dev" not in report.installed and report.rounds == 3


def test_a_failure_that_names_nothing_gets_the_programs_that_the_build_runs(monkeypatch):
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    machine = Machine({"autoconf": "Abnormal exit with child return code: no such file"})
    machine.sources = {"pypi:cyvcf2": ["bin:autoreconf", "bin:automake", "bin:libtoolize"]}
    report = machine.run(["pip", "install", "--no-binary", "cyvcf2", "cyvcf2"])
    assert report.code == 0 and {"autoconf", "automake", "libtool"} <= set(report.installed)


def test_the_programs_of_a_build_are_not_installed_before_it_fails():
    machine = Machine({})
    machine.sources = {"pypi:cyvcf2": ["bin:autoreconf"]}
    report = machine.run(["pip", "install", "--no-binary", "cyvcf2", "cyvcf2"])
    assert report.code == 0 and "autoconf" not in report.installed


@pytest.mark.parametrize("here", [True, False])
def test_a_program_that_setup_calls_is_installed_before_the_first_build(monkeypatch, here):
    monkeypatch.setattr(runner.shutil, "which", lambda name: "/opt/cmake" if here else None)
    machine = Machine({})
    machine.sources = {"pypi:dm-tree": ["runs:cmake"]}
    report = machine.run(["pip", "install", "--no-binary", "dm-tree", "dm-tree"])
    assert report.rounds == 1 and ("cmake" in report.installed) is not here


def test_boost_python_with_the_name_of_another_distribution_is_told(monkeypatch):
    monkeypatch.setattr(runner, "_LIBRARY_FOLDERS", ())
    error = "/usr/bin/ld: cannot find -lboost_python313: No such file or directory"
    machine = Machine({"never": error})
    report = machine.run(["make"])
    assert report.installed == ["libboost-python-dev"]
    assert any("libboost_python313.so" in advice for advice in report.advice)


def _boost(tmp_path, monkeypatch, *names):
    for name in names:
        (tmp_path / name).write_text(name)
    monkeypatch.setattr(runner, "_LIBRARY_FOLDERS", (str(tmp_path),))


def test_boost_python_under_another_name_is_linked_for_the_build(tmp_path, monkeypatch):
    _boost(tmp_path, monkeypatch, "libboost_python-py3.so")
    (tmp_path / "libboost_python3.so").symlink_to(tmp_path / "libboost_python-py3.so")
    seen = []

    class Linker(Machine):
        def execute(self, argv, log):
            if argv[0] == "env":
                link = Path(argv[1].partition("=")[2].split(":")[0], "libboost_python313.so")
                seen.append((link, link.read_text()))
                self.lacks = {}
            return super().execute(argv, log)

    error = "/usr/bin/ld: cannot find -lboost_python313: No such file or directory"
    report = Linker({"never": error}).run(["make"])
    assert report.code == 0 and not report.advice
    assert seen[0][1] == "libboost_python-py3.so" and not seen[0][0].parent.exists()


def test_boost_python_of_another_python_is_not_linked(tmp_path, monkeypatch):
    _boost(tmp_path, monkeypatch, "libboost_python314.so")
    assert not runner._under_another_name("boost_python313")
    assert runner._under_another_name("boost_python3").endswith("libboost_python314.so")
    _boost(tmp_path, monkeypatch, "libboost_python313.so")
    assert not runner._under_another_name("boost_python3")


def test_the_command_line_of_a_compiler_does_not_hide_the_cause():
    text = """gcc -O2 -Wall -c a.c
/usr/bin/ld: cannot find -lfoo: No such file or directory
error: Command '['g++', '-O2']' returned non-zero exit status 1.
"""
    assert runner.telling(text, 6) == ["/usr/bin/ld: cannot find -lfoo: No such file or directory"]


def test_when_two_projects_fail_each_goes_on_alone():
    """Together, both would be compiled again for each package that one of them lacks."""
    machine = Machine(ZLIB | CURL)
    two = "ERROR: Failed building wheel for one\nERROR: Failed building wheel for two\n"
    machine.lacks["zlib1g-dev"] = two + machine.lacks["zlib1g-dev"]
    report = machine.run(["pip", "install", "--no-binary", ":all:", "one", "two"])
    whole = [call for call in machine.calls if "one" in call and "two" in call]
    assert report.code == 0 and len(whole) == 1 and report.worked == ["pypi:one", "pypi:two"]


def test_what_a_source_cannot_be_built_without_is_there_before_the_first_try():
    machine = Machine({})
    machine.sources = {
        "pypi:cyvcf2": ["bin:autoreconf", "bin:automake", "bin:libtoolize", "configure.ac"],
        "pypi:py3exiv2": ["boost/python.hpp"],
    }
    report = machine.run(["pip", "install", "--no-binary", ":all:", "cyvcf2", "py3exiv2"])
    assert {"autoconf", "automake", "libtool"} <= set(report.installed)
    assert {"libboost-dev", "libboost-python-dev"} <= set(report.installed)
    assert report.rounds == 1


class Undeclared(Machine):
    """A project whose setup.py imports numpy, and whose pyproject.toml does not say so."""

    wheel = False
    whose = "iow"

    def execute(self, argv, log):
        self.calls.append(list(argv))
        if "wheel" in argv and argv[0] == "env":
            self.wheel = True
        if "apt-get" in argv or "--target" in argv or self.wheel:
            return 0
        log.write(b"ModuleNotFoundError: No module named 'numpy'\n")
        log.write(f"ERROR: Failed to build '{self.whose}' when getting requirements\n".encode())
        log.flush()
        return 1


def test_pip_is_given_no_limits_for_a_build_that_is_not_isolated(monkeypatch):
    """It refuses them together: "--build-constraint cannot be used with --no-build-isolation"."""
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    here = []

    def settle(command, folder, execute):
        pins = Path(folder, "pins.txt")
        pins.write_text("torch==2.10.0\n")
        return str(pins), b""

    machine = Wide({})
    plain, seen = machine.execute, []

    def execute(argv, log):
        if "torch==2.10.0" in argv:
            here.append("/v/torch")
        elif "--no-build-isolation" in argv:
            seen.append([word for word in argv if word.startswith("PIP_BUILD_CONSTRAINT=")])
            brought = machine.brought[-1]
            seen.append(Path(brought[brought.index("-c") + 1]).read_text())
        elif argv[-1] == "one" and "one" not in machine.built:
            said = b"No module named 'torch'\n" if here else b"torch/extension.h: No such file\n"
            log.write(said)
            log.flush()
            return 1
        return plain(argv, log)

    monkeypatch.delenv("CMAKE_TOOLCHAIN_FILE", raising=False)
    monkeypatch.setattr(runner, "_settle", settle)
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "".join(here[:1]))
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(THREE).code == 0
    assert seen == [[], "torch==2.10.0\n"]


def test_a_build_gets_the_python_project_that_it_forgot_to_declare():
    machine = Undeclared({})
    command = ["/v/bin/pip", "install", "--no-binary", "iow", "iow==1.0.8"]
    assert machine.run(command).code == 0
    built = next(call for call in machine.calls if call[0] == "env")
    assert "--no-build-isolation" in built and built[-1] == "iow==1.0.8"
    assert machine.calls[-1] == command  # and the user's own command is what installs it


def test_a_build_that_imports_torch_gets_it_with_what_the_project_declared(monkeypatch):
    """aihwkit's asks PyTorch itself how it was compiled, in the Python of the build."""
    here = []
    monkeypatch.setattr(runner, "source_of", lambda name, version="": f"{name} {version}".encode())
    monkeypatch.setattr(runner, "declared_by", lambda source: ["ninja", source.decode()])
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "".join(here))
    machine = Undeclared({})
    plain = machine.execute

    def execute(argv, log):
        if argv[-1] == "torch":
            here.append("/v/torch")
            machine.calls.append(list(argv))
            return 0
        if machine.wheel or "wheel" in argv or "--target" in argv or "apt-get" in argv:
            return plain(argv, log)
        machine.calls.append(list(argv))
        log.write(b"ModuleNotFoundError: No module named 'torch'\n")
        log.flush()
        return 1

    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["/v/bin/pip", "install", "--no-binary", "a", "a==1.2"]).code == 0
    tools = next(call for call in machine.calls if "--target" in call)
    assert tools[-2:] == ["ninja", "a 1.2"]
    built = next(call for call in machine.calls if "--no-build-isolation" in call)
    folder = tools[tools.index("--target") + 1]
    assert next(word for word in built if word.startswith("PATH=")).startswith(f"PATH={folder}/bin")


@pytest.mark.parametrize("extra, install", [([], False), (["--no-cache-dir"], True)])
def test_nothing_is_built_apart_when_that_would_not_help(extra, install):
    machine = Undeclared({})
    report = machine.run(["pip", "install", *extra, "--no-binary", "iow", "iow"], install)
    assert report.code == 1 and not any(call[0] == "env" for call in machine.calls)


def test_a_name_in_an_error_does_not_choose_what_comes_from_pypi():
    machine = Machine({"never": "ModuleNotFoundError: No module named 'numpyy_evil'"})
    machine.run(["pip", "install", "--no-binary", "iow", "iow"])
    assert not any("--target" in call for call in machine.calls)


def test_the_one_that_forgot_to_declare_can_be_a_dependency():
    machine = Undeclared({})
    assert machine.run(["pip", "install", "--no-binary", ":all:", "unifrac"]).code == 0
    assert next(call for call in machine.calls if call[0] == "env")[-1] == "iow"


def test_the_link_is_there_before_a_build_that_is_known_to_look_for_it(tmp_path, monkeypatch):
    _boost(tmp_path, monkeypatch, "libboost_python-py3.so")
    monkeypatch.setattr(runner, "_version_of", lambda python: "313")
    machine = Machine({})
    machine.sources = {"pypi:py3exiv2": ["boost/python.hpp"]}
    report = machine.run(["pip", "install", "--no-binary", ":all:", "py3exiv2"])
    assert report.rounds == 1 and machine.calls[-1][:1] == ["env"]
    _boost(tmp_path, monkeypatch, "libboost_python313.so")
    machine.run(["pip", "install", "--no-binary", ":all:", "py3exiv2"])
    assert machine.calls[-1][0] == "pip"  # it has the name already


def test_the_version_of_a_python_is_written_as_boost_does():
    assert runner._version_of(sys.executable) == "{}{}".format(*sys.version_info[:2])
    assert runner._version_of("/no/such/python") == ""


class Wide(Machine):
    """Each project lacks its own package, and pip installs those whose wheel was built."""

    def __init__(self, lacks):
        super().__init__({})
        self.each, self.built, self.chosen, self.brought = lacks, set(), {}, []

    def execute(self, argv, log):
        self.calls.append(list(argv))
        if "apt-get" in argv:
            self.each = {p: (k, e) for p, (k, e) in self.each.items() if k not in argv}
            return 0
        if "--dry-run" in argv:
            if not self.chosen:
                return 2  # an old pip: no such option
            Path(argv[argv.index("--report") + 1]).write_text(json.dumps(self.chosen))
            return 0
        if "sh" in argv:  # what a project forgot to declare is brought, and then it is built
            bring, build = argv[-1].split(" || exit 1; exec ")
            self.brought.append(shlex.split(bring.partition(" || ")[2]))
            return self.execute([*argv[: argv.index("sh")], *shlex.split(build)], log)
        if "-c" in argv:
            self.pins = Path(argv[argv.index("-c") + 1]).read_text().split()
        asked = [word for word in argv if word in ("one", "two", "three")]
        bad = [project for project in asked if project in self.each]
        for project in bad:
            log.write(self.each[project][1].encode() + b"\n")
        log.flush()
        self.built |= set(asked) - set(bad) if "wheel" in argv else set()
        return 1 if bad else 0


THREE = ["pip", "install", "-U", "--no-binary", ":all:", "one", "two", "three"]
NEED_ZLIB = ("zlib1g-dev", "fatal error: zlib.h: No such file or directory")
NEED_GSL = ("libgsl-dev", "fatal error: gsl/gsl_math.h: No such file or directory")


def test_projects_are_built_at_the_same_time_and_the_command_installs_them(monkeypatch, capsys):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({"one": NEED_ZLIB, "two": NEED_GSL})
    report = machine.run(THREE)
    builds = [call for call in machine.calls if "wheel" in call]
    assert report.code == 0 and machine.calls[-1] == THREE and machine.built == set(THREE[-3:])
    said = capsys.readouterr().err
    assert "three built (0 s" in said and "one not built (0 s" in said
    # The third was built once, and -U is not an option of pip wheel
    assert len(builds) == 5 and not any("-U" in call for call in builds)
    assert all("--no-binary" in call and "--no-deps" in call for call in builds)
    assert all(call[0] == "env" and call[1].startswith("DIST_EXTRA_CONFIG=") for call in builds)


def test_what_cannot_be_built_does_not_hold_the_others(monkeypatch):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({"one": NEED_ZLIB, "two": ("never", "error: this is not C")})
    report = machine.run(THREE)
    assert report.code == 1 and list(report.failed) == ["pypi:two"]
    assert report.worked == ["pypi:one", "pypi:three"]
    assert THREE not in machine.calls  # known to fail
    # pip would first get all that it needs to run, however large
    assert not any(c[-1] == "two" and "install" in c for c in machine.calls)
    rest = [word for word in THREE if word != "two"]
    assert [c for c in machine.calls if c[0] == "pip" and "one" in c and "-U" in c][-1] == rest


def _chosen(name, version, file, **more):
    return {
        "metadata": {"name": name, "version": version},
        "download_info": {"url": f"https://files.pythonhosted.org/{file}"},
        **more,
    }


def test_pip_chooses_the_versions_while_the_projects_are_built(monkeypatch):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({})
    machine.chosen = {
        "install": [
            _chosen("one", "1.0", "one-1.0.tar.gz"),
            _chosen("wrapt", "2.0", "wrapt-2.0-cp313-manylinux.whl"),
            _chosen("clint", "0.5.1", "clint-0.5.1.tar.gz"),
            _chosen("mine", "3", "mine.tar.gz", is_direct=True),
        ]
    }
    assert machine.run(THREE).code == 0
    last = machine.calls[-1]
    assert last[:-2] == THREE and last[-2] == "-c" and not Path(last[-1]).exists()
    assert machine.pins == ["one==1.0", "wrapt==2.0", "clint==0.5.1"]
    # What has no wheel is built too, and neither the project nor the wheel is
    others = [call for call in machine.calls if "clint==0.5.1" in call]
    assert len(others) == 1 and "wheel" in others[0] and "--no-deps" in others[0]
    assert not any("one==1.0" in call or "wrapt==2.0" in call for call in machine.calls)


def test_nothing_is_built_ahead_when_pip_would_not_keep_it(monkeypatch):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({})
    assert machine.run([*THREE, "--no-cache-dir"]).code == 0
    assert not any("wheel" in call for call in machine.calls)


def test_the_width_is_what_the_machine_has_room_for(monkeypatch):
    monkeypatch.undo()
    assert 1 <= runner.width_of_machine() <= runner.MAX_WIDE


@pytest.mark.parametrize("qt, package", [("5", "qtbase5-dev"), ("6", "qt6-base-dev")])
def test_a_pyqt_project_gets_the_qmake_of_its_qt(qt, package, monkeypatch):
    monkeypatch.setattr(runner, "_qmake_of", lambda version: f"/opt/qt {version}/qmake")
    seen = []

    class Qt(Machine):
        def execute(self, argv, log):
            if argv[0] == "env":
                folder = argv[1].removeprefix("PATH=").split(":")[0]
                seen.append(Path(folder, "qmake").read_text())
            return super().execute(argv, log)

    machine = Qt({})
    machine.sources = {"pypi:some": [f"qmake:{qt}"]}
    report = machine.run(["pip", "install", "--no-binary", "some", "some"])
    assert report.code == 0 and package in report.installed
    assert seen == [f"#!/bin/sh\nexec '/opt/qt {qt}/qmake' \"$@\"\n"]


def test_qmake_is_found_under_each_name(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    monkeypatch.setattr(runner, "_LIBRARY_FOLDERS", (str(tmp_path),))
    assert runner._qmake_of("5") == ""
    (tmp_path / "qt5/bin").mkdir(parents=True)
    (tmp_path / "qt5/bin/qmake").touch()
    assert runner._qmake_of("5") == str(tmp_path / "qt5/bin/qmake")
    monkeypatch.setattr(
        runner.shutil, "which", lambda name: {"qmake6": "/usr/bin/qmake6"}.get(name)
    )
    assert runner._qmake_of("6") == "/usr/bin/qmake6"


def test_builds_share_the_processors_and_wait_for_memory(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "WAIT", 0.01)
    free = iter([0, 0, runner.MEMORY_OF_A_BUILD])
    monkeypatch.setattr(runner, "_free", lambda: next(free, runner.MEMORY_OF_A_BUILD))
    mine, shares = runner._processors(), []

    def execute(command, log):
        shares.append(runner._processors())
        log.write(b"broken" if command == ["b"] else b"")
        return command == ["b"]

    with (tmp_path / "log").open("wb") as log:
        said = {}
        with runner._Builds(execute, log, 2) as builds:
            for name in "ab":
                builds.start(name, [name])
            while builds.running:
                said |= {name: text for name, (text, _) in builds.ended().items()}
    assert said == {"a": None, "b": "broken"} and runner._processors() == mine
    if len(mine) > 1:
        assert all(len(share) < len(mine) for share in shares)


def test_no_more_builds_than_there_is_memory_for(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(runner, "_processors", lambda: list(range(16)))
    for builds, width in ((0, 1), (1, 1), (2, 2), (9, runner.MAX_WIDE)):
        monkeypatch.setattr(runner, "_free", lambda n=builds: n * runner.MEMORY_OF_A_BUILD)
        assert runner.width_of_machine() == width


def test_a_build_is_killed_before_the_programs_of_the_user(tmp_path):
    with (tmp_path / "log").open("w+b") as log:
        assert runner.execute_in(["sh", "-c", "sleep 0.2; cat /proc/self/oom_score_adj"], log) == 0
        log.seek(0)
        assert b"\n800\n" in log.read()


OVS = ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "ovs", "ovs"]


def _ovs(monkeypatch, says, packages=("libopenvswitch-dev",)):
    """ovs, whose setup.py goes on without its module if that does not compile."""
    monkeypatch.setattr(runner, "_is_pure", lambda python, project: True)
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: True)
    monkeypatch.setattr(runner, "releases_of", lambda name: ["2.0.1", "3.5.4", "4.0.1"])
    monkeypatch.setattr(
        runner, "provider", lambda name, distro: packages[0] if "openvswitch" in name else None
    )
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "wheel" in argv:
            there = any("libopenvswitch-dev" in call for call in calls)
            log.write(says(there).encode())
            log.flush()
            if not says(there):
                Path(argv[argv.index("--wheel-dir") + 1], "ovs.whl").touch()
        return 0

    def check(names):
        there = any("libopenvswitch-dev" in call for call in calls)
        return [Check(n, OFFICIAL, installed="3.5.4-1" if there else "") for n in names]

    asked = {"pypi:ovs": ["-lopenvswitch", "compiled"]}
    report = runner.run(
        OVS,
        DEBIAN,
        install=True,
        execute=execute,
        check=check,
        load=lambda python, project: "",
        read=lambda command: asked,
    )
    return report, calls


def test_a_module_that_was_left_out_in_silence_is_built_once_its_library_is_here(monkeypatch):
    lacks = "fatal error: openvswitch/json.h: No such file or directory\n"
    report, calls = _ovs(monkeypatch, lambda there: "" if there else lacks)
    assert report.installed == ["libopenvswitch-dev"] and not report.partial
    assert "--force-reinstall" in calls[-1] and calls[-1][-1].endswith("ovs.whl")


def test_a_library_of_another_version_gets_the_release_that_fits(monkeypatch):
    lacks = "fatal error: openvswitch/json.h: No such file or directory\n"
    old = "ovs/_json.c:90:9: error: implicit declaration of function 'json_array_size'\n"
    calls = []

    def says(there):
        if not there:
            return lacks
        return "" if any("ovs==3.5.4" in call for call in calls) else old

    monkeypatch.setattr(runner, "say", lambda progress, text: calls.append(text))
    report, _ = _ovs(monkeypatch, says)
    assert report.code == 0 and not report.partial
    assert "ovs==3.5.4 was installed, and not 4.0.1" in " ".join(report.advice)


def _pikepdf(monkeypatch, word, install=True, offers="9.4.2-bp160.1.14"):
    """pikepdf, whose last release needs a newer qpdf than this distribution has."""
    monkeypatch.setattr(runner, "releases_of", lambda name: ["9.4.2", "10.19.0", "11.0b1"])
    monkeypatch.setattr(runner, "_version_of", lambda python: "313")
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "zypper" in argv or "pikepdf==9.4.2" in argv:
            return 0
        log.write(b"src/core/acroform.cpp:149:26: error: no member named 'validate'\n")
        log.flush()
        return 1

    def check(names):
        return [
            Check(n, OFFICIAL, offers if n == "python313-pikepdf" else "1")
            if n == "python313-pikepdf" or not n.endswith("-pikepdf")
            else Check(n, NOT_FOUND)
            for n in names
        ]

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", ":all:", word],
        find_distro("opensuse:16.0"),
        install=install,
        execute=execute,
        check=check,
        load=lambda python, project: "",
        read=lambda command: {},
    )
    return report, calls


def test_the_release_that_the_distribution_packages_is_tried_when_the_last_fails(monkeypatch):
    report, calls = _pikepdf(monkeypatch, "pikepdf")
    assert report.code == 0 and "pikepdf==9.4.2" in calls[-1]
    assert "opensuse:16.0 has python313-pikepdf 9.4.2" in " ".join(report.advice)


@pytest.mark.parametrize(
    ("word", "install"), [("pikepdf>=10", True), ("pikepdf==10.19.0", True), ("pikepdf", False)]
)
def test_another_release_is_only_told_if_the_command_chose_one(monkeypatch, word, install):
    report, calls = _pikepdf(monkeypatch, word, install)
    assert report.code and not any("pikepdf==9.4.2" in call for call in calls)
    assert "ask for pikepdf==9.4.2" in " ".join(report.advice)


def test_a_release_that_pypi_does_not_have_is_not_asked_for(monkeypatch):
    report, _ = _pikepdf(monkeypatch, "pikepdf", offers="9.4.3-1")
    assert report.code and "9.4.3" not in " ".join(report.advice)


def test_the_development_package_that_the_index_does_not_know_is_asked_to_the_repository():
    leap = find_distro("opensuse:16.0")

    def check(names):
        return [Check(n, OFFICIAL if n == "zfp-devel" else NOT_FOUND) for n in names]

    assert runner._development_of("-lzfp", leap, check) == "zfp-devel"
    assert runner._development_of("zfp.h", leap, check) == "zfp-devel"
    # No library of that name in this release: nothing is guessed
    anything = lambda names: [Check(n, OFFICIAL) for n in names]  # noqa: E731
    assert runner._development_of("-lnosuchlibrary", leap, anything) is None


def test_a_library_kept_aside_is_told_with_the_folder_that_makes_it_load(monkeypatch, tmp_path):
    folder = tmp_path / "gcc" / "mpich" / "lib64"
    folder.mkdir(parents=True)
    (folder / "libmpi.so.12").touch()
    monkeypatch.setattr(runner, "_ASIDE", (f"{tmp_path}/gcc/*/lib64",))
    monkeypatch.setenv("LD_LIBRARY_PATH", "/before")
    error = "RuntimeError: cannot load MPI library\nlibmpi.so.12: cannot open shared object file"

    def load(python, project):
        return "" if str(folder) in runner.os.environ["LD_LIBRARY_PATH"] else error

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "mpi4py", "mpi4py"],
        DEBIAN,
        install=True,
        execute=lambda argv, log: 0,
        check=lambda names: [Check(name, OFFICIAL, installed="1") for name in names],
        load=load,
        read=lambda command: {},
    )
    assert "pypi:mpi4py" in report.not_loading
    assert f"LD_LIBRARY_PATH={folder}`" in " ".join(report.advice)
    assert runner.os.environ["LD_LIBRARY_PATH"] == "/before"


def test_whether_a_wheel_has_modules(tmp_path):
    import zipfile

    files = {"with": "a/_b.so", "without": "a/b.py", "beside": ".a.mesonpy.libs/liba.so"}
    for name, file in files.items():
        with zipfile.ZipFile(tmp_path / name, "w") as wheel:
            wheel.writestr(file, "")
    assert runner._has_modules(tmp_path / "with")
    assert not runner._has_modules(tmp_path / "without")
    assert not runner._has_modules(tmp_path / "beside")
    assert not runner._has_modules(tmp_path / "absent")


@pytest.mark.parametrize(
    ("pure", "module", "lost"),
    [("false", b"", True), ("true", b"", False), ("false", b"\x7fELF...", False)],
)
def test_a_project_of_this_platform_with_nothing_compiled_lost_it(tmp_path, pure, module, lost):
    """torchopt: its extension is optional, and pip says nothing when it does not compile."""
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", venv], check=True)
    place = next(venv.glob("lib/python3*/site-packages"))
    info = place / "one-1.0.dist-info"
    info.mkdir()
    (place / "one.py").write_text("")
    (place / "program").write_bytes(module)
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: one\nVersion: 1.0\n")
    (info / "WHEEL").write_text(f"Wheel-Version: 1.0\nRoot-Is-Purelib: {pure}\n")
    (info / "RECORD").write_text("one.py,,\nprogram,,\none-1.0.dist-info/METADATA,,\n")
    assert runner._lost_its_modules(str(venv / "bin/python"), "one") is lost


def test_what_was_installed_without_a_module_is_pure():
    assert runner._is_pure(sys.executable, "pytest")
    assert not runner._is_pure(sys.executable, "no-such-project")


def test_the_threads_of_fftw_come_with_it_where_they_are_apart():
    from pkgpls.survey import one_of_each, provider

    leap = find_distro("opensuse:16.0")
    assert provider("-lfftw3_threads", leap) == "fftw3-threads-devel"
    assert provider("cmake:OpenCL", leap) == "ocl-icd-devel"
    # mpi4py names every MPI that it tried
    tried = ["libmpi.so", "libmpi.so.12", "libmpi.so.40"]
    assert len([n for n in one_of_each(tried, leap) if provider(n, leap)]) == 1


def test_a_library_that_python_does_not_import_is_not_imported(tmp_path):
    info = tmp_path / "thing-1.dist-info"
    (tmp_path / "thing").mkdir()
    info.mkdir()
    (tmp_path / "thing" / "__init__.py").touch()
    # It would fail, and scalene's kills the Python that imports it
    (tmp_path / "thing" / "libthing.so").write_bytes(b"\x7fELF, and no extension")
    (info / "METADATA").write_text("Name: thing\nVersion: 1\n")
    # Of macOS, that socketify brings to every system
    (tmp_path / "thing" / "lib_darwin.so").write_bytes(b"\xcf\xfa\xed\xfe, and more")
    (info / "RECORD").write_text(
        "thing/__init__.py,,\nthing/libthing.so,,\nthing/lib_darwin.so,,\n"
    )
    code = f"import sys; sys.path.insert(0, {str(tmp_path)!r})\n{runner._IMPORTS}"

    def imports():
        return subprocess.run([sys.executable, "-c", code, "thing"], capture_output=True, text=True)

    assert imports().returncode == 0
    (tmp_path / ".thing.libs").mkdir()
    (tmp_path / ".thing.libs" / "libthing.so.1").touch()
    (info / "RECORD").write_text(".thing.libs/libthing.so.1,,\n")
    assert "nothing that Python can import" in imports().stderr


def test_a_build_that_left_python_out_gets_the_program_it_looked_for(monkeypatch):
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: True)
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "wheel" in argv and "-v" in argv:
            if any("swig" in call for call in calls):
                Path(argv[argv.index("--wheel-dir") + 1], "libnvme.whl").touch()
            else:
                log.write(b"  Program swig found: NO\n")
                log.flush()
        return 0

    def load(python, project):
        return "" if "--force-reinstall" in calls[-1] else f"{runner.NOTHING} was installed"

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "libnvme", "libnvme"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=load,
        read=lambda command: {},
    )
    assert "swig" in report.installed
    assert not report.not_loading and not report.partial


def test_a_build_that_does_not_find_its_numpy_is_given_the_headers():
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "--target" in argv:
            Path(argv[argv.index("--target") + 1], "numpy/_core/include").mkdir(parents=True)
        elif "bdsf" in argv and not any(word.startswith("CPATH=") for word in argv):
            log.write(
                b"f2py.h:16:10: fatal error: numpy/arrayobject.h: No such file or directory\n"
            )
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "bdsf", "bdsf"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        read=lambda command: {},
    )
    assert report.code == 0
    given = next(word for word in calls[-1] if word.startswith("CPATH="))
    assert "/numpy/_core/include" in given and not Path(given[6:].partition(":")[0]).exists()


def _built_once(error, wanted, *, install=True):
    """What a build that fails with this error, until its environment has this, is run with."""
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "old" in argv and wanted not in argv:
            log.write(error.encode())
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=install,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    return report, calls


def test_a_header_that_the_compiler_says_was_forgotten_is_given(monkeypatch):
    monkeypatch.delenv("CXXFLAGS", raising=False)
    error = (
        "a.h:42:36: error: 'uint64_t' has not been declared\n"
        "a.h:17:1: note: 'uint64_t' is defined in header '<cstdint>'; this is probably fixable by"
        " adding '#include <cstdint>'\n"
    )
    report, _ = _built_once(error, "CXXFLAGS=-O2 -include cstdint")
    assert report.code == 0
    assert any("-include cstdint" in line for line in report.advice)
    assert _built_once(error, "CXXFLAGS=-O2 -include cstdint", install=False)[0].code


def test_a_name_with_no_type_is_the_int_that_it_always_was(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    # ruby-pcap 0.8.1 on Debian 13, whose extconf.rb drops the CFLAGS that it is given
    error = (
        "Pcap.{}:113:1: error: type of \u2018val\u2019 defaults to \u2018int\u2019"
        " [-Wimplicit-int]\n"
    )
    report, _ = _built_once(error.format("c"), "PKGPLS_LAST=-Wno-error=implicit-int")
    assert report.code == 0
    assert any("Pcap.c:113: `val` has no type there" in line for line in report.advice)
    assert _built_once(error.format("cpp"), "never")[0].code


def test_a_function_of_the_standard_that_nobody_declared_gets_its_header(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    # robotjs 0.9.1 on Arch, found by adjenk; one that is not of the standard stays an error
    error = (
        "../src/xdisplay.c:53:23: error: implicit declaration of function \u2018{}\u2019"
        " [-Wimplicit-function-declaration]\n"
    )
    report, _ = _built_once(error.format("strdup"), "CFLAGS=-O2 -include string.h")
    assert report.code == 0
    report, calls = _built_once(error.format("Py_Thing"), "never")
    assert report.code and not any("-include" in word for argv in calls for word in argv)


def test_the_users_own_flags_stay(monkeypatch):
    monkeypatch.setenv("CFLAGS", "-O1")
    error = "a.c:1:2: error: passing argument 1 from [-Wincompatible-pointer-types]\n"
    wanted = "CFLAGS=-O1 -Wno-error=incompatible-pointer-types"
    assert _built_once(error, wanted)[0].code == 0


def test_an_error_that_protects_the_program_stays_one(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    error = "ev.{}:300:1: error: no return statement in function [-Werror=return-type]\n"
    assert _built_once(error.format("c"), "CFLAGS=-O2 -Wno-error=return-type")[0].code == 0
    report, calls = _built_once(error.format("cpp"), "never")
    assert report.code and not any("return-type" in word for argv in calls for word in argv)


def test_packages_that_conflict_do_not_end_a_run_that_installed_others():
    failed = []

    def execute(argv, log):
        if "libevent-dev" in argv:
            return 100
        if "gevent" in argv and not failed:
            failed.append(1)
            log.write(b"a.c:1:10: fatal error: event2/event.h: No such file or directory\n")
            log.flush()
            return 1
        return int("gevent" in argv)

    report = runner.run(
        ["pip", "install", "--no-binary", "gevent", "gevent"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        read=lambda command: {},
    )
    assert report.code and not report.stopped
    assert report.conflicts == ["libevent-dev"]


def test_a_package_and_a_flag_are_given_to_the_same_build(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    error = (
        "ev.c:300:1: error: no return statement in function [-Werror=return-type]\n"
        "a.c:1:10: fatal error: curl/curl.h: No such file or directory\n"
    )
    report, _ = _built_once(error, "CFLAGS=-O2 -Wno-error=return-type")
    assert report.code == 0 and report.rounds == 2
    assert "libcurl4-openssl-dev" in report.installed


def test_pyqt_goes_in_before_a_project_that_is_built_with_its_bindings():
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "PyQt6-QHexEdit" in argv and not any(call[-1] == "PyQt6" for call in calls):
            log.write(
                b"QHexEdit.sip: line 3: column 9: 'QtCore/QtCoremod.sip' could not be found\n"
            )
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "PyQt6-QHexEdit", "PyQt6-QHexEdit"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:pyqt6-qhexedit": ["qmake:6"]},
    )
    assert report.code == 0
    assert ["pip", "install", "--quiet", "PyQt6"] in calls


def test_a_module_that_only_leads_to_the_systems_gets_it(monkeypatch):
    monkeypatch.setattr(runner, "_python_of", lambda command: "python3")
    official = {"python3-rpm"}
    said = "ImportError: Failed to import system RPM module. Make sure RPM Python bindings are"
    report = runner.run(
        ["pip", "install", "--no-binary", "rpm-head-signing", "rpm-head-signing"],
        DEBIAN,
        install=True,
        execute=lambda argv, log: (
            official.discard("python3-rpm") or 0 if "python3-rpm" in argv else 0
        ),
        check=lambda names: [Check(n, OFFICIAL if n in official else NOT_FOUND) for n in names],
        load=lambda python, project: said if official else "",
        read=lambda command: {},
    )
    assert "python3-rpm" in report.installed and not report.not_loading


def test_a_project_that_asks_for_cython_in_its_own_words_gets_it():
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if "urh" in argv and not any(word.startswith("PYTHONPATH=") for word in argv):
            log.write(b"You need Cython to build URH's extensions!\n")
            log.flush()
            return int(len(calls) < 4)
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "urh", "urh"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == 0
    assert any("--no-build-isolation" in argv and "urh" in argv for argv in calls)


@pytest.mark.parametrize(
    "said",
    [
        b"copy_file() got an unexpected keyword argument 'dry_run'",
        b"spawn() takes 1 positional argument but 3 were given",  # since 84
    ],
)
def test_a_setup_py_older_than_setuptools_81_is_built_with_the_one_before(said):
    seen = []

    def execute(argv, log):
        limits = [w for w in argv if w.startswith("PIP_BUILD_CONSTRAINT=")]
        if "old" in argv and not limits:
            log.write(b"TypeError: " + said + b"\n")
            log.flush()
            return 1
        seen.extend(Path(word.partition("=")[2]) for word in limits)
        assert all(path.read_text() == "setuptools<81\n" for path in seen)
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        read=lambda command: {},
    )
    assert report.code == 0 and seen and not seen[0].exists()
    assert not any("built with" in line for line in report.advice)


def test_a_long_build_is_not_repeated_when_nothing_was_found_for_it(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "LONG", -1)
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    built = {"big": 0, "small": 0}

    def execute(argv, log):
        name = argv[-1]
        if name not in built:
            return 0
        built[name] += 1
        said = b"cc1plus: out of memory %d\n" % built[name]
        if name == "small":
            said = b"a.c:1:10: fatal error: curl/curl.h: No such file or directory\n"
        if name == "big" or built[name] == 1:
            log.write(said)
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "big", "--no-binary", "small", "big", "small"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        read=lambda command: {},
    )
    assert built["big"] == 1 and built["small"] >= 2
    assert list(report.failed) == ["pypi:big"] and report.worked == ["pypi:small"]
    assert "out of memory" in " ".join(report.failed["pypi:big"])


def test_a_source_from_before_cmake_4_is_configured_anyway():
    error = "  Or, add -DCMAKE_POLICY_VERSION_MINIMUM=3.5 to try configuring anyway.\n"
    report, _ = _built_once(error, "CMAKE_POLICY_VERSION_MINIMUM=3.5")
    assert report.code == 0
    assert any("CMAKE_POLICY_VERSION_MINIMUM=3.5" in line for line in report.advice)


def test_a_compiler_that_runs_out_of_memory_is_asked_for_less(monkeypatch):
    monkeypatch.delenv("CXXFLAGS", raising=False)
    monkeypatch.delenv("CFLAGS", raising=False)
    error = "virtual memory exhausted: Cannot allocate memory\n"
    # First only what had no memory: with the flags of all, all would be compiled again
    report, calls = _built_once(error, "PKGPLS_LAST=-g0 -O1")
    assert report.rounds == 3
    alone, less = [call for call in calls if any("pkgpls-cc-" in word for word in call)]
    assert not any(word.startswith("PKGPLS_LAST=") for word in alone)
    assert "PKGPLS_LAST=-g0 -O1" in less
    # A CXXFLAGS would take the place of what a Makefile has of its own
    assert not any(word.startswith("CXXFLAGS=") for argv in calls for word in argv)
    assert report.code == 0
    assert any("built with -g0 -O1" in line for line in report.advice)
    assert _built_once(error, "never")[0].code


def test_the_flags_of_a_python_are_asked_to_it():
    assert "-O" in runner._flags_of(sys.executable)
    assert runner._flags_of("") == runner._flags_of("/nowhere/python") == "-O2"


def test_a_library_in_the_systems_own_folder_is_told_by_pkg_config():
    error = "libsndfile library was not found in standard locations: ['/usr', '/usr/local']\n"
    report, _ = _built_once(error, "PKG_CONFIG_ALLOW_SYSTEM_LIBS=1")
    assert report.code == 0


def test_a_projects_own_werror_lets_a_newer_compilers_warning_through(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    monkeypatch.delenv("CXXFLAGS", raising=False)
    error = (
        "g++ -Werror -flto=auto\n"
        "a.h:214:8: error: type 'struct A' violates the C++ One Definition Rule [-Werror=odr]\n"
    )
    ending = "lto1: all warnings being treated as errors\n"
    report, calls = _built_once(error + ending, "CXXFLAGS=-O2 -Wno-error=odr")
    assert report.code == 0
    assert not any(word.startswith("CFLAGS=") for argv in calls for word in argv)
    in_c = "a.c:1:2: error: unused variable 'x' [-Werror=unused-variable]\ncc1: " + ending
    assert _built_once(in_c, "CFLAGS=-O2 -Wno-error=unused-variable")[0].code == 0
    # Asked for by name, the error is meant
    assert _built_once(error, "never")[0].code
    wrong = "a.cpp:1:2: error: no return statement [-Werror=return-type]\n" + ending
    _, calls = _built_once(wrong, "never")
    assert not any("return-type" in word for argv in calls for word in argv)


def _rpy2(monkeypatch, word, error, *, builds=True):
    """A project whose last release uses a name that the library here is too old to have."""
    looked = []
    monkeypatch.setattr(runner, "releases_of", lambda name: [])
    monkeypatch.setattr(
        runner, "release_without", lambda name, missing: looked.append(missing) or "3.6.5"
    )
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if not builds and "rpy2==3.6.5" not in argv:
            log.write(error.encode())
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "rpy2", word],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(n, OFFICIAL) for n in names],
        load=lambda python, project: "" if "rpy2==3.6.5" in calls[-1] or not builds else error,
        read=lambda command: {},
    )
    return report, calls, looked


def test_a_release_from_before_what_the_library_lacks_is_installed(monkeypatch):
    error = "ImportError: /x/_api.abi3.so: undefined symbol: R_ClosureEnv"
    report, calls, looked = _rpy2(monkeypatch, "rpy2", error)
    assert report.code == 0 and "rpy2==3.6.5" in calls[-1] and looked == ["R_ClosureEnv"]
    assert not report.not_loading and "rpy2==3.6.5 was installed" in " ".join(report.advice)
    # Not when the user chose the release, and not for a name of Python or of C++
    report, calls, looked = _rpy2(monkeypatch, "rpy2==3.6.7", error)
    assert report.not_loading and not looked
    for name in ("PyUnicode_New", "_PyLong_New", "_ZN3foo3barEv"):
        assert not _rpy2(monkeypatch, "rpy2", f"undefined symbol: {name}")[2]


@pytest.mark.parametrize(
    "error",
    [
        "a.c:1:2: error: 'VK_NEW' undeclared (first use in this function)\n",
        "a.cpp:1:2: error: \u2018VK_NEW\u2019 was not declared in this scope\n",
        "a.c:1:2: error: implicit declaration of function \u2018VK_NEW\u2019\n",
        "ld: a.o: undefined reference to `VK_NEW'\n",
    ],
)
def test_it_is_installed_too_when_the_last_one_does_not_compile(monkeypatch, error):
    report, _, looked = _rpy2(monkeypatch, "rpy2", error, builds=False)
    assert report.code == 0 and looked == ["VK_NEW"]


def test_a_warning_in_a_header_goes_to_the_language_that_was_compiled(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    error = (
        "-- Check for working CXX compiler: /usr/bin/g++\n"
        "safe_math.h:11:47: error: comparison of promoted [-Werror=sign-compare]\n"
        "cc1: all warnings being treated as errors\n"
    )
    assert _built_once(error, "CFLAGS=-O2 -Wno-error=sign-compare")[0].code == 0


def test_a_makefile_without_an_order_is_run_one_job_at_a_time(monkeypatch):
    error = "Fatal error: can't create ../build/a.o: No such file or directory\n"
    monkeypatch.setenv("MAKEFLAGS", "-j2")
    assert _built_once(error, "MAKEFLAGS=-j1")[0].code == 0
    monkeypatch.delenv("MAKEFLAGS")
    report, calls = _built_once(error, "never")
    assert report.code and not any("MAKEFLAGS=-j1" in call for call in calls)


def test_a_source_from_before_the_newest_tools_gets_the_ones_before():
    errors = [
        "/x/pybind11/pybind11.h:2693:25: error: static assertion failed: def_property\n",
        "a.pyx:3:8: undeclared name not builtin: long\n",
    ]
    seen = []

    def execute(argv, log):
        file = next((w.partition("=")[2] for w in argv if w.startswith("PIP_BUILD_CONS")), "")
        limits = Path(file).read_text().split() if file else []
        seen.append(limits)
        if "old" in argv and len(limits) < len(errors):
            log.write(errors[len(limits)].encode())
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == 0 and seen[-1] == ["pybind11<3", "Cython<3.1"]


def test_a_short_build_does_not_wait_for_a_long_one(monkeypatch):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    small_is_built = Event()
    tries = []

    def execute(argv, log):
        if argv[-1] == "big" and "wheel" in argv:
            assert small_is_built.wait(20)  # its second try, with the first of the other going on
        if argv[-1] == "small" and "wheel" in argv:
            tries.append(argv)
            if len(tries) == 1:
                log.write(b"a.c:1:10: fatal error: curl/curl.h: No such file or directory\n")
                log.flush()
                return 1
            small_is_built.set()
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "big", "--no-binary", "small", "big", "small"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == 0 and len(tries) == 2


def test_what_one_brings_is_for_another_that_had_nothing_left_to_try(monkeypatch):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({"one": ("libgsl-dev", "error: some library is missing"), "two": NEED_GSL})
    assert machine.run(THREE).code == 0


def test_a_module_in_the_other_folder_of_libraries_is_imported(tmp_path):
    code = runner._IMPORTS.replace("importlib.metadata.files(sys.argv[1])", "FILES")
    (tmp_path / "align.py").write_text("import nowhere\n")
    file = "../../../lib64/python3.13/site-packages/align.py"
    start = f"import sys; sys.path.insert(0, {str(tmp_path)!r})\nfrom pathlib import Path\n"
    argv = [sys.executable, "-c", f"{start}FILES = [Path({file!r})]\n{code}"]
    done = subprocess.run(argv, capture_output=True, text=True, check=False)
    assert "No module named 'nowhere'" in done.stderr


def test_a_library_beside_its_module_is_told_with_its_folder(tmp_path):
    folder = tmp_path / "lib" / "python3.13" / "site-packages"
    folder.mkdir(parents=True)
    (folder / "libsimgrid.so.4.1").touch()
    error = "ImportError: libsimgrid.so.4.1: cannot open shared object file: No such file"

    def load(python, project):
        return "" if str(folder) in runner.os.environ.get("LD_LIBRARY_PATH", "") else error

    report = runner.run(
        [f"{tmp_path}/bin/python3", "-m", "pip", "install", "--no-binary", "simgrid", "simgrid"],
        DEBIAN,
        install=True,
        execute=lambda argv, log: 0,
        check=lambda names: [Check(name, OFFICIAL, installed="1") for name in names],
        load=load,
        read=lambda command: {},
    )
    assert f"LD_LIBRARY_PATH={folder}`" in " ".join(report.advice)


def test_blas_comes_with_its_interface_for_c_on_opensuse():
    for distro, both in (("opensuse:16.0", True), ("debian:13", False)):
        here = find_distro(distro, "x86_64")
        lapack = provider("-llapack", here)
        forecast = runner._forecast({"liblapack-dev": lapack}, ["-llapack"], here)
        assert lapack in forecast.now
        assert ("openblas-common-devel" in forecast.now) is both


@pytest.mark.parametrize(
    "error",
    [
        "m.h:94:13: note: \u2018bool\u2019 is a keyword with \u2018-std=c23\u2019 onwards\n",
        "a.c:3:20: error: too many arguments to function \u2018f\u2019; expected 0, have 1\n",
        "a.c:1:7: error: cannot use keyword 'false' as enumeration constant\n",
    ],
)
def test_a_source_from_before_c23_is_read_as_the_c_it_was(monkeypatch, error):
    monkeypatch.delenv("CFLAGS", raising=False)
    assert _built_once(error, "CFLAGS=-O2 -std=gnu17")[0].code == 0


def test_what_an_older_cython_wrote_is_written_again():
    error = "enet.c:9:2: error: too few arguments to function \u2018_PyLong_AsByteArray\u2019\n"
    assert _built_once(error, "CYTHON_FORCE_REGEN=1")[0].code == 0


def test_a_rust_project_with_bindgen_gets_clang_before_its_first_build():
    suse = find_distro("opensuse:16.0", "x86_64")
    assert {"libclang13", "clang21"} <= runner._forecast({}, ["crate:clang-sys"], suse).now
    here = runner._forecast({}, ["crate:clang-sys"], DEBIAN).now
    assert here == {"libclang-dev"}


def test_a_rust_project_gets_what_its_crates_need_before_its_first_build():
    """A failure of dora-rs came after 14 minutes: its OpenSSL is compiled too, and perl does it."""
    suse = find_distro("opensuse:16.0", "x86_64")
    now = runner._forecast({}, ["crate:openssl-sys", "crate:openssl-src"], suse).now
    assert {"perl", "libopenssl-devel"} <= now


def test_what_was_built_is_installed_before_the_longest_ends(monkeypatch, capsys):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    monkeypatch.setattr(runner, "PATIENCE", 0.1)
    monkeypatch.setattr(runner, "_settle", lambda *_: ("", b""))
    machine = Wide({})
    plain = machine.execute

    def execute(argv, log):
        if "wheel" in argv and argv[-1] == "two":
            time.sleep(0.6)
        return plain(argv, log)

    monkeypatch.setattr(machine, "execute", execute)
    report = machine.run(THREE)
    early = [word for word in THREE if word != "two"]
    assert report.code == 0 and early in machine.calls and machine.calls[-1] == THREE
    assert "installed so far: one three" in capsys.readouterr().err


def test_what_was_built_does_not_wait_for_the_versions_of_all(monkeypatch, capsys):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    monkeypatch.setattr(runner, "PATIENCE", 0.1)
    ended = threading.Event()
    monkeypatch.setattr(runner, "_settle", lambda *_: (ended.wait(20), ("", b""))[1])
    machine = Wide({})
    plain = machine.execute

    def execute(argv, log):
        if "wheel" in argv and argv[-1] == "one":  # the first, while a third waits for its turn
            time.sleep(0.6)
            ended.set()
        return plain(argv, log)

    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(THREE).code == 0
    assert "installed so far: two three" in capsys.readouterr().err


def test_a_build_without_memory_has_one_compiler_at_last(monkeypatch):
    for name in ("CFLAGS", "CXXFLAGS", "MAKEFLAGS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)  # nor flock, to wait with
    killed = "g++: fatal error: Killed signal terminated program cc1plus\n"
    machine = Machine({"one": killed})
    machine.run(["pip", "install", "--no-binary", "a", "a"])
    last = [call for call in machine.calls if "a" in call][-1]
    assert {"MAKEFLAGS=-j1", "CMAKE_BUILD_PARALLEL_LEVEL=1"} <= set(last)


def test_a_header_in_a_folder_of_its_own_is_told_to_the_build(monkeypatch, tmp_path):
    """multipers looks for Eigen/Core, and it is in /usr/include/eigen3."""
    for name in ("CFLAGS", "CXXFLAGS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runner, "_HEADERS", tmp_path)
    folder, calls = tmp_path / "eigen3", []

    def execute(argv, log):
        if "libeigen3-dev" in argv:
            (folder / "Eigen").mkdir(parents=True)
            (folder / "Eigen/Core").touch()
        if argv[-1] != "a" or "pip" not in argv:
            return 0
        calls.append(" ".join(argv))
        if f"-idirafter {folder}" in calls[-1]:
            return 0
        log.write(b"a.hpp:1:10: fatal error: Eigen/Core: No such file or directory\n")
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    report = machine.run(["pip", "install", "--no-binary", "a", "a"])
    assert report.code == 0 and "libeigen3-dev" in report.installed and len(calls) == 2


def test_a_header_that_is_in_more_folders_is_in_none(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "_HEADERS", tmp_path)
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "x.h").touch()
    (tmp_path / "one/y.h").touch()
    assert runner._folder_with("x.h") == "" and runner._folder_with("../one/y.h") == ""
    assert runner._folder_with("y.h") == str(tmp_path / "one")
    (tmp_path / "y.h").touch()
    assert runner._folder_with("y.h") == ""


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
@pytest.mark.parametrize(
    "killed",
    [
        'echo "g++: fatal error: Killed signal terminated program cc1plus" >&2; exit 1',
        "kill -9 $$",
        "exit 255",  # ccache, when the clang that it called was killed
    ],
)
def test_only_the_source_without_memory_is_compiled_again_and_alone(monkeypatch, tmp_path, killed):
    """multipers: three of its sources have no place beside others, and each one ended it all."""
    for name in ("CFLAGS", "CXXFLAGS", "MAKEFLAGS"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "g++").write_text(
        f"""#!/bin/sh
echo "$1" >> {tmp_path}/log
[ "$1" != big.cpp ] || [ "$(ls {tmp_path}/busy)" = "" ] && [ "$1" = big.cpp ] && exit 0
if [ "$1" = big.cpp ]; then
    {killed}
fi
[ "$1" != bad.cpp ] || {{ echo "bad.cpp: error: no" >&2; exit 3; }}
sleep 0.6; rm {tmp_path}/busy/$1
"""
    )
    (tmp_path / "g++").chmod(0o755)
    (tmp_path / "busy").mkdir()
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    codes, said = [], []

    def execute(argv, log):
        if argv[-1] != "a" or "pip" not in argv:
            return 0
        environment = argv[: argv.index("pip")]
        for name in ("one.cpp", "two.cpp"):
            (tmp_path / "busy" / name).touch()
        builds = [
            subprocess.Popen([*environment, "g++", name], stderr=subprocess.PIPE)
            for name in ("one.cpp", "two.cpp", "big.cpp", "bad.cpp")
        ]
        said.append([one.communicate()[1] for one in builds])
        codes.append([one.returncode for one in builds])
        log.write(said[-1][2] or b"unable to execute command: Killed" if codes[-1][2] else b"")
        log.flush()
        return codes[-1][2]

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "a", "a"]).code == 0
    # At first as always; then only that source is compiled twice, and what fails says it as before
    assert codes in (
        [[0, 0, 1, 3], [0, 0, 0, 3]],
        [[0, 0, -9, 3], [0, 0, 0, 3]],
        [[0, 0, 255, 3], [0, 0, 0, 3]],
    )
    assert said[1][2] == b"" and said[1][3] == b"bad.cpp: error: no\n"
    assert (tmp_path / "log").read_text().split().count("big.cpp") == 3


def test_a_compiler_without_memory_has_the_last_word_on_its_size(monkeypatch, tmp_path):
    """diode adds an -O3 of its own after the flags that it is given."""
    for name in ("CFLAGS", "CXXFLAGS", "MAKEFLAGS"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "g++").write_text('#!/bin/sh\necho "$@"\n')
    (tmp_path / "g++").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    said = []

    def execute(argv, log):
        if argv[-1] == "a" and "env" in argv:
            line = [*argv[: argv.index("pip")], "g++", "-O3", "a.cpp"]
            said.append(subprocess.run(line, capture_output=True, text=True).stdout.split())
        log.write(b"" if "-O1" in (said or [[]])[-1] else b"virtual memory exhausted: no\n")
        log.flush()
        return 0 if "-O1" in (said or [[]])[-1] else 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "a", "a"]).code == 0
    assert said[0] == ["-O3", "a.cpp"]
    assert said[1:] == [["-O3", "a.cpp", "-g0", "-O1", "-fno-lto", "-g0", "-O1"]]


def test_a_build_with_torch_has_the_release_that_will_be_installed(monkeypatch):
    monkeypatch.delenv("CMAKE_TOOLCHAIN_FILE", raising=False)
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    seen = {}
    ended = threading.Event()

    def settle(command, folder, execute):
        ended.wait(20)
        pins = Path(folder, "pins.txt")
        pins.write_text("numpy==2.5\ntorch==2.10.0\n")
        return str(pins), b""

    machine = Wide({})
    plain = machine.execute

    def execute(argv, log):
        if "wheel" in argv:
            given = dict(word.split("=", 1) for word in argv if re.match("(PIP|CMAKE)_", word))
            seen[argv[-1]] = {name: Path(file).read_text() for name, file in given.items()}
            if len(seen) == 2:
                ended.set()  # the other two did not wait for it
        return plain(argv, log)

    monkeypatch.setattr(runner, "_settle", settle)
    monkeypatch.setattr(machine, "execute", execute)
    machine.sources = {"pypi:one": ["cmake-in-wheel:torch"]}
    report = machine.run(THREE)
    assert report.code == 0 and list(seen)[-1] == "one" and seen["two"] == seen["three"] == {}
    limit = "torch==2.10.0\n"
    assert seen["one"] == {
        "CMAKE_TOOLCHAIN_FILE": runner.IN_WHEELS,
        "PIP_BUILD_CONSTRAINT": limit,
        "PIP_CONSTRAINT": limit,
    }
    assert not any("CMAKE_TOOLCHAIN" in line or "PIP_" in line for line in report.advice)


@pytest.mark.parametrize("alone", [False, True])
def test_a_build_that_did_not_declare_torch_gets_the_release_that_will_be_installed(
    monkeypatch, alone
):
    """aihwkit: it has PyTorch among what it needs to run, and not among what its build needs."""
    monkeypatch.delenv("CMAKE_TOOLCHAIN_FILE", raising=False)
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    here, seen, calls = [], [], []

    def settle(command, folder, execute):
        pins = Path(folder, "pins.txt")
        pins.write_text("numpy==2.5\ntorch==2.10.0\n")
        return str(pins), b""

    machine = Wide({})
    plain = machine.execute

    def execute(argv, log):
        calls.append(list(argv))
        if "torch==2.10.0" in argv:
            here.append("/v/torch")
            return 0
        mine = argv[-1] == "one" and ("wheel" in argv or alone)
        if mine:
            given = [word.partition("=")[2] for word in argv if word.startswith("CMAKE_TOOL")]
            seen.append(Path(given[0]).read_text() if given else "")
            if "/v/torch" not in seen[-1]:
                log.write(
                    b"  Could not find T_DIR using the following files:\n torch/extension.h\n"
                )
                log.flush()
                return 1
        return plain(argv, log)

    monkeypatch.setattr(runner, "_settle", settle)
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "".join(here[:1]))
    monkeypatch.setattr(machine, "execute", execute)
    report = machine.run(["pip", "install", "--no-binary", "one", "one"] if alone else THREE)
    assert report.code == 0 and seen[0] == ""
    assert "list(APPEND CMAKE_PREFIX_PATH [=[/v/torch]=])" in seen[1]
    assert len([argv for argv in calls if "torch==2.10.0" in argv]) == 1


def test_what_a_project_forgot_to_declare_is_not_looked_for_among_packages(monkeypatch):
    """aihwkit's build was tried again each time that another project got a package."""
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({"two": NEED_ZLIB, "three": NEED_GSL})
    plain, tried = machine.execute, []
    order, apart = [], threading.Event()

    def execute(argv, log):
        first = "wheel" in argv and "--no-build-isolation" not in argv
        if first and argv[-1] == "one" and "one" not in machine.built:
            tried.append(argv)
            log.write(b"ModuleNotFoundError: No module named 'numpy'\n")
            log.flush()
            return 1
        if "--no-build-isolation" in argv:
            apart.set()
        if argv[-1] == "three" and "wheel" in argv:
            order.append(apart.wait(20))  # it did not wait for the longest to end
        return plain(argv, log)

    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(THREE).code == 0
    assert len(tried) == 1 and all(order) and "numpy" in machine.brought[0]


def test_the_others_are_built_while_torch_is_installed(monkeypatch):
    """It took 8 minutes, and a project that was ready to be tried again waited for it."""
    monkeypatch.delenv("CMAKE_TOOLCHAIN_FILE", raising=False)
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    here, order, others = [], [], threading.Event()

    def settle(command, folder, execute):
        pins = Path(folder, "pins.txt")
        pins.write_text("torch==2.10.0\n")
        return str(pins), b""

    machine = Wide({})
    plain = machine.execute

    def execute(argv, log):
        if "torch==2.10.0" in argv and "wheel" not in argv:
            order.append("others" if others.wait(20) else "nothing")
            here.append("/v/torch")
        elif argv[-1] == "one" and "wheel" in argv and not here:
            log.write(b"torch/extension.h: No such file\n")
            log.flush()
            return 1
        elif argv[-1] == "three" and "wheel" in argv:
            others.set()
        return plain(argv, log)

    monkeypatch.setattr(runner, "_settle", settle)
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "".join(here[:1]))
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(THREE).code == 0 and order == ["others"]


def test_a_build_says_no_more_than_once_that_it_lacks_torch(monkeypatch):
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "")
    monkeypatch.setattr(runner, "_settle", lambda command, folder, execute: ("", b""))
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        log.write(b"fatal error: torch/extension.h: No such file or directory\n")
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "one", "one"]).code == 1
    assert len([argv for argv in calls if argv[-1] == "torch"]) == 1 and len(calls) < 8


def test_the_folder_of_a_module_is_found_without_importing_it():
    assert Path(runner._folder_of(sys.executable, "pytest")).name == "pytest"
    assert runner._folder_of(sys.executable, "no_such_module") == ""
    assert runner._folder_of("/no/python", "pytest") == ""


@pytest.mark.skipif(not shutil.which("cmake"), reason="it asks CMake itself")
def test_cmake_finds_what_pip_brought_for_the_build(tmp_path):
    env = tmp_path / "pip-build-env-x" / "overlay"
    package = env / "lib64/python3.13/site-packages/torch/share/cmake/Torch"
    package.mkdir(parents=True)
    (package / "TorchConfig.cmake").write_text("set(Torch_FOUND 1)\n")
    (tmp_path / "in-wheels.cmake").write_text(runner.IN_WHEELS)
    (tmp_path / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.15)\nproject(a NONE)\nfind_package(Torch REQUIRED)\n"
    )
    given = {"CMAKE_TOOLCHAIN_FILE": str(tmp_path / "in-wheels.cmake")}
    path = {"PATH": f"{env}/bin:{os.environ['PATH']}"}
    line = ["cmake", "-S", str(tmp_path), "-B", str(tmp_path / "b")]
    assert subprocess.run(line, env=os.environ | path, capture_output=True).returncode
    shutil.rmtree(tmp_path / "b")
    assert not subprocess.run(line, env=os.environ | path | given, capture_output=True).returncode


def test_a_rust_project_whose_compiler_was_stopped_is_built_one_crate_at_a_time(monkeypatch):
    monkeypatch.setenv("CARGO_BUILD_JOBS", "8")
    seen = []

    def execute(argv, log):
        if argv[-1] != "a":
            return 0  # not the project: what it needs
        seen.append("CARGO_BUILD_JOBS=1" in argv)
        log.write(
            b"process didn't exit successfully: `rustc --crate-name a` (signal: 9, SIGKILL)\n"
        )
        log.flush()
        return 0 if seen[-1] else 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "a", "a"]).code == 0
    assert seen == [False, True]


RUST_KILLED = (
    b"error: could not compile `a` (lib)\n"
    b"  process didn't exit successfully: `/x/rustc --crate-name a` (signal: 9, SIGKILL: kill)\n"
)


def test_a_crate_without_memory_is_built_with_less_and_only_once(monkeypatch):
    """raygeo: two builds of 23 and 41 minutes ended the same, and others were left without time."""
    monkeypatch.setenv("CARGO_PROFILE_RELEASE_OPT_LEVEL", "3")
    tries = []

    def execute(argv, log):
        if argv[-1] != "a":
            return 0
        tries.append([word for word in argv if word.startswith("CARGO_")])
        log.write(RUST_KILLED)
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "a", "a"]).code == 1
    assert tries == [
        [],
        [
            "CARGO_BUILD_JOBS=1",
            "CARGO_PROFILE_RELEASE_LTO=off",
            "CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16",
            "CARGO_PROFILE_RELEASE_DEBUG=0",
            "CARGO_PROFILE_RELEASE_OPT_LEVEL=1",
        ],
    ]


def test_a_crate_that_was_built_with_less_says_so(monkeypatch):
    tries = []

    def execute(argv, log):
        if argv[-1] != "a":
            return 0
        tries.append(argv)
        if "CARGO_PROFILE_RELEASE_OPT_LEVEL=1" in argv:
            return 0
        log.write(RUST_KILLED)
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    report = machine.run(["pip", "install", "--no-binary", "a", "a"])
    assert report.code == 0 and any("OPT_LEVEL=1" in line for line in report.advice)


def test_a_compiler_of_c_stopped_in_a_rust_project_keeps_the_way_of_c():
    said = "`cc -O3 a.c` (signal: 9, SIGKILL: kill)"
    assert runner._NO_MEMORY.search(said) and not runner._NO_MEMORY_IN_RUST.search(said)


def test_clang_gets_its_own_openmp(monkeypatch, tmp_path):
    """multipers: GCC has no memory for it, and with clang CMake found no OpenMP."""
    for name in ("clang++", "g++"):
        (tmp_path / name).touch(mode=0o755)
    which = shutil.which
    monkeypatch.setattr(
        runner.shutil, "which", lambda n: which(n, path=str(tmp_path) if "+" in n else None)
    )
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if argv[-1] != "a" or "pip" not in argv or any("libomp-dev" in call for call in calls):
            return 0
        clang = "-O1" in " ".join(argv)
        log.write(b"Could NOT find OpenMP_CXX (missing: OpenMP_CXX_FLAGS)\n" if clang else b"")
        log.write(b"" if clang else b"g++: fatal error: Killed signal terminated program cc1plus\n")
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    report = machine.run(["pip", "install", "--no-binary", "a", "a"])
    assert report.code == 0 and "libomp-dev" in report.installed
    assert any("and clang++" in line for line in report.advice)


@pytest.mark.parametrize("takes", ["clang++", "g++"])
def test_when_gcc_has_no_memory_clang_compiles_and_gcc_what_clang_refuses(
    monkeypatch, tmp_path, takes
):
    for name in ("CFLAGS", "CXXFLAGS", "MAKEFLAGS"):
        monkeypatch.delenv(name, raising=False)

    def program(name):
        (tmp_path / name).write_text(f'#!/bin/sh\necho {name} "$@"\n')
        (tmp_path / name).chmod(0o755)

    program("g++")
    monkeypatch.setenv("PATH", f"{tmp_path}:/bin:/usr/bin")
    which = shutil.which
    monkeypatch.setattr(
        runner.shutil, "which", lambda n: which(n, path=str(tmp_path) if "clang" in n else None)
    )
    used = []

    def execute(argv, log):
        if "apt-get" in argv and "clang" in argv:
            program("clang++")
        if argv[-1] != "a" or "pip" not in argv:
            return 0
        line = [*argv[: argv.index("pip")], "g++", "-O3"]
        used.append(subprocess.run(line, capture_output=True, text=True).stdout.split()[0])
        if used[-1] == takes and "-O1" in " ".join(argv):
            return 0
        clang = used[-1] == "clang++"
        log.write(b"error: unknown\n" if clang else b"g++: fatal error: Killed signal terminated")
        log.write(b"" if clang else b" program cc1plus\n")
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    report = machine.run(["pip", "install", "--no-binary", "a", "a"])
    assert report.code == 0 and "clang" in report.installed
    assert used == ["g++", "g++", "clang++", "g++"][: 3 if takes == "clang++" else 4]
    assert any("and clang++" in line for line in report.advice) is (takes == "clang++")


def test_what_a_project_says_in_its_own_words_is_tried():
    got = []
    error = "RuntimeError: the build requires CFITSIO development metadata; install it\n"

    def execute(argv, log):
        if "apt-get" in argv and "install" in argv:
            got.extend(word for word in argv if re.match("lib(?!c6-dev)", word))
        if "old" in argv and "libcfitsio-dev" not in got:
            log.write(error.encode())
            log.flush()
            return 1
        return 0

    def tried(install):
        return runner.run(
            ["pip", "install", "--no-binary", "old", "old"],
            DEBIAN,
            install=install,
            execute=execute,
            check=lambda names: [Check(name, OFFICIAL) for name in names],
            load=lambda python, project: "",
            read=lambda command: {},
        )

    assert tried(False).code  # it is not an answer, only something to try
    assert not got
    assert tried(True).code == 0
    assert got == ["libcfitsio-dev"]


def test_a_warning_that_the_flags_of_the_build_turn_on_again(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    error = (
        "a.c:1:2: error: too long [-Werror=unterminated-string-initialization]\n"
        "cc1: all warnings being treated as errors\n"
    )
    flag = "-Wno-error=unterminated-string-initialization"
    report, calls = _built_once(error, f"PKGPLS_LAST={flag}")
    assert report.code == 0
    last = next(argv for argv in calls if f"PKGPLS_LAST={flag}" in argv)
    assert any(word.startswith("PATH=") and "pkgpls-cc-" in word for word in last)
    assert any(flag in line and "PKGPLS_LAST" not in line for line in report.advice)


def test_flags_that_took_the_place_of_those_of_a_makefile_come_after_them(monkeypatch):
    for name in ("CFLAGS", "CXXFLAGS"):
        monkeypatch.delenv(name, raising=False)
    said = []
    forgot = "note: 'x' is defined in header '<cstdint>'; this is probably fixable by adding"
    forgot += " '#include <cstdint>'\n"

    def execute(argv, log):
        if "old" not in argv:
            return 0
        said.append([word for word in argv if word.startswith(("CXXFLAGS=", "PKGPLS_LAST="))])
        error = "ld: relocation against `.rodata' can not be used; recompile with -fPIC\n"
        log.write(({1: forgot, 2: error}.get(len(said), "")).encode())
        log.flush()
        return int(len(said) < 3)

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == 0
    assert said == [
        [],
        ["CXXFLAGS=-O2 -include cstdint"],
        ["PKGPLS_LAST=-include cstdint"],
    ]


def test_the_compiler_is_given_the_last_word(tmp_path):
    real, wrapper = tmp_path / "real", tmp_path / "gcc"
    real.write_text('#!/bin/sh\necho "$@"\n')
    wrapper.write_text(
        runner._PATIENT.format(
            cython=runner._CYTHON,
            cpp="",
            alone=runner._ALONE,
            lock=tmp_path / "lock",
            program=real,
            first="",
            less="-g0",
            last="$PKGPLS_LAST",
        )
    )
    for file in (real, wrapper):
        file.chmod(0o755)
    said = subprocess.run(
        [wrapper, "-Werror", "a.c"],
        env={**os.environ, "PKGPLS_LAST": "-Wno-error=x -Wno-error=y"},
        capture_output=True,
        text=True,
        check=True,
    )
    assert said.stdout.split() == ["-Werror", "a.c", "-Wno-error=x", "-Wno-error=y"]


def test_the_bindings_of_gdal_fit_the_library_that_is_here():
    limits = []
    error = (
        "Exception: Python bindings of GDAL 3.13.4 require at least libgdal 3.13.4,"
        " but 3.11.3 was found\n"
    )

    def execute(argv, log):
        limited = [word for word in argv if word.startswith("PIP_CONSTRAINT=")]
        limits.extend(Path(word.partition("=")[2]).read_text() for word in limited)
        if "old" in argv and not limited:
            log.write(error.encode())
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == 0
    assert limits == ["gdal<=3.11.3\n"]
    assert any("gdal<=3.11.3" in line for line in report.advice)


LEFT_OUT = "".join(
    f"Discarding https://files.pythonhosted.org/packages/cb/adani-{version}.tar.gz (from"
    " https://pypi.org/simple/adani/) (requires-python:>=3.8): Requested adani from"
    f" https://files.pythonhosted.org/packages/cb/adani-{version}.tar.gz (from"
    f" https://pypi.org/simple/adani/) has inconsistent version: expected '{version}', but"
    " metadata has '0+unknown'\n"
    for version in ("1.1.0", "1.0.8")
)


@pytest.mark.parametrize("builds", [True, False])
def test_a_release_that_pip_left_out_is_built_in_a_folder_of_its_name(monkeypatch, builds):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as files:
        info = tarfile.TarInfo("adani-abc/setup.py")
        files.addfile(info, io.BytesIO(b""))
    asked, folders = [], []

    def source_of(name, version=""):
        asked.append((name, version))
        return data.getvalue()

    def execute(argv, log):
        folder = next((word for word in argv if word.endswith("/adani-1.1.0")), "")
        if folder:
            folders.append(Path(folder, "setup.py").is_file())
            return 0 if builds else 1
        if "adani" in argv:
            log.write(LEFT_OUT.encode())
            log.flush()
        return 0

    monkeypatch.setattr(runner, "source_of", source_of)
    report = runner.run(
        ["python3", "-m", "pip", "install", "--no-binary", "adani", "adani"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert ("adani", "1.1.0") in asked
    assert folders
    assert all(folders)
    said = "was built from a folder named adani-1.1.0" if builds else "pip left out adani 1.1.0"
    assert any(said in line for line in report.advice)


@pytest.mark.parametrize("ends", ["", "error: something else\n"])
def test_what_was_solved_on_the_way_is_not_told_at_the_end(ends):
    """The GDAL of pygeoprocessing was one line of advice, and three that led elsewhere."""
    error = (
        "Exception: Python bindings of GDAL 3.13.4 require at least libgdal 3.13.4,"
        " but 3.11.3 was found\n"
        "CMake Error: Could not find a package configuration file provided by"
        ' "Nothing_that_is_packaged" with any of\n'
    )

    def execute(argv, log):
        if "old" not in argv:
            return 0
        limited = any(word.startswith("PIP_CONSTRAINT=") for word in argv)
        log.write((ends if limited else error).encode())
        log.flush()
        return int(not limited or bool(ends))

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == int(bool(ends))
    assert not report.unknown
    assert not any("build libgdal from source" in line for line in report.advice)
    assert any("gdal<=3.11.3" in line for line in report.advice)


def test_a_project_older_than_the_cpp_of_pytorch_is_compiled_with_it(monkeypatch, tmp_path):
    """torchopt asks CMake for C++17, that comes after the flags that a build is given."""
    for name in ("gcc", "g++"):
        (tmp_path / name).write_text('#!/bin/sh\necho "$@"\n')
        (tmp_path / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    error = "torch/all.h:9:2: error: #error C++20 or later compatible compiler is required to use"
    report, calls = _built_once(f"{error} PyTorch.\n", "PKGPLS_LAST_CPP=-std=c++20")
    assert report.code == 0
    assert any("-std=c++20" in line for line in report.advice)
    assert "PKGPLS_LAST_CPP=-std=c++20" in calls[-1]


def test_only_cpp_is_given_the_flags_of_cpp(monkeypatch, tmp_path):
    for name in ("gcc", "g++"):
        (tmp_path / name).write_text('#!/bin/sh\necho "$@"\n')
        (tmp_path / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    said = []

    def execute(argv, log):
        if "old" not in argv or "env" not in argv:
            log.write(b"a.h:1:2: error: #error C++20 or later compatible compiler is required\n")
            log.flush()
            return int("old" in argv)
        for name in ("gcc", "g++"):
            line = [*argv[: argv.index("pip")], name, "-std=c++17", "a"]
            said.append(subprocess.run(line, capture_output=True, text=True).stdout.split())
        return 0

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "old", "old"]).code == 0
    assert said == [["-std=c++17", "a"], ["-std=c++17", "a", "-std=c++20"]]


NOT_IMPLEMENTED = "_ZN3c1019NotImplementedErrorC1ENS_14SourceLocationE"


@pytest.mark.parametrize(
    ("symbol", "flag"),
    [
        (f"{NOT_IMPLEMENTED}Ss", "-D_GLIBCXX_USE_CXX11_ABI=1"),
        (f"{NOT_IMPLEMENTED}NSt7__cxx1112basic_stringIcEE", "-D_GLIBCXX_USE_CXX11_ABI=0"),
        ("_ZN3c105ErrorE", None),
        ("_ZN5other4nameESs", None),
    ],
)
def test_a_module_is_built_for_the_strings_of_the_pytorch_that_is_here(monkeypatch, symbol, flag):
    """torchopt asks for the old ones in its CMakeLists.txt, and PyTorch has the new ones."""
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: True)
    monkeypatch.setattr(runner, "_lost_its_modules", lambda python, project: False)
    builds = []

    def execute(argv, log):
        if "wheel" in argv:
            builds.append([word for word in argv if word.startswith("PKGPLS_LAST_CPP=")])
            Path(argv[argv.index("--wheel-dir") + 1], "old.whl").touch()
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "" if builds else f"_C.so: undefined symbol: {symbol}",
        read=lambda command: {},
    )
    assert builds == ([[f"PKGPLS_LAST_CPP={flag}"]] if flag else [])
    assert bool(report.not_loading) is not bool(flag)


def test_a_library_and_its_header_of_the_same_name_are_needed_from_the_start():
    """scylla-driver goes on without libev and says nothing. Many packages have an ev.h."""
    assert runner._forecast({}, ["ev.h", "-lev", "compiled"], DEBIAN).now == {"libev-dev"}
    assert not runner._forecast({}, ["-lev", "compiled"], DEBIAN).now


OF_ANOTHER_TIME = "Error compiling Cython file:\nCall with wrong number of arguments\n"


@pytest.mark.parametrize(
    ("day", "takes", "said", "works"),
    [
        ("2025-12-04", True, OF_ANOTHER_TIME, True),  # mlinsights, with scikit-learn 1.10
        ("2025-12-04", True, "x.cpp:3:5: error: no member named 'y' in 'z'\n", True),
        ("2025-12-04", True, "x.c:3:5: fatal error: zz9.h: No such file or directory\n", False),
        ("2025-12-04", False, OF_ANOTHER_TIME, False),  # a pip from before 26
        ("", True, OF_ANOTHER_TIME, False),  # an index that does not say it
    ],
)
def test_a_source_that_newer_releases_broke_is_built_with_those_of_its_time(
    monkeypatch, day, takes, said, works
):
    monkeypatch.setattr(runner, "released", lambda project, version: day)
    monkeypatch.setattr(runner, "_takes_a_day", lambda python: takes)
    monkeypatch.setattr(runner, "_version_of", lambda python: "313")
    given = "PIP_UPLOADED_PRIOR_TO=2025-12-07"
    ran = []

    def execute(argv, log):
        if "--no-binary" in argv:
            ran.append(given in argv)
            if given not in argv:
                log.write(said.encode())
                log.flush()
                return 1
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old==1.0"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:old": []},  # it was read, and asks the system for nothing
    )
    assert (True in ran) is works
    assert (report.code == 0) is works
    assert any(given in line for line in report.advice) is works


def test_what_a_build_was_given_is_not_told_when_it_failed_all_the_same(monkeypatch):
    """coal, alone in its command: "was built with PIP_UPLOADED_PRIOR_TO", and it was not built."""
    monkeypatch.setattr(runner, "released", lambda project, version: "2025-12-04")
    monkeypatch.setattr(runner, "_takes_a_day", lambda python: True)
    monkeypatch.setattr(runner, "_version_of", lambda python: "313")

    def execute(argv, log):
        log.write(OF_ANOTHER_TIME.encode())
        log.flush()
        return int("--no-binary" in argv)

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old==1.0"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:old": []},
    )
    assert report.code == 1 and not any("was built with" in line for line in report.advice)


@pytest.mark.parametrize(
    ("released", "day"),
    [
        ("", ""),
        ("2025-12-04", "2025-12-07"),
        ("2019-01-01", "2025-04-05"),  # and there was no Python 3.13, so no wheel for it
        ("2999-01-01", ""),  # nothing is newer than it
    ],
)
def test_the_day_of_a_source_is_not_before_its_python(monkeypatch, released, day):
    monkeypatch.setattr(runner, "_version_of", lambda python: "313")
    assert runner._day_for(released, "python3") == day


@pytest.mark.parametrize(
    ("said", "file"),
    [
        (
            'CMake Error: The source directory "/tmp/pip-install-7k66akvs/old_'
            'e0415b5c7a5b4dafbb60506d54d69163/_cmake" does not exist.',
            "_cmake",
        ),
        ("error: [Errno 2] No such file or directory: 'requirements.txt'", "requirements.txt"),
        ("cc1plus: fatal error: src/old.cpp: No such file or directory", "src/old.cpp"),
        ("include could not find requested file:\n\n    cmake/own.cmake\n", "cmake/own.cmake"),
        ("x.c:1:10: fatal error: zz9.h: No such file or directory", ""),
    ],
)
def test_a_file_that_pypi_has_not_is_looked_for_in_the_repository(monkeypatch, said, file):
    tag, looked = "git+https://github.com/who/old@1.0", []

    def tag_with(project, version, files):
        looked.extend(files)
        return file, "1.0", tag

    def execute(argv, log):
        if "--no-binary" in argv:
            log.write(said.encode())
            log.flush()
            return 1
        return 0

    monkeypatch.setattr(runner, "tag_with", tag_with)
    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert looked == ([file] if file else [])
    assert any(f"'old@{tag}'" in line for line in report.advice) is bool(file)


@pytest.mark.parametrize("at", [" @ ", "@", "[all] @ "])
def test_a_project_given_by_its_address_is_still_known_by_its_name(at):
    command = ["pip", "install", "--no-binary", "old"]
    assert runner.projects_of([*command, f"old{at}git+https://github.com/w/o@1"]) == ["pypi:old"]
    assert runner.projects_of([*command, "./here", "https://example.org/old.tar.gz"]) == []


@pytest.mark.parametrize(
    ("loads", "partial", "seconds", "imported", "hint"),
    [
        (["pypi:lxml"], {}, 90, "pypi:lxml", True),
        (["pypi:lxml"], {}, 5, "pypi:lxml", False),
        (["pypi:lxml", "pypi:cffi"], {}, 90, "pypi:lxml pypi:cffi", False),
        (["pypi:lxml", "pypi:cffi"], {"pypi:cffi": "x.c: error"}, 90, "pypi:lxml", False),
        ([], {}, 90, "", False),
    ],
)
def test_the_end_says_what_was_imported(
    capsys, monkeypatch, tmp_path, loads, partial, seconds, imported, hint
):
    from pkgpls import cli

    report = runner.Report(0, tmp_path / "log", 1, seconds, loads=loads, partial=partial)
    monkeypatch.setattr(cli, "host_distro_id", lambda: "debian:13")
    monkeypatch.setattr(runner, "run", lambda *_, **__: report)
    assert cli.main(["run", "--install", "--", "pip", "install", "x"]) == 0
    out = capsys.readouterr().out
    said = f"imported, with their compiled modules: {imported}\n"
    assert (said in out) if imported else ("imported" not in out)
    assert (cli.ALL_AT_ONCE in out) is hint


@pytest.mark.parametrize(
    ("release", "said", "added"),
    [
        ("opensuse:16.0", "  krb5 libpq5 libressl-devel postgresql-devel\n", True),
        ("tumbleweed", "  libressl-devel postgresql-devel\n", True),
        ("opensuse:16.0", "  libpq5 postgresql-devel\n", False),
        ("opensuse:16.0", "Problem: the installed libressl-devel conflicts with it\n", False),
        ("fedora:44", "  libressl-devel\n", False),
    ],
)
def test_libressl_does_not_take_the_place_of_openssl(release, said, added):
    """psycopg2-yugabytedb: after libressl-devel, zypper refuses all that needs OpenSSL itself."""
    calls = []

    def execute(argv, log):
        calls.append(argv)
        if "--dry-run" in argv:
            log.write(said.encode())
            log.flush()
        elif argv == ["make"] and len(calls) == 1:
            log.write(b"fatal error: libpq-fe.h: No such file or directory\n")
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["make"],
        find_distro(release),
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
    )
    assert ("libopenssl-devel" in report.installed) is added
    assert any("libopenssl-devel" in call for call in calls) is added
    # zypper takes what comes after the names for one more name
    tried = [call for call in calls if "--dry-run" in call]
    assert all(call.index("--dry-run") == call.index("install") + 1 for call in tried)


@pytest.mark.parametrize(
    ("module", "said"),
    [
        ("nowhere", "wants: silk._silk needs the Python module nowhere"),  # audioop, as graiax's
        ("tkinter.nowhere", ""),  # of Python itself: a part that a distribution keeps apart
        ("silk.nowhere", ""),
    ],
)
def test_what_a_compiled_module_wants_and_is_not_declared(tmp_path, module, said):
    (tmp_path / "silk").mkdir()
    (tmp_path / "silk" / "__init__.py").write_text("")
    (tmp_path / "silk" / "_silk.so").write_bytes(b"\x7fELF PyInit__silk")
    code = runner._IMPORTS.replace("importlib.metadata.files(sys.argv[1])", "FILES")
    code = code.replace("importlib.import_module(name)", "imported(name)")
    start = f"""
import importlib, sys
from pathlib import Path
sys.path.insert(0, {str(tmp_path)!r})
class At(type(Path())):
    def locate(self): return Path({str(tmp_path)!r}, self)
FILES = [At("silk/__init__.py"), At("silk/_silk.so")]
def imported(name):
    if name.endswith("._silk"):
        raise ModuleNotFoundError("No module named", name={module!r})
"""
    done = subprocess.run([sys.executable, "-c", start + code], capture_output=True, text=True)
    assert done.stderr.strip() == said


def test_a_module_that_wants_another_is_told_and_not_called_ready(capsys, monkeypatch):
    from pkgpls import cli

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "silk", "silk"],
        DEBIAN,
        install=True,
        execute=lambda argv, log: 0,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "wants: silk._silk needs the Python module audioop",
        read=lambda command: {},
    )
    assert report.code == 0 and not report.not_loading and report.wants
    monkeypatch.setattr(cli, "host_distro_id", lambda: "debian:13")
    monkeypatch.setattr(runner, "run", lambda *_, **__: report)
    cli.main(["run", "--install", "--", "pip", "install", "x"])
    out = capsys.readouterr().out
    assert "silk._silk needs the Python module audioop, which pypi:silk does not declare" in out
    assert "with their compiled modules" not in out


@pytest.mark.parametrize(
    "error",
    [
        "utils.c:397:12: error: implicit declaration of function '_PyInterpreterState_Get'; did you"
        " mean 'PyInterpreterState_Get'? [-Wimplicit-function-declaration]\n",
        "a.cpp:3:9: error: '_PyInterpreterState_Get' was not declared in this scope; did you mean"
        " 'PyInterpreterState_Get'?\n",
    ],
)
def test_a_name_that_python_made_public_is_given_to_an_older_source(monkeypatch, error):
    monkeypatch.delenv("CFLAGS", raising=False)
    given = "CFLAGS=-O2 -D_PyInterpreterState_Get=PyInterpreterState_Get"
    assert _built_once(error, given)[0].code == 0
    other = error.replace("mean 'PyInterpreterState_Get'", "mean 'PyInterpreterState_Head'")
    assert not any("-D_Py" in word for call in _built_once(other, given)[1] for word in call)


def test_a_newer_cpp_is_added_to_the_flags_of_a_rebuild(monkeypatch):
    """torchopt needs both, and was built before with only one of them in pip's own cache."""
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: True)
    monkeypatch.setattr(runner, "_lost_its_modules", lambda python, project: False)
    builds = []

    def execute(argv, log):
        if "wheel" in argv:
            builds.append([word for word in argv if word.startswith("PKGPLS_LAST_CPP=")])
            if len(builds) == 1:
                log.write(
                    b"all.h:9:2: error: #error C++20 or later compatible compiler is required"
                )
                log.flush()
                return 1
            Path(argv[argv.index("--wheel-dir") + 1], "old.whl").touch()
        return 0

    symbol = "_ZN3c1019NotImplementedErrorC1ENS_14SourceLocationESs"
    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: f"undefined symbol: {symbol}" if len(builds) < 2 else "",
        read=lambda command: {},
    )
    assert builds[-1] == ["PKGPLS_LAST_CPP=-D_GLIBCXX_USE_CXX11_ABI=1 -std=c++20"]
    assert not report.not_loading and not report.partial


@pytest.mark.parametrize(
    ("official", "installed"),
    [({"zzgeo"}, "zzgeo"), ({"zzgeo-data", "zzgeo"}, "zzgeo-data"), (set(), None)],
)
def test_the_data_of_a_library_is_found_by_its_usual_names(official, installed):
    said = b'Cannot bundle it: the data directory\n        "/usr/share/zzgeo" does not exist.\n'
    got = []

    def execute(argv, log):
        if "apt-get" in argv:
            got.extend(argv)
        elif not got:
            log.write(said)
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["make"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(n, OFFICIAL if n in official else NOT_FOUND) for n in names],
    )
    assert report.installed == ([installed] if installed else [])
    assert bool(report.code) is not bool(installed)


@pytest.mark.parametrize(
    ("says", "added"),
    [
        ("raise OSError('You may need to reinstall')", True),
        ("raise ImportError('libz.so.9: cannot open')", False),  # it says it by itself
    ],
)
def test_the_loader_is_asked_what_a_project_hides(tmp_path, says, added):
    (tmp_path / "proj").mkdir()
    (tmp_path / "proj" / "__init__.py").write_text(says)
    (tmp_path / "proj" / "libown.so").write_text("not a library")
    info = tmp_path / "proj-1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: proj\nVersion: 1\n")
    (info / "RECORD").write_text("proj/__init__.py,,\nproj/libown.so,,\n")
    script = f"import sys; sys.path.insert(0, {str(tmp_path)!r})\n" + runner._IMPORTS
    argv = [sys.executable, "-c", script, "proj"]
    done = subprocess.run(argv, capture_output=True, text=True, check=False)
    assert done.returncode and says.partition("'")[2][:9] in done.stderr
    assert ("libown.so: " in done.stderr) is added


def _keeper(tmp_path, monkeypatch):
    """The compiler that a build is given, with a ccache that only writes what it was asked."""
    monkeypatch.setattr(runner.tempfile, "gettempdir", lambda: str(tmp_path))
    ccache = tmp_path / "ccache"
    ccache.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {tmp_path}/asked\n')
    ccache.chmod(0o755)
    wrapper = tmp_path / "g++"
    wrapper.write_text(runner._keeper("/usr/bin/g++", str(ccache), tmp_path / "cache"))
    wrapper.chmod(0o755)

    def asked(*argv, at=tmp_path / "at" / "old"):
        env = {**os.environ, "PKGPLS_AT": str(at) if at else ""}
        subprocess.run([str(wrapper), "-c", *map(str, argv)], env=env, check=True)
        words = (tmp_path / "asked").read_text().splitlines()
        assert words.pop(1) == "-c"
        return words

    return asked


def test_nothing_changes_when_the_compiler_links(tmp_path, monkeypatch):
    """CMake did not find in xgrammar's library the folder that it had given for its libraries."""
    _keeper(tmp_path, monkeypatch)
    linker, env = tmp_path / "ld++", tmp_path / "pip-build-env-x1"
    linker.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {tmp_path}/linked\n')
    linker.chmod(0o755)
    env.mkdir()
    wrapper = tmp_path / "g++"
    ccache = str(tmp_path / "ccache")
    wrapper.write_text(runner._keeper(str(linker), ccache, tmp_path / "cache"))
    argv = ["-shared", "-o", "a.so", "a.o", f"-Wl,-rpath,{env}/lib"]
    at = {**os.environ, "PKGPLS_AT": str(tmp_path / "at")}
    subprocess.run([str(wrapper), *argv], env=at, check=True)
    assert (tmp_path / "linked").read_text().splitlines() == argv
    assert not (tmp_path / "asked").exists() and not (tmp_path / "at").exists()


def test_a_build_begun_again_is_the_same_for_the_compiler(tmp_path, monkeypatch):
    asked, seen = _keeper(tmp_path, monkeypatch), []
    for chance in ("x1", "y2"):
        env, tmp = tmp_path / f"pip-build-env-{chance}", tmp_path / f"tmp{chance}"
        src = tmp_path / f"pip-wheel-{chance}" / f"old_{chance}"
        for folder in (env / "overlay", src, tmp):
            folder.mkdir(parents=True)
        (src / "a b.cpp").write_text("")
        argv = [f"-I{env}/overlay", "-isystem", tmp / "i", '-DX="a b"', "-c"]
        seen.append(asked(*argv, src / "a b.cpp"))
        assert Path(seen[-1][-1]).is_file()  # by the link
        for folder in (env, src.parent, tmp):
            shutil.rmtree(folder)
    assert seen[0] == seen[1]
    assert seen[0][0] == "/usr/bin/g++" and '-DX="a b"' in seen[0]
    assert "x1" not in "".join(seen[0]).replace(str(tmp_path), "")


def test_two_builds_that_are_alive_never_share_a_link(tmp_path, monkeypatch):
    asked = _keeper(tmp_path, monkeypatch)
    one, other = tmp_path / "pip-build-env-x1", tmp_path / "pip-build-env-y2"
    one.mkdir()
    other.mkdir()
    assert asked(f"-I{one}/i")[1] == f"-I{tmp_path}/at/old/env/i"
    assert asked(f"-I{other}/i")[1] == f"-I{other}/i"
    assert asked(f"-I{one}/i")[1] == f"-I{tmp_path}/at/old/env/i"


def test_what_the_compiler_writes_keeps_its_name(tmp_path, monkeypatch):
    asked = _keeper(tmp_path, monkeypatch)
    here = tmp_path / "tmpx1"
    here.mkdir()
    argv = ["-MT", f"{here}/a.o", "-MF", f"{here}/a.d", "-o", f"{here}/a.o"]
    assert asked(*argv, f"-I{here}")[1:] == [*argv, f"-I{tmp_path}/at/old/tmp"]
    assert asked(f"-I{here}", at=None)[1] == f"-I{here}"


@pytest.mark.parametrize(
    ("many", "release", "asks"),
    [(True, "debian:13", True), (False, "debian:13", False), (True, "rhel:9", False)],
)
def test_a_project_is_compiled_with_what_keeps_it(monkeypatch, many, release, asks):
    """RHEL has ccache only in EPEL, and nobody asked for another repository."""
    got, builds = set(), []
    monkeypatch.setattr(runner, "_ccache", lambda: "/usr/bin/ccache" if "ccache" in got else "")
    monkeypatch.setattr(runner.shutil, "which", lambda name: f"/usr/bin/{name}")

    def execute(argv, log):
        got.update(argv if "wheel" not in argv else ())
        if "old" in argv:
            builds.append(argv)
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        find_distro(release),
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:old": ["many-files"] if many else ["compiled"]},
    )
    assert report.code == 0
    given = [word for word in builds[0] if word.startswith(("PATH=", "PKGPLS_AT="))]
    assert any("pkgpls-cc-" in word for word in given) is asks  # that call those of ccache
    assert any(word.endswith("/pkgpls/at/old") for word in given) is asks
    assert not any("PKGPLS_AT" in line for line in report.advice)


NOT_ACCEPTED = """\
  Could not find a configuration file for package "nanobind" that is
  compatible with requested version "{}".

  The following configuration files were considered but not accepted:

    {}/site-packages/nanobind/cmake/nanobind-config.cmake, version: {}
"""
IN_ENV = "/tmp/pip-build-env-x1/overlay/lib/python3.13"


@pytest.mark.parametrize(
    ("asked", "at", "here", "limit"),
    [
        ("2.4.0", IN_ENV, "3.1.0", "nanobind<3"),  # gemmi
        ("3.0", IN_ENV, "2.9.0", ""),  # older: a limit would not bring a newer one
        ("2.4.0", "/usr/lib/python3", "3.1.0", ""),  # not brought by pip
    ],
)
def test_a_newer_major_than_cmake_accepts_is_not_brought(asked, at, here, limit):
    limits = []

    def execute(argv, log):
        given = [word.partition("=")[2] for word in argv if word.startswith("PIP_BUILD_CONSTR")]
        limits.extend(Path(file).read_text().split() for file in given)
        if "old" in argv and not given:
            log.write(NOT_ACCEPTED.format(asked, at, here).encode())
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert ([limit] in limits) is bool(limit)
    assert bool(report.code) is not bool(limit)


@pytest.mark.parametrize(("name", "given"), [("generate_n", True), ("quite_other", False)])
def test_a_name_of_the_algorithm_header_that_was_forgotten(monkeypatch, name, given):
    monkeypatch.delenv("CXXFLAGS", raising=False)
    error = f"a.hh:167:14: error: \u2018{name}\u2019 is not a member of \u2018std\u2019 [-Wt]\n"
    report, _ = _built_once(error, "CXXFLAGS=-O2 -include algorithm")
    assert (report.code == 0) is given


def test_a_template_that_nobody_uses_is_not_an_error():
    """The CGAL of openSUSE has some, that GCC 15 reads: pyg4ometry."""
    error = "it.h:219:22: error: 'class X<G>' has no member named 'base' [-Wtemplate-body]\n"
    report, _ = _built_once(error, "PKGPLS_LAST_CPP=-Wno-template-body")
    assert report.code == 0
    assert any("-Wno-template-body" in line for line in report.advice)


@pytest.mark.parametrize(
    ("said", "given"),
    [
        (
            "frame 3.0 is not supported. Set\n  -DGW_ALLOW_UNSUPPORTED_FRAME=ON to try regardless.",
            1,
        ),
        ("Set -DWITH_FRAME=OFF to build without it.", 0),  # another thing would be built
        ("Set -DGW_ALLOW_UNSUPPORTED_FRAME=ON to break it.", 0),
    ],
)
def test_the_option_that_a_project_gives_to_go_on(monkeypatch, said, given):
    monkeypatch.delenv("CMAKE_ARGS", raising=False)
    error = f"CMake Error at CMakeLists.txt:95 (message):\n  {said}\n"
    report, _ = _built_once(error, "CMAKE_ARGS=-DGW_ALLOW_UNSUPPORTED_FRAME=ON")
    assert (report.code == 0) is bool(given)


def test_what_a_build_without_memory_did_not_find_is_not_installed():
    found = "-- Could NOT find ZLIB (missing: ZLIB_LIBRARY)\n"
    killed = "c++: fatal error: Killed signal terminated program cc1plus\n"
    report, _ = _built_once(found + killed, "PKGPLS_LAST=-g0 -O1")
    assert report.code == 0 and "zlib1g-dev" not in report.installed


def test_cpp_without_a_return_stays_an_error():
    """medpy: with the warning let through, what its function returns is of chance."""
    error = "graph.h:20:77: error: no return statement in function [-Werror=return-type]\n"
    _, calls = _built_once(error, "never")
    assert not any("-Wno-error=return-type" in word for call in calls for word in call)


def test_nothing_is_installed_or_dated_for_a_build_that_only_lacks_memory(monkeypatch):
    """pyg4ometry took two more builds of ten minutes, that could not help."""
    monkeypatch.setattr(runner, "released", lambda *_: pytest.fail("no other day has more memory"))
    text = (
        "-- Could NOT find ZLIB (missing: ZLIB_LIBRARY)\n"
        "it.h:219:22: error: 'class X<G>' has no member named 'base' [-Wtemplate-body]\n"
        "c++: fatal error: Killed signal terminated program cc1plus\n"
    )
    report, calls = _built_once(text, "never")
    assert report.code and "zlib1g-dev" not in report.installed
    assert not any("PIP_UPLOADED_PRIOR_TO" in word for call in calls for word in call)


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("'PyEval_CallObject' was not declared in this scope; did you mean 'PyObject_CallObject'?",
         "-DPyEval_CallObject=PyObject_CallObject"),
        ("implicit declaration of function 'PyEval_CallMethod' [-Wimplicit-function-declaration]",
         "-DPyEval_CallMethod=PyObject_CallMethod"),
        ("'gettimeofday' was not declared in this scope", "-include sys/time.h"),
        ("implicit declaration of function 'usleep'; did you mean 'sleep'? [-Wimplicit-function-"
         "declaration]", "-include unistd.h"),
        ("implicit declaration of function 'getpid' [-Wimplicit-function-declaration]",
         "-include unistd.h"),
    ],
)  # fmt: skip
def test_what_python_renamed_and_what_the_system_declares(monkeypatch, said, wanted):
    """rtmidi was written for a Python with the first, and for headers that brought the others."""
    for name in ("CFLAGS", "CXXFLAGS"):
        monkeypatch.delenv(name, raising=False)
    error = f"m.cpp:97:14: error: {said}\n"
    for name in ("CFLAGS", "CXXFLAGS"):
        assert _built_once(error, f"{name}=-O2 {wanted}")[0].code == 0


@pytest.mark.parametrize(
    "said",
    [
        "RuntimeError: CONDA_PREFIX and CONDA_PREFIX_1 not found in env variables",
        "KeyError: 'CONDA_PREFIX'",
    ],
)
def test_a_build_that_looks_only_where_conda_is_looks_in_the_system(monkeypatch, said):
    """pyqstrat."""
    monkeypatch.delenv("CONDA_PREFIX", raising=False)
    assert _built_once(f"  {said}\n", "CONDA_PREFIX=/usr")[0].code == 0
    monkeypatch.setenv("CONDA_PREFIX", "/opt/conda")
    _, calls = _built_once(f"  {said}\n", "never")
    assert not any("CONDA_PREFIX=" in word for call in calls for word in call)


def test_a_function_of_the_project_with_the_name_of_one_of_the_system(monkeypatch):
    monkeypatch.delenv("CFLAGS", raising=False)
    _, calls = _built_once("m.c:9:1: error: conflicting types for 'usleep'\n", "never")
    assert not any("unistd.h" in word for call in calls for word in call)


@pytest.mark.parametrize(
    ("beside", "tool", "given"),
    [
        (True, "setuptools", "LD_RUN_PATH=$ORIGIN"),
        (True, "meson-python", "LDFLAGS=-Wl,-rpath,$ORIGIN"),
        (False, "setuptools", ""),
    ],
)
def test_a_module_is_told_to_look_beside_itself_for_its_own_library(
    monkeypatch, tmp_path, beside, tool, given
):
    """simgrid installs libsimgrid.so.4.1 beside its module, that has no path to it."""
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: True)
    monkeypatch.setattr(runner, "_lost_its_modules", lambda python, project: False)
    monkeypatch.delenv("LDFLAGS", raising=False)
    monkeypatch.setattr(runner, "source_of", lambda *_: b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: [tool])
    site, builds = tmp_path / "lib/python3.13/site-packages", []
    site.mkdir(parents=True)
    if beside:
        (site / "libsim.so.4.1").touch()

    def execute(argv, log):
        if "wheel" in argv:
            builds.append([word for word in argv if word.startswith(("LD_RUN_PATH=", "LDFLAGS="))])
            Path(argv[argv.index("--wheel-dir") + 1], "sim.whl").touch()
        return 0

    error = "ImportError: libsim.so.4.1: cannot open shared object file: No such file or directory"
    report = runner.run(
        [f"{tmp_path}/bin/python", "-m", "pip", "install", "--no-binary", "sim", "sim"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "" if builds else error,
        read=lambda command: {},
    )
    assert builds == ([[given]] if beside else [])
    assert bool(report.not_loading) is not beside


def _loads_once_built_again(monkeypatch, tmp_path, error):
    """The flags of each build of a project that does not load, with this error, the first time."""
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: True)
    monkeypatch.setattr(runner, "_lost_its_modules", lambda python, project: False)
    monkeypatch.setattr(runner, "source_of", lambda *_: b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: ["meson-python"])
    monkeypatch.delenv("LDFLAGS", raising=False)
    builds = []

    def execute(argv, log):
        if "wheel" in argv:
            builds.extend(word for word in argv if word.startswith("LDFLAGS="))
            Path(argv[argv.index("--wheel-dir") + 1], "own.whl").touch()
        return 0

    report = runner.run(
        [f"{tmp_path}/bin/python", "-m", "pip", "install", "--no-binary", "own", "own"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "" if builds else error,
        read=lambda command: {},
    )
    return report, builds


@pytest.mark.parametrize("own", [True, False])
def test_a_module_linked_with_a_library_kept_aside_gets_the_path_to_it(monkeypatch, tmp_path, own):
    """fluidfft-fftwmpi: a link in the environment is for mpi4py, and not for its own module."""
    aside = tmp_path / "openmpi5/libmpi.so.40"
    aside.parent.mkdir()
    aside.touch()
    monkeypatch.setattr(runner, "_aside", lambda library: [aside])
    monkeypatch.setattr(runner, "_asks_for", lambda python, project, library: own)
    error = (
        "import fluidfft_fftwmpi.fft2d.mpi_with_fftwmpi2d: ImportError: libmpi.so.40: cannot open"
        " shared object file: No such file or directory"
    )
    report, builds = _loads_once_built_again(monkeypatch, tmp_path, error)
    assert builds == ([f"LDFLAGS=-Wl,-rpath,{aside.parent}"] if own else [])
    assert bool(report.not_loading) is not own


def test_a_module_gets_the_cblas_that_the_gsl_of_the_system_does_not_bring(monkeypatch, tmp_path):
    """lintegrate and pygsl-lite, on openSUSE."""
    error = "import lintegrate: ImportError: /lib64/libgsl.so.28: undefined symbol: cblas_ctrmv"
    report, builds = _loads_once_built_again(monkeypatch, tmp_path, error)
    assert builds == [f"LDFLAGS={runner.GSL_CBLAS}"] and not report.not_loading


def test_a_library_is_asked_for_by_the_modules_of_the_project_itself(tmp_path):
    site = tmp_path / "site"
    (site / "own-1.0.dist-info").mkdir(parents=True)
    (site / "own-1.0.dist-info/METADATA").write_text("Metadata-Version: 2.1\nName: own\n")
    (site / "own-1.0.dist-info/RECORD").write_text("own.so,,\n")
    (site / "own.so").write_bytes(b"ELF\0libmpi.so.40\0libc.so.6\0")
    given = f"import sys; sys.path.insert(0, {str(site)!r})\n" + runner._LINKED
    for library, code in (("libmpi.so.40", 3), ("libmpi.so.4", 0)):
        done = subprocess.run([sys.executable, "-I", "-c", given, "own", library], check=False)
        assert done.returncode == code


def test_what_stays_in_memory_of_a_package_that_did_not_load_is_not_loaded(tmp_path):
    """ffcv without Pillow: its _libffcv was imported before the error, and Python gives it."""
    (tmp_path / "ff").mkdir()
    (tmp_path / "ff" / "__init__.py").write_text(
        "import sys, types\nsys.modules['ff._lib'] = types.ModuleType('ff._lib')\nimport nowhere\n"
    )
    (tmp_path / "ff" / "_lib.so").write_bytes(b"\x7fELF PyInit__lib")
    code = runner._IMPORTS.replace("importlib.metadata.files(sys.argv[1])", "FILES")
    start = f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(tmp_path)!r})
class At(type(Path())):
    def locate(self): return Path({str(tmp_path)!r}, self)
FILES = [At("ff/__init__.py"), At("ff/_lib.so")]
"""
    done = subprocess.run([sys.executable, "-c", start + code], capture_output=True, text=True)
    assert done.stderr.strip() == "wants: ff needs the Python module nowhere"


def test_a_build_that_forgot_one_thing_is_given_what_it_did_declare(monkeypatch):
    """cygrid forgot numpy for this Python, and its extension-helpers was not there either."""
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: ["extension-helpers", "numpy==1.2"])
    machine, shells = Undeclared({}), []
    plain = machine.execute

    def execute(argv, log):
        if argv[:2] == ["sh", "-c"]:
            shells.append(argv[2])
            argv = shlex.split(argv[2].partition(" || ")[0])
        return plain(argv, log)

    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["/v/bin/pip", "install", "--no-binary", "iow", "iow"]).code == 0
    all_of_it, _, without = shells[0].partition(" || ")
    assert all_of_it.endswith("extension-helpers numpy==1.2")
    assert "extension-helpers" not in without and without.endswith("Cython pybind11")


@pytest.mark.parametrize(
    ("said", "there", "given"),
    [
        ("../meson.build:9:11: ERROR: Command `/tmp/a/_version.py` failed with status 127.", 0, 1),
        ("/usr/bin/env: \u2018python\u2019: No such file or directory", 0, 1),
        ("/bin/sh: line 1: python: command not found", 0, 1),
        (
            "/usr/bin/env: \u2018python\u2019: No such file or directory",
            1,
            0,
        ),  # the user's own stays
        ("/bin/sh: line 1: python: command not found", 0, 0),
    ],
)
def test_a_build_that_asks_for_python_gets_the_one_of_its_pip(
    monkeypatch, tmp_path, said, there, given
):
    """pfapack runs a script with it, and openSUSE has only python3."""
    (tmp_path / "bin").mkdir()
    own = tmp_path / "bin/python"
    own.write_text('#!/bin/sh\necho "own $1"\n')
    own.chmod(0o755)
    which = shutil.which

    def found(name, *rest, **more):
        if name == "python":
            return "/usr/bin/python" if there else None
        return which(name, *rest, **more)

    monkeypatch.setattr(runner.shutil, "which", found)
    answers = []

    def execute(argv, log):
        if "pip" not in argv or argv[-1] != "a":
            return 0
        paths = [word for word in argv if word.startswith("PATH=")]
        first = Path(paths[0][5:].partition(":")[0], "python") if paths else Path("/none")
        if first.is_file():
            answers.append(subprocess.run([first, "x"], capture_output=True, text=True).stdout)
            return 0
        log.write(said.encode() + b"\n")
        log.flush()
        return 1

    install = bool(given or there)
    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    command = [str(own), "-m", "pip", "install", "--no-binary", "a", "a"]
    report = machine.run(command, install)
    assert answers == (["own x\n"] if given else [])
    assert bool(report.code) is not bool(given)


_AS_BEFORE_3 = "-X legacy_implicit_noexcept=True -X cpow=True -I . -I . -o a.c a.pyx"


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
@pytest.mark.parametrize(("own", "crashes"), [("0.29.37", 0), ("", 0), ("0.29.37", 1)])
def test_a_project_that_asks_for_an_old_cython_gets_its_c_from_a_later_one(tmp_path, own, crashes):
    """imgui, whose build has the Cython that wrote the C that this Python does not take."""
    later = tmp_path / "later/bin"
    later.mkdir(parents=True)
    source = tmp_path / "imgui"
    source.mkdir()
    (source / "core.cpp").write_text("/* Generated by Cython 0.29.37 */\nold\n")
    (source / "core.pyx").write_text("x = 1")
    script = """#!/bin/sh
[ "$1" != --version ] || {{ echo "Cython version {0}" >&2; exit; }}
echo "$PYTHONPATH $*" >> {1}/asked
printf 'new\\n' > imgui/core.cpp
"""
    if own:
        (tmp_path / "cython").write_text(script.format(own, tmp_path))
        (tmp_path / "cython").chmod(0o755)
    before = tmp_path / "later/before/bin"
    before.mkdir(parents=True)
    crash = script.replace("printf", "exit 1; printf") if crashes else script
    (later / "cython").write_text(crash.format("3.3.2", tmp_path))
    (before / "cython").write_text(script.format("3.0.12", tmp_path))
    for one in (later, before):
        (one / "cython").chmod(0o755)
    (tmp_path / "g++").write_text("#!/bin/sh\ntail -n 1 imgui/core.cpp\n")
    wrapper = tmp_path / "wrapper"
    words = {"cpp": "+", "first": "", "less": "", "last": ""}
    wrapper.write_text(
        runner._PATIENT.format(
            cython=runner._CYTHON,
            alone=runner._ALONE,
            lock=tmp_path / "lock",
            program=tmp_path / "g++",
            **words,
        )
    )
    for name in ("g++", "wrapper"):
        (tmp_path / name).chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", runner._CYTHON: str(later.parent)}
    env["PYTHONPATH"] = "/of/the/build"
    call = [wrapper, "-c", "imgui/core.cpp", "-o", "core.o"]
    done = subprocess.run(call, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, "new\n")
    rest = (
        "--cplus -X language_level=2 -X legacy_implicit_noexcept=True"
        " -X cpow=True -I . -I imgui -o imgui/core.cpp imgui/core.pyx"
    )
    used = [later.parent, before.parent][: 1 + crashes]
    asked = (tmp_path / "asked").read_text().splitlines()
    assert asked == [f"{one}:/of/the/build {rest}" for one in used]


def test_the_compiler_is_reached_by_the_name_that_debian_gives_it(monkeypatch, tmp_path):
    """Its Python has CXX=x86_64-linux-gnu-g++, and nothing of this ever got to setuptools there."""
    name = f"{platform.machine()}-linux-gnu-g++"
    (tmp_path / name).write_text('#!/bin/sh\necho "$@"\n')
    (tmp_path / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    said = []

    def execute(argv, log):
        if "old" not in argv or "env" not in argv:
            log.write(b"a.h:1:2: error: #error C++20 or later compatible compiler is required\n")
            log.flush()
            return int("old" in argv)
        line = [*argv[: argv.index("pip")], name, "a"]
        said.append(subprocess.run(line, capture_output=True, text=True).stdout.split())
        return 0

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "old", "old"]).code == 0
    assert said == [["a", "-std=c++20"]]


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
@pytest.mark.parametrize(
    ("made", "pyx", "fails", "text", "asked"),
    [
        ("0.29.32", "x = 1", 0, "new", f"-X language_level=2 {_AS_BEFORE_3}"),
        ("0.29.32", "# cython: language_level=3", 0, "new", _AS_BEFORE_3),
        ("3.0.1", "x = 1", 0, "new", "-I . -I . -o a.c a.pyx"),
        ("3.1.2", "x = 1", 0, "old", ""),  # just made
        ("0.29.32", "x = 1", 1, "old", f"-X language_level=2 {_AS_BEFORE_3}"),
        ("0.29.32", None, 0, "old", ""),
        (None, "x = 1", 0, "old", ""),  # written by hand
    ],
)
def test_c_of_an_older_cython_is_made_again_where_it_is_compiled(
    monkeypatch, tmp_path, made, pyx, fails, text, asked
):
    """The setup.py of cosmic-profiles names its .c, so nothing else asks Cython for it."""
    head = f"/* Generated by Cython {made} */" if made else "/* mine */"
    (tmp_path / "a.c").write_text(f"{head}\nold\n")
    if pyx:
        (tmp_path / "a.pyx").write_text(pyx)
    (tmp_path / "cython").write_text(
        f"""#!/bin/sh
[ "$1" != --version ] || {{ echo "Cython version 3.1.2" >&2; exit; }}
echo "$*" > asked
echo broken > a.c
[ {fails} = 0 ] || exit 1
printf '/* Generated by Cython 3.1.2 */\\nnew\\n' > a.c
"""
    )
    (tmp_path / "gcc").write_text("#!/bin/sh\ntail -n 1 a.c\n")
    wrapper = tmp_path / "wrapper"
    wrapper.write_text(
        runner._PATIENT.format(
            cython=runner._CYTHON,
            cpp="",
            alone=runner._ALONE,
            lock=tmp_path / "lock",
            program=tmp_path / "gcc",
            first="",
            less="",
            last="",
        )
    )
    for name in ("cython", "gcc", "wrapper"):
        (tmp_path / name).chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", runner._CYTHON: "1"}
    call = [wrapper, "-c", "a.c", "-o", "a.o"]
    done = subprocess.run(call, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, f"{text}\n")
    said = tmp_path / "asked"
    assert (said.read_text().strip() if said.exists() else "") == asked


@pytest.mark.parametrize(("project", "said"), [("fast-wsgi", True), ("other", False)])
def test_the_module_named_after_a_project_must_load(tmp_path, project, said):
    """pkgpls said that fastwsgi loads, for its _fastwsgi.so did."""
    (tmp_path / "fastwsgi.py").write_text("import nowhere_at_all")
    (tmp_path / "beside.py").write_text("")
    code = runner._IMPORTS.replace("importlib.metadata.files(sys.argv[1])", "FILES")
    start = f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(tmp_path)!r})
FILES = [Path("fastwsgi.py"), Path("beside.py")]
"""
    done = subprocess.run(
        [sys.executable, "-c", start + code, project], capture_output=True, text=True
    )
    wanted = "wants: fastwsgi needs the Python module nowhere_at_all"
    assert done.stderr.strip() == (wanted if said else "")


@pytest.mark.parametrize(
    ("module", "install", "brought"),
    [("pkg_resources", True, True), ("pkg_resources", False, False), ("audioop", True, False)],
)
def test_what_a_project_needs_to_run_and_setuptools_took_away_is_brought(module, install, brought):
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        return 0

    def load(python, project):
        there = any("setuptools<81" in call and "--target" not in call for call in calls)
        return "" if there else f"wants: fastwsgi needs the Python module {module}"

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "fastwsgi", "fastwsgi"],
        DEBIAN,
        install=install,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=load,
        read=lambda command: {},
    )
    bring = ["/usr/bin/python3", "-m", "pip", "install", "--quiet", "setuptools<81"]
    assert (bring in calls) is brought and bool(report.wants) is not brought


def test_a_pxi_that_a_source_came_without_is_a_file_of_its_own():
    said = "a/helper.pyx:11:0: 'array_defs.pxi' not found\n"
    assert [next(filter(None, found)) for found in runner._OWN_FILE.findall(said)] == [
        "array_defs.pxi"
    ]


def test_old_c_that_cython_cannot_make_again_is_not_mended_with_flags(monkeypatch):
    monkeypatch.setattr(runner, "_settle", lambda *_: ("", b""))
    old = "a.c:9:2: error: too few arguments to function \u2018_PyLong_AsByteArray\u2019\n"
    more = "a.c:1:2: error: implicit declaration of function \u2018_PyList_Extend\u2019; did you"
    calls = []

    def execute(argv, log):
        calls.append(" ".join(argv))
        again = "Error compiling Cython file:\n" if "CYTHON_FORCE_REGEN=1" in calls[-1] else ""
        log.write(f"{again}{old}{more} mean \u2018PyList_Extend\u2019?\n".encode())
        log.flush()
        return 1

    machine = Machine({})
    monkeypatch.setattr(machine, "execute", execute)
    assert machine.run(["pip", "install", "--no-binary", "a", "a"]).code
    assert any("CYTHON_FORCE_REGEN=1" in call for call in calls)
    assert not any("-D_PyList_Extend" in call for call in calls)


def _imported(tmp_path, files):
    code = runner._IMPORTS.replace("importlib.metadata.files(sys.argv[1])", "FILES")
    start = f"""
import sys
from pathlib import Path
sys.path[:0] = [{str(tmp_path)!r}, {str(tmp_path / "in.prefix/lib/python3.13/site-packages")!r}]
class At(type(Path())):
    def locate(self): return Path({str(tmp_path)!r}, self)
FILES = [At(file) for file in {files!r}]
"""
    return subprocess.run(
        [sys.executable, "-c", start + code, "it"], capture_output=True, text=True
    ).stderr.strip()


def test_a_package_in_the_site_packages_of_a_folder_of_its_own(tmp_path):
    """eigenpy loads from there, and pkgpls said that nothing can be imported and built it again."""
    own = "in.prefix/lib/python3.13/site-packages/it"
    (tmp_path / own).mkdir(parents=True)
    files = [f"{own}/__init__.py", "in.prefix/lib/libit.so"]
    (tmp_path / files[0]).write_text("")
    (tmp_path / files[1]).write_bytes(b"")
    assert _imported(tmp_path, files) == ""
    (tmp_path / files[0]).write_text("raise ValueError('no')")
    assert _imported(tmp_path, files).startswith("import it: ValueError: no")


@pytest.mark.parametrize("beside", [True, False])
def test_a_library_that_does_not_find_the_one_beside_it(monkeypatch, tmp_path, beside):
    """pfapack imports, and what it is for does not: its libcpfapack.so wants its libpfapack.so."""
    (tmp_path / "it").mkdir()
    (tmp_path / "it/__init__.py").write_text(
        """
import ctypes
def opened(path):
    raise OSError("libone.so: cannot open shared object file: No such file or directory")
ctypes.CDLL = opened
"""
    )
    files = ["it/__init__.py", "it/libtwo.so", *(["it/libone.so"] if beside else [])]
    for file in files[1:]:
        (tmp_path / file).write_bytes(b"\x7fELF")
    said = _imported(tmp_path, files)
    assert said.startswith("libtwo.so does not look beside it for libone.so: cannot") is beside
    assert bool(said) is beside


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
@pytest.mark.parametrize(
    ("args", "clang", "plus", "code"),
    [
        ("-c big.cpp", 0, "+", 0),
        ("-c big.cpp -fopenmp", 0, "+", 1),
        ("-c big.cpp", 1, "+", 1),  # clang does not take it: what GCC said is told
        ("-c big.c", 0, "", 1),
        ("big.o -o big", 0, "+", 1),  # to link is not for it
    ],
)
def test_clang_compiles_only_the_source_that_gcc_has_no_memory_for(
    tmp_path, args, clang, plus, code
):
    """eigenpy was compiled whole three times for the sake of three of its sources."""
    killed = "g++: fatal error: Killed signal terminated program cc1plus"
    (tmp_path / "g++").write_text(f'#!/bin/sh\necho g >> log\necho "{killed}" >&2\nexit 1\n')
    (tmp_path / "clang++").write_text(f"#!/bin/sh\necho c >> log\necho no >&2\nexit {clang}\n")
    wrapper = tmp_path / "wrapper"
    wrapper.write_text(
        runner._PATIENT.format(
            cython=runner._CYTHON,
            cpp=plus,
            alone=runner._ALONE,
            lock=tmp_path / "lock",
            program=tmp_path / "g++",
            first="",
            less="-O1",
            last="",
        )
    )
    for name in ("g++", "clang++", "wrapper"):
        (tmp_path / name).chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}"}
    done = subprocess.run(
        [wrapper, *args.split()], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert (done.returncode, done.stderr) == (code, "" if code == 0 else killed + "\n")
    tried = plus and "-c" in args and "-fopenmp" not in args
    assert (tmp_path / "log").read_text().split() == ["g", "g", *(["c"] if tried else [])]
    # And the next one does not ask GCC alone again, if clang did it
    how = tmp_path / "how"
    for again in (1, 2):
        (tmp_path / "log").unlink()
        done = subprocess.run(
            [wrapper, *args.split()], cwd=tmp_path, env={**env, runner._ALONE: str(how)}
        )
        assert done.returncode == code
        learned = again == 2 and tried and code == 0
        asked = ["g", "c"] if learned else ["g", "g", *(["c"] if tried else [])]
        assert (tmp_path / "log").read_text().split() == asked
    assert how.read_text().split()[0] == "less"


def test_what_was_compiled_alone_is_told(monkeypatch):
    """The build passed at the first round, and pip by itself would have failed."""
    monkeypatch.setattr(runner, "_ccache", lambda: "/usr/bin/ccache")

    def execute(argv, log):
        for word in argv:
            if word.startswith(f"{runner._ALONE}="):
                Path(word.partition("=")[2]).write_text("less\nclang\n")
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:old": ["many-files"]},
    )
    assert report.code == 0 and any("old has sources that" in line for line in report.advice)


def test_two_builds_in_one_folder_are_not_asked_of_a_project(monkeypatch):
    """pkgpls made setuptools run spt3g's CMake twice at the same time, in the same folder."""
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    machine = Wide({})
    machine.sources = {"pypi:two": [runner.ONE_BY_ONE]}
    report = runner.run(
        THREE,
        DEBIAN,
        install=True,
        execute=machine.execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: machine.sources,
    )
    builds = {call[-1]: call for call in machine.calls if "wheel" in call}
    told = {p: any("DIST_EXTRA_CONFIG" in w for w in call) for p, call in builds.items()}
    assert report.code == 0 and told == {"one": True, "two": False, "three": True}


@pytest.mark.parametrize("strict", [True, False])
def test_a_compiler_that_a_project_tried_in_vain_is_tried_without_suse_s_error(monkeypatch, strict):
    """The code galsim tries it with has no return, and SUSE's Python makes that an error."""
    monkeypatch.delenv("CFLAGS", raising=False)
    flags = "-O2 -Werror=return-type" if strict else "-O2"
    monkeypatch.setattr(runner, "_flags_of", lambda python: flags)
    error = (
        "The compiler gcc with flags -O2 -std=c++14 did not successfully compile C++14 code\n"
        "error: Compiler is not C++-14 compatible\n"
    )
    report, calls = _built_once(error, f"CFLAGS={flags} -Wno-error=return-type")
    assert (report.code == 0) is strict
    assert any("return-type" in w for call in calls for w in call) is strict


@pytest.mark.parametrize(
    ("said", "brought"),
    [
        ("pyreadr requires either pandas or polars to be installed. Please install", "pandas"),
        ("wants: old needs the Python module numpy", "numpy"),
        ("old requires either sesame or poppy to be installed", ""),  # not of the fixed list
        ("wants: old needs the Python module sesame", ""),
    ],
)
def test_what_a_project_says_it_runs_with_is_brought(said, brought):
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "" if any("--quiet" in call for call in calls) else said,
        read=lambda command: {},
    )
    assert [call[-1] for call in calls if "--quiet" in call] == ([brought] if brought else [])
    assert (report.loads == ["pypi:old"] and not report.wants) is bool(brought)


@pytest.mark.parametrize(
    ("release", "package"),
    [("opensuse:16.0", "openmpi4-devel"), ("fedora:45", "openmpi-devel"), ("debian:13", "")],
)
def test_an_mpi_out_of_path_is_installed_and_given_to_the_build(
    tmp_path, monkeypatch, release, package
):
    programs = tmp_path / "bin"
    monkeypatch.setattr(runner, "_places", lambda patterns: [programs] if programs.exists() else [])
    monkeypatch.delenv("LDFLAGS", raising=False)
    (tmp_path / "lib64").mkdir()
    (tmp_path / "lib64" / "libmpi.so.40").write_text("")
    which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "mpicc" else which(name))
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        if any(tool in argv for tool in ("zypper", "dnf")) and package in argv:
            programs.mkdir(exist_ok=True)
        if "old" in argv and not any(w.startswith(f"PATH={programs}") for w in argv):
            log.write(
                b'../meson.build:19:10: ERROR: Dependency "mpi" not found'
                b" (tried config-tool and pkg-config)"
            )
            log.flush()
            return 1
        return 0

    report = runner.run(
        ["pip", "install", "--no-binary", "old", "old"],
        find_distro(release),
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert (report.code == 0) is bool(package)
    if package:
        assert package in report.installed
        built = [call for call in calls if "old" in call]
        # And it finds that MPI when it is loaded, for the loader looks in no folder of an MPI
        assert f"LDFLAGS=-Wl,-rpath,{tmp_path}/lib64" in built[-1]
        assert not any("LDFLAGS" in word for word in built[0])
    assert provider("mpi", find_distro("opensuse:16.0")) is None  # told to nobody else


@pytest.mark.parametrize(("there", "install"), [(True, True), (True, False), (False, True)])
def test_the_loader_is_told_of_a_library_that_a_build_put_where_it_looks(
    tmp_path, monkeypatch, there, install
):
    """spt3g runs make install for its own libraries, and nothing runs ldconfig after it."""
    monkeypatch.setattr(runner, "_LISTED", (str(tmp_path),))
    if there:
        (tmp_path / "libold-core.so").write_text("")
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        return 0

    def load(python, project):
        told = any(call[-1].endswith("ldconfig") for call in calls)
        lost = "libold-core.so: cannot open shared object file: No such file or directory"
        return "" if told else f"import old._core: ImportError: {lost}"

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=install,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=load,
        read=lambda command: {},
    )
    assert (report.loads == ["pypi:old"]) is (there and install)
    assert any(call[-1].endswith("ldconfig") for call in calls) is (there and install)


def test_a_second_mpi_is_not_installed_for_a_library_that_is_here(tmp_path, monkeypatch):
    """The first was of openmpi4-devel, and pkgpls got openmpi5-libs for the same libmpi.so.40."""
    (tmp_path / "libmpi.so.40").write_text("")
    lost = "ImportError: libmpi.so.40: cannot open shared object file: No such file or directory"
    installed = {}
    for here in (True, False):
        monkeypatch.setattr(runner, "_ASIDE", (str(tmp_path),) if here else ())
        report = runner.run(
            ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
            find_distro("opensuse:16.0"),
            install=True,
            execute=lambda argv, log: 0,
            check=lambda names: [Check(name, OFFICIAL) for name in names],
            load=lambda python, project: "" if os.environ.get("LD_LIBRARY_PATH") else lost,
            read=lambda command: {},
        )
        installed[here] = [name for name in report.installed if "mpi" in name]
        assert any(str(tmp_path) in line for line in report.advice) is here
    assert installed[True] == [] and installed[False]


OF_ANOTHER_PYTHON = (
    "/tmp/pip-build-env-sw/overlay/lib/python3.13/site-packages/pybind11/include/pybind11/cast.h"
    ":446:36: error: invalid use of incomplete type \u2018PyFrameObject\u2019 {aka"
    " \u2018struct _frame\u2019}"
)


def _apart(monkeypatch, said, declared):
    """A project that fails with this until it is built apart; and what it was given there."""
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: declared)
    monkeypatch.setattr(runner, "released", lambda *project: "")
    monkeypatch.setattr(runner, "_development_of", lambda *given: "")
    calls, brought = [], []

    def execute(argv, log):
        calls.append(list(argv))
        words = shlex.split(argv[-1]) if "sh" in argv else argv
        if "--target" in words or "--prefix" in argv[-1]:
            at = "--target" if "--target" in words else "--prefix"
            words = words if at in words else shlex.split(words[words.index("-c") + 1])
            folder = Path(words[words.index(at) + 1].removesuffix("/both"))
            brought.append((words, (folder / "sitecustomize.py").read_text()))
            return 0
        if "apt-get" in argv or any("--no-build-isolation" in call for call in calls):
            return 0
        log.write(said.encode() + b"\n")
        log.flush()
        return 1

    report = runner.run(
        ["/v/bin/pip", "install", "--no-binary", "a", "a==1.2"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    return report, brought


@pytest.mark.parametrize(
    ("said", "declared", "there", "left_out"),
    [
        # eqcorrscan, that asks PyPI for parts of setuptools and of Python
        (
            "ERROR: No matching distribution found for pkg-resources",
            ["obspy", "pkg-resources", "os", "glob", "distutils"],
            {"setuptools<81", "obspy"},
            {"pkg-resources", "os", "glob", "distutils"},
        ),
        # mmcv, whose setup.py reads its version as Python did it before 3.13
        ("  KeyError: '__version__'", ["ninja"], {"setuptools", "ninja"}, set()),
        # tkwant, that declares nothing
        ("  ModuleNotFoundError: No module named 'scipy'", [], {"setuptools", "scipy"}, set()),
        # ylearn
        (
            "error in ylearn setup command: 'python_requires' must be a string containing valid"
            " version specifiers; Invalid specifier: '>=3.6.*'",
            ["oldest-supported-numpy", "urllib3"],
            {"setuptools", "urllib3"},
            set(),
        ),
        # pyqstrat, and ncvis, that says it in its own words
        ("  ModuleNotFoundError: No module named 'pybind11'", [], {"pybind11<3"}, {"pybind11"}),
        (
            "numpy/cython/pybind11 are not installed:\n>> pip install numpy cython pybind11",
            [],
            {"numpy", "Cython", "pybind11"},
            set(),
        ),
        # pp-sketchlib
        (OF_ANOTHER_PYTHON, ["pybind11~=2.6.1", "ninja"], {"pybind11<3"}, {"pybind11~=2.6.1"}),
    ],
)
def test_a_build_that_its_own_declaration_stops_is_made_apart(
    monkeypatch, said, declared, there, left_out
):
    report, brought = _apart(monkeypatch, said, declared)
    assert report.code == 0 and len(brought) == 1
    words, site = brought[0]
    assert there <= set(words) and not left_out & set(words) and site == runner.FOR_A_BUILD


@pytest.mark.parametrize(
    "said",
    [
        "ERROR: No matching distribution found for sesame",
        "KeyError: 'sesame'",
        "a 1.2 requires torch<2.1, which is not installed.",
        "Invalid specifier: '>=three'",
    ],
)
def test_what_an_error_only_resembles_is_not_built_apart(monkeypatch, said):
    report, brought = _apart(monkeypatch, said, ["ninja"])
    assert report.code == 1 and not brought


@pytest.mark.parametrize(
    ("two", "declared", "apart"),
    [
        (True, ["eigenpy[build] >= 3.13, < 4"], True),
        (False, ["eigenpy[build] >= 3.13, < 4"], False),
        (True, ["cmeel"], False),  # nor is it in the other folder
    ],
)
def test_what_pip_left_in_two_folders_is_given_in_one(monkeypatch, two, declared, apart):
    """coal asks for eigenpy, that is in lib64 on openSUSE, and looks for all of it in lib."""
    monkeypatch.setattr(runner, "_in_two_folders", lambda python: two)
    said = 'Could not find a package configuration file provided by "eigenpy"'
    report, brought = _apart(monkeypatch, said, declared)
    assert (report.code == 0) is apart and bool(brought) is apart


OF_CYTHON_2 = [
    "      tkwant/onebody/kernels.pyx:415:65: complex types are unordered",
    "a/b.pyx:4:11: Cannot assign type 'double (double) except? -1 nogil' to 'F' (alias of 'double"
    " (*)(double) noexcept nogil'). Exception values are incompatible",
]


@pytest.mark.parametrize("said", OF_CYTHON_2)
@pytest.mark.parametrize("others", [[], ["b"]])
@pytest.mark.parametrize("before", ["", "  ModuleNotFoundError: No module named 'scipy'"])
def test_a_source_of_the_cython_before_3_gets_its_rules(monkeypatch, said, before, others):
    """tkwant does not declare scipy either, and is built apart for that first."""
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: [])
    monkeypatch.setattr(runner, "released", lambda *project: "2025-04-02")
    monkeypatch.setattr(runner, "_day_for", lambda *given: "2025-04-05")
    monkeypatch.setattr(runner, "_takes_a_day", lambda python: True)
    monkeypatch.setattr(runner, "_development_of", lambda *given: "")
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)  # two are built side by side
    tries, given = [], []

    def execute(argv, log):
        words = " ".join(argv)
        if "a==1.2" not in words or "--dry-run" in words or any(tries):
            return 0
        tries.append(f"{runner._OLD_RULES}=1" in words)
        given.extend(argv)
        if tries[-1]:
            return 0
        text = before if before and len(tries) == 1 else f"Error compiling Cython file:\n{said}"
        log.write(text.encode() + b"\n")
        log.flush()
        return 1

    report = runner.run(
        ["/v/bin/pip", "install", "--no-binary", ":all:", "a==1.2", *others],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:a": []},
    )
    assert not any(runner._AS_OF in word for word in given)
    assert report.code == 0 and tries.index(True) == (2 if before else 1)
    assert "a was built with the rules of the Cython before 3," in " ".join(report.advice)


def test_what_the_language_itself_has_is_not_taken_for_a_library():
    """ylearn's old C: a release from before va_start would be an empty one."""
    said = "a.cpp:9:5: error: \u2018{}\u2019 was not declared in this scope"
    assert runner._TOO_NEW.findall(said.format("va_start")) == []
    assert runner._TOO_NEW.findall(said.format("R_ClosureEnv")) == ["R_ClosureEnv"]


@pytest.mark.parametrize(
    "said",
    [
        "too few arguments to function \u2018_PyLong_AsByteArray\u2019",
        "too few arguments to function \u2018int _PyLong_AsByteArray(PyLongObject*, unsigned char*,"
        " size_t, int, int, int)\u2019",
        "\u2018_PyGC_FINALIZED\u2019 was not declared in this scope",
    ],
)
def test_what_an_older_cython_wrote_is_known_in_c_and_in_cplusplus(monkeypatch, said):
    """kenlm, whose C++ of an older Cython came with its .pyx."""
    monkeypatch.delenv("CXXFLAGS", raising=False)
    report, _ = _built_once(f"python/kenlm.cpp:9:2: error: {said}\n", "CYTHON_FORCE_REGEN=1")
    assert report.code == 0


def test_a_forgotten_header_is_read_in_the_lines_that_cmake_cut(monkeypatch):
    """openimageio, whose CMake builds yaml-cpp and tells the failure of it."""
    monkeypatch.delenv("CXXFLAGS", raising=False)
    error = (
        "  CMake Error at src/cmake/dependency_utils.cmake:1051 (message):\n"
        "    Building local yaml-cpp failed (exit code 1):\n\n"
        "    /tmp/build/deps/yaml-cpp/src/emitterutils.cpp:13:1:\n"
        "    note: 'uint16_t' is defined in header '<cstdint>'; this is probably fixable\n"
        "    by adding '#include <cstdint>'\n"
    )
    assert _built_once(error, "CXXFLAGS=-O2 -include cstdint")[0].code == 0


def test_two_things_that_were_not_declared_are_said_one_after_the_other(monkeypatch):
    """Of a project that is built beside others, as sesame with scipy and then an old exec()."""
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: [])
    monkeypatch.setattr(runner, "width_of_machine", lambda: 2)
    lacks = ["ModuleNotFoundError: No module named 'scipy'", "KeyError: '__version__'"]
    said = []

    def execute(argv, log):
        words = " ".join(argv)
        if "a==1.2" not in words or "--dry-run" in words or len(said) == len(lacks):
            return 0
        said.append(lacks[len(said)])
        log.write(said[-1].encode() + b"\n")
        log.flush()
        return 1

    lines = io.StringIO()
    report = runner.run(
        ["/v/bin/pip", "install", "--no-binary", ":all:", "a==1.2", "b"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
        progress=lines,
    )
    text = lines.getvalue()
    assert report.code == 0 and "a==1.2 does not declare scipy" in text
    assert "a==1.2 was written for a Python before 3.13" in text and "a not built" in text


def test_the_rules_of_the_cython_before_3_are_given_only_when_asked(tmp_path):
    compiler = tmp_path / "Cython/Compiler"
    compiler.mkdir(parents=True)
    (tmp_path / "Cython/__init__.py").touch()
    (compiler / "__init__.py").touch()
    (compiler / "Options.py").write_text("_directive_defaults = {'cpow': None, 'other': 1}\n")
    (tmp_path / "sitecustomize.py").write_text(runner.FOR_A_BUILD)
    code = "from Cython.Compiler.Options import _directive_defaults as d; print(d)"
    for asked, rule in (({}, "None"), ({runner._OLD_RULES: "1"}, "True")):
        done = subprocess.run(
            [sys.executable, "-c", code],
            env={"PYTHONPATH": str(tmp_path), **asked},
            capture_output=True,
            text=True,
            check=True,
        )
        assert done.stdout.strip() == f"{{'cpow': {rule}, 'other': 1}}"


def test_a_version_read_with_exec_in_a_function_is_there_again():
    """In every Python: before 3.13 it changes nothing."""
    code = runner.FOR_A_BUILD.replace("__file__", "'here'") + (
        "def version():\n    exec(\"__version__ = '2.2.0'\")\n    return locals()['__version__']\n"
        "assert version() == '2.2.0'\n"
        "exec('top = 1')\nassert top == 1\n"
        "class Inside:\n    exec('own = 2')\nassert Inside.own == 2\n"
        "space = {}\nexec('a = 3', space)\nassert space['a'] == 3\n"
        "exec(\"setup = '>=3.6.*, !=3.7.*, ==3.*'\", space)\n"
        "assert space['setup'] == '>=3.6, !=3.7.*, ==3.*'\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, check=False)
    assert done.returncode == 0, done.stderr.decode()


@pytest.mark.parametrize(
    ("said", "optional", "brought"),
    [
        (
            "import sedona: ImportError: Apache Sedona requires PySpark. Please install PySpark"
            " before using Sedona spark.",
            "pyspark<4.2.0,>=3.4.0",
            "pyspark<4.2.0,>=3.4.0",
        ),
        (
            "import deodr: ModuleNotFoundError: No module named 'typing_extensions'",
            "",
            "typing_extensions",
        ),
        ("import odd: ModuleNotFoundError: No module named 'sesame'", "", ""),
        ("import odd: ImportError: odd requires sesame. Please install sesame", "", ""),
    ],
)
def test_a_name_in_an_error_is_only_brought_if_the_project_or_the_list_has_it(
    monkeypatch, said, optional, brought
):
    monkeypatch.setattr(runner, "_optional_of", lambda python, project, module: optional)
    calls = []

    def execute(argv, log):
        calls.append(list(argv))
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "" if any("--quiet" in call for call in calls) else said,
        read=lambda command: {},
    )
    assert [call[-1] for call in calls if "--quiet" in call] == ([brought] if brought else [])
    assert (report.loads == ["pypi:old"]) is bool(brought)


def test_what_is_optional_is_read_from_the_project_itself(tmp_path):
    info = tmp_path / "old-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: old\nVersion: 1.0\nRequires-Dist: attrs\n"
        "Provides-Extra: spark\nProvides-Extra: far\n"
        'Requires-Dist: pyspark<3; python_version < "3" and extra == "spark"\n'
        'Requires-Dist: pyspark<4.2.0,>=3.4.0; python_version >= "3" and extra == "spark"\n'
        'Requires-Dist: far @ https://example.org/far.zip ; extra == "far"\n'
    )
    python = tmp_path / "python"  # that has this project, and is called with -I -c CODE PROJECT
    python.write_text(
        f'#!/bin/sh\nPYTHONPATH={shlex.quote(str(tmp_path))} exec {sys.executable} -c "$3" "$4"\n'
    )
    python.chmod(0o755)
    found = [runner._optional_of(str(python), "old", name) for name in ("PySpark", "attrs", "far")]
    assert found == ["pyspark<4.2.0,>=3.4.0", "", ""]


def test_what_talks_to_java_gets_a_jdk_when_its_failure_names_nothing(tmp_path, monkeypatch):
    """python-javabridge only says that it expected str, not NoneType."""
    javac = tmp_path / "jvm/java-25/bin/javac"
    javac.parent.mkdir(parents=True)
    javac.write_text("")
    (tmp_path / "jvm/java-25/include").mkdir()
    (tmp_path / "jvm/java-25/include/jni.h").write_text("")
    machine, which = Machine({}), shutil.which
    installed, calls = [], []

    def execute(argv, log):
        calls.append(list(argv))
        if "zypper" in argv:
            installed.extend(argv)
        elif "java-25-openjdk-devel" not in installed:
            log.write(b"TypeError: expected str, bytes or os.PathLike object, not NoneType\n")
            log.flush()
            return 1
        return 0

    def here(name, **more):
        if name == "javac":
            return str(javac) if "java-25-openjdk-devel" in installed else None
        return which(name, **more)

    monkeypatch.setattr(runner.shutil, "which", here)
    monkeypatch.setattr(runner, "released", lambda *project: "")
    monkeypatch.delenv("JAVA_HOME", raising=False)
    report = runner.run(
        ["pip", "install", "--no-binary", "python-javabridge", "python-javabridge"],
        find_distro("opensuse:16.0"),
        install=True,
        execute=execute,
        check=machine.check,
        load=lambda python, project: "",
        read=lambda command: {"pypi:python-javabridge": ["jni.h", runner.COMPILED]},
    )
    assert report.code == 0 and "java-25-openjdk-devel" in report.installed
    assert any(f"JAVA_HOME={javac.parent.parent}" in call for call in calls)


def test_a_jdk_is_found_behind_the_program_that_chooses_one(tmp_path, monkeypatch):
    """openSUSE's /usr/bin/javac is a link to /usr/bin/alts, and JAVA_HOME was /usr."""
    programs, home = tmp_path / "usr/bin", tmp_path / "jvm/java-25-openjdk-25"
    programs.mkdir(parents=True)
    (programs / "alts").touch()
    (programs / "javac").symlink_to("alts")
    monkeypatch.setattr(runner.shutil, "which", lambda name: str(programs / name))
    monkeypatch.setattr(runner, "_places", lambda patterns: [home])
    assert runner._java_home() == ""
    (home / "include").mkdir(parents=True)
    (home / "include/jni.h").touch()
    assert runner._java_home() == str(home)


PIP_OF_TWO_FOLDERS = """#!/bin/sh
while [ "$1" != --prefix ]; do shift; done
for lib in lib lib64; do mkdir -p "$2/$lib/python3.13/site-packages/cmeel.prefix"; done
touch "$2/lib/python3.13/site-packages/cmeel.prefix/one"
touch "$2/lib64/python3.13/site-packages/cmeel.prefix/two"
mkdir "$2/bin" && touch "$2/bin/cmake"
"""


def test_both_halves_of_a_folder_are_there_for_the_build(tmp_path, monkeypatch):
    """pip install --target takes only the first cmeel.prefix, and says that it was there."""
    pip = tmp_path / "pip"
    pip.write_text(PIP_OF_TWO_FOLDERS)
    pip.chmod(0o755)
    monkeypatch.setattr(runner, "_in_two_folders", lambda python: True)
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: ["eigenpy>=3"])
    monkeypatch.setattr(runner, "released", lambda *project: "")
    monkeypatch.setattr(runner, "_development_of", lambda *given: "")
    there = []

    def execute(argv, log):
        if "--prefix" in argv[-1]:
            return subprocess.run(argv, check=False).returncode
        if "--no-build-isolation" in argv:
            folder = Path(argv[argv.index("--wheel-dir") + 1])
            there.extend(sorted(p.name for p in (folder / "cmeel.prefix").iterdir()))
            there.append((folder / "bin/cmake").exists())
        if there or "apt-get" in argv:
            return 0
        log.write(b'Could not find a package configuration file provided by "eigenpy"\n')
        log.flush()
        return 1

    report = runner.run(
        [str(pip), "install", "--no-binary", "coal", "coal"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {},
    )
    assert report.code == 0 and there == ["one", "two", True]


def test_libraries_that_are_said_one_at_a_time_are_all_brought():
    """OpenCV's module wants libGL.so.1, and only then says that it wants libgthread too."""
    machine = Machine({})
    lost = [
        "ImportError: libzbar.so.0: cannot open shared object file",
        "ImportError: libgthread-2.0.so.0: cannot open shared object file",
    ]

    def load(python, project):
        brought = [
            call for call in machine.installs if set(call) & {"libzbar0t64", "libglib2.0-0t64"}
        ]
        return lost[len(brought)] if len(brought) < 2 else ""

    report = runner.run(
        ["/usr/bin/python3", "-m", *PIP],
        DEBIAN,
        install=True,
        execute=machine.execute,
        check=machine.check,
        load=load,
        read=lambda command: {},
    )
    assert not report.not_loading and {"libzbar0t64", "libglib2.0-0t64"} <= set(report.installed)


@pytest.mark.parametrize("environment", [True, False])
def test_an_mpi_out_of_the_loaders_folders_is_linked_in_the_environment(
    tmp_path, monkeypatch, environment
):
    """mpi4py looks there first; and the system's own Python is not touched."""
    mpi, venv = tmp_path / "mpich/lib64", tmp_path / "venv"
    mpi.mkdir(parents=True)
    (mpi / "libmpi.so.12").touch()
    (venv / "bin").mkdir(parents=True)
    (venv / "lib").mkdir()
    (venv / "bin/python").symlink_to(sys.executable)
    if environment:
        (venv / "pyvenv.cfg").touch()
    monkeypatch.setattr(runner, "_ASIDE", (str(mpi),))
    monkeypatch.setattr(runner, "_python_of", lambda command: str(venv / "bin/python"))
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    link = venv / "lib/libmpi.so.12"

    def load(python, project):
        told = str(mpi) in os.environ.get("LD_LIBRARY_PATH", "")
        return "" if told or link.exists() else "libmpi.so.12: cannot open shared object file"

    report = runner.run(
        [str(venv / "bin/pip"), "install", "--no-binary", "mesher", "mesher"],
        DEBIAN,
        install=True,
        execute=lambda argv, log: 0,
        check=lambda names: [Check(name, OFFICIAL, installed="1") for name in names],
        load=load,
        read=lambda command: {},
    )
    assert link.is_symlink() is environment
    assert (report.loads == ["pypi:mesher"]) is environment


def test_modules_left_out_for_want_of_pytorch_are_built_with_it(monkeypatch):
    """mmcv is installed without them, after it was given the pkg_resources that it imports."""
    monkeypatch.setattr(runner, "source_of", lambda name, version="": b"")
    monkeypatch.setattr(runner, "declared_by", lambda source: [])
    monkeypatch.setattr(runner, "released", lambda *project: "")
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "/v/torch")
    built, brought = [], []
    monkeypatch.setattr(runner, "_is_pure", lambda python, project: not built)
    monkeypatch.setattr(runner, "_has_modules", lambda wheel: len(brought) == 2)

    def execute(argv, log):
        if "--target" in argv:
            brought.append([word for word in argv if word.startswith("setuptools")])
        elif "--no-build-isolation" in argv:
            Path(argv[argv.index("--wheel-dir") + 1], "mmcv-2-cp313-cp313-any.whl").touch()
            log.write(b"Skip building ext ops due to the absence of torch.\n")
        elif "--force-reinstall" in argv:
            built.append(argv)
        elif "-v" in argv:
            log.write(b"ModuleNotFoundError: No module named 'pkg_resources'\n")
            log.flush()
            return 1
        log.flush()
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "mmcv", "mmcv"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:mmcv": [runner.COMPILED]},
    )
    assert built and not report.partial and brought == [["setuptools<81"], ["setuptools<81"]]


def test_a_folder_given_to_a_build_has_its_pth_files_read(tmp_path):
    """cmeel looks in sys.path for the folder that its own .pth file puts there (coal)."""
    folder, inside = tmp_path / "given", tmp_path / "given/cmeel.prefix/lib"
    inside.mkdir(parents=True)
    (folder / "cmeel.pth").write_text("cmeel.prefix/lib\n")
    (folder / "sitecustomize.py").write_text(runner.FOR_A_BUILD)
    done = subprocess.run(
        [sys.executable, "-c", "import sys; print(*sys.path, sep='\\n')"],
        env={**os.environ, "PYTHONPATH": str(folder)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert str(inside) in done.stdout.splitlines()


@pytest.mark.parametrize(
    ("words", "index", "given"),
    [
        ([runner.WITH_TORCH], "https://download.pytorch.org/whl/cpu", True),
        ([runner.WITH_TORCH], "", False),  # a card, or a place of the user's own
        ([], "https://download.pytorch.org/whl/cpu", False),
    ],
)
def test_pip_takes_the_small_pytorch_where_there_is_no_card(monkeypatch, words, index, given):
    monkeypatch.setattr(runner.processor, "small_index", lambda command: index)
    machine = Machine(ZLIB)
    machine.sources = {"pypi:sphericart-torch": words}
    command = ["pip", "install", "--no-binary", "sphericart-torch", "sphericart-torch"]
    assert machine.run(command).code == 0
    pips = [call for call in machine.calls if "pip" in call]
    assert pips and all((f"PIP_EXTRA_INDEX_URL={index}" in call) is given for call in pips)
    assert not any("PIP_EXTRA_INDEX_URL" in w for call in machine.installs for w in call)


def test_a_build_of_another_day_does_not_ask_pytorch_for_its_index(monkeypatch):
    """That index says of no file when it came, and pip then stops with an error (coal)."""
    monkeypatch.setattr(runner.processor, "small_index", lambda command: "https://cpu.example")
    monkeypatch.setattr(runner, "released", lambda project, version: "2025-12-04")
    monkeypatch.setattr(runner, "_takes_a_day", lambda python: True)
    monkeypatch.setattr(runner, "_version_of", lambda python: "313")
    dated, plain = [], []

    def execute(argv, log):
        if "--no-binary" in argv:
            of_a_day = "PIP_UPLOADED_PRIOR_TO=2025-12-07" in argv
            more = "PIP_EXTRA_INDEX_URL=https://cpu.example" in argv
            (dated if of_a_day else plain).append(more)
            if not of_a_day:
                log.write(OF_ANOTHER_TIME.encode())
                log.flush()
                return 1
        return 0

    report = runner.run(
        ["/usr/bin/python3", "-m", "pip", "install", "--no-binary", "old", "old==1.0"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:old": [runner.WITH_TORCH]},
    )
    assert report.code == 0 and dated and not any(dated) and plain and all(plain)


def test_a_project_that_says_in_its_own_words_that_it_requires_torch_gets_it(monkeypatch):
    """theseus-ai prints this and ends: no import error names it."""
    monkeypatch.setattr(runner, "_folder_of", lambda python, name: "")
    calls = []
    monkeypatch.setattr(runner, "say", lambda progress, text: calls.append(text))
    _apart(monkeypatch, "      Theseus installation requires torch.", [])
    assert any("installing torch" in text for text in calls)


@pytest.mark.parametrize(("python", "again"), [("313", True), ("312", False)])
def test_c_of_a_cython_that_does_not_know_this_python_is_not_built_first(
    monkeypatch, python, again
):
    """imgui, beside others: its first build could only fail, after a minute."""
    calls = []

    def execute(argv, log):
        calls.append(" ".join(argv))
        return 0

    monkeypatch.setattr(runner, "_version_of", lambda program: python)
    monkeypatch.setattr(runner, "width_of_machine", lambda: 1)
    report = runner.run(
        ["/v/bin/pip", "install", "--no-binary", "imgui,pilk", "imgui", "pilk"],
        DEBIAN,
        install=True,
        execute=execute,
        check=lambda names: [Check(name, OFFICIAL) for name in names],
        load=lambda python, project: "",
        read=lambda command: {"pypi:imgui": [runner.OLD_CYTHON], "pypi:pilk": []},
    )
    assert report.code == 0
    brought = [call.split()[-1] for call in calls if "--target" in call and "ython" in call]
    assert brought == (["Cython<3.1", "Cython"] if again else [])
    builds = [call for call in calls if call.endswith(" imgui") and "--target" not in call]
    assert all(f"{runner._CYTHON}=" in call for call in builds) and bool(builds) is again


def test_the_program_itself_is_installed_when_it_is_not_here(monkeypatch):
    monkeypatch.setattr(runner, "_is_here", lambda program: program != "ruby")
    machine = Machine({})
    report = machine.run(["env", "A=1", "ruby", "-v"])
    assert (report.code, report.rounds, report.installed) == (0, 1, ["ruby"])


@pytest.mark.parametrize(
    ("command", "names"),
    [
        ("cpanm --notest Tickit Sereal::Encoder@4.0 DBD::Pg~1", "tickit sereal-encoder dbd-pg"),
        ("env A=1 cpanm -n X::Y", "x-y"),
        ("cpanm ./here https://example.org/A.tar.gz", ""),
        ("make install", ""),
    ],
)
def test_what_cpanm_builds_is_read_from_its_command(command, names):
    assert runner.others_of(command.split()) == [f"cpan:{name}" for name in names.split()]


def test_what_gem_and_bundler_build_is_read_too(tmp_path, monkeypatch):
    line = "gem install --no-document pg -v 1.5 -- --with-x"
    assert runner.others_of(line.split()) == ["gem:pg"]
    monkeypatch.chdir(tmp_path)
    assert runner.others_of(["bundle", "install"]) == []
    (tmp_path / "Gemfile").write_text("gem 'mysql2'\n")
    assert runner.others_of(["bundle", "install"]) == ["gem:mysql2"]


def test_a_module_of_perl_gets_its_packages_before_the_first_try_and_a_gem_after_it():
    machine = Machine({"libffi-dev": "no"})
    report = machine.run(["cpanm", "FFI::Platypus"])
    assert (report.code, report.rounds) == (0, 1) and "gcc" in report.installed
    assert Machine({}).run(["cpanm", "PCP::PMDA"]).installed == []  # the recipe of all of pcp
    assert Machine({}).run(["gem", "install", "pg"]).installed == []  # it can come compiled
    machine = Machine({"libpq-dev": "ERROR:  Error installing pg:"})
    report = machine.run(["gem", "install", "pg"])
    assert (report.code, report.installed) == (0, ["libpq-dev"])
    machine = Machine(
        {"ruby-dev": "ERROR: Failed to build gem native extension.\nError installing pg:"}
    )
    report = machine.run(["gem", "install", "pg"])
    assert report.rounds == 2 and {"ruby-dev", "gcc", "make", "libpq-dev"} <= {*report.installed}


CPANM = """Entering Other-1.0
Building
-> OK
Entering ExtUtils-PkgConfig-1.16
*** ExtUtils::PkgConfig requires the pkg-config utility, but it doesn't
-> N/A
-> FAIL Configure failed for ExtUtils-PkgConfig-1.16. See {0} for details.
-> FAIL Installing the dependencies failed: Module 'ExtUtils::PkgConfig' is not installed
"""


def test_the_log_that_cpanm_points_to_is_read_and_its_end_shown(tmp_path):
    file = tmp_path / ".cpanm/work/17.5/build.log"
    file.parent.mkdir(parents=True)
    file.write_text(CPANM.format(file))
    says = (
        "Successfully installed DBD-Pg-3.1\n"
        f"! Configure failed for ExtUtils-PkgConfig-1.16. See {file} for details."
    )
    machine = Machine({"pkgconf": says})
    assert machine.run(["cpanm", "Tickit", "DBD::Pg"]).code == 0
    machine = Machine({"another": says})
    report = machine.run(["cpanm", "Tickit", "DBD::Pg"])
    end = runner.tail(report)
    assert any("requires the pkg-config utility" in line for line in end)
    assert not any("Other-1.0" in line for line in end)
    assert any("installed cpan:dbd-pg, and not cpan:tickit" in line for line in report.advice)


def test_the_tests_of_perl_run_at_the_same_time_until_one_fails(monkeypatch):
    monkeypatch.delenv("HARNESS_OPTIONS", raising=False)
    monkeypatch.setattr(runner, "_processors", lambda: [0, 1, 2, 3])
    machine = Machine({"x": "Result: FAIL"})
    assert machine.run(["cpanm", "X"]).rounds == 2
    assert machine.calls == [["env", "HARNESS_OPTIONS=j4", "cpanm", "X"], ["cpanm", "X"]]
    assert Machine({}).run(["make"]).code == 0


def test_tests_that_want_a_terminal_get_the_name_of_one(monkeypatch):
    monkeypatch.setattr(runner, "_processors", lambda: [0])
    monkeypatch.delenv("TERM", raising=False)
    machine = Machine({"x": "uninitialized value at lib/Tickit/Term.pm line 1\nResult: FAIL"})
    machine.run(["cpanm", "X"])
    assert machine.calls[-1] == ["env", "TERM=xterm", "cpanm", "X"]
    monkeypatch.setenv("TERM", "vt100")
    assert machine.run(["cpanm", "X"]).rounds == 1


def test_pkg_config_takes_two_options_that_ruby_gives_as_one(tmp_path, monkeypatch):
    program = tmp_path / "pkg-config"
    program.write_text('#!/bin/sh\nfor word do echo "[$word]"; done\n')
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    said = []

    class Ruby(Machine):
        def execute(self, argv, log):
            if argv[0] == "env":
                line = [*argv[:2], "pkg-config", "--libs --static", "a b"]
                said.append(subprocess.run(line, capture_output=True, text=True).stdout)
                return 0
            return super().execute(argv, log)

    report = Ruby({"x": "pkgconf: unknown option -- libs --static"}).run(["gem", "install", "x"])
    assert report.code == 0 and said == ["[--libs]\n[--static]\n[a b]\n"]


def test_a_module_that_asks_for_the_folder_of_its_library_gets_the_systems(monkeypatch):
    monkeypatch.setattr(runner, "_processors", lambda: [0])
    monkeypatch.delenv("SYBASE", raising=False)
    says = "Please set SYBASE in CONFIG, or set the $SYBASE environment variable at Makefile.PL"
    machine = Machine({"x": says})
    assert machine.run(["cpanm", "X"]).rounds == 2
    assert machine.calls[-1] == ["env", "SYBASE=/usr", "cpanm", "X"]
    assert machine.run(["make"]).rounds == 1
    assert Machine({"x": "set the JAVA_HOME environment variable"}).run(["cpanm", "X"]).rounds == 1


def test_a_version_with_a_v_has_a_folder_without_it(tmp_path):
    """EAV::XS 0.7.8, which fails as EAV-XS-v0.7.8: what its Makefile.PL said was not read."""
    file = tmp_path / ".cpanm/work/17.5/build.log"
    file.parent.mkdir(parents=True)
    file.write_text(
        "cpanm\nEntering EAV-XS-0.7.8\nConfiguring EAV-XS-v0.7.8\nRunning Makefile.PL\n"
        "WARNING: Could not found libidn2 and libidn libraries on this system.\n-> N/A\n"
        f"-> FAIL Configure failed for EAV-XS-v0.7.8. See {file} for details.\n"
    )
    says = f"! Configure failed for EAV-XS-v0.7.8. See {file} for details.\n"
    said, _ = runner.told_elsewhere(says)
    assert "Could not found libidn2" in said


def test_a_module_whose_own_tests_fail_is_told_from_one_that_does_not_compile(tmp_path):
    file = tmp_path / ".cpanm/work/17.5/build.log"
    file.parent.mkdir(parents=True)
    file.write_text(
        "\nEntering Graphics-Libplot-2.2\nRunning make test\nPERL_DL_NONLAZY=1 perl test.pl\n"
        "no screen here\n-> FAIL Installing Graphics::Libplot failed. See x\n"
        "\nEntering A-B-1.0\na.c:1:2: error: no\n-> FAIL Installing A::B failed. See x\n"
    )
    says = "".join(
        f"Building and testing {name} ... ! Installing {name} failed. See {file} for details.\n"
        for name in ("Graphics::Libplot", "A::B")
    )
    report = Machine({"x": says}).run(["cpanm", "Graphics::Libplot", "A::B"])
    [advice] = [line for line in report.advice if "only its own tests" in line]
    assert "--notest Graphics::Libplot" in advice and "A::B" not in advice
    end = "\n".join(runner.tail(report))
    assert "no screen here" in end and "a.c:1:2" in end  # both, not only the last


def test_a_build_hears_the_signals_that_a_shell_in_the_background_took_away():
    code = (
        "import signal, subprocess, sys; from pkgpls import runner\n"
        "signal.signal(signal.SIGINT, signal.SIG_IGN); runner._heard()\n"
        "see = 'import signal; print(signal.getsignal(signal.SIGINT) is not signal.SIG_IGN)'\n"
        "print(subprocess.run([sys.executable, '-c', see], capture_output=True).stdout)"
    )
    said = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert "True" in said.stdout


def test_who_waits_for_modules_of_perl_is_told_how_to(capsys):
    Machine({}).run(["cpanm", "X"])
    assert "pkgpls wait" in capsys.readouterr().err
    Machine({}).run(["make"])
    assert "pkgpls wait" not in capsys.readouterr().err


R = ["Rscript", "-e", 'install.packages(c("RODBC", "minpack.lm"), repos="https://x.org")']
R_SAYS = "* DONE (minpack.lm)\nERROR: configuration failed for package \u2018RODBC\u2019\n"


def test_what_r_installs_is_read_from_its_expression_or_script(tmp_path):
    assert runner.r_packages(R) == ["RODBC", "minpack.lm"]
    assert runner.r_packages(["R", "-q", "-e", "install.packages('curl')"]) == ["curl"]
    script = tmp_path / "all.R"
    script.write_text("install.packages(c('a.b',\n  'c'))\nlibrary(x)\ninstall.packages(\"d\")\n")
    assert runner.r_packages(["Rscript", str(script)]) == ["a.b", "c", "d"]
    assert runner.r_packages(["Rscript", "-e", "library('x')"]) == []
    assert runner.r_packages(["echo", "install.packages('x')"]) == []


def test_only_what_r_did_not_install_is_told_to_it_again():
    assert runner._without(R, ["minpack.lm"])[2].startswith('install.packages(c("RODBC"), repos')
    assert runner._without(R, ["RODBC"])[2].startswith('install.packages(c("minpack.lm"), repos')
    assert runner._without(R, ["RODBC", "minpack.lm"]) == R


def test_r_that_ends_well_without_having_installed_is_a_failure():
    says = R_SAYS + "installation of package \u2018RODBC\u2019 had non-zero exit status"

    class Quiet(Machine):
        def execute(self, argv, log):
            code = super().execute(argv, log)
            return code if "apt-get" in argv else 0

    machine = Quiet({"unixodbc-dev": says})
    report = machine.run(R)
    assert report.code == 0 and "unixodbc-dev" in report.installed
    report = Quiet({"nothing": says}).run(R)
    assert report.code == 1
    assert any("cran:minpack-lm, and not cran:rodbc" in line for line in report.advice)
    many = "  installation of 2 packages failed:  \u2018a.b\u2019, \u2018c\u2019"
    assert runner.r_failed(many) == ["a.b", "c"]
    guess = "installation of one or more packages failed,\n  probably \u2018a\u2019, \u2018b\u2019"
    assert runner.r_failed(guess) == ["a", "b"]
    error = "ERROR: configuration failed for package \u2018{0}\u2019\n"
    assert runner.r_failed(error.format("a") + "* DONE (a)\n" + error.format("b")) == ["b"]


def test_r_installs_several_at_once_and_one_by_one_when_the_memory_ends(monkeypatch):
    monkeypatch.setattr(runner, "width_of_machine", lambda: 3)
    monkeypatch.setattr(runner, "_processors", lambda: {0, 1, 2})
    monkeypatch.setattr(runner, "_free", lambda: 1 << 34)
    monkeypatch.delenv("CMAKE_BUILD_PARALLEL_LEVEL", raising=False)
    monkeypatch.delenv("R_PROFILE_USER", raising=False)
    machine = Machine({"x": "g++: fatal error: Killed signal terminated program cc1plus"})
    machine.run(R)
    [first, second] = [call for call in machine.calls if "LANGUAGE=en" in call]
    assert any(word.startswith("R_PROFILE_USER=") for word in first)
    assert not any(word.startswith("R_PROFILE_USER=") for word in second)
    # And CMake, that otelsdk builds with, is told of the processors in the first only
    assert "CMAKE_BUILD_PARALLEL_LEVEL=3" in first
    assert not any(word.startswith("CMAKE_BUILD_PARALLEL_LEVEL=") for word in second)


def test_only_what_failed_in_r_is_read_and_shown():
    text = (
        "* installing *source* package \u2018a\u2019 ...\nchecking for mpi.h... no\n* DONE (a)\n"
        "* installing *source* package \u2018b\u2019 ...\nsql.h not found\n"
        "* removing \u2018/l/b\u2019\n"
        "* installing *source* package \u2018c\u2019 ...\nno zlib\n\n"
        "The downloaded source packages are\n"
    )
    said = runner.r_said_of(text, ["b", "c", "never-began"])
    assert {name: words.strip() for name, words in said.items()} == {
        "b": "sql.h not found",
        "c": "no zlib",
    }


def test_the_lock_of_an_install_of_r_that_was_stopped_is_moved_and_kept(tmp_path, monkeypatch):
    lock = tmp_path / "00LOCK-x"
    (lock / "x").mkdir(parents=True)
    (lock / "x" / "before").write_text("the release from before")
    says = "failed to lock directory \u2018{0}\u2019 for modifying\nTry removing \u2018{1}\u2019\n"
    monkeypatch.setattr(runner, "_r_is_installing", lambda: True)
    assert runner._unlocked(says.format(tmp_path, lock)) == [] and lock.exists()
    monkeypatch.setattr(runner, "_r_is_installing", lambda: False)
    other = tmp_path / "mine"
    other.mkdir()
    assert runner._unlocked(says.format(tmp_path, other)) == [] and other.exists()
    assert runner._unlocked(says.format("/usr", lock)) == [] and lock.exists()
    [kept] = runner._unlocked(says.format(tmp_path, lock))
    assert not lock.exists() and Path(kept, "x", "before").read_text() == "the release from before"


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("error: RcppParallel requires cmake (>= 3.5); cmake was not found", "bin:cmake"),
        ("OS unsupported - unable to find GNU libtool", "bin:libtool"),
        ("Makefile.am:7: error: Libtool library used but 'LIBTOOL' is undefined", "bin:libtoolize"),
        (
            "Failed to complete patch task; patch(1) or git(1) is required. (RuntimeError)",
            "bin:patch",
        ),
        (
            "*** ExtUtils::PkgConfig requires the pkg-config utility, but it doesn't",
            "bin:pkg-config",
        ),
        ("* The libssl header files are required to build Net-SSLeay, but", "openssl/ssl.h"),
    ],
)
def test_what_r_and_perl_say_that_they_lack(text, name):
    from pkgpls.survey import errors_in

    assert errors_in(text, probes=False) == [name]


def test_a_gem_that_is_asked_for_as_source_gets_its_packages_before_the_first_try():
    report = Machine({}).run(["gem", "install", "--platform=ruby", "pg"])
    assert {"ruby-dev", "gcc", "make", "libpq-dev"} <= {*report.installed} and report.rounds == 1


def test_a_library_whose_package_forgot_what_it_is_linked_with(tmp_path, monkeypatch):
    here = tmp_path / "pc"
    here.mkdir()
    program = tmp_path / "pkg-config"
    (here / "symphony.pc").write_text(
        f"prefix={tmp_path}\nlibdir=${{prefix}}/pc\n\nName: SYMPHONY\nRequires: osi\n"
        "Libs: -L${libdir} -lSym -lz \\\n  -lown -lpthread -Wl,-z,now -l:odd.a\nLibs.private: -lm\n"
    )
    program.write_text(f'#!/bin/sh\necho "/none:{here}"\n')
    program.chmod(0o755)
    (here / "libown.a").touch()
    monkeypatch.setattr(runner.shutil, "which", lambda name: str(program))
    monkeypatch.setattr(runner, "_has_library", lambda name: name in ("Sym", "pthread"))
    start = time.time()
    assert list(runner.links_unsaid(start - 60)) == ["-lz"]
    assert runner.links_unsaid(start + 60) == {}  # it was here before
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    assert runner.links_unsaid(0) == {}
