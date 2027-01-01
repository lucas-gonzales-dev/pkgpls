"""What a wider run of tests/e2e/pip-source.sh (28 more packages) found, sorted by tools/triage.py.

Fedora 45 and Debian 13: Jev called 6 of the failures a missing package, and pkgpls read the
name in 5 of them and still had no answer.
"""

from __future__ import annotations

import pytest

from pkgpls.distro import find_distro
from pkgpls.survey import errors_in, names_in, one_of_each, provider


@pytest.mark.parametrize(
    ("release", "package"),
    [
        ("fedora:45", "libmpc-devel"),
        ("debian:13", "libmpc-dev"),
        ("alpine:3.25", "mpc1-dev"),
        ("tumbleweed", "mpc-devel"),
        ("arch", "libmpc"),
    ],
)
def test_mpc_has_no_pkg_config_module_on_most(release: str, package: str) -> None:
    # gmpy2: "src/gmpy2.h:78:10: fatal error: mpc.h: No such file or directory"
    distro = find_distro(release)
    assert provider("mpc.h", distro) == package
    assert provider("-lmpc", distro) == package


def test_lmpc_is_not_the_xfce_plugin() -> None:
    # Fedora's index has a libmpc.so: xfce4-mpc-plugin's, in its panel plugin directory
    assert provider("-lmpc", find_distro("fedora:45")) == "libmpc-devel"


@pytest.mark.parametrize(
    ("release", "package"),
    [
        ("fedora:45", "leveldb-devel"),
        ("debian:13", "libleveldb-dev"),
        ("ubuntu:24.04", "libleveldb-dev"),
        ("alpine:3.25", "leveldb-dev"),
    ],
)
def test_leveldb_headers(release: str, package: str) -> None:
    # plyvel: "fatal error: leveldb/db.h: No such file or directory"
    assert provider("leveldb/db.h", find_distro(release)) == package


@pytest.mark.parametrize(
    ("release", "package"),
    [("fedora:45", "freetds-devel"), ("debian:13", "freetds-dev"), ("alpine:3.25", "freetds-dev")],
)
def test_freetds_db_library(release: str, package: str) -> None:
    # pymssql: "fatal error: sqlfront.h: No such file or directory"
    distro = find_distro(release)
    assert provider("sqlfront.h", distro) == package
    assert provider("sybdb.h", distro) == package


@pytest.mark.parametrize(
    ("release", "package"),
    [("fedora:45", "hdf5-devel"), ("debian:13", "libhdf5-dev"), ("alpine:3.25", "hdf5-dev")],
)
def test_a_bare_so_name_needs_the_development_package(release: str, package: str) -> None:
    # h5py: round 1 installed hdf5, and "libhdf5.so: cannot open shared object file" came again
    text = "error: libhdf5.so: cannot open shared object file: No such file or directory"
    assert names_in(text) == ["-lhdf5"]
    assert provider("-lhdf5", find_distro(release)) == package


def test_a_numbered_so_name_stays_as_it_is() -> None:
    text = "OSError: libportaudio.so.2: cannot open shared object file: No such file or directory"
    assert names_in(text) == ["libportaudio.so.2"]


def test_pyproj_asks_for_the_proj_program() -> None:
    text = "proj executable not found. Please set the PROJ_DIR variable. For more information"
    assert names_in(text) == ["bin:proj"]
    assert provider("bin:proj", find_distro("fedora:45")) == "proj"
    assert provider("bin:proj", find_distro("debian:13")) == "proj-bin"


@pytest.mark.parametrize(
    ("release", "package"),
    [
        ("fedora:45", "redhat-rpm-config"),
        ("rhel:9", "redhat-rpm-config"),
        ("amazonlinux:2023", "amazon-rpm-config"),  # dnf provides, in the image
    ],
)
def test_fedoras_spec_file_comes_from_rpm_config(release: str, package: str) -> None:
    # Epic-Drytu's gem run on Fedora 45 (#19): every gem stopped here, in mkmf.log
    for quoted in ("'{}'", "\u2018{}\u2019"):  # gcc's own quotes in a UTF-8 locale
        spec = quoted.format("/usr/lib/rpm/redhat/redhat-hardened-cc1")
        text = f"gcc: fatal error: cannot read spec file {spec}: No such file or directory"
        assert names_in(text) == ["redhat-hardened-cc1"]
    assert provider("redhat-hardened-cc1", find_distro(release)) == package


def test_extconf_runs_which() -> None:
    # charlock_holmes on Fedora 45 (#19)
    text = "extconf.rb:5:in 'Kernel#`': No such file or directory - which (Errno::ENOENT)"
    assert names_in(text) == ["bin:which"]
    assert provider("bin:which", find_distro("fedora:45")) == "which"


def test_mpi_only_where_its_compilers_are_on_the_path() -> None:
    # mpi4py: "_configtest.c:2:10: fatal error: mpi.h: No such file or directory"
    assert provider("mpi.h", find_distro("debian:13")) == "mpi-default-dev"
    assert provider("mpi.h", find_distro("fedora:45")) is None


def test_dpkg_tools_only_where_dpkg_is_the_package_manager() -> None:
    # pygame: "/bin/sh: line 1: dpkg-architecture: command not found", then it goes on
    names = ["bin:dpkg-architecture", "freetype2.pc"]
    assert one_of_each(names, find_distro("fedora:45")) == ["freetype2.pc"]
    assert one_of_each(names, find_distro("alpine:3.25")) == ["freetype2.pc"]
    assert one_of_each(names, find_distro("debian:13")) == names


def test_a_bare_library_musl_could_not_load_is_the_development_package() -> None:
    # h5py on Alpine: "Error loading shared library libhdf5.so: No such file or directory"
    log = "error: Error loading shared library libhdf5.so: No such file or directory"
    assert names_in(log) == ["-lhdf5"]
    assert provider("-lhdf5", find_distro("alpine:3.25")) == "hdf5-dev"
    numbered = "Error loading shared library libportaudio.so.2: No such file or directory"
    assert names_in(numbered) == ["libportaudio.so.2"]


def test_meson_without_git_for_a_subproject() -> None:
    line = "../meson.build:189:14: ERROR: Git program not found, cannot download glslang.wrap"
    assert errors_in(line, probes=False) == ["bin:git"]


def test_what_a_build_says_is_read_the_same_inside_pip() -> None:
    # createrepo-agent: CMake leaves an empty line, that pip fills with spaces
    said = [
        "  The following required packages were not found:",
        "",
        "   - createrepo_c",
        "",
        "/bin/sh: 1: sassc: not found",
    ]
    plain = errors_in("\n".join(said), probes=False)
    inside = "  ╰─> [5 lines of output]\n" + "\n".join(" " * 6 + line for line in said)
    assert errors_in(inside, probes=False) == plain == ["bin:sassc", "createrepo_c.pc"]


def test_cmake_without_a_fortran_compiler() -> None:
    text = "(enable_language):\n  No CMAKE_Fortran_COMPILER could be found.\n"
    assert errors_in(text, probes=False) == ["bin:gfortran"]


def test_projects_that_name_the_software_and_no_file() -> None:
    berkeley = "Can't find a local Oracle Berkeley DB installation.\n"
    assert errors_in(berkeley, probes=False) == ["-ldb"]
    assert provider("-ldb", find_distro("opensuse:16.0", "x86_64")) == "libdb-4_8-devel"
    eav = (  # EAV::XS 0.7.8, under cpanm
        "WARNING: Could not found libidn2 and libidn libraries on this system.\n"
        "         Looking for idnkit...\n\nCould not find idnkit header files. Please, set"
        " proper directory,\nfor instance, /opt/local.\n"
    )
    assert errors_in(eav, probes=False) == ["libidn2.pc"]
    sockets = "Your pkg-config can\u2019t find libwebsockets; aborting \u2026\n"
    assert errors_in(sockets, probes=False) == ["libwebsockets.pc"]
    prolog = "RuntimeError: Failed to find SWI-Prolog components\n"
    assert errors_in(prolog, probes=False) == ["bin:swipl"]


def test_rpy2_needs_the_program_and_the_headers_of_r() -> None:
    error = "Error: rpy2 in API mode cannot be built without R in the PATH or R_HOME defined.\n"
    assert errors_in(error, probes=False) == ["bin:R", "libR.pc"]
    suse = find_distro("opensuse:16.0", "x86_64")
    assert [provider(name, suse) for name in ("bin:R", "libR.pc")] == ["R-core", "R-core-devel"]


def test_a_package_of_pkg_config_and_opengl_asked_in_words() -> None:
    suse = find_distro("opensuse:16.0", "x86_64")
    for said, name, package in (
        ("RuntimeError: Could not find required package: opencv4.\n", "opencv4.pc", "opencv-devel"),
        ("WARNING: Could not load OpenGL library.\n", "libGL.so.1", "libglvnd"),
        ("OSError: GL ES 2.0 library not found\n", "libGLESv2.so.2", "libglvnd"),
    ):
        assert errors_in(said, probes=False) == [name]
        assert provider(name, suse) == package


def test_petsc_needs_diff_and_blas() -> None:
    blas = "  Could not find a functional BLAS. Run with --with-blas-lib=<lib> to indicate\n"
    assert errors_in(blas, probes=False) == ["-lblas", "-llapack"]
    assert provider("-llapack", find_distro("debian:13", "x86_64")) == "liblapack-dev"
    assert errors_in("Could not locate diff executable\n", probes=False) == ["bin:diff"]
    assert provider("bin:diff", find_distro("opensuse:16.0", "x86_64")) == "diffutils"


def test_debian_has_blas_among_alternatives() -> None:
    for name in ("debian:11", "debian:13", "ubuntu:24.04"):
        here = find_distro(name, "x86_64")
        assert provider("-lblas", here) == provider("blas.pc", here) == "libblas-dev"
        assert provider("-llapack", here) == provider("lapack.pc", here) == "liblapack-dev"
        assert provider("lapacke.h", here) == "liblapacke-dev"


def test_petsc_with_mpi_and_no_fortran() -> None:
    error = "    Cannot compile FC with /usr/bin/mpifort.\n"
    assert errors_in(error, probes=False) == ["bin:gfortran"]
    assert provider("bin:gfortran", find_distro("debian:13", "x86_64")) == "gfortran"
