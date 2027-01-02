"""What the public pages say is what this version is."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pkgpls.named import as_called

ROOT = Path(__file__).parent.parent
VERSION = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(), re.M)[1]
README = (ROOT / "README.md").read_text()


def test_every_manifest_has_this_version():
    server = json.loads((ROOT / "server.json").read_text())
    versions = [server["version"], *(package["version"] for package in server["packages"])]
    for name in (
        ".claude-plugin/plugin.json",
        ".codex-plugin/plugin.json",
        "gemini-extension.json",
    ):
        versions.append(json.loads((ROOT / name).read_text())["version"])
    assert set(versions) == {VERSION}
    assert len(server["description"]) <= 100  # the registry's limit


def test_the_docs_pin_and_present_this_version():
    pins = re.findall(r"(?:rev: v|pkgpls@v|pkgpls==)([\d.]+\d)", README)
    pins += re.findall(r"pkgpls==([\d.]+\d)", (ROOT / "SECURITY.md").read_text())
    assert pins and set(pins) == {VERSION}
    assert f"**{VERSION}**" in README.partition("## What's new")[2].partition("\n## ")[0]
    releases = re.findall(r"^## (\d\S+)", (ROOT / "CHANGELOG.md").read_text(), re.M)
    assert releases[0] == VERSION


@pytest.mark.parametrize(
    ("args", "command"),
    [
        (["find", "libssl.so.1.1", "--distro", "ubuntu:24.04"], "pkgpls find libssl.so.1.1"),
        (["find", "sodium.h", "--distro", "rockylinux:9"], "pkgpls find sodium.h"),
        (
            ["find", "ImportError: libcudnn.so.9: cannot open shared object file"],
            'pkgpls find "ImportError: libcudnn',
        ),
    ],
)
def test_the_readme_shows_what_the_command_prints(args, command, capsys, monkeypatch):
    from pkgpls import cli

    monkeypatch.setattr(sys, "argv", ["pkgpls"])
    cli.main(args)
    shown = README.partition(f"$ {command}")[2].partition("\n")[2].partition("```")[0]
    assert shown.split() == capsys.readouterr().out.split()


def test_the_plugin_finds_what_pipx_installed_when_path_lacks_it(tmp_path):
    """A desktop app opened before ~/.local/bin existed does not have it in PATH."""
    programs = tmp_path / ".local" / "bin"
    programs.mkdir(parents=True)
    for name in ("pkgpls", "pkgpls-hook"):
        (programs / name).write_text(f'#!/bin/sh\necho "{name} $*"\n')
        (programs / name).chmod(0o755)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())

    server = plugin["mcpServers"]["pkgpls"]
    commands = [[server["command"], *server["args"]]]
    for event in ("PostToolUse", "PostToolUseFailure"):
        commands.append(["sh", "-c", plugin["hooks"][event][0]["hooks"][0]["command"]])
    said = [subprocess.run(c, env=env, capture_output=True, text=True).stdout for c in commands]
    assert [line.strip() for line in said] == ["pkgpls mcp", "pkgpls-hook", "pkgpls-hook"]

    # Without pkgpls the hook stays quiet
    env["HOME"] = "/nonexistent"
    quiet = subprocess.run(commands[1], env=env, capture_output=True, text=True)
    assert (quiet.returncode, quiet.stdout, quiet.stderr) == (0, "", "")


def _alone(event: str, payload: dict, home: Path) -> str:
    """What a hook of the plugin says on a machine where only the plugin is."""
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    command = plugin["hooks"][event][0]["hooks"][0]["command"]
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
    given = json.dumps({"hook_event_name": event, "session_id": str(home), **payload})
    done = subprocess.run(
        ["sh", "-c", command], env=env, input=given, capture_output=True, text=True
    )
    assert (done.returncode, done.stderr) == (0, "")
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""


@pytest.mark.skipif(shutil.which("pkgpls", path="/usr/bin:/bin") is not None, reason="it is here")
def test_the_plugin_works_where_nobody_installed_pkgpls(tmp_path):
    log = (
        "./MyApp: error while loading shared libraries: libfuse.so.2: cannot open shared object"
        " file: No such file or directory"
    )
    failed = {"tool_name": "Bash", "tool_input": {"command": "./MyApp"}, "error": log}
    assert "libfuse.so.2 is missing" in _alone("PostToolUseFailure", failed, tmp_path)

    # Only who can install is told of `get`, by a path that the agent's shell finds
    asked = {"prompt": "Install the R packages monoreg and sbrl."}
    said = _alone("UserPromptSubmit", asked, tmp_path)
    if os.geteuid() == 0 or shutil.which("sudo", path="/usr/bin:/bin"):
        assert f"`{ROOT}/plugin/pkgpls get cran:monoreg cran:sbrl`" in said
        assert "`pkgpls " not in said
    own = [str(ROOT / "plugin/pkgpls"), "--version"]
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
    assert version in subprocess.run(own, env=env, capture_output=True, text=True).stdout


def test_an_old_python_keeps_the_hook_quiet(tmp_path):
    (tmp_path / "python3").write_text("#!/bin/sh\nexit 1\n")
    (tmp_path / "python3").chmod(0o755)
    for name in ("sh", "dirname"):
        (tmp_path / name).symlink_to(shutil.which(name))
    for word, code in (("hook", 0), ("get", 1)):
        run = [shutil.which("sh"), str(ROOT / "plugin/pkgpls"), word]
        done = subprocess.run(run, env={"PATH": str(tmp_path)}, capture_output=True, text=True)
        assert done.returncode == code and ("Python 3.10" in done.stderr) == bool(code)


def test_only_commands_are_named_by_their_path(monkeypatch):
    text = "pkgpls read this. Run `pkgpls wait`, or pkgpls get cran:x. cat /tmp/pkgpls-get-1.log"
    assert as_called(text) == text
    monkeypatch.setenv("PKGPLS_COMMAND", "/my plugins/pkgpls")
    assert as_called(text) == (
        "pkgpls read this. Run `'/my plugins/pkgpls' wait`, or '/my plugins/pkgpls' get cran:x."
        " cat /tmp/pkgpls-get-1.log"
    )


def test_codex_gets_the_same_hooks_and_server_as_claude_code():
    claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    codex = json.loads((ROOT / ".codex-plugin/plugin.json").read_text())
    hooks = json.loads((ROOT / codex["hooks"]).read_text())["hooks"]
    assert codex["mcpServers"] == claude["mcpServers"]
    # Codex has no event only for failures
    assert set(hooks) == {"UserPromptSubmit", "PreToolUse", "PostToolUse"}
    for event, [entry] in hooks.items():
        assert entry.get("matcher") == (None if event == "UserPromptSubmit" else "^Bash$")
        assert entry["hooks"] == claude["hooks"][event][0]["hooks"]
