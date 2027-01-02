import io
import threading
from pathlib import Path

import pytest

from pkgpls import cli, get, posit
from pkgpls.distro import find_distro
from pkgpls.older import Older
from pkgpls.runner import Report, others_of
from pkgpls.upstream import Source
from pkgpls.verify import NOT_FOUND, OFFICIAL, Check

DEBIAN = find_distro("debian:13")


class System:
    """What it has in its repositories, and what loads once a package or a build brought it."""

    def __init__(self, tmp_path, offers, *, builds=(), broken=()):
        self.offers, self.builds = dict(offers), set(builds)  # package -> what it makes load
        self.broken = set(broken)  # loads only after a build of its own load command
        self.here, self.packages, self.built, self.lines = set(), set(), [], []
        self.log = tmp_path / "build.log"
        self.log.write_text("fatal error: x.h: No such file or directory\n")
        self.programs = {}
        self.sources = {}

    def execute(self, argv, log):
        self.lines.append(list(argv))
        for package in self.offers.keys() & set(argv):
            self.packages.add(package)
            self.here.add(self.offers[package])
        return 0

    def check(self, names):
        def offered(name):
            ready = name.startswith(("r-cran-", "lib", "ruby-")) and not name.endswith("-dev")
            return name in self.offers or not ready

        return [Check(n, OFFICIAL if offered(n) else NOT_FOUND) for n in names]

    def load(self, one, python):
        if str(one) in self.here and str(one) not in self.broken:
            return "1.0", ""
        return "", "it does not load"

    def build(self, command, distro, *, install, progress):
        self.built.append(command)
        said = " ".join(command)
        for name in self.builds:
            if name.partition(":")[2] in said:
                self.here.add(name)
        self.broken -= {b for b in self.broken if b.partition(":")[2] in said}
        return Report(0, self.log)

    def get(self, *names, **more):
        return get.get(
            names,
            DEBIAN,
            where=self.programs.get,
            **{
                "read": lambda ones: {
                    one: self.sources.get(one, Source(["compiled"])) for one in ones
                },
                "progress": io.StringIO(),
                "wide": 1,
                "check": self.check,
                "build": self.build,
                "execute": self.execute,
                "load": self.load,
                "use": lambda kind, name: "",
                "learn": lambda kind, name: "",
                "show": lambda kind, name: [],
                "past": lambda kind, name, here: None,
                "of_its_time": lambda name, built, here: [],
                "tree": lambda names, **more: {},
                "share": lambda: False,
                "lacking_data": lambda packages: {},
                "light": lambda packages: [],
                "skips": lambda name: [],
                "lack": lambda name: ([], {}),
                "compiled_by_posit": lambda at, versions, r: set(),
                **more,
            },
        )


def origins(got):
    return {str(one): one.origin for one in got.wanted}


def test_what_the_distribution_has_is_not_compiled(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl", "ruby-fcgi": "gem:fcgi"})
    got = system.get("cran:RCurl", "gem:fcgi")
    assert set(origins(got).values()) == {"debian:13, ready"} and not system.built
    installs = [line for line in system.lines if "install" in line]
    assert len(installs) == 1  # all in one transaction


@pytest.mark.parametrize("name", ["RcppGSL", "RCurl"])
def test_what_compiles_for_its_user_comes_with_the_compilers(tmp_path, name):
    ready = f"r-cran-{name.lower()}"
    system = System(tmp_path, {ready: f"cran:{name}"})
    got = system.get(f"cran:{name}")
    assert set(origins(got).values()) == {"debian:13, ready"} and not system.built
    brought = {word for line in system.lines if "install" in line for word in line}
    tools = {"g++", "make", "gfortran", "libblas-dev", "liblapack-dev"}
    assert ready in brought and (tools <= brought if name == "RcppGSL" else not tools & brought)


def test_what_it_does_not_have_is_compiled_with_its_tools_in_the_same_transaction(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl"}, builds=["cran:fw", "gem:own"])
    got = system.get("cran:RCurl", "cran:fw", "gem:own")
    assert origins(got) == {
        "cran:RCurl": "debian:13, ready",
        "cran:fw": "CRAN",
        "gem:own": "rubygems.org",
    }
    [first] = [line for line in system.lines if "install" in line]
    assert {"r-cran-rcurl", "gcc", "g++", "make", "ruby-dev"} <= set(first)
    assert not any("RCurl" in " ".join(command) for command in system.built)


def test_the_sources_say_what_to_bring_before_the_first_try(tmp_path):
    offers = {"r-cran-rcpp": "cran:Rcpp"}
    system = System(tmp_path, offers, builds=["cran:fw"])
    system.sources = {
        ("cran", "fw"): Source(
            ["fftw3.h", "-lfftw3", "gsl/gsl_math.h", "compiled"],
            [("cran", "Rcpp"), ("cran", "b;c")],
        )
    }
    system.get("cran:fw")
    [first] = [line for line in system.lines if "install" in line]
    assert {"libfftw3-dev", "r-cran-rcpp", "gfortran"} <= set(first)
    assert "libgsl-dev" not in first  # one word alone is often of an optional part


def test_a_ready_package_that_does_not_load_is_repaired_and_then_compiled(tmp_path):
    offers = {"r-cran-rcppparallel": "cran:RcppParallel"}
    system = System(tmp_path, offers, broken=["cran:RcppParallel"])
    got = system.get("cran:RcppParallel")
    assert origins(got) == {"cran:RcppParallel": "debian:13, ready"}
    assert [command[:2] for command in system.built] == [["Rscript", "-e"]]
    system = System(tmp_path, {"r-cran-x1": "nothing"}, builds=["cran:x1"])
    system.builds, real = set(), system.build

    def build(command, *rest, **more):
        if "install.packages" in " ".join(command):
            system.here.add("cran:x1")
        return real(command, *rest, **more)

    system.build = build
    assert origins(system.get("cran:x1")) == {"cran:x1": "CRAN"}


def test_the_languages_are_built_at_the_same_time_and_what_fails_is_repaired_alone(tmp_path):
    system = System(tmp_path, {}, builds=["gem:pf2"])
    both, real = threading.Barrier(2, timeout=5), system.execute

    def execute(argv, log):
        argv = argv[next(i for i, word in enumerate(argv) if word != "env" and "=" not in word) :]
        if argv[0] in ("Rscript", "cpanm", "gem"):
            both.wait()  # breaks if one waits for the end of the other
            log.write(f"{argv[0]} was here\n".encode())
            system.here |= {"cran:fw"} if argv[0] == "Rscript" else set()
        return real(argv, log)

    system.execute = execute
    got = system.get("cran:fw", "gem:pf2", wide=2)
    assert origins(got) == {"cran:fw": "CRAN", "gem:pf2": "rubygems.org"}
    assert [command[0] for command in system.built] == ["gem"]
    log = got.log.read_text()  # R ends while the others are at it, and its part comes last
    assert "Rscript was here" in log and "gem was here" in log


def test_r_compiles_while_the_packages_of_the_others_are_installed(tmp_path):
    system = System(tmp_path, {})
    real, began, installed = system.execute, threading.Event(), threading.Event()

    def execute(argv, log):
        if "Rscript" in argv:
            began.set()
            assert installed.wait(10)  # it is still compiling when the packages of Ruby come
            system.here.add("cran:fw")
        elif "install" in argv and "ruby-dev" in argv:
            assert began.wait(10)
            installed.set()
        elif "gem" in argv:
            system.here.add("gem:pf2")
        return real(argv, log)

    system.execute = execute
    got = system.get("cran:fw", "gem:pf2", wide=2)
    assert origins(got) == {"cran:fw": "CRAN", "gem:pf2": "rubygems.org"}
    assert not system.built  # nothing was built twice
    first = next(line for line in system.lines if "install" in line)
    assert "r-base-core" in first and "ruby-dev" not in first


@pytest.mark.parametrize(("files", "first"), [(3, "-j2"), (4, "-j3")])
def test_two_of_r_beside_each_other_take_the_memory_of_one(tmp_path, monkeypatch, files, first):
    monkeypatch.setattr(get.os, "cpu_count", lambda: 3)
    monkeypatch.setattr(get, "free", lambda: files * get.MEMORY_OF_A_FILE)
    monkeypatch.delenv("CMAKE_BUILD_PARALLEL_LEVEL", raising=False)
    system = System(tmp_path, {})
    system.sources = {("cran", "large"): Source(["a.h", "b.h", "compiled"])}
    system.get("cran:small", "cran:large", wide=0)
    [large] = [x for x in system.lines if "install.packages" in x[-1] and "large" in x[-1]]
    assert f"MAKEFLAGS={first}" in large
    [small] = [x for x in system.lines if "install.packages" in x[-1] and "small" in x[-1]]
    assert not any(word.startswith("MAKEFLAGS") for word in small)  # one file after another


@pytest.mark.parametrize("ready", [True, False])
def test_what_posit_compiled_brings_its_libraries_and_no_tool_to_build(tmp_path, ready):
    system = System(tmp_path, {}, builds=["cran:sdk"])
    says = ["bin:cmake", "package:protobuf-compiler", "-lprotobuf"]  # as otelsdk
    system.sources = {
        ("cran", "sdk"): Source(["compiled"], versions={"sdk": "0.3.0"}, declares=says)
    }
    of_posit(system, "cran:sdk", served={"sdk"} if ready else set())
    brought = {word for line in system.lines if "install" in line for word in line}
    assert "libprotobuf-dev" in brought
    assert ({"cmake", "protobuf-compiler"} <= brought) is not ready


def test_two_of_r_with_nothing_in_common_do_not_wait_for_each_other(tmp_path):
    system = System(tmp_path, {"r-cran-coda": "cran:coda"})
    system.sources = {
        ("cran", "otelsdk"): Source(["a.h", "b.h", "compiled"], [("cran", "otel")]),
        ("cran", "neojags"): Source(["compiled"], [("cran", "rjags"), ("cran", "coda")]),
        ("cran", "runjags"): Source(["compiled"], [("cran", "rjags"), ("cran", "coda")]),
    }
    repaired = threading.Event()
    waited = []

    def execute(argv, log):
        if "install.packages" in " ".join(argv) and "otelsdk" in argv[-1]:
            waited.append(repaired.wait(5))
            system.here.add("cran:otelsdk")
        return system.execute(argv, log)

    def build(command, *rest, **more):
        if "neojags" in " ".join(command):
            system.here |= {"cran:neojags", "cran:runjags"}
            repaired.set()
        return system.build(command, *rest, **more)

    three = ("cran:otelsdk", "cran:neojags", "cran:runjags")
    got = system.get(*three, wide=3, execute=execute, build=build)
    assert waited == [True] and not any(one.error for one in got.wanted)
    lines = [line for line in system.lines if "install.packages" in " ".join(line)]
    assert sorted("otelsdk" in line[-1] for line in lines) == [False, True]
    # With little room they are one build, as before
    small = System(tmp_path, {}, builds=[])
    small.sources = system.sources
    small.get(*three, wide=1)
    assert all(name.partition(":")[2] in " ".join(small.built[0]) for name in three)


def test_what_is_of_cpan_compiles_while_the_packages_of_r_are_installed(tmp_path):
    system = System(tmp_path, {})
    real, began, installed = system.execute, threading.Event(), threading.Event()

    def execute(argv, log):
        if "cpanm" in argv and argv[-1] == "Punk":
            began.set()
            assert installed.wait(10)  # it is still compiling when the packages of R come
            system.here.add("cpan:Punk")
        elif "install" in argv and "r-base-core" in argv:
            assert began.wait(10)
            installed.set()
        elif "Rscript" in argv:
            system.here.add("cran:fw")
        return real(argv, log)

    system.execute = execute
    got = system.get("cran:fw", "cpan:Punk", wide=2)
    assert origins(got) == {"cran:fw": "CRAN", "cpan:Punk": "CPAN"} and not system.built
    first = next(line for line in system.lines if "install" in line)
    assert "cpanminus" in first and "r-base-core" not in first


def test_what_a_library_is_linked_with_comes_when_its_package_does_not_say_it(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl"})
    # As if it did not help: it is asked for once
    got = system.get("cran:RCurl", unsaid=lambda since: {"-lz": "/usr/lib/pkgconfig/symphony.pc"})
    assert "  zlib1g-dev: -lz, asked by /usr/lib/pkgconfig/symphony.pc" in get.told(got)
    came = [line for line in system.lines if "install" in line]
    assert ["zlib1g-dev" in line for line in came] == [False, True]


@pytest.mark.parametrize(("megabytes", "builds"), [(0, 1), (900, 1), (2200, 3), (90000, 4)])
def test_the_memory_says_how_many_languages_are_built_at_once(monkeypatch, megabytes, builds):
    monkeypatch.setattr(get, "free", lambda: megabytes * 1024 * 1024)
    monkeypatch.setattr(get.os, "cpu_count", lambda: 4)
    assert get.languages_at_once() == builds


def test_the_index_is_brought_once(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl"}, builds=["cran:fw", "gem:pf2"])
    system.get("cran:RCurl", "cran:fw", "gem:pf2")
    assert [line[-2:] for line in system.lines].count(["update", "-q"]) == 1


def test_the_newest_and_the_programs_of_another_place_do_not_take_what_is_ready(tmp_path):
    offers = {"ruby-fcgi": "gem:fcgi"}
    system = System(tmp_path, offers, builds=["gem:fcgi"])
    assert origins(system.get("gem:fcgi", newest=True)) == {"gem:fcgi": "rubygems.org"}
    system = System(tmp_path, offers, builds=["gem:fcgi"])
    system.programs = {"ruby": "/home/me/.rbenv/shims/ruby"}  # it does not see those packages
    assert origins(system.get("gem:fcgi")) == {"gem:fcgi": "rubygems.org"}


def test_what_is_here_is_left_as_it_is(tmp_path):
    system = System(tmp_path, {})
    system.programs, system.here = {"perl": "/usr/bin/perl"}, {"cpan:DBI"}
    assert origins(system.get("cpan:DBI")) == {"cpan:DBI": "already here"}
    assert not system.lines and not system.built


def test_the_end_has_a_line_for_each_and_why_one_failed(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl"})
    got = system.get("cran:RCurl", "cran:nothere")
    said = "\n".join(get.told(got))
    assert "cran:RCurl    loads, 1.0, debian:13, ready" in said
    assert "cran:nothere  does not load" in said and "1 of 2 loaded just now" in said
    assert "x.h: No such file" in said


def test_a_python_project_without_a_ready_package_wants_a_python(tmp_path):
    system = System(tmp_path, {}, builds=["pypi:lxml"])
    system.check = lambda names: [Check(n, NOT_FOUND) for n in names]
    [one] = system.get("pypi:lxml").wanted
    assert "--python" in one.error and not system.built
    system.programs = {"python3": "/usr/bin/python3"}
    got = system.get("pypi:lxml", python="/venv/bin/python")
    assert origins(got) == {"pypi:lxml": "PyPI"}
    assert system.built == [["/venv/bin/python", "-m", "pip", "install", "lxml"]]


@pytest.mark.parametrize(
    "text",
    [
        "RCurl",
        "npm:x",
        "cran:a);system('x'",
        "gem:-x",
        "cpan:A;b",
        "gem:a#{b}",
        "pypi:",
        "cran:a\n",
    ],
)
def test_only_names_are_taken(text, capsys, monkeypatch):
    with pytest.raises(get.NotAName):
        get.read_name(text)
    monkeypatch.setattr(cli, "host_distro_id", lambda: "debian:13")
    assert cli.main(["get", "--", text]) == 2
    assert "write it as cran:RCurl" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "distro", "package"),
    [
        ("cran:minpack.lm", "debian:13", "r-cran-minpack.lm"),
        ("cran:RCurl", "fedora:45", "R-RCurl"),
        ("cpan:Imager", "debian:13", "libimager-perl"),
        ("cpan:DBD-Pg", "fedora:45", "perl-DBD-Pg"),
        ("gem:ffi_yajl", "ubuntu:24.04", "ruby-ffi-yajl"),
        ("gem:pg", "opensuse:16.0", ""),
        ("pypi:python-ldap", "debian:13", "python3-ldap"),
        ("cran:RCurl", "wolfi", ""),
    ],
)
def test_the_name_that_each_distribution_gives(name, distro, package):
    assert get.ready_name(get.read_name(name), find_distro(distro)) == package


def test_the_gem_is_found_by_the_file_that_it_has(tmp_path):
    command = get.loading(get.read_name("gem:ruby-magic-static"))
    assert command[0] == "ruby" and "{{" not in command[2] and '#{s.version}"' in command[2]
    assert Path(command[0]).name == "ruby"


def test_the_name_of_a_perl_module_is_shown_whole():
    assert cli._safe("cpan:DBD::Sybase  loads") == "cpan:DBD::Sybase  loads"
    for bad in ("::error::x", "cpan:::error::x", "xcpan:A::set-output name=a::b"):
        assert "\N{REPLACEMENT CHARACTER}" in cli._safe(bad)


def test_what_loads_and_says_that_a_part_is_missing_is_not_called_complete(tmp_path):
    said = "rgrpc was installed without gRPC C++; its functions will error. See ?grpc_available."
    assert get.lacks(f"Loading required package: x\n{said}\n") == said
    assert not get.lacks("Loading required package: methods\nThe following object is masked\n")
    one = get.Wanted("cran", "rgrpc", "CRAN", "0.1.3", lacks=said)
    told = get.told(get.Got([one], tmp_path / "x"))
    assert f"cran:rgrpc is incomplete, it says: {said}" in told


RGRPC = """* installing *source* package 'rgrpc' ...
rgrpc: pkg-config cannot find 'grpc++'.
  Installing WITHOUT gRPC: every call errors and
  Ubuntu/Debian: sudo apt install libgrpc++-dev libprotobuf-dev
* DONE (rgrpc)
"""


@pytest.mark.parametrize("wide", [1, 2])
def test_what_says_that_it_is_incomplete_is_built_again_with_what_it_named(tmp_path, wide):
    system = System(tmp_path, {}, builds=["cran:rgrpc", "gem:own"])
    system.log.write_text(RGRPC)
    whole = {"libgrpc++-dev", "libprotobuf-dev"}

    def execute(argv, log):
        system.lines.append(list(argv))
        if "install" in argv:
            system.packages |= set(argv)
        elif any("rgrpc" in word for word in argv):
            log.write(RGRPC.encode())
            system.here.add("cran:rgrpc")
        elif "gem" in argv:
            system.here.add("gem:own")
        return 0

    def load(one, python):
        if one.name == "rgrpc" and not whole <= system.packages:
            one.lacks = "installed without gRPC C++"
        return system.load(one, python)

    got = system.get("cran:rgrpc", "gem:own", execute=execute, load=load, wide=wide)
    [one] = [one for one in got.wanted if one.name == "rgrpc"]
    assert not one.error and not one.lacks and whole <= set(got.installed)


def test_what_stays_incomplete_is_said_and_not_built_for_ever(tmp_path):
    system = System(tmp_path, {}, builds=["cran:rgrpc"])

    def load(one, python):
        one.lacks = "installed without its engine"
        return system.load(one, python)

    got = system.get("cran:rgrpc", load=load)
    assert any("cran:rgrpc is incomplete" in line for line in get.told(got))
    assert len(system.built) == 1


def test_the_log_says_how_long_each_stage_took(tmp_path):
    got = System(tmp_path, {"r-cran-rcurl": "cran:RCurl"}, builds=["gem:own"]).get(
        "cran:RCurl", "gem:own"
    )
    last = got.log.read_text().splitlines()[-1]
    for stage in ("asking the package manager", "installing packages", "reading sources", "builds"):
        assert stage in last


def test_each_one_is_tried_and_its_line_says_how_it_went(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl", "ruby-fcgi": "gem:fcgi"})
    got = system.get(
        "cran:RCurl",
        "gem:fcgi",
        "cran:none",
        use=lambda kind, name: "its own example url ran" if kind == "cran" else "",
        learn=lambda kind, name: "/gems/fcgi/README.md",
    )
    first, second, third, *_ = get.told(got)
    assert first.endswith("debian:13, ready; its own example url ran")
    assert second.endswith("ready; not tried, how to use it: /gems/fcgi/README.md")
    assert third.endswith("does not load")  # and nothing of it is run


def test_the_log_has_the_reason_of_each_package(tmp_path):
    system = System(tmp_path, {}, builds=["gem:pg"])
    system.sources = {("gem", "pg"): Source(["compiled", "libpq-fe.h", "-lpq"])}
    log = system.get("gem:pg").log.read_text()
    assert "# libpq-dev: libpq-fe.h, in the source of gem:pg" in log


def test_a_build_of_many_files_uses_the_processors(monkeypatch, tmp_path):
    monkeypatch.setattr(get.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("R_MAKEVARS_USER", raising=False)
    monkeypatch.delenv("CMAKE_BUILD_PARALLEL_LEVEL", raising=False)
    cmake = "CMAKE_BUILD_PARALLEL_LEVEL=3"  # otelsdk builds with it, and one file at a time
    env, jobs, level, flags = get.quicker("cran", 3, str(tmp_path))
    assert (env, jobs, level) == ("env", "MAKEFLAGS=-j3", cmake)
    assert "CXX17FLAGS += -g0" in Path(flags.partition("=")[2]).read_text()
    assert get.quicker("gem", 3, "") == ["env", "MAKEFLAGS=-j3 -- debugflags=-g0", cmake]
    assert get.quicker("cpan", 3, "") == ["env", "MAKEFLAGS=-j3 -- PERLTYPE=-g0", cmake]
    assert get.quicker("cran", 1, str(tmp_path)) == []
    (tmp_path / ".R").mkdir()
    (tmp_path / ".R/Makevars").write_text("CFLAGS = -O3")  # the user's own flags stay
    assert get.quicker("cran", 3, str(tmp_path)) == ["env", "MAKEFLAGS=-j3", cmake]
    assert "Ncpus = 3)" in get.building("cran", ["fw"], jobs=3)[-1]
    assert "Ncpus" not in get.building("cran", ["fw"])[-1]


def of_posit(system, *names, served, **more):
    """`get` of packages of R in a system whose package manager says the version of R."""

    def check(asked):
        return [
            Check(c.package, c.verdict, "4.5.0-3+b1" if c.package == "r-base-core" else "")
            for c in system.check(asked)
        ]

    asked = []

    def compiled(at, versions, r):
        asked.append((at, dict(versions), r))
        return set(served)

    got = system.get(*names, check=check, compiled_by_posit=compiled, **more)
    return got, asked


def test_what_posit_compiled_for_this_system_needs_no_compiler(tmp_path):
    system = System(tmp_path, {})
    system.sources = {("cran", "fw"): Source(["compiled"], versions={"fw": "1.2"})}
    real = system.execute

    def execute(argv, log):
        if "Rscript" in argv:
            assert "packagemanager.posit.co/cran/__linux__/trixie/latest" in argv[-1]
            system.here.add("cran:fw")
        return real(argv, log)

    got, asked = of_posit(system, "cran:fw", served=["fw"], execute=execute)
    assert asked == [(posit.repository(DEBIAN), {"fw": "1.2"}, "4.5.0-3+b1")]
    assert get.told(got)[0] == "cran:fw  loads, 1.0, CRAN, compiled by Posit"
    assert "r-base-core" in got.installed and "g++" not in got.installed
    assert not system.built


def test_what_does_not_load_as_posit_compiled_it_is_compiled_from_cran(tmp_path):
    system = System(tmp_path, {}, builds=["cran:fw"])
    system.sources = {("cran", "fw"): Source(["compiled"], versions={"fw": "1.2"})}
    system.builds = set()
    real = system.build

    def build(command, distro, **more):
        if "install.packages" in command[-1]:
            assert "posit" not in command[-1]
            system.here.add("cran:fw")
        return real(command, distro, **more)

    got, _ = of_posit(system, "cran:fw", served=["fw"], build=build)
    assert origins(got) == {"cran:fw": "CRAN"}
    assert len(system.built) == 2  # first what its load command lacks, then the compilation


def test_posit_can_be_left_out(tmp_path, monkeypatch):
    sources = {("cran", "fw"): Source(["compiled"], versions={"fw": "1.2"})}
    system = System(tmp_path, {}, builds=["cran:fw"])
    system.sources = sources
    _, asked = of_posit(system, "cran:fw", served=["fw"], no_posit=True)
    assert not asked
    monkeypatch.setenv("PKGPLS_NO_POSIT", "1")
    assert posit.repository(DEBIAN) == ""


@pytest.mark.parametrize(("one", "where"), [("gem:fw", "ARCH_FLAG"), ("cpan:Fw", "PERLTYPE")])
def test_c_that_is_older_than_the_compiler_is_read_as_it_was(tmp_path, one, where):
    # ruby-pcap 0.8.1 on Debian 13: 101 of the 124 commands that agents ran after a `get`
    system = System(tmp_path, {})
    error = (
        "Fw.c:113:1: error: type of \u2018val\u2019 defaults to \u2018int\u2019 [-Wimplicit-int]\n"
    )
    system.log.write_text(error)

    def execute(argv, log):
        system.lines.append(list(argv))
        if "-Wno-error=incompatible-pointer-types" in " ".join(argv):
            system.here.add(one)
        elif any("implicit-int" in word for word in argv):  # the next file has another kind
            log.write(b"b.c:1:2: error: passing argument 1 [-Wincompatible-pointer-types]\n")
        return 0

    past = pytest.fail  # the newest is what was asked for
    (got,) = system.get(one, execute=execute, past=past).wanted
    flags = "-Wno-error=implicit-int\\ -Wno-error=incompatible-pointer-types"
    assert any(f" -- {where}=-g0\\ {flags}" in word for line in system.lines for word in line)
    assert not got.error and "Fw.c:113: `val` has no type there" in got.origin

    system = System(tmp_path, {})  # what no flag mends says what it said
    (got,) = system.get(one).wanted
    assert got.error == "it does not load"


def test_an_older_release_gets_in_where_the_newest_does_not(tmp_path, monkeypatch):
    monkeypatch.setattr(get, "own_version", lambda kind: "4.5.0")
    system = System(tmp_path, {})
    release = Older("1.0", "2.0", "2.0 wants R >= 4.6", "https://x/fw_1.0.tar.gz", ["Rcpp"])
    real = system.build

    def build(command, distro, **more):
        if release.address in command[-1]:
            assert 'setdiff(c("Rcpp")' in command[-1]
            system.here.add("cran:fw")
        return real(command, distro, **more)

    got = system.get("cran:fw", build=build, past=lambda kind, name, here: release)
    said = get.told(got)
    assert said[0] == "cran:fw  loads, 1.0, CRAN, an older release: 2.0 wants R >= 4.6"
    assert not got.reports
    # And one that does not get in either says what the newest did
    system = System(tmp_path, {})
    got = system.get("gem:fw", past=lambda kind, name, here: Older("1", "2", "2 does not"))
    assert got.wanted[0].error == "it does not load"
    assert system.built[-1][-3:] == ["fw", "-v", "1"] and got.reports


RICE = (
    "/var/lib/gems/3.3.0/gems/rice-4.12.0/include/rice/rice.hpp:14933:52: error: no member\n"
    "Gem files will remain installed in /var/lib/gems/3.3.0/gems/fw-0.1.1 for inspection.\n"
)


def test_a_gem_is_built_with_what_there_was_when_it_was_released(tmp_path, monkeypatch):
    # taglib-simple 0.1.1, of January 2025, does not build with the rice of April 2026
    monkeypatch.setattr(get, "own_version", lambda kind: "3.3.8")
    asked, builds = [], True

    def execute(argv, log):
        system.lines.append(list(argv))
        if builds and "RUBYLIB=/var/lib/gems/3.3.0/gems/rice-4.3.3/lib" in argv:
            system.here.add("gem:fw")
        return 0

    def of_its_time(name, built, here):
        asked.append((name, built["rice"], here))
        return [("rice", "4.3.3")]

    system = System(tmp_path, {})
    system.log.write_text(RICE)
    got = system.get("gem:fw", execute=execute, of_its_time=of_its_time, past=pytest.fail)
    assert asked == [("fw", "4.12.0", "3.3.8")]
    assert ["gem", "install", "--no-document", "rice", "-v", "4.3.3"] in system.lines
    assert not got.reports and get.told(got)[0].endswith(
        ", built with rice 4.3.3, of its time, for it does not build with rice 4.12.0"
    )
    builds = False  # what it does not mend says what it said
    system = System(tmp_path, {})
    system.log.write_text(RICE)
    got = system.get("gem:fw", execute=execute, of_its_time=of_its_time)
    assert got.wanted[0].error == "it does not load" and got.reports


BUILT = (
    "$ gem install --no-document fw-pre_x\n"
    "Successfully installed fw-pre_x-1.1.1-x86_64-linux\n1 gem installed\n"
)


def test_a_gem_that_comes_compiled_and_does_not_load_is_compiled_here(tmp_path):
    # ed-precompiled_bcrypt_pbkdf on Debian 13
    system = System(tmp_path, {})
    system.log.write_text(BUILT)
    lost = "libruby.so.{}: cannot open shared object file: No such file or directory - /x.so\n"
    error = lost.format("3.4") + lost.format("3.3")
    source = ["gem", "install", "--no-document", "fw-pre_x", "-v", "1.1.1", "--platform=ruby"]

    def load(one, python):
        return ("1.1.1", "") if source in system.built else ("", error)

    got = system.get("gem:fw-pre_x", load=load, past=pytest.fail)
    gone = ["gem", "uninstall", "fw-pre_x", "-v", "1.1.1", "--platform=x86_64-linux", "-x", "-I"]
    assert gone in system.lines and not got.reports
    assert get.told(got)[0].endswith(
        ", compiled from its source, for the one that comes compiled looks for libruby.so.3.3,"
        " that is not here"
    )
    assert len(others_of(source)) == 1  # "ruby" is no gem of this line


def test_a_gem_that_was_compiled_here_is_not_taken_away(tmp_path):
    system = System(tmp_path, {})
    system.log.write_text("Successfully installed fw-1.1.1\n1 gem installed\n")
    system.get("gem:fw")
    assert not any("uninstall" in line for line in system.lines)


def test_what_ruby_says_comes_without_where_it_was_called_from(tmp_path, monkeypatch):
    program = tmp_path / "ruby"
    program.write_text(
        "#!/bin/sh\nexec >&2\necho 'a.rb:1: libruby.so.3.3: cannot open (LoadError)'\n"
        "printf '\\tfrom b.rb:2\\n'\nexit 1\n"
    )
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    error = get._load(get.read_name("gem:fw"), "")[1]
    assert error == "a.rb:1: libruby.so.3.3: cannot open (LoadError)"


JAGS = (
    "configure: error: pkg-config found JAGS 4.3.2 but rjags requires JAGS 5.x.y\n"
    "ERROR: configuration failed for package \u2018rjags\u2019\n"
)
RUNJAGS = "ERROR: compilation failed for package \u2018runjags\u2019\n"
WAITS = "ERROR: dependency \u2018runjags\u2019 is not available for package \u2018neojags\u2019\n"


def test_sources_are_read_while_the_package_manager_brings_its_index(tmp_path):
    system = System(tmp_path, {}, builds=["cran:monoreg"])
    began, read = threading.Event(), []

    def check(names):
        assert began.wait(5)  # one after the other, it would wait for ever
        return system.check(names)

    def sources(ones):
        began.set()
        read.extend(ones)
        return {one: Source(["compiled"]) for one in ones}

    got = system.get("cran:monoreg", check=check, read=sources)
    assert not got.wanted[0].error and read.count(("cran", "monoreg")) == 1


def test_prima_is_loaded_without_a_screen_where_there_is_none(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    line = get.loading(get.Wanted("cpan", "Prima::Cairo"))
    assert line[:3] == ["perl", "-MPrima::noX11", "-MPrima::Cairo"]
    assert get.loading(get.Wanted("cpan", "Cairo"))[1] == "-MCairo"
    one = get.Wanted("cpan", "Prima::Cairo", "CPAN", "1.08", tried="3 of its tests ran and pass")
    said = get.told(get.Got([one], Path("x.log")))
    assert any("`use Prima::noX11;`" in line for line in said)  # whoever uses it meets the same
    monkeypatch.setenv("DISPLAY", ":0")
    assert get.loading(get.Wanted("cpan", "Prima::Cairo"))[1] == "-MPrima::Cairo"


def test_what_a_package_depends_on_goes_back_a_release(tmp_path, monkeypatch):
    # neojags 0.1.8 on Debian 13, that has JAGS 4: rjags and runjags go back, and it does not
    monkeypatch.setattr(get, "own_version", lambda kind: "4.5.0")
    system = System(tmp_path, {})
    releases = {
        "rjags": Older("4-18", "5-6", "5-6 does not build here", "https://x/rjags_4-18.tar.gz"),
        "runjags": Older("2.2.2-5", "2.3.1-1", "2.3.1-1 does not build here", "https://x/runjags"),
    }
    asked, gone_back = [], []
    real = system.build

    def build(command, distro, **more):
        report = real(command, distro, **more)
        for name, release in releases.items():
            if release.address in command[-1]:
                gone_back.append(name)
                return report
        if len(gone_back) == 2:
            system.here.add("cran:neojags")
        report.log.write_text(JAGS + RUNJAGS + WAITS)
        return report

    def past(kind, name, here):
        asked.append(name)
        return releases.get(name)

    got = system.get("cran:neojags", build=build, past=past)
    assert asked == gone_back == ["rjags", "runjags"]
    assert get.told(got)[0] == (
        "cran:neojags  loads, 1.0, CRAN, with rjags 4-18, for 5-6 does not build here,"
        " runjags 2.2.2-5, for 2.3.1-1 does not build here"
    )
    assert not got.reports


def test_only_what_waits_for_another_makes_a_dependency_go_back():
    assert get.failed_alone(JAGS + RUNJAGS + WAITS + JAGS) == ["rjags", "runjags"]
    lazy = "ERROR: lazy loading failed for package \u2018runjags\u2019\n"  # with rjags 4-18
    assert get.failed_alone(JAGS + lazy + WAITS) == ["rjags", "runjags"]
    assert get.waits_for_another("neojags", JAGS + RUNJAGS + WAITS)
    assert not get.waits_for_another("runjags", JAGS + RUNJAGS + WAITS)


def test_the_log_says_what_the_machine_waited_for_and_what_was_repaired(tmp_path):
    (tmp_path / "io").write_text(
        "some avg10=1.0 avg60=3.7 avg300=9.7 total=2500000\nfull avg10=0 total=9\n"
    )
    assert get.waits(tmp_path) == {"disk": 2.5}
    assert get.waits(tmp_path / "none") == {}
    system = System(tmp_path, {}, builds=["gem:pg"])
    assert "# every one loads: an error above" in system.get("gem:pg").log.read_text()
    assert "# every one loads" not in System(tmp_path, {}).get("gem:pg").log.read_text()


def test_a_module_that_the_distribution_has_is_taken_from_it_at_any_depth(tmp_path):
    system = System(tmp_path, {"libdbi-perl": "cpan:DBI"}, builds=["cpan:Punk"])

    def tree(names, lacks=None):
        if lacks:
            assert lacks({"DBIx::Loop": "0", "DBI": "1.6"}) == {"DBIx::Loop"}
        return {"Punk": {"DBIx::Loop"}, "DBIx::Loop": set(), "Eshu": set()}

    real = system.execute

    def execute(argv, log):
        if argv[-1] == "Punk":
            system.here.add("cpan:Punk")
        return real(argv, log)

    system.sources["cpan", "Eshu"] = Source(["expat.h", "-lexpat"])
    got = system.get("cpan:Punk", wide=2, tree=tree, execute=execute)
    # What a module that it brings wants is there before the first build, and it is not built twice
    order = [" ".join(line) for line in system.lines]
    headers = next(i for i, line in enumerate(order) if "libexpat1-dev" in line)
    assert headers < next(
        i for i, line in enumerate(order) if "cpanm" in line and "--notest" in line
    )
    assert "libdbi-perl" in got.installed
    # The tests of what was asked for are run where cpanm built it, and the others' folders go away
    apart = {line[-1]: any("CPANM_HOME" in w for w in line) for line in system.lines}
    assert apart["DBIx::Loop"] and not apart["Punk"]
    built = [line[-1] for line in system.lines if "cpanm" in line]
    assert built.index("DBIx::Loop") < built.index("Punk") and built[-1] == "Punk"


def test_what_loads_is_said_while_the_others_build(tmp_path):
    said = io.StringIO()
    system = System(tmp_path, {"libdbi-perl": "cpan:DBI"}, builds=["cpan:Fw"])
    system.get("cpan:DBI", "cpan:Fw", progress=said)
    assert "cpan:DBI can be used now, the report will show how" in said.getvalue()
    assert "cpan:Fw can be used now" not in said.getvalue()  # the report comes with it


def test_the_first_help_says_what_changes_the_system(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    said = capsys.readouterr().out
    assert "Only `get` and `run --install` change this system." in said
    assert "signed repositories" in said and "Every command\nthat they run is in the log" in said
    for name in ("debian:13", "ubuntu:24.04"):
        assert "--no-remove" in find_distro(name).install_command(["gcc"], unattended=True)


def test_what_an_r_package_calls_and_only_suggests_comes_if_it_is_ready(tmp_path):
    system = System(tmp_path, {"r-cran-json": "cran:json"}, builds=["cran:fw"])
    system.sources["cran", "fw"] = Source(["compiled"], uses=["json"])
    got = system.get("cran:fw", light=list)
    assert "r-cran-json" in got.installed
    assert "  r-cran-json: cran:fw calls it, and only suggests it" in get.told(got)
    system = System(tmp_path, {"r-cran-json": "cran:json"}, builds=["cran:fw"])
    system.sources["cran", "fw"] = Source(["compiled"], uses=["json"])
    assert "r-cran-json" not in system.get("cran:fw", light=lambda ones: []).installed


@pytest.mark.parametrize("loads", [True, False])
def test_a_gem_is_linked_with_the_library_of_the_system_if_it_takes_that(tmp_path, loads):
    system = System(tmp_path, {}, builds=["gem:def"])
    system.sources["gem", "def"] = Source(["zlib.h", get.TAKES_SYSTEM])
    real = system.execute

    def execute(argv, log):
        if argv[-1] == "--use-system-libraries" and loads:
            system.here.add("gem:def")
        elif argv[-1] == "pf2":
            system.here.add("gem:pf2")
        return real(argv, log)

    got = system.get("gem:def", "gem:pf2", wide=2, execute=execute)
    assert origins(got) == {"gem:def": "rubygems.org", "gem:pf2": "rubygems.org"}
    lines = [" ".join(line) for line in system.lines if "gem" in line]
    assert lines[0].endswith("gem install --no-document def -- --use-system-libraries")
    assert lines[1].endswith("gem install --no-document pf2")
    assert bool(system.built) is not loads  # the way of before, where that did not do


def test_what_its_tests_skip_without_is_installed_and_they_run_again(tmp_path):
    offers = {"libdbd-sqlite3-perl": "perl:DBD::SQLite"}
    system, runs = System(tmp_path, offers, builds=["cpan:Punk"]), []

    def use(kind, name):
        runs.append("libdbd-sqlite3-perl" in str(system.lines))
        return "ran"

    got = system.get(
        "cpan:Punk", use=use, light=list, skips=lambda name: ["DBD::SQLite", "Not::Offered"]
    )
    assert runs == [False, True] and "libdbd-sqlite3-perl" in got.installed
    assert "  libdbd-sqlite3-perl: DBD::SQLite, for tests of cpan:Punk" in get.told(got)


def test_a_program_that_its_tests_call_is_installed_and_they_run_again(tmp_path):
    system, runs = System(tmp_path, {"rpm": "bin:rpmbuild"}, builds=["cpan:URPM"]), []

    def use(kind, name):
        runs.append("rpm" in str(system.lines))
        return "ran"

    got = system.get("cpan:URPM", use=use, light=list, skips=lambda name: ["bin:rpmbuild"])
    assert runs == [False, True]
    assert "  rpm: rpmbuild, for tests of cpan:URPM" in get.told(got)


def test_what_a_part_of_a_module_wants_and_nothing_declares_is_brought(tmp_path):
    offers = {"libanyevent-perl": "perl:AnyEvent", "libtry-tiny-perl": "perl:Try::Tiny"}
    system = System(tmp_path, offers, builds=["cpan:Net::Libwebsockets"])

    def lack(name):
        wants = [] if "libtry-tiny-perl" in str(system.lines) else ["Try::Tiny"]
        return wants, {"AnyEvent": "Net::Libwebsockets::Loop::AnyEvent"}

    got = system.get("cpan:Net::Libwebsockets", lack=lack)
    assert "libtry-tiny-perl" in got.installed and "libanyevent-perl" not in got.installed
    assert (
        "cpan:Net::Libwebsockets wants Try::Tiny and does not declare it: it is here now; it has"
        " parts for what is not here, `pkgpls get cpan:` brings it:"
        " Net::Libwebsockets::Loop::AnyEvent with AnyEvent"
    ) in get.told(got)


def test_what_waits_for_a_server_is_left_to_try(tmp_path):
    system = System(tmp_path, {}, builds=["cran:RMySQL", "cran:cld3"])
    idle = "its own example a ran; 5 more did nothing, for they want `has()`, and here it is not so"
    got = system.get(
        "cran:RMySQL", "cran:cld3", use=lambda kind, name: idle if name == "RMySQL" else "ran"
    )
    said = "\n".join(get.told(got))
    assert "cran:cld3 did their own work just now" in said and "Only cran:RMySQL is left" in said


def test_small_data_that_a_library_recommends_is_installed(tmp_path):
    system = System(tmp_path, {"libtext-hunspell-perl": "cpan:Text::Hunspell"})
    got = system.get(
        "cpan:Text::Hunspell",
        lacking_data=lambda packages: {"hunspell-en-us": "libhunspell-1.7-0"},
        light=list,
    )
    assert "hunspell-en-us" in got.installed and not got.data
    assert "  hunspell-en-us: data that libhunspell-1.7-0 recommends" in get.told(got)


def test_large_data_that_a_library_recommends_is_named_and_not_installed(tmp_path):
    asked = []

    def lacking(packages):
        asked.extend(packages)
        return {"hunspell-en-us": "libhunspell-1.7-0"}

    system = System(tmp_path, {"libtext-hunspell-perl": "cpan:Text::Hunspell"})
    got = system.get("cpan:Text::Hunspell", lacking_data=lacking)
    assert "libtext-hunspell-perl" in asked
    assert "hunspell-en-us" not in got.installed
    assert any(
        line.startswith("not installed: hunspell-en-us, data that libhunspell-1.7-0 recommends")
        for line in get.told(got)
    )


@pytest.mark.parametrize(
    ("brings", "asked"),
    [([("cpan", "File::Raw")], {"make", "gcc", "g++"}), ([], {"make"})],
)
def test_what_a_module_brings_can_want_a_compiler_that_it_does_not(tmp_path, brings, asked):
    system = System(tmp_path, {}, builds=["cpan:Punk::OAuth2"])
    system.sources[("cpan", "Punk::OAuth2")] = Source([], brings)
    system.get("cpan:Punk::OAuth2")
    installed = {word for line in system.lines if "install" in line for word in line}
    assert installed & {"make", "gcc", "g++"} == asked


def test_the_report_says_what_is_left_to_try(tmp_path):
    system = System(tmp_path, {}, builds=["cran:fw", "gem:own"])
    says = {"fw": "its own example fw ran", "own": ""}
    got = system.get(
        "cran:fw", "gem:own", use=lambda kind, name: says[name], learn=lambda kind, name: "/README"
    )
    assert any("Only gem:own is left to try" in line for line in get.told(got))
    says["own"] = "its own example own ran"
    system = System(tmp_path, {}, builds=["cran:fw", "gem:own"])
    got = system.get("cran:fw", "gem:own", use=lambda kind, name: says[name])
    assert any("none is left to try" in line for line in get.told(got))
    says["own"] = "its own example stops, no such file"
    system = System(tmp_path, {}, builds=["cran:fw", "gem:own"])
    got = system.get("cran:fw", "gem:own", use=lambda kind, name: says[name])
    assert not any("left to try" in line for line in get.told(got))


def test_r_without_codetools_is_not_an_incomplete_package():
    # vcfppR 0.8.4, in Debian 13
    said = (
        "code for methods in class \u201cRcpp_vcfreader\u201d was not checked for suspicious field"
        " assignments (recommended package \u2018codetools\u2019 not available?)\n"
    )
    assert get.lacks(said) == ""
    assert get.lacks(said + "installed without its engine") == "installed without its engine"


def test_codetools_comes_with_r(tmp_path):
    system = System(tmp_path, {"r-cran-rcurl": "cran:RCurl", "r-cran-codetools": "cran:codetools"})
    assert "r-cran-codetools" in system.get("cran:RCurl").installed
