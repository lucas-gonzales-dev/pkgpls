"""What the public pages say is what this version is."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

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
