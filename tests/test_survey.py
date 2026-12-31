import io
import json
import time

import pytest
from elfbuilder import write_elf
from mapbuilder import write_map

from pkgpls import cli, survey
from pkgpls.distro import Distro, find_distro
from pkgpls.survey import errors_in, names_in, provider

OLD = Distro("debian:12", {"libGL.so.1": "libgl1"}, {"GLIBC": "2.36", "GLIBCXX": "3.4.30"})
NEW = Distro("debian:13", {"libGL.so.1": "libgl1"}, {"GLIBC": "2.41", "GLIBCXX": "3.4.33"})
MUSL = Distro("alpine:3.25", {"libGL.so.1": "mesa-gl"})


@pytest.fixture(autouse=True)
def distros(monkeypatch):
    known = {distro.id: distro for distro in (MUSL, OLD, NEW)}
    monkeypatch.setattr(cli, "supported", lambda: list(known))
    monkeypatch.setattr(cli, "find_distro", lambda name, arch=None: known[name])
    monkeypatch.setattr(cli, "host_distro_id", lambda: "debian:13")
    monkeypatch.setattr(cli, "host_arch", lambda: "x86_64")


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("libGL.so.1", ["libGL.so.1"]),
        (
            "ImportError: libGL.so.1: cannot open shared object file: No such file or directory",
            ["libGL.so.1"],
        ),
        (
            "./app: error while loading shared libraries: libodbc.so.2: cannot open shared",
            ["libodbc.so.2"],
        ),
        (
            "/lib/x86_64-linux-gnu/libc.so.6: version `GLIBC_2.38' not found (required by ./app)",
            ["GLIBC_2.38"],
        ),
        (
            "Error loading shared library libstdc++.so.6: No such file (needed by /app/a.so)",
            ["libstdc++.so.6"],
        ),
        ("\tliba.so.0 => not found\n\tlibb-2.so.1 => not found", ["liba.so.0", "libb-2.so.1"]),
        ("OSError: cannot load library 'libgobject-2.0-0'", ["libgobject-2.0.so.0"]),
        ("a.c:1:10: fatal error: openssl/ssl.h: No such file or directory", ["openssl/ssl.h"]),
        ("a.c:1:10: fatal error: 'sql.h' file not found", ["sql.h"]),
        ("/usr/bin/ld: cannot find -lssl: No such file or directory", ["-lssl"]),
        ("ld.lld: error: unable to find library -lz", ["-lz"]),
        ("No package 'cairo' found", ["cairo.pc"]),
        ("Package gtk+-3.0 was not found in the pkg-config search path.", ["gtk+-3.0.pc"]),
        ("Package 'libffi', required by 'virtual:world', not found", ["libffi.pc"]),
        ("The system library `openssl` required by crate `openssl-sys`", ["openssl.pc"]),
        ('ERROR: Dependency "cairo" not found, tried pkgconfig', ["cairo.pc"]),
        # otelsdk 0.3.0 of CRAN, Debian 13, when only libprotobuf-dev was there
        (
            "CMake Error at cmake/protobuf.cmake:73 (message):\n"
            "  A required protobuf target (protobuf::protoc) was not imported\n",
            ["bin:protoc"],
        ),
        ("  A required protobuf target (protobuf::libprotobuf) was not imported\n", []),
        (
            "CMake Error at /usr/lib/cmake/protobuf/protobuf-targets.cmake:71 (message):\n"
            '  The imported target "protobuf::protoc" references the file\n\n'
            '     "/usr/bin/protoc"\n\n  but this file does not exist.  Possible reasons:\n',
            ["bin:protoc"],
        ),
        # pip install from source, Debian 13 (tests/e2e/pip-source.sh)
        ('meson.build:31:12: ERROR: Dependency "cairo" not found (tried pkg-config)', ["cairo.pc"]),
        (
            "Error: Please make sure the libxml2 and libxslt development packages are installed.",
            ["-lxml2", "-lxslt"],
        ),
        ("../meson.build:35:9: ERROR: Dependency 'girepository-2.0' is required but not found.",
         ["girepository-2.0.pc"]),
        ("ConfigurationError: Could not run curl-config: [Errno 2] No such file", ["curl-config"]),
        ("FileNotFoundError: [Errno 2] No such file or directory: 'gdal-config'", ["gdal-config"]),
        # A program, not a library (#9)
        ("bash: protoc: command not found", ["bin:protoc"]),
        ("/bin/sh: 1: h5cc: not found", ["bin:h5cc"]),
        ("Failed to run protoc.", ["bin:protoc"]),
        ("Could not find `dot` executable!", ["bin:dot"]),
        ("FileNotFoundError: [Errno 2] No such file or directory: 'dot'", ["bin:dot"]),
        ("      error: [Errno 2] No such file or directory: 'cmake'", ["bin:cmake"]),
        ("error: [Errno 2] No such file or directory: 'requirements.txt'", []),
        ("checking for h5cc... no\nchecking for h5pcc... no", ["bin:h5cc", "bin:h5pcc"]),
        ("RequiredDependencyException: jpeg", ["jpeglib.h"]),
        ("RequiredDependencyException: zlib", ["zlib.h"]),
        ("error: xmlsec1 is not installed or not in path.", ["xmlsec1.pc"]),
        (
            "Command 'pkg-config --exists mysqlclient' returned non-zero exit status 1.\n"
            "Command 'pkg-config --exists mariadb' returned non-zero exit status 1.",
            ["mysqlclient.pc", "mariadb.pc"],
        ),
        ("Error: pg_config executable not found.", ["pg_config"]),
        ("checking for pg_config... no", ["pg_config"]),
        ("configure: error: gsl-config not found, is GSL installed?", ["gsl-config"]),
        ("mysql_config: not found", ["mysql_config"]),
        # A configure script probes for programs it can do without too
        ("checking for gdal-config... no", ["gdal-config"]),
        ("Configuration failed because libxml-2.0 was not found. Try", ["libxml-2.0.pc"]),
        # R packages also name the library file they could not link with
        ("Configuration failed because libudunits2.so was not found. Try", ["-ludunits2"]),
        ("checking for ut_read_xml in -ludunits2... no", ["-ludunits2"]),
        ("checking whether pkg-config knows about libtiff-4... no", ["libtiff-4.pc"]),
        ("Could not find directory of OpenSSL installation, and this", ["openssl.pc"]),
        ("unfortunately `pkg-config`\n  could not be found. If", ["pkg-config"]),
        ("./configure: line 9: pkg-config: command not found", ["pkg-config"]),
        # Rust's pkg-config crate names the module it wanted when pkg-config itself is missing
        (
            "Could not run `PKG_CONFIG_ALLOW_SYSTEM_LIBS=1 PKG_CONFIG_ALLOW_SYSTEM_CFLAGS=1 "
            "pkg-config --libs --cflags alsa`\nThe pkg-config command could not be found.",
            ["alsa.pc", "pkg-config"],
        ),
        (
            "Could not run `PKG_CONFIG_ALLOW_SYSTEM_CFLAGS=1 pkg-config --libs --cflags dbus-1 "
            "'dbus-1 >= 1.6'`\nThe pkg-config command could not be found.",
            ["dbus-1.pc", "pkg-config"],
        ),
        # clang-sys, and bindgen through it, looking for libclang at run time
        (
            'Unable to find libclang: "couldn\'t find any valid shared libraries matching: '
            "['libclang.so', 'libclang-*.so', 'libclang.so.*', 'libclang-*.so.*'], set the",
            ["libclang.so"],
        ),
        # mysqlclient-sys swallows what pkg-config said
        ("Did not find a compatible version of libmysqlclient.", ["mysqlclient.pc"]),
        ("Did not find pkg-config by name 'pkg-config'", ["pkg-config"]),
        ("OSError: cannot load library 'gobject-2.0-0': gobject-2.0-0", ["libgobject-2.0.so.0"]),
        ("cannot load library 'libcairo.so.2': libcairo.so.2: cannot", ["libcairo.so.2"]),
        ('OSError: no library called "cairo-2" was found', ["libcairo.so.2"]),
        ("cannot load library 'GL'", ["libGL.so"]),
        ("checking for zlib.h... no\nchecking for unistd.h... yes", ["zlib.h"]),
        ("  Could NOT find ZLIB (missing: ZLIB_LIBRARY ZLIB_INCLUDE_DIR)", ["cmake:ZLIB"]),
        (
            'Could not find a package configuration file provided by "Qt6" with any of',
            ["cmake:Qt6"],
        ),
        ("#include <zlib.h>", ["zlib.h"]),
        ("openssl/ssl.h cairo.pc -lz pg_config", ["openssl/ssl.h", "cairo.pc", "-lz", "pg_config"]),
        # Only the error counts in a build log, not the files that it names on the way.
        (
            "gcc -shared x.o -o x.so -lz\nb.c:3:1: fatal error: ffi.h: No such file or directory",
            ["ffi.h"],
        ),
        ("nothing here", []),
    ],
)  # fmt: skip
def test_reads_the_names_out_of_real_error_messages(text, names):
    assert names_in(text) == names


def test_provider_of_a_symbol_version_is_a_release_that_is_new_enough():
    assert provider("GLIBC_2.38", OLD) is None
    assert provider("GLIBC_2.38", NEW) == "GLIBC 2.41"
    assert provider("GLIBC_2.38", MUSL) is None


@pytest.mark.parametrize(
    ("name", "package"),
    [
        ("openssl/ssl.h", "openssl-dev"),
        ("X11/extensions/Xrandr.h", "xrandr-dev"),
        ("X11/extensions/other.h", None),
        ("X11/Xlib.h", None),
        ("-lz", "zlib-dev"),
        ("cmake:ZLIB", "zlib-dev"),
        ("cmake:zlib", "zlib-dev"),
        ("cmake:Nope", None),
        ("zlib.pc", "zlib-dev"),
        ("unknown.h", None),
        ("openssl", None),
        ("libcairo.so", "libcairo2"),
        ("libnope.so", None),
        ("bin:protoc", "protobuf-compiler"),
        ("gsl-config", "libgsl-dev"),
        ("bin:nope", None),
    ],
)
def test_provider_of_what_a_compiler_asks_for(tmp_path, monkeypatch, name, package):
    names = {"openssl/": "openssl", "X11/extensions/Xrandr.h": "xrandr", "-lz": "zlib"}
    names["cmake:zlib"] = "zlib"
    monkeypatch.setattr(survey, "HEADERS", write_map(tmp_path / "h.gz", names))
    survey._headers.cache_clear()
    modules = {f"pc:{name}": f"{name}-dev" for name in ("openssl", "xrandr", "zlib")}
    modules |= {"libcairo.so.1": "old", "libcairo.so.2": "libcairo2"}
    modules |= {"bin:protoc": "protobuf-compiler", "bin:gsl-config": "libgsl-dev"}
    assert provider(name, Distro("debian:13", modules)) == package
    survey._headers.cache_clear()


def test_find_groups_the_releases_and_gives_the_command_for_this_machine(capsys):
    assert cli.main(["find", "ImportError: libGL.so.1: cannot open shared object file"]) == 0
    out = capsys.readouterr().out
    assert "debian  12 13  libgl1" in out
    assert "On debian:13:\n\napt-get install --no-install-recommends libgl1" in out


def test_find_explains_what_to_do_about_glibc(capsys):
    assert cli.main(["find", "version `GLIBC_2.38' not found"]) == 0
    out = capsys.readouterr().out
    assert "debian  13  GLIBC 2.41" in out and "build made with an older glibc" in out


def test_find_reads_a_log_from_stdin(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("x: libGL.so.1: cannot open\n"))
    assert cli.main(["find", "-", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["libGL.so.1"]["alpine:3.25"] == {
        "package": "mesa-gl",
        "install": "apk add --no-cache mesa-gl",
    }


def test_find_reports_the_version_a_release_has_as_json(capsys):
    cli.main(["find", "GLIBC_2.38", "--format", "json"])
    assert json.loads(capsys.readouterr().out) == {
        "GLIBC_2.38": {"debian:13": {"has": "GLIBC_2.41"}}
    }


def test_find_for_one_distro_is_unattended(capsys):
    cli.main(["find", "libGL.so.1", "--distro", "debian:12"])
    out = capsys.readouterr().out
    assert "apt-get install -y --no-remove" in out and "alpine" not in out


def test_find_can_give_only_the_packages_for_a_script(capsys):
    assert cli.main(["find", "libGL.so.1", "--format", "packages"]) == 0
    assert capsys.readouterr().out == "libgl1\n"
    assert (
        cli.main(["find", "libGL.so.1 libnope.so.1", "--format=packages", "--distro=alpine:3.25"])
        == 1
    )
    captured = capsys.readouterr()
    assert captured.out == "mesa-gl\n" and "libnope.so.1" in captured.err


def test_find_says_when_there_is_no_answer(capsys):
    assert cli.main(["find", "libnope.so.1"]) == 1
    assert "Not found" in capsys.readouterr().out
    assert cli.main(["find", "hello"]) == 2


def test_where_tells_the_three_kinds_of_answer(tmp_path, capsys):
    write_elf(tmp_path / "a", ["libc.so.6", "libGL.so.1"], versions=["GLIBC_2.38"])
    assert cli.main(["where", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "no     alpine:3.25  built for glibc",
        "no     debian:12    needs GLIBC_2.38, has 2.36",
        "yes    debian:13    libgl1",
    ]
    write_elf(tmp_path / "b", ["libvendor.so.1"])
    cli.main(["where", str(tmp_path), "--format", "json"])
    debian = json.loads(capsys.readouterr().out)[2]
    assert debian["runs"] is False and debian["not_packaged"] == ["libvendor.so.1"]
    cli.main(["where", str(tmp_path)])
    assert "maybe  debian:13    not packaged: libvendor.so.1" in capsys.readouterr().out


def test_where_fails_when_no_distro_can_run_it(tmp_path, capsys):
    write_elf(tmp_path / "a", ["libc.so.6"], versions=["GLIBC_2.99"])
    assert cli.main(["where", str(tmp_path)]) == 1


def test_scan_fails_for_a_distro_that_is_too_old(tmp_path, capsys):
    write_elf(tmp_path / "a", ["libc.so.6", "libGL.so.1"], versions=["GLIBC_2.38"])
    assert cli.main(["scan", str(tmp_path), "--distro", "debian:12"]) == 1
    assert "GLIBC_2.38, has 2.36" in capsys.readouterr().out
    assert cli.main(["scan", str(tmp_path), "--distro", "debian:12", "--format=packages"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "libgl1\n" and "GLIBC_2.38" in captured.err
    cli.main(["scan", str(tmp_path), "--distro", "debian:12", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["too_new"][0]["version"] == "GLIBC_2.38"


def test_check_uses_the_versions_of_this_machine(tmp_path, capsys, monkeypatch):
    write_elf(tmp_path / "a", ["libc.so.6"], versions=["GLIBC_2.41"])
    monkeypatch.setattr(cli, "library_directories", lambda: [])
    monkeypatch.setattr(cli, "host_versions", lambda directories: {"GLIBC": "2.40"})
    assert cli.main(["check", str(tmp_path)]) == 1
    assert "GLIBC_2.41, has 2.40" in capsys.readouterr().out


@pytest.mark.parametrize(
    "text",
    [
        "lib" + ".so" * 50_000,
        ("lib" + ".so" * 200 + ": cannot open shared object file\n") * 300,
        ("lib" + ".so" * 200 + " => not found\n") * 300,
        "fatal error: " + "a/" * 50_000,
        ("Package 'a', required by " + "x" * 150) * 1000,
        "a" + "." * 100_000 + "h",
        "cannot load library '" + "a-1" * 50_000,
        ("pkg-config" + " " * 19) * 10_000,
        "/" + "a/" * 50_000 + "mkmf.lo",
        "Can't locate " + "a/" * 50_000,
        "'a" * 50_000,
        "a+1-" * 50_000,
        "The following required packages were not found:\n\n" + " - a\n" * 20_000,
    ],
    ids=[
        "dotted",
        "loader",
        "ldd",
        "header",
        "pkg-config",
        "dots",
        "cffi",
        "spaces",
        "mkmf",
        "perl",
        "quotes",
        "programs",
        "cmake",
    ],
)
def test_hostile_logs_take_linear_time(text, takes_linear_time):
    # A log comes from a build that anybody can write. These took minutes with the first patterns.
    assert takes_linear_time(names_in, text, 1)


def test_gpu_libraries_lead_to_pypi_or_to_the_driver(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(
        survey, "PYPI", write_map(tmp_path / "p.gz", {"libcudnn.so.9": "a-cu12 a-cu13"})
    )
    survey._pypi.cache_clear()
    assert cli.main(["find", "libcudnn.so.9: cannot open shared object file"]) == 0
    out = capsys.readouterr().out
    assert "pip    a-cu12 or a-cu13" in out and "torch.version.cuda" in out
    report = json.loads(
        cli.main(["find", "libcudnn.so.9", "--format=json"]) or capsys.readouterr().out
    )
    assert report["libcudnn.so.9"]["pip"] == {"packages": ["a-cu12", "a-cu13"]}
    for library in ("libcuda.so.1", "libnvidia-ml.so.1", "libGLX_nvidia.so.0"):
        assert cli.main(["find", library]) == 0
        assert "--gpus all" in capsys.readouterr().out
    assert not survey.from_driver("libcudart.so.12")
    assert not survey.from_driver("libnvidia-egl-wayland.so.1")
    survey._pypi.cache_clear()


@pytest.mark.parametrize(
    ("library", "expected"),
    [
        ("libicu.so.72", ("libicu.so.76", "libicu76", "an older")),
        ("libicu.so.80", ("libicu.so.76", "libicu76", "a newer")),
        ("libicu.so.76", None),
        ("libnope.so.1", None),
        ("libicu.so.x1", None),
        ("icu.pc", None),
    ],
)
def test_instead_names_the_version_a_release_has(library, expected):
    release = Distro("debian:13", {"libicu.so.76": "libicu76", "libicu.so.7a": "junk"})
    found = survey.instead(library, release)
    assert (found and (found.library, found.package, found.built_for)) == expected


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("WARNING: The Python lzma extension was not compiled. Missing the lzma lib?", ["lzma.h"]),
        (
            "ERROR: The Python ssl extension was not compiled. Missing the OpenSSL lib?",
            ["openssl/ssl.h"],
        ),
        (
            "WARNING: The Python tkinter extension was not compiled and GUI subsystem has been"
            " detected. Missing the Tk toolkit?",
            ["tk.h"],
        ),
        ("ModuleNotFoundError: No module named '_lzma'", ["lzma.h"]),
        ("ModuleNotFoundError: No module named '_sqlite3'", ["sqlite3.h"]),
        ("ModuleNotFoundError: No module named '_ctypes'", ["ffi.h"]),
        ("checking for stdlib extension module _bz2... missing", ["bzlib.h"]),
        ("ModuleNotFoundError: No module named 'readline'", ["readline/readline.h"]),
        ("ModuleNotFoundError: No module named 'zlib'", ["zlib.h"]),
        ("checking for stdlib extension module _ctypes... yes", []),
        ("checking for stdlib extension module readline... missing", ["readline/readline.h"]),
        ("checking for stdlib extension module _curses_panel... missing", ["ncurses.h"]),
        ("checking for stdlib extension module _zstd... missing", ["zstd.h"]),
        # CPython says "disabled" when it finds no SQLite at all
        ("checking for stdlib extension module _sqlite3... disabled", ["sqlite3.h"]),
        # The system Python packages tkinter apart, so this one has two answers.
        ("ModuleNotFoundError: No module named '_tkinter'", []),
        ("ModuleNotFoundError: No module named 'numpy'", []),
    ],
)
def test_names_in_reads_python_built_from_source(text, names):
    assert names_in(text) == names


def test_configure_probes_are_a_last_resort():
    log = (
        "checking for bluetooth.h... no\n"
        "checking for zlib.h... yes\n"
        "checking for stdlib extension module _lzma... missing\n"
    )
    assert names_in(log) == ["lzma.h"]
    assert names_in("checking for bluetooth.h... no\n") == ["bluetooth.h"]
    assert names_in("checking for gdal-config... no\nfatal error: zlib.h: No such file") == [
        "zlib.h"
    ]


# Excerpts of real logs of install.packages() in a clean Debian 13 (R 4.5.0)
UNITS_LOG = """\
checking for XML_ParserCreate in -lexpat... no
checking for udunits2.h... no
checking for udunits2/udunits2.h... no
checking for ut_read_xml in -ludunits2... no
configure: error: in '/tmp/RtmpnScYxS/R.INSTALL1d87571c2f59/units':
  Configuration failed because libudunits2.so was not found. Try installing:
    * deb: libudunits2-dev (Debian, Ubuntu, ...)
"""
TIFF_LOG = """\
checking for pkg-config... /usr/bin/pkg-config
configure: Using libtiff directly doesn't work, falling back to pkg-config.
configure: Note that you can provide correct PKG_LIBS to allow installation without pkg-config.
checking whether pkg-config knows about libtiff-4... no
configure: error: Install libtiff-dev or equivalent first (or set PKG_MODULE if non-standard)
"""


def test_reads_r_package_logs():
    assert names_in(UNITS_LOG) == ["-ludunits2"]
    assert names_in(TIFF_LOG) == ["libtiff-4.pc"]


# Excerpts of real logs of gem install in a clean Debian 13 (Ruby 3.3, mkmf)
MKMF_LOGS = [
    ("checking for rb_absint_size()... yes\nchecking for -lmysqlclient... no\n", ["-lmysqlclient"]),
    (
        "checking for -lgnurx... no\nchecking for magic_open() in -lmagic... no\n",
        ["-lgnurx", "-lmagic"],
    ),
    (
        "checking for pkg-config for icu-i18n... not found\n"
        "checking for pkg-config for icu-uc... not found\nchecking for -licui18n... no\n",
        ["icu-i18n.pc", "icu-uc.pc", "bin:pkg-config", "-licui18n"],
    ),
    (
        "checking for pkg-config for libidn... not found\nchecking for -lidn... no\n",
        ["libidn.pc", "bin:pkg-config", "-lidn"],
    ),
    (
        "checking for rb_enc_interned_str() in ruby.h... yes\nchecking for zlib.h... no\n",
        ["zlib.h"],
    ),
]


@pytest.mark.parametrize(("text", "names"), MKMF_LOGS)
def test_reads_ruby_gem_logs(text, names):
    assert names_in(text) == names


# rugged 1.9.8 in a clean Debian 13: the output names no library, its mkmf.log does
RUGGED_MKMF_LOG = """\
have_library: checking for -lgnurx... -------------------- no

/usr/bin/ld: cannot find -lgnurx: No such file or directory
--------------------

find_executable: checking for cmake... -------------------- yes

--------------------

[100%] Built target libgit2package
"x86_64-linux-gnu-gcc -o conftest conftest.c -lgit2 -lssl -lcrypto -lz -lzstd"
/usr/bin/ld: cannot find -lzstd: No such file or directory
collect2: error: ld returned 1 exit status
"""


def gem_output(log):
    return (
        "checking for -lgit2... *** extconf.rb failed ***\n"
        "/usr/lib/ruby/3.3.0/mkmf.rb:480:in `try_do': The compiler failed to generate an "
        "executable file. (RuntimeError)\n"
        "To see why this extension failed to compile, please check the mkmf.log which can be "
        f"found here:\n\n  {log}\n"
    )


def test_reads_the_mkmf_log_the_output_points_to(tmp_path):
    log = tmp_path / "mkmf.log"
    log.write_text(RUGGED_MKMF_LOG)
    # Only the check that stopped the build: -lgnurx failed too, and did not matter
    assert names_in(gem_output(log)) == ["-lzstd"]
    assert names_in(gem_output(tmp_path / "gone" / "mkmf.log")) == []


def test_libclang_is_an_error_not_only_a_name():
    text = "couldn't find any valid shared libraries matching: ['libclang.so', 'libclang-*.so']"
    assert survey.errors_in(text, probes=False) == ["libclang.so"]


def test_the_check_that_stopped_the_build_comes_first(tmp_path):
    # rugged also names PCRE, which libgit2 can do without and Debian 13 no longer has
    log = tmp_path / "mkmf.log"
    log.write_text(RUGGED_MKMF_LOG)
    output = "-- Could NOT find PCRE (missing: PCRE_LIBRARY PCRE_INCLUDE_DIR)\n" + gem_output(log)
    assert names_in(output) == ["-lzstd", "cmake:PCRE"]


def test_rmagick_lacks_imagemagick():
    assert names_in("ERROR: Can't install RMagick 7.3.1.\nCan't find the ImageMagick library") == [
        "MagickCore.pc"
    ]


def test_a_build_looking_for_a_package_manager_lacks_nothing():
    # rmagick probes for Homebrew and pacman to know where it runs, then fails on ImageMagick
    log = "checking for brew... no\nchecking for pacman... no\nERROR: Can't install RMagick\n"
    assert names_in(log) == []


def test_a_header_leads_to_the_module_of_the_same_library():
    # magick's log names both; they must not lead to two packages that conflict
    from pkgpls.survey import _module_of

    assert _module_of("Magick++.h") == "Magick++"


def test_shipped_releases_know_their_programs():
    from pkgpls.distro import find_distro

    assert provider("bin:protoc", find_distro("debian:13")) == "protobuf-compiler"
    assert provider("bin:dot", find_distro("fedora:44")) == "graphviz"


@pytest.mark.parametrize(
    ("text", "names"),
    [
        # A machine set to Portuguese, as Ubuntu's language packs translate them
        ("bash: linha 1: protoc: comando não encontrado", ["bin:protoc"]),
        ("x.c:1:10: erro fatal: zlib.h: Arquivo ou diretório inexistente", ["zlib.h"]),
        (
            "app: erro ao carregar bibliotecas compartilhadas: libfuse.so.2: não é possível "
            "abrir arquivo compartilhado: Arquivo ou diretório inexistente",
            ["libfuse.so.2"],
        ),
        (
            "/usr/bin/ld: não foi possível localizar -lpq: Arquivo ou diretório inexistente",
            ["-lpq"],
        ),
        # Spanish, German
        ("x.c:1:10: error fatal: zlib.h: No existe el archivo o el directorio", ["zlib.h"]),
        ("bash: protoc: Kommando nicht gefunden.", ["bin:protoc"]),
    ],
)
def test_reads_errors_in_other_languages(text, names):
    assert names_in(text) == names


def test_cxxabi_and_gcc_errors_name_the_release_that_has_them():
    text = "./app: /lib/x86_64-linux-gnu/libstdc++.so.6: version `CXXABI_1.3.15' not found"
    assert names_in(text) == ["CXXABI_1.3.15"]
    assert names_in("libgcc_s.so.1: version `GCC_14.0.0' not found (required by ./app)") == [
        "GCC_14.0.0"
    ]
    from pkgpls.distro import find_distro

    assert provider("CXXABI_1.3.15", find_distro("debian:12")) is None
    assert provider("CXXABI_1.3.15", find_distro("debian:13")) == "CXXABI 1.3.15"
    assert provider("GCC_14.0.0", find_distro("rhel:9")) is None


@pytest.mark.parametrize(
    ("version", "old", "advice"),
    [
        ("GLIBC_2.99", "GLIBC_2.17", "glibc comes with the release"),
        ("GLIBCXX_3.4.99", "GLIBCXX_3.4.20", "libstdc++ comes with the release"),
        ("CXXABI_1.3.99", "CXXABI_1.3.9", "libstdc++ comes with the release"),
        ("GCC_99.0.0", "GCC_4.8.0", "libgcc_s comes with the release"),
    ],
)
def test_a_symbol_version_gets_advice_never_an_install_command(capsys, version, old, advice):
    cli.main(["find", version, "--distro", "debian:13"])
    out = capsys.readouterr().out
    assert advice in out and "apt-get install" not in out
    cli.main(["find", old, "--distro", "debian:13"])  # one the release has
    assert "apt-get install" not in capsys.readouterr().out


def test_go_names_the_program_it_could_not_run():
    # cgo runs pkg-config; os/exec says so the same way for any program
    log = 'github.com/pebbe/zmq4: exec: "pkg-config": executable file not found in $PATH'
    assert survey.errors_in(log, probes=False) == ["bin:pkg-config"]
    assert survey.errors_in('exec: "ffmpeg": executable file not found in $PATH', probes=False) == [
        "bin:ffmpeg"
    ]


def test_mysqlclient_on_alpine_is_the_mariadb_connector():
    # Alpine has no mysqlclient.pc; mysqlclient-sys and Python's mysqlclient also accept the
    # connector's mysql_config, as Debian's libmariadb-dev-compat provides the module itself
    from pkgpls.distro import find_distro

    for release in ("alpine:3.24", "alpine:3.25"):
        assert provider("mysqlclient.pc", find_distro(release)) == "mariadb-connector-c-dev"


@pytest.mark.parametrize(
    ("release", "gdbm", "dbm"),
    [
        ("debian:11", "libgdbm-dev", "libgdbm-compat-dev"),
        ("debian:13", "libgdbm-dev", "libgdbm-compat-dev"),
        ("ubuntu:24.04", "libgdbm-dev", "libgdbm-compat-dev"),
        ("fedora:45", "gdbm-devel", "gdbm-devel"),
        ("rhel:8", "gdbm-devel", "gdbm-devel"),
        ("rhel:9", "gdbm-devel@CRB", "gdbm-devel@CRB"),
        ("rhel:10", "gdbm-devel@CRB", "gdbm-devel@CRB"),
        ("amazonlinux:2023", "gdbm-devel", "gdbm-devel"),
        ("opensuse:15.6", "gdbm-devel", "gdbm-devel"),
        ("opensuse:16.0", "gdbm-devel", "gdbm-devel"),
        ("tumbleweed", "gdbm-devel", "gdbm-devel"),
        ("alpine:3.25", "gdbm-dev", "gdbm-dev"),
        ("wolfi", "gdbm-dev", "gdbm-dev"),
        ("void", "gdbm-devel", "gdbm-devel"),
        ("arch", "gdbm", "gdbm"),
    ],
)
def test_python_without_dbm_gets_the_gdbm_package(release, gdbm, dbm):
    from pkgpls.distro import find_distro

    log = (
        "checking for stdlib extension module _gdbm... missing\n"
        "checking for stdlib extension module _dbm... missing\n"
    )
    found = {name: provider(name, find_distro(release)) for name in survey.errors_in(log, probes=0)}
    assert found == {"gdbm.h": gdbm, "ndbm.h": dbm}
    assert survey.errors_in("No module named '_gdbm'", probes=False) == ["gdbm.h"]


# What pkgconf 1.8 and 2.x, pkg-config 0.29.2, Meson, CMake 3.31 and 4.3 and confluent-kafka-go
# print when the library is there with a version the build does not take.
PKGCONF = (
    "Package dependency requirement 'glib-2.0 >= 2.990' could not be satisfied.\n"
    "Package 'glib-2.0' has version '2.84.4', required version is '>= 2.990'\n"
)
WRONG_VERSION = [
    (PKGCONF, ("glib-2.0", ">= 2.990", "2.84.4")),
    (
        "Requested 'glib-2.0 >= 2.990' but version of GLib is 2.66.8",
        ("glib-2.0", ">= 2.990", "2.66.8"),
    ),
    (
        "Package 'gtk+-3.0' requires 'glib-2.0 >= 2.990' but version of GLib is 2.66.8",
        ("glib-2.0", ">= 2.990", "2.66.8"),
    ),
    (
        "m/meson.build:2:0: ERROR: Dependency lookup for glib-2.0 with method 'pkgconfig' failed:"
        " Invalid version, need 'glib-2.0' ['>= 2.990', '< 3'] found '2.84.4'.",
        ("glib-2.0", ">= 2.990, < 3", "2.84.4"),
    ),
    (
        'Could NOT find ZLIB: Found unsuitable version "1.3.1", but required is at\n'
        '  least "9.9" (found /usr/lib/x86_64-linux-gnu/libz.so, )',
        ("ZLIB", ">= 9.9", "1.3.1"),
    ),
    (
        'Could NOT find ZLIB: Found unsuitable version "1.3.1", but required is\n'
        '  exact version "1.2" (found /usr/lib64/libz.so, )',
        ("ZLIB", "= 1.2", "1.3.1"),
    ),
    (
        '  Could not find a configuration file for package "zstd" that is compatible\n'
        '  with requested version "9.9".\n\n'
        "  The following configuration files were considered but not accepted:\n\n"
        "    /usr/lib/x86_64-linux-gnu/cmake/zstd/zstdConfig.cmake, version: 1.5.7\n",
        ("zstd", "9.9", "1.5.7"),
    ),
    (
        '00version.go:44:2: error: #error "confluent-kafka-go requires librdkafka v2.16.0 or'
        ' later. Install the latest version of librdkafka from the Confluent repositories"',
        ("librdkafka", ">= 2.16.0", ""),
    ),
]


@pytest.mark.parametrize(("text", "expected"), WRONG_VERSION)
def test_a_library_with_the_wrong_version_is_not_a_missing_one(text, expected):
    (wrong,) = survey.wrong_versions(text)
    assert (wrong.name, wrong.needs, wrong.found) == expected
    assert names_in(text) == []


def test_a_missing_library_beside_a_wrong_version_is_still_named():
    log = PKGCONF + "Package 'cairo', required by 'virtual:world', not found"
    assert names_in(log) == ["cairo.pc"]
    assert [wrong.name for wrong in survey.wrong_versions(log)] == ["glib-2.0"]


@pytest.mark.parametrize(
    "text",
    [
        "Could NOT find ZLIB (missing: ZLIB_LIBRARY ZLIB_INCLUDE_DIR)",
        "checking for glib-2.0 >= 2.990... yes",
        "this project requires libfoo or later",
    ],
)
def test_other_output_has_no_wrong_version(text):
    assert survey.wrong_versions(text) == []


def test_hostile_wrong_version_text_is_read_in_linear_time():
    start = time.process_time()
    for part in (
        "Package 'a' has version '",
        "requires liba v1.",
        "Could NOT find a: ",
        "'>= 1', ",
    ):
        survey.wrong_versions(part * 40_000)
    survey.wrong_versions('for package "a" that is compatible with requested version "1"' * 5_000)
    assert time.process_time() - start < 3


def test_find_says_the_version_is_wrong_and_installs_nothing(capsys):
    code = cli.main(["find", "--distro", "debian:13", PKGCONF])
    out = capsys.readouterr().out
    assert code == 1
    assert "glib-2.0" in out and "2.84.4" in out and ">= 2.990" in out
    assert "apt-get" not in out


def test_find_formats_for_programs_tell_the_wrong_version(capsys):
    assert cli.main(["find", "--distro", "debian:13", "--format", "json", PKGCONF]) == 1
    entry = json.loads(capsys.readouterr().out)["glib-2.0"]["wrong_version"]
    assert (entry["found"], entry["needs"]) == ("2.84.4", ">= 2.990")
    assert "installing its package again" in entry["advice"].lower()

    assert cli.main(["find", "--distro", "debian:13", "--format", "packages", PKGCONF]) == 1
    out, err = capsys.readouterr()
    assert out == "" and "2.84.4" in err


def test_a_hostile_version_cannot_reach_the_terminal(capsys):
    cli.main(["find", "Package 'a' has version '\x1b[31m1', required version is '>= 2'"])
    out, err = capsys.readouterr()
    assert "\x1b" not in out + err


def test_a_library_is_not_looked_for_among_the_programs(monkeypatch):
    from pkgpls.distro import Table

    table = Table(b"\nlibz.so.1\tz\n", programs="never read")
    monkeypatch.setattr(Table, "_programs", property(lambda self: pytest.fail("read")))
    assert provider("libnone.so.1", Distro("debian:13", table)) is None


@pytest.mark.parametrize(
    "text",
    [
        "Command 'pipx' not found, but can be installed with:\nsudo apt install pipx",
        "Comando 'pipx' não encontrado, mas poder ser instalado com:\nsudo apt install pipx",
        "Command 'pipx' not found, but can be installed with:\n\n"
        "sudo snap install pipx  # version 1.0, or\nsudo apt  install pipx  # version 1.4.3-1",
    ],
)
def test_ubuntus_own_message_for_a_missing_program(text):
    from pkgpls import hook

    assert survey.errors_in(text, probes=False) == ["bin:pipx"]
    assert hook.might_be_missing(text)


def test_a_typo_is_not_a_missing_program():
    typo = "Command 'gti' not found, did you mean:\n  command 'git' from deb git (1:2.43.0)\n"
    typo += "Try: sudo apt install <deb name>"
    assert survey.errors_in(typo, probes=False) == []


@pytest.mark.parametrize(
    ("text", "name"),
    [
        # What a Claude Code session ran on Ubuntu in Portuguese, before compiling anything
        (
            "ls: não foi possível acessar '/usr/include/gdbm.h': Arquivo ou diretório inexistente",
            "gdbm.h",
        ),
        (
            "ls: cannot access '/usr/include/openssl/ssl.h': No such file or directory",
            "openssl/ssl.h",
        ),
        (
            "cat: /usr/include/x86_64-linux-gnu/curl/curl.h: No such file or directory",
            "curl/curl.h",
        ),
        ("cat: /usr/include/zlib.h: No such file or directory", "zlib.h"),
    ],
)
def test_a_header_looked_for_and_not_there(text, name):
    from pkgpls import hook

    assert survey.errors_in(text, probes=False) == [name] == names_in(text)
    assert hook.might_be_missing(text)


@pytest.mark.parametrize(
    "text",
    [
        "ls: cannot access '/home/me/app/include/app.h': No such file or directory",
        "ls: cannot access '/usr/include/*.h': No such file or directory",
        "ls: cannot access '/etc/app.conf': No such file or directory",
        "/usr/include/zlib.h",
    ],
)
def test_other_files_not_there_are_not_headers_of_a_package(text):
    assert survey.errors_in(text, probes=False) == []


# From the programs themselves, run without the tool they need, or from their source code.
MISSING_PROGRAMS = [
    ("configure: error: no acceptable C compiler found in $PATH", ["bin:cc"]),
    (
        "gcc -c a.c\nmake: gcc: No such file or directory\nmake: *** [Makefile:2: a] Error 127",
        ["bin:gcc"],
    ),
    ("make[2]: protoc: No such file or directory", ["bin:protoc"]),
    ("zsh: command not found: cmake", ["bin:cmake"]),
    ("fish: Unknown command: cmake", ["bin:cmake"]),
    (
        "env: node: No such file or directory".replace("node", "\u2018node\u2019"),
        ["bin:node"],
    ),
    ("/usr/bin/env: 'node': No such file or directory", ["bin:node"]),
    ("env: can't execute 'node': No such file or directory", ["bin:node"]),  # BusyBox
    (
        "error: command 'x86_64-linux-gnu-gcc' failed: No such file or directory",
        ["bin:x86_64-linux-gnu-gcc"],
    ),
    ("gyp ERR! stack Error: not found: make", ["bin:make"]),
    (
        "Configuring File-Raw-0.19 ... ! Can't configure the distribution. You probably need to"
        " have 'make'. See /root/.cpanm/work/1/build.log for details.",
        ["bin:make"],
    ),
    (
        "CMake Error at cmake/Packages.cmake:43 (find_library):\n  Could not find A_GMP_LIBRARY"
        " using the following names: gmp, gmp10\nCall Stack (most recent call first):",
        ["-lgmp"],
    ),
    (
        "CMake Error at CMakeLists.txt:4 (find_program):\n  Could not find SWIG using the following"
        " names: swig",
        ["bin:swig"],
    ),
    (
        "CMake Error at CMakeLists.txt:4 (find_path):\n  Could not find GMP_INC using the following"
        " files: gmp.h",
        ["gmp.h"],
    ),
    (
        "CMake Error at cmake/FindOpenBLAS.cmake:79 (MESSAGE):\n  Could not find OpenBLAS\n",
        ["cmake:OpenBLAS"],
    ),
    (
        "CMake Error at cmake/FindTools.cmake:9 (message):\n  Could not find the file a.txt\n",
        [],
    ),
    (
        "warning: openssl-sys@0.9.118: configuring OpenSSL build: Command 'perl' not found. Is perl"
        " installed?",
        ["bin:perl"],
    ),
    ("Error: spawn ffmpeg ENOENT\n    at ChildProcess._handle.onexit", ["bin:ffmpeg"]),
    ("npm ERR! code ENOENT\nnpm ERR! syscall spawn git\nnpm ERR! path git", ["bin:git"]),
    (
        "error: linker `cc` not found\n  |\n  = note: No such file or directory (os error 2)",
        ["bin:cc"],
    ),
    ('error occurred in cc-rs: failed to find tool "c++": No such file or directory', ["bin:c++"]),
    ("No such file or directory (os error 2)\nis `cmake` not installed?", ["bin:cmake"]),
    ("Could not find `protoc`. If `protoc` is installed, try setting the `PROTOC`", ["bin:protoc"]),
    (
        "  No CMAKE_C_COMPILER could be found.\n  No CMAKE_CXX_COMPILER could be found.",
        ["bin:cc", "bin:c++"],
    ),
    ('CMake was unable to find a build program corresponding to "Ninja".', ["bin:ninja"]),
    ('CMake was unable to find a build program corresponding to "Unix Makefiles".', ["bin:make"]),
    ("meson.build:2:2: ERROR: Program 'gperf' not found or not executable", ["bin:gperf"]),
    ("meson.build:1:0: ERROR: Unknown compiler(s): [['cc'], ['gcc'], ['clang']]", ["bin:cc"]),
    ('Can\'t exec "aclocal": No such file or directory at /usr/share/autoconf', ["bin:aclocal"]),
    (
        'java.io.IOException: Cannot run program "dot": error=2, No such file or directory',
        ["bin:dot"],
    ),
    ("Errno::ENOENT: No such file or directory - convert", ["bin:convert"]),
]
MISSING_LIBRARIES = [
    ("meson.build:2:24: ERROR: C shared or static library 'zstd' not found", ["-lzstd"]),
    ("* Missing (or bad) C library: pcre", ["-lpcre"]),
    ("* Missing (or bad) C libraries: gmp, z", ["-lgmp", "-lz"]),
    ("* Missing (or bad) header file: zlib.h", ["zlib.h"]),
    ("foo.m:1:9: error: 'zlib.h' file not found", ["zlib.h"]),
    ("error: unable to find dynamic system library 'z' using strategy 'paths_first'", ["-lz"]),
    ("mold: fatal: library not found: ssl", ["-lssl"]),
    (
        "DllNotFoundException: Unable to load shared library 'libgdiplus' or one of its",
        ["libgdiplus.so"],
    ),
    ("Couldn't find a valid ICU package installed on the system.", ["libicuuc.so"]),
    (
        "Could not find header file for OPENSSL\n  No file openssl/ssl.h in /usr/include",
        ["openssl/ssl.h"],
    ),
    (
        "From 6.5.0, xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform",
        ["libxcb-cursor.so.0"],
    ),
]


@pytest.mark.parametrize(("text", "names"), MISSING_PROGRAMS + MISSING_LIBRARIES)
def test_what_more_languages_and_build_tools_say(text, names):
    from pkgpls import hook

    assert survey.errors_in(text, probes=False) == names
    assert hook.might_be_missing(text)


@pytest.mark.parametrize(
    "text",
    [
        "make: ./gen.sh: No such file or directory",
        "make: Makefile: No such file or directory",
        "Error: spawn ./run.sh ENOENT",
        "Errno::ENOENT: No such file or directory - config.yml",
        "cat: notes.md: No such file or directory",
        "env: ./tool: No such file or directory".replace("./tool", "\u2018./tool\u2019"),
        "GET /favicon.ico 404 Not Found",
        "KeyError: 'x' not found in list",
    ],
)
def test_files_of_the_project_are_not_programs(text):
    assert survey.errors_in(text, probes=False) == []


@pytest.mark.parametrize(
    "release", ["debian:13", "ubuntu:24.04", "wolfi", "void", "fedora:45", "amazonlinux:2023"]
)
def test_every_release_has_the_compilers_and_build_programs(release):
    from pkgpls.distro import find_distro

    distro = find_distro(release, "x86_64")
    programs = ["cc", "c++", "gcc", "g++", "aclocal", "make", "cmake", "git", "node"]
    assert [p for p in programs if not provider(f"bin:{p}", distro)] == []


def test_a_library_to_link_is_found_by_the_name_of_its_module():
    from pkgpls.distro import find_distro

    assert provider("-lpcre", find_distro("ubuntu:24.04", "x86_64")) == "libpcre3-dev"
    assert provider("-lnosuchthing", find_distro("ubuntu:24.04", "x86_64")) is None


@pytest.mark.parametrize(
    "error",
    [
        "a.c:81:47: error: invalid use of incomplete typedef \u2018ASN1_STRING\u2019 {aka"
        " \u2018struct asn1_string_st\u2019}",  # gcc, yara-python on Fedora 45
        "a.c:3:9: error: incomplete definition of type 'struct asn1_string_st'",  # clang
    ],
)
def test_code_for_openssl_3_with_the_headers_of_openssl_4(error):
    (wrong,) = survey.wrong_versions(error)
    assert "openssl3-devel" in wrong.advice
    assert not survey.wrong_versions(error.replace("asn1_string_st", "mine"))


def test_meson_says_that_a_subproject_wants_cmake():
    assert names_in("../meson.build:23:26: ERROR: Unable to find CMake\n") == ["bin:cmake"]


def test_an_install_that_a_log_shows_is_not_an_advice():
    log = "missing, in no package known here: x\n{}zypper install -y --no-recommends gcc make\n"
    assert names_in(log.format("$ ")) == [] and names_in(log.format("$ sudo ")) == []
    assert names_in(log.format("Try: ")) == ["package:gcc", "package:make"]


@pytest.mark.parametrize(
    "name, release, package",
    [
        ("QtWidgets/QWidget", "debian:13", "qt6-base-dev"),
        ("QtWidgets/qwidget.h", "fedora:45", "qt6-qtbase-devel"),
        ("QtWidgets/QWidget", "opensuse:16.0", "qt6-widgets-devel"),
        ("cmake:Qt5Widgets", "opensuse:16.0", "libQt5Widgets-devel"),
        ("cmake:Qt6PrintSupport", "tumbleweed", "qt6-printsupport-devel"),
        ("cmake:Qt5Widgets", "debian:13", "qtbase5-dev"),
        ("QtNoSuchModule/x.h", "debian:13", None),
    ],
)
def test_a_module_of_qt_is_in_its_own_package_and_not_in_pyside(name, release, package):
    assert provider(name, find_distro(release)) == package


@pytest.mark.parametrize(
    "said",
    [
        "a.hpp:114:10: fatal error: 'Eigen/Core' file not found",
        "a.hpp:114:10: fatal error: Eigen/Core: No such file or directory",
    ],
)
def test_a_header_of_cpp_can_have_no_extension(said):
    assert errors_in(said, probes=False) == ["Eigen/Core"]
    assert provider("Eigen/Core", find_distro("opensuse:16.0")) == "eigen3-devel"
    assert not errors_in(said.replace("Eigen/Core", "src/main"), probes=False)


@pytest.mark.parametrize(
    "header, suse, debian",
    [
        ("CGAL/Min_sphere_of_spheres_d_traits_d.h", "cgal-devel", "libcgal-dev"),
        ("opencv2/core.hpp", "opencv-devel", "libopencv-dev"),  # and not opencv3-devel
        ("vtkVersion.h", "vtk-devel", "libvtk9-dev"),
        ("H5Cpp.h", "hdf5-devel", "libhdf5-dev"),
        ("cryptopp/aes.h", "libcryptopp-devel", "libcrypto++-dev"),
        ("catch2/catch.hpp", "Catch2-2-devel", None),  # the third version has no such header
    ],
)
def test_the_headers_of_a_large_project_are_of_its_package(header, suse, debian):
    assert provider(header, find_distro("opensuse:16.0")) == suse
    assert provider(header, find_distro("debian:13")) == debian


def test_cmake_lists_the_names_behind_the_one_that_a_project_gives_it():
    """pygplates asks for find_package(QT NAMES Qt6 Qt5). No package is called so, and the closest
    name on Ubuntu was of qtutilities."""
    said = (
        'Could not find a package configuration file provided by "{}"{} with any of\n'
        "  the following names:\n\n    {}Config.cmake\n    {}-config.cmake\n"
    )
    assert names_in(said.format("QT", "", "Qt6", "qt6")) == ["cmake:Qt6"]
    version = " (requested version 2.1)"
    assert names_in(said.format("gflags", version, "gflags", "gflags")) == ["cmake:gflags"]
    short = 'Could not find a package configuration file provided by "fmt", but\n'
    assert names_in(short) == ["cmake:fmt"]


def test_a_version_that_cmake_did_not_find_is_a_library_that_is_not_here():
    said = (
        'Could NOT find GDAL: Found unsuitable version "{}", but\n'
        '  required is at least "2.0" (found {})\n'
    )
    absent = said.format("GDAL_VERSION-NOTFOUND", "GDAL_LIBRARY-NOTFOUND")
    assert names_in(absent) == ["cmake:GDAL"]
    assert not survey.wrong_versions(absent)
    old = said.format("1.9", "/usr/lib/libgdal.so")
    assert not names_in(old)
    assert survey.wrong_versions(old)[0].found == "1.9"


@pytest.mark.parametrize(
    ("said", "names"),
    [
        ("Unable to find 'patchelf' command - cannot set RPATH", ["bin:patchelf"]),
        ("error: could not find the 'doxygen' program", ["bin:doxygen"]),
        ('Cannot find "swig" executable', ["bin:swig"]),
        ("Could not find the program", []),
        ("Unable to find 'here' anywhere", []),
    ],
)
def test_a_program_that_a_project_names_between_quotes(said, names):
    assert names_in(said) == names
    from pkgpls import hook

    assert not names or hook.might_be_missing(said)


@pytest.mark.parametrize("release", ["opensuse:16.0", "debian:13", "fedora:44", "arch"])
@pytest.mark.parametrize("header", ["klu.h", "amd.h", "cholmod.h"])
def test_the_headers_of_suitesparse_by_their_own_name(release, header):
    distro = find_distro(release)
    assert "suitesparse" in (survey.provider(header, distro) or "")


@pytest.mark.parametrize(
    ("module", "release", "package"),
    [
        ("Curses", "opensuse:16.0", "ncurses-devel"),  # cytoplay
        ("Curses", "debian:13", "libncurses-dev"),
        ("BISON", "fedora:45", "bison"),
        ("GIF", "debian:13", "libgif-dev"),
        ("BLAS", "debian:13", "libblas-dev"),
        ("LAPACK", "ubuntu:24.04", "liblapack-dev"),
        ("ICU", "arch", "icu"),
        ("XercesC", "opensuse:16.0", "libxerces-c-devel"),
        ("Threads", "debian:13", None),  # of the C library: no package brings it
    ],
)
def test_a_library_that_cmake_has_a_module_of_its_own_for(module, release, package):
    said = f"CMake Error at FindPackageHandleStandardArgs.cmake:233 (message):\n  Could NOT find {module} (missing: X_LIBRARY)\n"  # noqa: E501
    names = survey.errors_in(said, probes=True)
    assert names == [f"cmake:{module}"]
    assert survey.provider(names[0], find_distro(release)) == package


@pytest.mark.parametrize(
    ("name", "release", "package"),
    [
        ("curses", "opensuse:16.0", "ncurses-devel"),
        ("pcap", "debian:13", "libpcap0.8-dev"),
        ("qt6", "fedora:45", "qt6-qtbase-devel"),
        ("mpi", "debian:13", "mpi-default-dev"),
        ("dl", "debian:13", None),  # of the C library
    ],
)
def test_a_library_that_meson_has_a_name_of_its_own_for(name, release, package):
    said = f'../meson.build:3:1: ERROR: Dependency "{name}" not found, tried pkgconfig\n'
    assert survey.provider(survey.errors_in(said, probes=True)[0], find_distro(release)) == package


def test_a_long_name_that_cmake_puts_on_the_next_line_is_read():
    """mesher's build, whose Boost.Program_options nobody was told of."""
    text = """
      CMake Error at /usr/lib64/cmake/Boost-1.86.0/BoostConfig.cmake:141 (find_package):
        Could not find a package configuration file provided by
        "boost_program_options" (requested version 1.86.0) with any of the
        following names:

          boost_program_optionsConfig.cmake
          boost_program_options-config.cmake
"""
    assert survey.errors_in(text, probes=True) == ["cmake:boost_program_options"]


@pytest.mark.parametrize(
    ("release", "package"),
    [
        ("opensuse:15.6", "java-21-openjdk-devel"),
        ("opensuse:16.0", "java-25-openjdk-devel"),
        ("fedora:45", "java-25-openjdk-devel"),
        ("rhel:8", "java-21-openjdk-devel"),
        ("debian:13", "default-jdk-headless"),
    ],
)
def test_the_header_and_the_compiler_of_java_are_in_the_jdk(release, package):
    distro = find_distro(release)
    names = ("jni.h", "bin:javac", "cmake:JNI", "jni.pc")
    assert {survey.provider(name, distro) for name in names} == {package}


def test_what_no_list_of_files_has_of_maven_and_erlang():
    for release in ("debian:13", "ubuntu:24.04"):
        distro = find_distro(release)
        assert survey.provider("bin:mvn", distro) == "maven"
        assert survey.provider("erl_nif.h", distro) == "erlang-dev"


_COAL = """\
  Preparing metadata (pyproject.toml): finished with status 'error'
  error: subprocess-exited-with-error
      -- Could NOT find Doxygen (missing: DOXYGEN_EXECUTABLE)
      -- Failed to find Doxygen, documentation will not be generated.
      -- Checking for NumPy
      CMake Error at /tmp/bld/_deps/jrl-cmakemodules-src/package-config.cmake:208 (find_package):
        Could not find a package configuration file provided by "eigenpy"
        (requested version 2.9.2) with any of the following names:
error: metadata-generation-failed
"""


@pytest.mark.parametrize(
    ("text", "names"),
    [
        (_COAL, ["cmake:eigenpy"]),
        # Nothing else failed, or it is what failed
        ("-- Could NOT find Doxygen (missing: DOXYGEN_EXECUTABLE)\n", ["cmake:Doxygen"]),
        (
            "CMake Error at FindPackageHandleStandardArgs.cmake:233 (message):\n"
            "  Could NOT find Doxygen (missing: DOXYGEN_EXECUTABLE)\n",
            ["cmake:Doxygen"],
        ),
        (
            "-- Could NOT find Doxygen (missing: DOXYGEN_EXECUTABLE)\n"
            "CMake Error at CMakeLists.txt:9 (message):\n  Doxygen is needed\n",
            ["cmake:Doxygen"],
        ),
    ],
)
def test_what_only_makes_the_documentation_is_not_brought_for_another_failure(text, names):
    assert survey.errors_in(text, probes=True) == names


def test_gd_is_found_for_a_find_module_of_the_project():
    """py-gd has a FindGD.cmake of its own."""
    text = "  Could NOT find GD (missing: GD_LIBRARY GD_INCLUDE_DIR)\n"
    assert errors_in(text, probes=True) == ["cmake:GD"]
    assert provider("cmake:GD", find_distro("opensuse:16.0")) == "gd-devel"
    assert provider("cmake:GD", find_distro("debian:13")) == "libgd-dev"


def test_a_build_that_looks_for_cmake_itself():
    """horovod, that then tries to bring one of 2018 with pip."""
    log = "Could not find a recent CMake to build Horovod. Attempting to install CMake 3.13 to a"
    assert "bin:cmake" in errors_in(log, probes=False)


def test_fftw_for_threads_has_a_package_of_its_own_in_some_distributions():
    """shtns."""
    log = (
        "CMake Error at FindPackageHandleStandardArgs.cmake:290 (message):\n"
        "  Could NOT find FFTW (missing: FFTW_DOUBLE_PRECISION_LIBRARIES\n"
        "  FFTW_DOUBLE_PRECISION_OMP_LIBRARIES FFTW_INCLUDE_DIRS)\n"
    )
    leap = find_distro("opensuse:16.0")
    found = {provider(name, leap) for name in errors_in(log, probes=False)}
    assert "fftw3-openmp-devel" in found
    threads = errors_in(log.replace("OMP_LIB", "THREADS_LIB"), probes=False)
    assert "fftw3-threads-devel" in {provider(name, leap) for name in threads}


def test_a_header_of_glibc_that_musl_does_not_have():
    """The package of musl was the answer for 44 of them that it does not carry."""
    alpine = find_distro("alpine:3.24")
    assert provider("stdio.h", alpine) in ("musl-dev", None)
    assert provider("sys/stat.h", alpine) in ("musl-dev", None)
    for name in ("execinfo.h", "gnu/libc-version.h", "mcheck.h"):
        assert provider(name, alpine) is None
    assert provider("fts.h", alpine) == "musl-fts-dev"
    assert provider("argp.h", alpine) == "argp-standalone"
    assert provider("sys/queue.h", alpine) == "bsd-compat-headers"
    assert provider("execinfo.h", find_distro("ubuntu:24.04")) == "libc6-dev"


def test_the_header_of_glx_is_mesas_on_opensuse():
    """libglvnd-devel, which has glx.pc, did not bring it: go-gl/glfw stopped there."""
    said = (
        "./glfw/include/GLFW/glfw3native.h:141:12: fatal error: GL/glx.h: No such file or directory"
    )
    for name in ("tumbleweed", "opensuse:16.0"):
        suse = find_distro(name)
        assert [provider(one, suse) for one in errors_in(said, probes=False)] == [
            "Mesa-libGL-devel"
        ]
    assert provider("GL/glx.h", find_distro("fedora:45")) == "libglvnd-devel"


def test_mysqlclient_says_only_which_variables_to_set():
    log = (
        "      Exception: Can not find valid pkg-config name.\n"
        "      Specify MYSQLCLIENT_CFLAGS and MYSQLCLIENT_LDFLAGS env vars manually\n"
    )
    assert errors_in(log, probes=True) == ["mysqlclient.pc"]
