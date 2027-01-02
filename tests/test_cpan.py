import json
import threading

from pkgpls.cpan import graph, in_order

# distribution -> what it wants
CPAN = {
    "App": ["Fast", "JSON::Fast", "strict", "perl"],
    "Fast": ["Base"],
    "JSON-Fast": ["Base"],
    "Base": [],
}


def get(address):
    what, _, name = address.partition("/v1/")[2].partition("/")
    if what == "download_url":
        return json.dumps({"distribution": name.replace("::", "-")}).encode()
    said = [
        {"module": module, "relationship": "requires", "phase": "runtime", "version": ">= 1.2"}
        for module in CPAN[name]
    ]
    said.append({"module": "Test::More", "relationship": "requires", "phase": "test"})
    return json.dumps({"release": {"dependency": said}}).encode()


def test_each_distribution_waits_only_for_what_it_needs():
    asked = {}

    def lacks(wanted):
        asked.update(wanted)
        return set(wanted) - {"strict"}

    needs = graph(["App"], get, lacks)
    assert needs == {
        "App": {"Fast", "JSON::Fast"},
        "Fast": {"Base"},
        "JSON::Fast": {"Base"},
        "Base": set(),
    }
    assert asked["Base"] == "1.2" and "Test::More" not in asked
    assert "perl" not in asked  # no distribution to read: 20 MB, for almost every module


def test_without_an_answer_cpanm_does_it_alone():
    assert graph(["App"], lambda address: b"nothing", lambda wanted: set()) == {}


def test_two_that_do_not_wait_for_each_other_build_together():
    both, order = threading.Barrier(2, timeout=10), []

    def build(name):
        if name in ("Fast", "JSON::Fast"):
            both.wait()
        order.append(name)

    needs = {"App": {"Fast", "JSON::Fast"}, "Fast": {"Base"}, "JSON::Fast": {"Base"}, "Base": ()}
    in_order(needs, build, 4)
    assert order[0] == "Base" and order[-1] == "App" and len(order) == 4
    in_order({"a": {"b"}, "b": {"a"}}, order.append, 2)  # a circle ends too
    assert len(order) == 4


def test_what_the_longest_chain_waits_for_goes_first():
    order = []
    in_order({"small": [], "x": [], "base": [], "mid": {"base"}, "top": {"mid"}}, order.append, 1)
    assert order[0] == "base" and set(order) == {"small", "x", "base", "mid", "top"}
