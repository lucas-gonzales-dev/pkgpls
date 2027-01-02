import hashlib
import io
import json
import sys
import tarfile
import zipfile

import pytest

from pkgpls import sources
from pkgpls.needs import _table

FILES = {
    "setup.py": "Extension('x', libraries=['pq', 'z'], extra_link_args=['-lm'])",
    "meson.build": "dep = dependency('cairo')\n",
    "CMakeLists.txt": "find_package(OpenSSL REQUIRED)\npkg_check_modules(FOO REQUIRED libfoo)\n",
    "cmake/hts.cmake": "execute_process(COMMAND autoreconf -i)\n# no git/flex.h here\n",
    "Cargo.lock": '[[package]]\nname = "openssl-sys"\nversion = "0.9"\n',
    "src/x.c": '#include <zlib.h>\n#include "own.h"\n#  include "sub/deep.h"\n',
    "src/x.pyx": "cdef extern from 'libpq-fe.h':\n",
    "include/own.h": "",
    "vendor/sub/deep.h": "",
    "tests/t.c": "#include <check.h>\n",
}


def _tar(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as packed:
        for name, text in files.items():
            member = tarfile.TarInfo(f"x-1.0/{name}")
            member.size = len(text)
            packed.addfile(member, io.BytesIO(text.encode()))
    return data.getvalue()


def _zip(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as packed:
        for name, text in files.items():
            packed.writestr(f"x-1.0/{name}", text)
    return data.getvalue()


@pytest.mark.parametrize("pack", [_tar, _zip])
def test_the_source_says_what_it_asks_for(pack):
    names = set(sources.names_of_source(pack(FILES)))
    assert {"zlib.h", "libpq-fe.h", "-lpq", "-lz", "-lm", "pc:cairo", "pc:libfoo"} <= names
    assert {"cmake:OpenSSL", "crate:openssl-sys"} <= names
    assert {"bin:autoreconf", "bin:automake", "bin:libtoolize"} <= names
    assert not {"bin:git", "bin:flex"} & names
    assert not {"own.h", "sub/deep.h", "check.h"} & names  # its own, and its tests


def test_a_gem_that_builds_its_library_with_cmake_says_so():
    files = {"ext/x/extconf.rb": "recipe = MiniPortileCMake.new('libdeflate', '1.18')\n"}
    assert "runs:cmake" in sources.names_of_source(_tar(files))
    files["ext/x/extconf.rb"] += "unless arg_config('--use-system-libraries')\n"
    names = sources.names_of_source(_tar(files))
    assert "runs:cmake" not in names and sources.TAKES_SYSTEM in names
    files = {"ext/x/extconf.rb": "recipe = MiniPortile.new('libdeflate', '1.18')\n"}
    assert "runs:cmake" not in sources.names_of_source(_tar(files))


def test_a_gem_that_names_its_library_in_a_variable_says_it():
    build = """package_name = "groonga"
module_name = "other"
unless PKGConfig.have_package(package_name, major, minor, micro)
  install_local_groonga(package_name, major, minor, micro)
end
"""  # as in the extconf.rb of rroonga 16.1.8
    names = sources.names_of_source(_tar({"ext/groonga/extconf.rb": build}))
    assert "pc:groonga" in names and "pc:other" not in names and "pc:package_name" not in names


def test_a_module_of_perl_that_checks_its_libraries_says_them():
    build = """use Devel::CheckLib '1.03';
check_lib_or_exit(
    lib    => 'X11',
    header => [ 'X11/Xlib.h', 'X11/Xutil.h' ],
    incpath => \\@incpath,
    libpath => \\@libpath,
);
check_lib_or_exit( lib => ['Xtst', 'Xext'] );
"""  # the first as in the Makefile.PL of X11::Xlib 0.25
    names = sources.names_of_source(_tar({"X11-Xlib-0.25/Makefile.PL": build}))
    assert {"-lX11", "-lXtst", "-lXext"} <= set(names) and "-lX11/Xlib.h" not in names


def test_a_module_of_perl_that_asks_pkg_config_says_what_for():
    build = """$build->use_pkgconfig( "libasyncns",
   atleast_version => "0.6",
   alien           => "Alien::Libasyncns", # yes, capitalised differently
);
my %more = ExtUtils::PkgConfig->find('fuse3');
unless (eval { %gtk = ExtUtils::PkgConfig->find ("gtk+-2.0 >= $build_reqs{'Gtk+'}");
my %spell = ExtUtils::PkgConfig->find('gtkspell-2.0 >= '
    .$build_reqs{GtkSpell});
"""  # of Net::LibAsyncNS 0.05, and of Gtk2 1.24993 and Gtk2::Spell 1.05, the last two
    names = sources.names_of_source(_tar({"Net-LibAsyncNS-0.05/Build.PL": build}))
    assert {"pc:libasyncns", "pc:fuse3", "pc:gtk+-2.0", "pc:gtkspell-2.0"} <= set(names)
    assert "pc:Alien" not in names


def test_a_name_that_perl_keeps_in_a_variable_is_read():
    build = """my $PKG = 'libwebsockets';

if (!ExtUtils::PkgConfig->exists($PKG)) {
    die "Your pkg-config can't find $PKG; aborting\\n";
}
"""  # of Net::Libwebsockets 0.02
    names = sources.names_of_source(_tar({"Net-Libwebsockets-0.02/Makefile.PL": build}))
    assert "pc:libwebsockets" in names


def test_an_alienfile_says_what_it_would_take_from_the_system():
    build = """plugin 'PkgConfig' => (
    pkg_name => 'sqlite3',
    minimum_version => $min_target_version,
);

plugin 'Probe::CommandLine' => (
  command  => 'sqlite3',
  secondary => 1,  #  secondary to pkgconf probe
);
"""  # of Alien::sqlite 1.10
    archive = _tar({"alienfile": build})
    assert sources.asked_by_alien(archive) == ["pc:sqlite3", "bin:sqlite3"]
    looks = """probe sub {
  my($build) = @_;
  my $old_cmake = $build->install_prop->{my_old_cmake} = which 'cmake';
  'share';
};

share {
  my $xz = which 'xz';
"""  # of Alien::cmake3 0.10, and the last line is not of it
    assert sources.asked_by_alien(_tar({"alienfile": looks})) == ["bin:cmake"]
    assert sources.asked_by_alien(b"not an archive") == []


@pytest.mark.parametrize("data", [b"", b"PK\x03\x04 broken", b"not an archive", _tar(FILES)[:90]])
def test_what_cannot_be_read_says_nothing(data):
    assert sources.names_of_source(data) == []


def test_metacpan_is_asked_once_and_archives_are_not_kept(monkeypatch):
    asked = []
    monkeypatch.setattr(sources, "fetched", lambda url: asked.append(url) or b"x")
    about, archive = (
        "https://fastapi.metacpan.org/v1/release/X-Y",
        "https://cpan.metacpan.org/X.tgz",
    )
    for _ in range(2):
        assert sources.once(about) == sources.once(archive) == b"x"
    assert asked == [about, archive, archive]


def test_only_the_file_that_pypi_vouches_for_is_read(monkeypatch):
    data = _tar(FILES)
    file = {
        "packagetype": "sdist",
        "size": len(data),
        "url": sources.FILES + "x.tar.gz",
        "digests": {"sha256": hashlib.sha256(data).hexdigest()},
    }
    replies = {sources.PYPI + "x/1.0/json": json.dumps({"urls": [file]}).encode()}
    replies[file["url"]] = data
    monkeypatch.setattr(sources, "fetched", replies.__getitem__)
    assert sources.source_of("x", "1.0") == data
    replies[file["url"]] = data + b"changed"
    assert sources.source_of("x", "1.0") == b""
    assert sources.source_of("absent") == b""


def test_a_project_that_only_shares_its_name_is_not_in_the_map():
    assert not {"pypi:mrpt", "pypi:tf", "pypi:zookeeper", "pypi:cockpit"} & set(_table())
    assert "pypi:psycopg2" in set(_table())


@pytest.mark.parametrize("ready", [True, False])
def test_a_source_that_must_make_its_configure_says_so(ready):
    files = {
        "setup.py": "subprocess.run(['autoreconf', '-i'])",
        "lib/configure.ac": "",
        **({"lib/configure": ""} if ready else {}),
    }
    assert (sources.NO_CONFIGURE in sources.names_of_source(_tar(files))) is not ready


@pytest.mark.parametrize("name, qt", [("QScintilla", "5"), ("PyQt6-QScintilla", "6")])
def test_a_pyqt_project_says_which_qmake_it_runs(name, qt):
    text = f"[build-system]\nrequires = ['sip', 'PyQt-builder >=1.6']\n[project]\nname = '{name}'\n"
    names = sources.names_of_source(_tar({"pyproject.toml": text}))
    assert [n for n in names if n.startswith(sources.QMAKE)] == [f"qmake:{qt}"]


@pytest.mark.parametrize(
    "files, runs",
    [
        ({"setup.py": "subprocess.check_call(['cmake', '--version'])"}, ["runs:cmake"]),  # dm-tree
        ({"setup.py": "check_call(\n    ['cmake', '-S', src])"}, ["runs:cmake"]),
        (
            {"setup.py": "self.spawn(['cmake', ext.sourcedir] + args)"},
            ["runs:cmake"],
        ),  # aicspylibczi
        ({"setup.py": "requirements = ['cmake', 'ninja']"}, []),
        ({"setup.py": 'subprocess.run(f"msgfmt po/{x}.po", shell=True)'}, ["runs:msgfmt"]),
        ({"setup.py": "found = shutil.which('cmake')"}, ["runs:cmake"]),  # pycares
        (
            {
                "setup.py": "run(['cmake', '..'])",
                "pyproject.toml": "[build-system]\nrequires = ['setuptools', 'cmake>=3.18']\n",
            },
            [],  # pip brings it: pyspoa
        ),
        ({"setup.py": "setup(setup_requires=['cmake'])"}, []),
        ({"setup.py": "# you can also build it with cmake"}, []),
    ],
)
def test_a_program_that_setup_calls_is_known_before_it_fails(files, runs):
    names = sources.names_of_source(_tar(files))
    assert [n for n in names if n.startswith(sources.RUNS)] == runs


@pytest.mark.parametrize(
    ("setup", "alone"),
    [
        ("class B(build_ext):\n  def f(self): run(['cmake', '..'])", True),  # spt3g
        ("class B(build_ext):\n  def f(self): self.spawn(['make'])", True),
        ("from cmake_build import CMakeExtension, build_ext", True),
        ("ext = Extension('a', ['a.c']); cmdclass = {'build_ext': build_ext}", False),
        ("# cmake makes the library first\ncmdclass = {'build_ext': build_ext}", False),
    ],
)
def test_modules_that_another_build_system_makes_are_built_one_by_one(setup, alone):
    names = sources.names_of_source(_tar({"setup.py": setup}))
    assert (sources.ONE_BY_ONE in names) is alone


def test_the_release_from_before_a_name_is_the_newest_that_does_not_use_it(monkeypatch):
    new = _tar({"src/api.h": "SEXP R_ClosureEnv(SEXP env);\n"})
    old = _tar({"src/api.h": "SEXP CLOENV(SEXP env);\n"})
    source = {"3.10": new, "3.9": new, "3.6": old, "3.5": old}
    monkeypatch.setattr(sources, "releases_of", lambda name: ["3.6", "3.10", "4.0a1", "3.5", "3.9"])
    monkeypatch.setattr(sources, "source_of", lambda name, version: source.get(version, b""))
    assert sources.release_without("rpy2-rinterface", "R_ClosureEnv") == "3.6"
    assert sources.release_without("rpy2-rinterface", "R_Closure") == ""  # part of a name
    source["3.9"] = b""  # not read: nothing is guessed about those before it
    assert sources.release_without("rpy2-rinterface", "R_ClosureEnv") == ""


def test_what_cmake_looks_for_and_pip_brings_is_told():
    needs = '[build-system]\nrequires = [\n "scikit-build-core",\n "torch>=2.10",\n]\n'
    cmake = "find_package(Torch REQUIRED)\nfind_package(OpenSSL)\n"
    names = sources.names_of_source(_tar({"pyproject.toml": needs, "CMakeLists.txt": cmake}))
    assert "cmake-in-wheel:torch" in names and "cmake-in-wheel:openssl" not in names


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Python reads TOML from 3.11 on")
def test_what_a_build_declares_is_names_and_versions_only():
    said = (
        '[build-system]\nrequires = ["setuptools >= 77", "setuptools_scm[toml]>=6", "wheel",\n'
        '"numpy>=2; python_version > \'3.8\'", "a @ https://x.org/a", "--index-url=b", "../c"]\n'
    )
    archive = _tar({"pyproject.toml": said, "b/pyproject.toml": "[build-system]"})
    assert sources.declared_by(archive) == [
        "setuptools >= 77",
        "setuptools_scm[toml]>=6",
        "wheel",
        "numpy>=2; python_version > '3.8'",
    ]
    assert sources.declared_by(_tar({"setup.py": ""})) == sources.declared_by(b"no archive") == []
    assert sources.declared_by(_tar({"pyproject.toml": "[tool]\n"})) == []


def test_the_day_that_a_source_was_released(monkeypatch):
    files = [{"packagetype": "bdist_wheel"}]
    files.append({"packagetype": "sdist", "upload_time": "2025-12-04T09:49:58"})
    replies = {
        f"{sources.PYPI}old/1.0/json": json.dumps({"urls": files}).encode(),
        f"{sources.PYPI}old/json": json.dumps({"urls": files[:1]}).encode(),
    }
    monkeypatch.setattr(sources, "fetched", replies.__getitem__)
    assert sources.released("old", "1.0") == "2025-12-04"
    assert sources.released("old") == ""
    assert sources.released("nobody-has-it") == ""


def packed(*names):
    held = io.BytesIO()
    with tarfile.open(fileobj=held, mode="w:gz") as files:
        for name in names:
            files.addfile(tarfile.TarInfo(name))
    return held.getvalue()


@pytest.mark.parametrize(
    ("homepage", "lacks", "found"),
    [
        ("https://github.com/who/old", "_cmake", True),  # mlinsights
        ("https://github.com/who/old/", "_cmake", True),
        ("https://github.com/who/old", "cmake/own.cmake", True),  # cryptoauthlib, from its lib
        ("https://github.com/who/old", "setup.py", False),  # PyPI has it
        ("https://github.com/who/old", "made.c", False),  # neither has: a step was to write it
        ("https://example.org/who/old", "_cmake", False),
        (None, "_cmake", False),
    ],
)
def test_a_release_whose_source_lacks_its_own_files_is_in_its_repository(
    monkeypatch, homepage, lacks, found
):
    info = {"version": "1.0", "project_urls": None, "home_page": homepage}
    replies = {
        f"{sources.PYPI}old/json": json.dumps({"info": info}).encode(),
        sources.TAGS.format("who", "old", "v1.0"): packed(
            "old-1.0/_cmake/x.txt", "old-1/lib/cmake/own.cmake", "old-1.0/setup.py"
        ),
    }

    def get(url):
        if url not in replies:
            raise OSError(url)
        return replies[url]

    monkeypatch.setattr(sources, "fetched", get)
    monkeypatch.setattr(sources, "source_of", lambda *_: packed("old-1.0/setup.py"))
    told = (lacks, "1.0", "git+https://github.com/who/old@v1.0") if found else ("", "", "")
    assert sources.tag_with("old", "", [lacks]) == told


@pytest.mark.parametrize(
    ("files", "folder"),
    [
        (["setup.py", "examples/setup.py"], ""),
        (["lib/a.c", "python/setup.py", "python/pyproject.toml"], "python"),
        (["one/setup.py", "two/setup.py"], None),
        (["lib/a.c"], None),
        (["a b/setup.py"], None),
    ],
)
def test_the_folder_of_a_repository_that_pip_can_build(files, folder):
    assert sources._project_in(set(files)) == folder


@pytest.mark.parametrize(
    ("folder", "files", "many"), [("src", 8, True), ("src", 7, False), ("tests", 8, False)]
)
def test_a_source_with_many_files_to_compile(folder, files, many):
    """pygplates has CMake and no setup.py, and a build of it that begins again takes 25 minutes."""
    archive = packed(*(f"old-1/{folder}/{n}.cpp" for n in range(files)), "old-1/CMakeLists.txt")
    assert ("many-files" in sources.names_of_source(archive)) is many


@pytest.mark.parametrize(
    ("name", "text", "asks"),
    [
        ("pyproject.toml", '[build-system]\nrequires = ["setuptools", "torch>=2.1"]\n', True),
        ("pyproject.toml", '[project]\ndependencies = ["numpy", "torch"]\n', True),
        ("setup.py", "setup(install_requires=['torch ; python_version > \"3\"'])\n", True),
        ("pyproject.toml", '[project]\ndependencies = ["torchmetrics", "pytorch-ignite"]\n', False),
        ("README.py", "'torch'", False),
    ],
)
def test_a_project_that_asks_for_pytorch_is_known_before_it_is_built(name, text, asks):
    assert (sources.WITH_TORCH in sources.names_of_source(_tar({name: text}))) is asks


@pytest.mark.parametrize(
    ("made", "beside", "old"),
    [("0.29.37", "core.pyx", True), ("3.0.12", "core.pyx", False), ("0.29.37", "other.pyx", False)],
)
def test_c_that_an_old_cython_wrote_is_told_when_it_can_be_made_again(made, beside, old):
    files = {"imgui/core.cpp": f"/* Generated by Cython {made} */\n", f"imgui/{beside}": "x = 1\n"}
    assert (sources.OLD_CYTHON in sources.names_of_source(_tar(files))) is old


def test_the_recipe_of_the_library_that_a_gem_builds_is_read():
    recipe = "execute('autogen', %w[sh ./autogen.sh])"
    names = sources.names_of_source(_tar({"ext/k1/extconf.rb": "", "ext/k1/k1_recipe.rb": recipe}))
    assert {"bin:autoreconf", "bin:automake", "bin:libtoolize"} <= set(names)
    assert not sources.names_of_source(_tar({"ext/k1/extconf.rb": "", "lib/k1_recipe.rb": recipe}))


def test_the_config_program_that_a_configure_looks_for_is_told():
    find = sources._CONFIG_PROGRAM.findall
    assert find("AC_PATH_PROG([GSL_CONFIG], [gsl-config])") == ["gsl-config"]
    assert find("AC_CHECK_PROGS(XML, xml2-config)") == ["xml2-config"]
    assert find("set dummy gsl-config; ac_word=$2") == ["gsl-config"]
    assert find("AC_PATH_TOOL([PKG_CONFIG], [pkg-config])\nset dummy pkg-config;") == []
    assert find("set dummy curl-config; ac_word=$2") == []


def test_what_a_package_of_r_says_that_it_asks_of_the_system():
    def asked(says):
        return sources.asked_of_system(f"Package: x\nSystemRequirements: {says}\nImports: a")

    # otelsdk, glpsol and RAppArmor of CRAN
    assert asked("cmake, protobuf-compiler, libprotobuf, libcurl,\n        zlib, GNU make") == [
        "bin:cmake",
        "package:protobuf-compiler",
        "-lprotobuf",
        "-lcurl",
    ]
    assert asked("GLPK (>= 5.0): libglpk-dev (deb), glpk-devel (rpm), glpk (brew)") == [
        "package:libglpk-dev"
    ]
    assert asked("linux (>= 3.0), libapparmor-dev") == ["package:libapparmor-dev"]
    assert asked("libpng (>= 1.6)") == ["-lpng"]
    assert asked("Cargo (Rust's package manager), rustc >= 1.80.0, xz") == ["bin:cargo"]
    # What is not always needed is not brought
    assert asked("rustc & cargo if building from source") == []
    assert asked("C++17, libtiff (optional), libssl-dev for the tests") == []
    assert sources.asked_of_system("Package: x\nImports: a") == []
