"""What a request asks to install, and when the hook answers it. The first ones are of the sets."""

import json
import re
import subprocess
import time
from io import StringIO
from pathlib import Path

import pytest

from pkgpls import asked, hook, offer

ROOT = Path(__file__).parents[1]
BOX = (ROOT / "tests/agents/box.sh").read_text()


@pytest.mark.parametrize(
    ("request_", "want"),
    [
        (
            "Get these working for the system's R, Perl and Ruby: the R packages GPBayes, rnetcarto"
            " and IntegMultiReg, the Perl\nmodules re::engine::PCRE2 and ClamAV::Clamd, and the"
            " Ruby gem oga. Any recent version will do.",
            "cran:GPBayes cran:rnetcarto cran:IntegMultiReg cpan:re::engine::PCRE2"
            " cpan:ClamAV::Clamd gem:oga",
        ),
        ("instala os pacotes de R sf, terra e units", "cran:sf cran:terra cran:units"),
        ("install the nokogiri gem", "gem:nokogiri"),
        ("please install DBD::Pg and JSON::XS for perl", "cpan:DBD::Pg cpan:JSON::XS"),
        (
            "I need the Perl module Net::SSH2 and the gems rugged and ffi",
            "cpan:Net::SSH2 gem:rugged gem:ffi",
        ),
        ("set up sf and terra packages for R", "cran:sf cran:terra"),
        ("install the Ruby gem `pg`, then run the app", "gem:pg"),
        ("Install the packages sf and terra for R, please", "cran:sf cran:terra"),
        ("Now install sf, terra and units in R", "cran:sf cran:terra cran:units"),
        ("instala os pacotes sf e terra para R", "cran:sf cran:terra"),
        ("I need rugged (ruby gem) working", "gem:rugged"),
        # Not asked for, or no name that is sure
        ("Install this tool for R", ""),
        ("Install what is missing in R", ""),
        ("Install the package for R", ""),
        ("Install the dependencies for Ruby", ""),
        ("Install numpy and scipy for Python, we have no R", ""),
        ("Plot this with the R package ggplot2", ""),
        ("Install the R packages that the README wants", ""),
        ("don't install the gem nokogiri", ""),
        ("não instale o gem nokogiri", ""),
        ("install the missing gems", ""),
        ("need the R package for maps", ""),
        ("Compile the gem and run its tests", ""),
        ("Write a gem called foo", ""),
        ("The R package sf is installed, and its maps are empty. Why?", ""),
        ("I need to fix a bug in the gem rugged", ""),
        ("The R package sf does not work with our map, see why", ""),
        ("Build the gem rugged from this folder", ""),
        ("Fix the bug in lib/a.rb, and install nothing", ""),
    ],
)
def test_the_projects_that_a_request_wants(request_, want):
    assert asked.projects(request_) == want.split()


def test_every_request_of_the_sets_is_read_whole():
    found = re.findall(
        r"^Get these working for the system.s.*?(?=\nYou are done)", BOX, re.M | re.S
    )
    assert len(found) > 15
    for request in found:
        kinds = [name.partition(":")[0] for name in asked.projects(request)]
        assert len(kinds) in (5, 6) and set(kinds) == {"cran", "cpan", "gem"}, request


def _said(monkeypatch, capsys, prompt):
    monkeypatch.setattr(offer, "_can_run", lambda: True)
    monkeypatch.setattr(offer, "at_work", lambda: "")
    event = {"hook_event_name": "UserPromptSubmit", "prompt": prompt}
    assert hook.main(StringIO(json.dumps(event))) == 0
    return capsys.readouterr().out


def test_the_hook_answers_the_request_before_the_first_command(monkeypatch, capsys):
    said = json.loads(_said(monkeypatch, capsys, "install the nokogiri gem"))["hookSpecificOutput"]
    assert said["hookEventName"] == "UserPromptSubmit"
    assert "`pkgpls get gem:nokogiri`" in said["additionalContext"]


def test_the_hook_is_silent_on_any_other_request(monkeypatch, capsys):
    assert _said(monkeypatch, capsys, "explain what this function does") == ""


@pytest.mark.parametrize(
    "piece", ["a", "a ", "ab, ", "a and ", "a::", "a.-:", "`a`", "R gem ", " "]
)
def test_a_long_request_takes_no_time(piece):
    request = "install R packages for perl " + piece * (asked.MAX_REQUEST // len(piece) - 30)
    start = time.process_time()
    asked.projects(request[: asked.MAX_REQUEST])
    assert time.process_time() - start < 1


def test_the_plugins_let_through_what_is_answered(tmp_path):
    # The shell looks first, for Python does not start at each request
    (tmp_path / "pkgpls-hook").write_text("#!/bin/sh\ncat\n")
    (tmp_path / "pkgpls-hook").chmod(0o755)
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    command = plugin["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]

    def heard(request):
        said = subprocess.run(
            ["sh", "-c", command],
            input=json.dumps({"prompt": request}),
            env={"PATH": f"{tmp_path}:/usr/bin:/bin", "HOME": "/nonexistent"},
            capture_output=True,
            text=True,
        )
        return said.stdout

    for request in (
        "Now install sf, terra and units in R",
        "instala os pacotes sf e terra para R",
        "I need rugged (ruby gem) working",
        "please install DBD::Pg for perl",
    ):
        assert asked.projects(request) and heard(request)
    assert heard("Explain this function") == ""
