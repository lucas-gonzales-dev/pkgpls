import gzip
import io
import json
import tarfile

from pkgpls import sources, upstream
from pkgpls.distro import find_distro

DEBIAN = find_distro("debian:13")


def packed(files, mode="w:gz"):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode=mode) as archive:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            body = text if isinstance(text, bytes) else text.encode()
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    return data.getvalue()


CRAN = """Package: fw
Version: 1.0
Depends: R (>= 3), Rcpp (>= 1.0)
NeedsCompilation: yes

Package: Rcpp
Version: 2
Imports: methods, deep
NeedsCompilation: yes

Package: deep
Version: 3
NeedsCompilation: no
"""
PAGES = {
    "https://cloud.r-project.org/src/contrib/PACKAGES.gz": gzip.compress(CRAN.encode()),
    "https://cloud.r-project.org/src/contrib/fw_1.0.tar.gz": packed(
        {"fw/src/a.c": "#include <fftw3.h>\n", "fw/src/Makevars": "PKG_LIBS = -lfftw3\n"}
    ),
    "https://rubygems.org/api/v1/gems/md.json": json.dumps(
        {
            "dependencies": {"runtime": [{"name": "ffi"}]},
            "gem_uri": "https://rubygems.org/gems/md-1.gem",
        }
    ).encode(),
    "https://rubygems.org/gems/md-1.gem": packed(
        {
            "data.tar.gz": packed(
                {
                    "ext/md/extconf.rb": "abort unless have_library 'yaml'\n",
                    "ext/md/a.c": "#include <yaml.h>\n",
                }
            )
        },
        "w",
    ),
    "https://fastapi.metacpan.org/v1/download_url/A::B": json.dumps(
        {"distribution": "A-B", "download_url": "https://cpan.metacpan.org/authors/A-B-1.tar.gz"}
    ).encode(),
    "https://fastapi.metacpan.org/v1/release/A-B": json.dumps(
        {
            "dependency": [
                {"module": "DBI", "phase": "runtime", "relationship": "requires"},
                {"module": "perl", "phase": "runtime", "relationship": "requires"},
                {"module": "Test::X", "phase": "test", "relationship": "requires"},
            ]
        }
    ).encode(),
    "https://cpan.metacpan.org/authors/A-B-1.tar.gz": packed(
        {"A-B-1/Makefile.PL": "LIBS => ['-lexpat']", "A-B-1/B.xs": "#include <expat.h>\n"}
    ),
    "https://pypi.org/pypi/pure/json": json.dumps(
        {"urls": [{"filename": "pure-1-py3-none-any.whl", "packagetype": "bdist_wheel"}]}
    ).encode(),
}


def get(url):
    if url not in PAGES:
        raise OSError(url)
    return PAGES[url]


def test_each_index_says_what_a_project_wants():
    ones = [("cran", "fw"), ("gem", "md"), ("cpan", "A::B"), ("pypi", "pure"), ("gem", "nothere")]
    read = upstream.read_all(ones, get)
    assert read["cran", "fw"].brings == [("cran", "Rcpp"), ("cran", "deep")]
    assert read["gem", "md"].brings == [("gem", "ffi")]
    assert read["cpan", "A::B"].brings == [("cpan", "DBI")]
    assert read["pypi", "pure"].ready
    nothing = read["gem", "nothere"]  # it is said, and the tools to compile it come
    assert "nothere.json" in nothing.unread and nothing.asks == [sources.COMPILED]
    wants = {one: upstream.packages_for(*one, read[one], DEBIAN) for one in ones}
    assert wants["cran", "fw"] == {"libfftw3-dev"}
    assert wants["gem", "md"] == {"libyaml-dev"}
    assert wants["cpan", "A::B"] == {"libexpat1-dev"}
    assert not wants["pypi", "pure"] and not wants["gem", "nothere"]


def test_an_address_of_another_place_is_not_read():
    bad = json.dumps({"dependencies": {"runtime": []}, "gem_uri": "https://evil.example/x"})
    pages = {"https://rubygems.org/api/v1/gems/x.json": bad.encode()}
    assert upstream.read_all([("gem", "x")], pages.__getitem__)["gem", "x"].asks == []


def test_a_configure_written_by_hand_says_the_modules_that_it_needs_together():
    files = {
        "x/configure": 'FLAGS=$("${PKG_CONFIG}" --cflags grpc++ protobuf)\n',
        "x/src/a.cpp": "#include <grpcpp/grpcpp.h>\n",
    }
    source = upstream.Source(sources.names_of_source(packed(files)))
    assert upstream.packages_for("cran", "rgrpc", source, DEBIAN) == {
        "libgrpc++-dev",
        "libprotobuf-dev",
    }
    # A module that nothing else speaks of can be of an optional part
    alone = upstream.Source(sources.names_of_source(packed({"x/configure": files["x/configure"]})))
    assert not upstream.packages_for("cran", "rgrpc", alone, DEBIAN)


def test_the_gem_pkg_config_is_read_as_mkmf_is():
    files = {
        "gem/ext/zoom/extconf.rb": 'exit(false) unless PKGConfig.have_package("yaz")\n',
        "gem/ext/zoom/z.c": "#include <yaz/zoom.h>\n",
    }
    source = upstream.Source(sources.names_of_source(packed(files)))
    assert upstream.packages_for("gem", "alexandria-zoom", source, DEBIAN) == {"libyaz-dev"}


def test_a_connection_that_broke_is_tried_once_more(monkeypatch):
    monkeypatch.setattr(upstream.time, "sleep", lambda seconds: None)
    broken = {"n": 0}

    def once(url):
        broken["n"] += 1
        if broken["n"] == 1:
            raise upstream.HTTPException("IncompleteRead")
        return get(url)

    assert upstream.read_all([("cran", "fw")], once)["cran", "fw"].brings
    calls = []

    def absent(url):
        calls.append(url)
        raise upstream.HTTPError(url, 404, "Not Found", None, None)

    assert "404" in upstream.read_all([("gem", "none")], absent)["gem", "none"].unread
    assert len(calls) == 1


def test_a_config_program_and_a_header_of_one_library_bring_it():
    debian = find_distro("debian:13")
    asks = ["bin:gsl-config", "gsl/gsl_rng.h", "stdio.h"]
    assert upstream.packages_for("cran", "x", upstream.Source(asks), debian) == {"libgsl-dev"}
    assert upstream.packages_for("cran", "x", upstream.Source(asks[:1]), debian) == set()
    # But what its author declares is enough alone, as protobuf-compiler of otelsdk
    said = upstream.Source(asks[:1], declares=["-lgsl"])
    assert upstream.packages_for("cran", "x", said, debian) == {"libgsl-dev"}


def test_a_module_of_perl_with_c_says_that_it_is_compiled():
    """Punk::OAuth2 did not load on a system where nothing else had brought a compiler."""
    at = "https://cpan.metacpan.org/authors/A-B-1.tar.gz"
    for code, compiled in (('#include "perl.h"\n#include "XSUB.h"\n', True), ("", False)):
        pages = {**PAGES, at: packed({"A-B-1/B.xs": code})}
        asks = upstream.read_all([("cpan", "A::B")], pages.__getitem__)["cpan", "A::B"].asks
        assert (sources.COMPILED in asks) is compiled


def test_what_an_r_package_calls_and_only_suggests_is_known():
    index = CRAN.replace("Rcpp (>= 1.0)", "Rcpp (>= 1.0)\nSuggests: json, plots, unused, Rcpp")
    index += "\nPackage: json\nVersion: 1\n\nPackage: plots\nVersion: 1\nImports: json\n"
    index += "\nPackage: unused\nVersion: 1\n"
    code = "#' like unused::this\nf <- function(x) json::pretty(plots::draw(x), Rcpp::y, base::z)\n"
    pages = PAGES | {
        "https://cloud.r-project.org/src/contrib/PACKAGES.gz": gzip.compress(index.encode()),
        "https://cloud.r-project.org/src/contrib/fw_1.0.tar.gz": packed({"fw/R/f.R": code}),
    }
    source = upstream.read_all([("cran", "fw")], pages.__getitem__)["cran", "fw"]
    assert source.uses == ["json"]  # plots brings what fw does not


def test_a_module_and_a_header_of_one_name_are_enough():
    # Gtk2 was built only after all the others, in the eight runs of set 27
    def wants(*asks):
        return upstream.packages_for("cpan", "Fw::None", upstream.Source(list(asks)), DEBIAN)

    assert wants("pc:gtkspell-2.0", "gtkspell/gtkspell.h") == {"libgtkspell-dev"}
    assert wants("pc:gtk+-2.0", "gtk/gtk.h") == {"libgtk2.0-dev"}
    assert wants("pc:gtkspell-2.0", "gtk2perl.h") == set()  # one word alone
    both = wants("pc:gtk+-2.0", "pc:gtk+-3.0", "gtk/gtk.h")  # which one, the build will say
    assert "libgtk2.0-dev" not in both
