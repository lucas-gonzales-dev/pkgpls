import io
import json

import pytest

from pkgpls import before, cli, hook, offer, turns
from pkgpls.distro import find_distro

DEBIAN = find_distro("debian:13")


@pytest.mark.parametrize(
    ("command", "names"),
    [
        ("cpan -T Text::Hunspell Punk::OAuth2", ["cpan:Text::Hunspell", "cpan:Punk::OAuth2"]),
        (
            'apt-get update; Rscript -e "install.packages(c(\\"xslt\\",\\"bigcurve\\"),'
            ' repos=\\"https://cloud.r-project.org\\")" && cpanm -n Punk && gem install http3',
            ["cran:xslt", "cran:bigcurve", "cpan:Punk", "gem:http3"],
        ),
        ("Rscript -e 'install.packages(\"poisbinom\")' 2>&1 | tail -4", ["cran:poisbinom"]),
        ("sudo -E timeout 900 cpanm -j 4 Moose >log 2>&1", ["cpan:Moose"]),
        (
            "cpanm --notest File::Raw > /tmp/c.log 2>&1; echo EXIT=$?; tail -4 /tmp/c.log",
            ["cpan:File::Raw"],
        ),
        ("cpanm Moose &>/tmp/c.log; echo $?", ["cpan:Moose"]),
        (
            'Rscript -e "install.packages(c(\\"spate\\",\\"gslnls\\"), Ncpus=4,'
            ' lib=\\"/usr/local/lib/R/site-library\\")" > /tmp/r.log 2>&1',
            ["cran:spate", "cran:gslnls"],
        ),
        # Another place, another version, or nothing to build
        ('Rscript -e \'install.packages("poisbinom", lib="/tmp/l")\'', []),
        ("Rscript -e 'install.packages(\"./a_1.0.tar.gz\", repos=NULL)'", []),
        ("grep -n 'install.packages(\"x\")' setup.R", []),
        ("cpanm -L local Moose", []),
        ("cpanm --installdeps .", []),
        ("cpanm --test-only Moose", []),
        ("cpanm ./Punk-0.1.tar.gz", []),
        ("gem install pg -v 1.2.3", []),
        ("gem list pg; cpanm --version; echo cpanm Moose", []),
        ("docker run x cpanm Moose", []),
        ("pkgpls run --install -- cpanm Moose", []),
    ],
)
def test_the_projects_that_a_command_builds_are_read(command, names):
    assert offer.wanted(command) == names


@pytest.fixture
def here(monkeypatch):
    monkeypatch.setattr(offer, "at_work", lambda: None)
    monkeypatch.setattr(offer, "left_out", set)
    monkeypatch.setattr(offer.shutil, "which", lambda name: f"/usr/bin/{name}")


def test_get_is_offered_once_in_a_session(here, tmp_path):
    def ask(command, session="s"):
        payload = {"session_id": session, "tool_input": {"command": command}}
        said = before.answer(payload, "debian:13", run=lambda argv: "", folder=tmp_path / "seen")
        return said["hookSpecificOutput"]["permissionDecisionReason"] if said else ""

    assert "`pkgpls get cpan:Punk::OAuth2`" in ask("cpanm Punk::OAuth2")
    assert ask("cpanm Punk::OAuth2") == ask("cpanm Moose") == ""
    assert "pkgpls get" in ask("cpanm Moose", session="another")


def test_get_is_not_offered_where_it_does_not_help_or_cannot_run(here, monkeypatch):
    assert offer.instead("gem install rake", DEBIAN) == ""  # only Ruby
    assert "gem:pg" in offer.instead("gem install pg", DEBIAN)
    monkeypatch.setattr(offer, "at_work", lambda: (7, 1.0))
    assert offer.instead("cpanm Moose", DEBIAN) == ""
    monkeypatch.setattr(offer, "at_work", lambda: None)
    monkeypatch.setattr(offer.shutil, "which", lambda name: None)
    assert offer.instead("cpanm Moose", DEBIAN) == ""


def test_get_is_not_offered_for_what_it_could_not_bring(here, tmp_path, monkeypatch):
    monkeypatch.setattr(turns.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(offer, "left_out", turns.left_out)
    by_hand = "apt-get update && apt-get install -y libx11-dev && cpanm X11::Xlib"
    assert "cpan:X11::Xlib`" in offer.instead(by_hand, DEBIAN)
    turns.leave_out(["cpan:X11::Xlib"], ["cpan:Conf::Libconfig"])
    assert offer.instead(by_hand, DEBIAN) == ""
    assert "cpan:Moose`" in offer.instead("cpanm Moose", DEBIAN)
    turns.leave_out([], ["cpan:X11::Xlib"])
    assert turns.left_out() == set()


def test_get_is_told_where_a_language_is_looked_for(here, monkeypatch):
    said = offer.early(["bin:Rscript", "bin:ruby"])
    assert offer.MEASURED in said
    assert (
        "`pkgpls get cran:NAME" in said and "where Posit has" in said and "add --no-posit" in said
    )
    assert "--no-posit cran:poisbinom`" in offer.instead(
        "Rscript -e 'install.packages(\"poisbinom\")'", DEBIAN
    )
    assert offer.early(["bin:curl", "libGL.so.1"]) == ""
    monkeypatch.setattr(offer.shutil, "which", lambda name: None)
    assert offer.early(["bin:Rscript"]) == ""


def test_who_looks_at_a_package_manager_is_told_once_to_wait(here, monkeypatch, tmp_path):
    def ask(command, session="s"):
        payload = {"session_id": session, "tool_input": {"command": command}}
        said = before.answer(payload, "debian:13", run=lambda argv: "", folder=tmp_path / "seen")
        return said["hookSpecificOutput"]["permissionDecisionReason"] if said else ""

    look = "sleep 60; pgrep -a apt-get | head -3; tail -5 /tmp/apt.log"
    monkeypatch.setattr(hook, "installing", lambda **_: "")
    assert ask(look) == ""
    monkeypatch.setattr(hook, "installing", lambda **_: "apt-get")
    assert ask("ls /tmp") == ask("pgrep nginx") == ""
    assert "`pkgpls wait`" in ask(look)
    assert ask(look) == ""


def test_who_sleeps_before_waiting_is_told_once_that_wait_does_it(here, monkeypatch, tmp_path):
    def ask(command):
        payload = {"session_id": "s", "tool_input": {"command": command}}
        said = before.answer(payload, "debian:13", run=lambda argv: "", folder=tmp_path / "seen")
        return said["hookSpecificOutput"]["permissionDecisionReason"] if said else ""

    sleeps = "sleep 240; pkgpls wait 2>&1 | tail -5"
    assert ask(sleeps) == ""  # nothing is at work
    monkeypatch.setattr(before, "at_work", lambda: (7, 1.0))
    assert ask("pkgpls wait") == ask("sleep 2; pkgpls wait") == ""
    assert "without a sleep" in ask(sleeps) and ask(sleeps) == ""


def test_who_sleeps_before_reading_what_get_prints_is_told_to_wait(here, monkeypatch, tmp_path):
    def ask(command):
        payload = {"session_id": "s", "tool_input": {"command": command}}
        said = before.answer(payload, "debian:13", run=lambda argv: "", folder=tmp_path / "seen")
        return said["hookSpecificOutput"]["permissionDecisionReason"] if said else ""

    sleeps = "sleep 240; cat /tmp/tasks/bf6q13bn8.output 2>/dev/null | tail -40"
    assert ask(sleeps) == ""  # nothing is at work
    monkeypatch.setattr(before, "at_work", lambda: (7, 1.0))
    assert ask("sleep 30; curl -s localhost:8080") == ""
    assert "`pkgpls wait` ends as soon as" in ask(sleeps) and ask(sleeps) == ""


def test_a_language_with_headers_is_told_of_get_when_it_is_stopped_for_another_reason(here):
    said = offer.for_projects(["r-base-core", "ruby", "libjq-dev"])
    assert "`pkgpls get cran:NAME" in said and "add --no-posit" in said and "by hand" not in said
    assert offer.for_projects(["r-base-core"]) == offer.for_projects(["libjq-dev", "gcc"]) == ""


def test_wait_ends_with_the_package_manager(monkeypatch, capsys):
    left = ["apt-get", "apt-get", ""]
    monkeypatch.setattr(hook, "installing", lambda **_: left.pop(0))
    monkeypatch.setattr(turns, "at_work", lambda: None)
    monkeypatch.setattr(turns, "LOOK", 0)
    assert cli.main(["wait"]) == 0
    assert "apt-get has ended" in capsys.readouterr().out


def test_a_language_that_is_looked_for_in_silence_is_seen(here):
    look = "cat /etc/os-release; command -v Rscript; command -v perl; command -v ruby"
    assert offer.silent(look, "ID=debian\n/usr/bin/perl\n") == ["bin:Rscript", "bin:ruby"]
    assert offer.silent("which R ruby gem 2>/dev/null", "/usr/bin/ruby\n") == ["bin:R", "bin:gem"]
    assert offer.silent("which curl; echo type", "") == []


def test_the_hook_tells_of_get_after_a_silent_look(here, monkeypatch, capsys):
    monkeypatch.setattr(hook, "installing", lambda **_: "")
    monkeypatch.setattr(hook, "is_installed", lambda name: False)

    def after(command, output):
        payload = {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "tool_response": {"stdout": output, "stderr": ""},
        }
        hook.main(io.StringIO(json.dumps(payload)))
        return capsys.readouterr().out

    assert "pkgpls get cran:NAME" in after("command -v Rscript", "")
    said = after("Rscript --version", "sh: 1: Rscript: not found")
    assert "pkgpls get" in said and "cpanm or gem itself" in said and "apt-get" not in said
    look = "cat ./box; command -v Rscript; command -v ruby"
    assert "pkgpls get" in after(look, "cat: ./box: No such file or directory\n")
    assert after("command -v Rscript", "/usr/bin/Rscript\n") == ""
    monkeypatch.setattr(hook, "is_installed", lambda name: True)
    assert after("command -v Rscript", "") == ""


def test_an_error_of_another_program_does_not_hide_a_language_that_is_missing(here, monkeypatch):
    # The first command of gpt-6.3-astra in set 16
    monkeypatch.setattr(hook, "installing", lambda **_: "")
    monkeypatch.setattr(hook, "is_installed", lambda name: False)
    monkeypatch.setattr(hook, "host_distro_id", lambda: "debian:13")
    payload = {
        "tool_name": "Bash",
        "tool_input": {
            "command": "id; which Rscript perl ruby gem cpanm; curl -IsS https://x | head"
        },
        "tool_response": {"stdout": "/usr/bin/perl\nbash: line 1: curl: command not found\n"},
    }
    said = hook._answer(payload)["hookSpecificOutput"]["additionalContext"]
    assert said.index("pkgpls get cran:NAME") < said.index("curl is not here either")
    assert "apt-get install" not in said  # of curl, below "install nothing before"
    assert "Rscript, ruby, gem and cpanm are not on this machine" in said.replace(
        ", cpanm", " and cpanm"
    )


def test_the_offer_of_get_does_not_come_with_how_to_install_the_language(here, monkeypatch):
    monkeypatch.setattr(hook, "installing", lambda **_: "")
    monkeypatch.setattr(hook, "is_installed", lambda name: False)
    monkeypatch.setattr(hook, "host_distro_id", lambda: "debian:13")

    def after(output):
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "Rscript --version; ruby -v; jq --version"},
            "tool_response": {"stdout": output, "stderr": ""},
        }
        return hook._answer(payload)["hookSpecificOutput"]["additionalContext"]

    said = after("sh: 1: Rscript: not found\nsh: 1: ruby: not found\n")
    assert "install nothing before" in said and "apt-get install" not in said
    assert "For any other use, they are in r-base-core, ruby." in said
    said = after("sh: 1: Rscript: not found\nsh: 1: jq: not found\n")
    assert "install nothing before" in said and "jq" in said.partition("apt-get install")[2]
    assert "r-base-core" not in said
