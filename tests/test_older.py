import gzip
import io
import json
import tarfile

import pytest

from pkgpls.older import _before, allows, gems_of_its_time, older, perl_numbers

CRAN = "https://cloud.r-project.org/src/contrib"


def source(name, description):
    made = io.BytesIO()
    with tarfile.open(fileobj=made, mode="w:gz") as files:
        member = tarfile.TarInfo(f"{name}/DESCRIPTION")
        member.size = len(description)
        files.addfile(member, io.BytesIO(description.encode()))
    return made.getvalue()


def cran(newest, **releases):
    """An index with this record of fw, and the releases that are in the archive."""
    pages = {f"{CRAN}/PACKAGES.gz": gzip.compress(f"Package: a\n\n{newest}\n\n".encode())}
    names = [version.replace("v", "").replace("_", ".") for version in releases]
    pages[f"{CRAN}/Archive/fw/"] = "".join(
        f'<a href="fw_{name}.tar.gz">' for name in names
    ).encode()
    for name, description in zip(names, releases.values(), strict=True):
        pages[f"{CRAN}/Archive/fw/fw_{name}.tar.gz"] = source("fw", description)
    return pages.__getitem__


def test_the_last_release_that_takes_this_r_is_found():
    get = cran(
        "Package: fw\nVersion: 2.1\nDepends: R (>= 4.6), methods",
        v1_9="Package: fw\nDepends: R (>= 3.5)\nImports: Rcpp (>= 1.0),\n  R6\n",
        v2_0="Package: fw\nDepends: R (>= 4.6.0)\n",
        v1_10="Package: fw\nDepends: methods, R (>= 4.1)\nImports: Rcpp (>= 1.0),\n  R6\n",
    )
    found = older("cran", "fw", "4.5.0", get)
    assert (found.version, found.why) == ("1.10", "2.1 wants R >= 4.6")
    assert found.address.endswith("/Archive/fw/fw_1.10.tar.gz")
    assert found.brings == ["methods", "Rcpp", "R6"]


def test_what_does_not_build_is_tried_in_the_series_before():
    get = cran("Package: fw\nVersion: 2.1.4", v2_1_3="Package: fw\n", v2_0_9="Package: fw\n")
    found = older("cran", "fw", "4.5.0", get)
    assert (found.version, found.why) == ("2.0.9", "2.1.4 does not build here")


def gems(*releases):
    said = [
        {"number": number, "platform": platform, "prerelease": False, "ruby_version": ruby}
        for number, platform, ruby in releases
    ]
    return lambda address: json.dumps(said).encode()


def test_a_gem_for_a_newer_ruby_is_taken_from_before():
    get = gems(
        ("3.0", "ruby", ">= 3.4"),
        ("2.10", "x86_64-linux", ">= 3.1"),
        ("2.9", "ruby", ">= 3.1"),
        ("2.10", "ruby", ">= 3.2, < 4.1.dev"),
    )
    found = older("gem", "fw", "3.3.8", get)
    assert (found.version, found.why) == ("2.10", "3.0 wants Ruby >= 3.4")
    assert older("gem", "fw", "3.4.1", get).version == "2.10"
    assert older("gem", "fw", "3.4.1", gems(("1.0", "ruby", ""))) is None


def cpan(*releases):
    said = [
        {
            "version": version,
            "status": status,
            "download_url": f"https://cpan.metacpan.org/authors/id/A/AA/AAA/Fw-{version}.tar.gz",
            "dependency": [{"module": "perl", "relationship": "requires", "version": perl}],
        }
        for version, status, perl in releases
    ]

    def get(address):
        if "/download_url/" in address:
            return b'{"distribution": "Fw"}'
        return json.dumps({"hits": {"hits": [{"_source": one} for one in said]}}).encode()

    return get


def test_a_module_for_a_newer_perl_is_taken_from_before():
    get = cpan(
        ("0.10", "latest", "5.042"),
        ("0.09", "cpan", "v5.42.0"),
        ("0.08", "backpan", "5.010"),
        ("0.07", "cpan", "5.010001"),
    )
    found = older("cpan", "Fw", "5.40.1", get)
    assert (found.version, found.why) == ("0.07", "0.10 wants Perl 5.042")
    assert found.address.endswith("/Fw-0.07.tar.gz")
    found = older("cpan", "Fw", "5.42.0", get)
    assert (found.version, found.why) == ("0.09", "0.10 does not build here")
    assert older("cpan", "Fw", "5.42.0", cpan(("1", "latest", "0"))) is None


def test_both_ways_to_write_a_version_of_perl():
    assert perl_numbers("5.010001") == perl_numbers("v5.10.1") == perl_numbers("5.10.1")
    assert perl_numbers("5.006") == [5, 6, 0] and perl_numbers("5.6.0") == [5, 6, 0]


def test_no_answer_is_none():
    def get(address):
        raise OSError("no network")

    assert older("cran", "fw", "4.5.0", get) is None
    assert older("cpan", "Fw", "5.40", get) is None


@pytest.mark.parametrize(
    ("asked", "here", "fits"),
    [
        (">= 4.5", "4.5.0", True),
        (">= 4.5.1", "4.5", False),
        (">= 3.1, < 4.0", "4.0.0", False),
        ("", "1", True),
    ],
)
def test_what_a_version_allows(asked, here, fits):
    assert allows(asked, here) == fits


def test_a_release_of_cran_with_a_dash_is_of_the_series_before_it():
    past = ["4-16", "4-17", "4-18", "5-5"]
    assert _before("5-6", past)[0] == "4-18"  # rjags 5 wants JAGS 5
    assert _before("2.3.1-1", ["2.2.2-5", "2.3.0-5"])[0] == "2.2.2-5"  # runjags


def test_the_gems_of_the_day_of_a_release():
    # taglib-simple 0.1.1 is of January 2025, and takes any rice
    about = {
        "version_created_at": "2025-01-11T02:00:00.000Z",
        "dependencies": {"runtime": [{"name": "rice", "requirements": ">= 0"}]},
    }
    rices = [
        ("4.12.0", "2026-04-20", ">= 3.1"),
        ("4.3.3", "2024-11-09", ">= 3.1"),
        ("4.3.2", "2024-10-30", ">= 3.1"),
        ("4.3.4", "2024-12-01", ">= 9"),
    ]
    versions = [
        {
            "number": number,
            "created_at": day,
            "ruby_version": asks,
            "platform": "ruby",
            "prerelease": False,
        }
        for number, day, asks in rices
    ]

    def get(address):
        return json.dumps(about if address.endswith("/gems/fw.json") else versions).encode()

    built = {"fw": "0.1.1", "rice": "4.12.0", "another": "2"}
    assert gems_of_its_time("fw", built, "3.3.8", get) == [("rice", "4.3.3")]
    assert gems_of_its_time("fw", {"rice": "4.3.3"}, "3.3.8", get) == []
    about["dependencies"]["runtime"][0]["requirements"] = "~> 4.3.0, < 4.3.3"
    assert gems_of_its_time("fw", built, "3.3.8", get) == [("rice", "4.3.2")]
    assert gems_of_its_time("fw", built, "3.3.8", lambda address: b"no") == []
