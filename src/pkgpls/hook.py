"""A hook for coding agents: after each shell command, say which package its output lacks.

The agent gives the hook the command's result on stdin. Claude Code, Codex and Qwen Code call
the event PostToolUse, or PostToolUseFailure when it exited non-zero, and Gemini CLI AfterTool.
Antigravity has its own shape (see _from_antigravity). Run in the real Claude Code, Codex and
Antigravity; the shapes of the others are from their documentation.
When the output names a library, header or module that a package of this machine's release
provides, the hook checks where the package manager would take it from and hands the agent the
verdict and the install command, as additional context. Otherwise it prints nothing. It never
installs anything, and it never fails the agent's turn.

Before a command (Claude Code's PreToolUse) it only looks at installs: see before.py.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .verify import Check

MAX_INPUT = 8 * 1024 * 1024
MAX_OUTPUT_READ = 1024 * 1024  # the end of a long log is where the error is
MAX_CONTEXT = 9000  # Claude Code moves anything over 10,000 characters to a file
SHELLS = {"Bash", "run_shell_command"}  # the second in Gemini CLI and Qwen Code
# Words that every error the reader knows contains (a test holds them to that). Output without
# any of them is answered before the package maps are loaded: most commands are fine.
SIGNS = (
    ") was not imported",
    "but this file does not exist",
    "Can't locate ",
    "Unable to load dynamic library",
    "execvp",
    "eaders for kernel",
    "library version mismatch",
    "cannot load crypto",
    ": MISSING",
    "issing",
    "trying to start process",
    "library is required",
    "libraries on this system",
    "link with ",
    "link/include C library",
    "package is missing",
    "required by nextflow",
    "satisfies the requirement",
    "... Missing",
    "tool is missing",
    "is required to ",
    "LLVM version is ",
    "Cannot exec",
    "Failed to find ",
    "was not provided by any",
    "error setting certificate",
    "No rule to make target",
    "could not be satisfied",
    "found: NO",
    "specify a valid ",
    "detect any ",
    "Could not load library",
    "run custom build command",
    "not in your PATH",
    "You probably need to have '",
    "Unable to get page count",
    "failed to execute",
    "Couldn't find ",
    "failed to find ",
    "Unable to find ",
    "find the '",
    'find the "',
    "could not find any library",
    "NoBackendError",
    "needs to be in PATH",
    "' not found. Is ",
    "but it's not installed",
    "but not installed",
    "is required but",
    "must have ",
    "must install the ",
    "FailedToExecuteCommand",
    "ensurepip",
    "introspection typelib",
    " not available",
    "Install the ",
    "is missing",
    "to undefined function",
    "LaTeX Error: File",
    "no element ",
    "Cannot open module file",
    "find application file",
    "extension control file",
    "find Python",
    "command could be found",
    "head is null",
    "find header files for",
    "Cannot find ",
    "must be installed prior",
    "undefined macro",
    "unexpected token",
    "required tools",
    "please install ",
    "required packages were",
    "No time zone ",
    "failed to exec",
    "will first need to be installed",
    "your system-packager",
    "locate package",
    "-E ended with return code",
    "no installation candidate",
    "is not available, but",
    "No match for argument",
    "Unable to find a match",
    "No provider of ",
    "no such package",
    "target not found",
    "in repository pool",
    "cannot open shared object file",
    "cannot read spec file",
    "seems not to be installed",
    "for clone of",
    "Minimum supported ",
    " was found",
    " requires lib",
    "You need a compatible ",
    "find a local Oracle ",
    "cannot be built without ",
    "not find required package: ",
    "Could not load ",
    "library not found",
    "Could not locate ",
    "Cannot compile FC ",
    "find a functional ",
    "no (nonexistent)",
    "root directory and/or headers",
    "ClangDiagnostic",
    "Error loading shared library",
    "not found",
    "fatal error: ",
    "cannot find -l",
    "unable to find library -l",
    "No package ",
    "required by crate",
    "Could NOT find",
    "package configuration file provided by",
    "Could not find",
    "pkg-config",
    "extension was not compiled",
    "checking for",
    "No module named",
    "cannot load library",
    "no library called",
    "development package",
    "RequiredDependencyException",
    "is not installed",
    "Could not run ",
    "Failed to run ",
    "No such file or directory",
    "no acceptable ",
    "could be found",
    "build program corresponding to",
    "Unknown compiler(s)",
    "can't find Rust ",
    "Unknown command",
    "ENOENT",
    "failed to find tool",
    "not installed?",
    "Cannot run program",
    "Missing (or bad)",
    "No file ",
    "dynamic system library",
    "Unable to load shared library",
    "valid ICU ",
    "to load the Qt xcb",
    "Can't find the ",
    "Did not find a compatible version",
    "MYSQLCLIENT_LDFLAGS",
    "valid shared libraries matching",
    "mkmf.log",
    "unable to find GNU",
    "Libtool library used",
    "(1) is required",
    " utility, but it doesn",
    "header files are required",
    "required version is",
    "but version of ",
    "Invalid version, need",
    "that is compatible",
    " or later",
    "sudo ",
    "/usr/include/",
)
_SIGNS = re.compile("|".join(re.escape(sign) for sign in SIGNS))
# A command that ran somewhere else: this machine's release says nothing about it.
ELSEWHERE = re.compile(
    r"\b(docker|podman|nerdctl|kubectl|ssh|vagrant|lxc|distrobox|toolbox|bwrap|chroot|systemd-nspawn"
    r"|unshare|proot|flatpak-builder|pbuilder|sbuild)\b"
)
# Source code and documentation quote errors. Logs and .txt files, which hold real ones, are out.
SOURCE = re.compile(
    r"[\w./~+-]{1,300}\.(?:py|pyi|js|jsx|ts|tsx|mjs|c|cc|cpp|cxx|h|hpp|rs|go|rb|java|kt|cs|php|pl"
    r"|lua|zig|swift|sh|bash|md|rst|html|json|jsonl|toml|ya?ml|patch|diff)\b"
)
MAX_SOURCES, MAX_SOURCE_READ = 20, 1024 * 1024
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
# gh shows issues and pull requests, which quote errors from logs that are not this machine's
_SEARCHES = {"grep", "rg", "git", "gh"}
_READERS = _SEARCHES | {
    *("cd", "cat", "zcat", "head", "tail", "sed", "awk", "cut", "sort", "uniq", "wc", "ls"),
    *("echo", "printf", "for", "do", "done", "diff", "find", "tr"),
}
_ASSIGNMENT = re.compile(r"^\w+=\S*$")
_LOG = re.compile(r"\.(?:log|txt|out|err)\b")


def is_root() -> bool:
    return os.geteuid() == 0


def might_be_missing(output: str) -> bool:
    from .english import in_english  # small, and only read when the English words are not there

    return bool(_SIGNS.search(output) or _SIGNS.search(in_english(output)))


def is_installed(program: str) -> bool:
    from shutil import which

    return which(program) is not None


def host_distro_id() -> str | None:
    from .distro import host_distro_id as host

    return host()


def only_read(command: str, output: str, failed: bool) -> bool:
    """The optional model's word that the errors were read, not hit (pkgpls.gate); off unset."""
    from .gate import only_read as gate

    return gate(command, output, failed)


def verify(packages: Sequence[str]) -> list[Check]:
    from .verify import verify as check

    return check(packages)


# While this file exists the hook says nothing: to compare an agent with and without it
OFF = Path.home() / ".config" / "pkgpls" / "hook-off"


def main(stdin: IO[str] | None = None) -> int:
    if OFF.exists():
        return 0
    try:
        payload = json.loads((stdin or sys.stdin).read(MAX_INPUT) or "null")
        if isinstance(payload, dict) and "toolCall" in payload:
            answer = _answer_antigravity(payload)
        else:
            answer = _answer(payload) if isinstance(payload, dict) else None
    except Exception:  # a hook that breaks would show up on every command
        answer = None
    if answer:
        from .named import as_called

        told = answer.get("hookSpecificOutput", answer)
        told.update({key: as_called(said) for key, said in told.items() if isinstance(said, str)})
        print(json.dumps(answer))
    return 0


def _answer_antigravity(payload: Mapping[str, Any]) -> dict[str, Any] | None:
    """Antigravity adds nothing to a result, it only replaces it: with itself and the answer.

    Only after a command: before one, an answer of this hook could stand for the user's approval.
    """
    result = payload.get("result")
    if payload.get("hookEventName") != "PostToolUse" or not isinstance(result, str) or not result:
        return None  # its manual says there is no result; without it, there is nothing to keep
    answer = _answer(_from_antigravity(payload, result))
    if not answer:
        return None
    context = answer["hookSpecificOutput"]["additionalContext"]
    return {"overwriteResult": f"{result.rstrip()}\n\n{context}\n"}


def _from_antigravity(payload: Mapping[str, Any], result: str) -> dict[str, Any]:
    call = payload.get("toolCall") or {}
    args = call.get("args") or {}
    status = re.match(r"Command exited with code (\d+)", result)
    failed = bool(payload.get("error")) or bool(status and status[1] != "0")
    return {
        "hook_event_name": "PostToolUseFailure" if failed else "PostToolUse",
        "tool_name": "Bash" if call.get("name") == "run_command" else call.get("name"),
        "tool_input": {"command": args.get("CommandLine", "")},
        "tool_response": result.replace("\r\n", "\n"),
        "cwd": args.get("Cwd") or payload.get("cwd"),
        "lastUserInput": payload.get("lastUserInput"),
    }


_REPORT_OF_GET = re.compile(r"^(?:all \d+|\d+ of \d+) loaded just now, \d+ s, log ", re.M)
# What it says of each project, and what it shows of their manuals. Not what those that failed say
_LINE_OF_GET = re.compile(r"^(?:(?:cran|cpan|gem|pypi):\S+ | {2}\| ).*\n?", re.M)


def _answer(payload: Mapping[str, Any]) -> dict[str, Any] | None:
    event = str(payload.get("hook_event_name") or "PostToolUse")
    if event == "UserPromptSubmit":
        from .asked import answer as of_the_request

        said = of_the_request(str(payload.get("prompt") or ""))
        told = {"hookEventName": event, "additionalContext": said}
        return {"hookSpecificOutput": told} if said else None
    if payload.get("tool_name") not in SHELLS or payload.get("is_interrupt"):
        return None
    if event == "PreToolUse":
        if ELSEWHERE.search(_command(payload)):
            return None
        from .before import answer

        return answer(payload, host_distro_id())
    output = _output(payload)[-MAX_OUTPUT_READ:]
    if _REPORT_OF_GET.search(output):
        # "talks to redis-server, which was not installed" was read as an error. The answer said
        # how to install it, and luna and Haiku 5.5 did, though nobody had asked for it
        output = _LINE_OF_GET.sub("", output)
        payload = {**payload, "tool_response": output, "error": None}
    if not might_be_missing(output):
        return _of_the_silent(event, _command(payload), output)
    from .survey import wrong_versions

    names = names_missing(payload)
    # A build that went on did without the library
    wrong = wrong_versions(output) if _failed(payload, output) else []
    command = _command(payload)
    if (names or wrong) and only_read(command, output, _failed(payload, output)):
        return None
    if names and _only_reads(command) and (asked := _asked(payload)):
        context = _for_releases(names, asked)
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}
    here = not ELSEWHERE.search(command)
    if names and here and (manager := installing()):
        context = (
            f"pkgpls read this command's output: {_list(names)} {_is(names)} missing."
            f" {manager} is at work on this machine at this moment, so it may be on its way. Wait"
            " until it ends and run this command again before you install anything for it."
        )
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}
    more = _more(names, command, output, str(payload.get("cwd") or ".")) if names else []
    parts = [_context(names, command, more)] if names else []
    if not _only_reads(command) and not ELSEWHERE.search(command):
        parts.append(_python_modules(command, output, str(payload.get("cwd") or ".")))
    if names and here:
        from .offer import early, is_language, silent

        # First, for Haiku and luna did what they read first, and the offer came after it. And not
        # with the line that installs the languages: Sonnet 5.6 was told to install nothing before
        # `get`, and below that to install R and Ruby. It did, and went on by hand for 25 minutes
        # `which Rscript ruby; curl -I ...` says that curl is missing and nothing of the others. An
        # answer of curl alone was all that gpt-6.3-astra had, and it did the rest by hand
        quiet = [n for n in silent(command, output) if n not in names and not is_installed(n[4:])]
        if offer := early([*names, *quiet]):
            others = [name for name in names if not is_language(name)]
            languages = [name for name in [*names, *quiet] if is_language(name)]
            if others and _ONLY_TO_LOOK.issuperset(others):
                # Below "install nothing before" came how to install curl, in the two rounds of
                # sets 20 and 21 in which gpt-6.3-astra did all by hand
                parts[0] = f"{_list(others)} {_is(others)} not here either. `get` does without."
            else:
                parts[0] = _context(others, command, more) if others else _packages_of(languages)
            parts = [f"{_list(languages)} {_is(languages)} not on this machine. {offer}", *parts]
    context = _cut("\n".join([*filter(None, parts), *(item.advice for item in wrong)]))
    if not context:  # another error in the same output is no reason to say nothing of these
        return _of_the_silent(event, command, output)
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}


_ONLY_TO_LOOK = frozenset({"bin:curl", "bin:wget", "bin:file"})


def _packages_of(names: Sequence[str]) -> str:
    from .distro import find_distro
    from .survey import provider

    release = host_distro_id()
    packages = [p for n in names if release and (p := provider(n, find_distro(release)))]
    return f"For any other use, they are in {_list(packages)}." if packages else ""


def _of_the_silent(event: str, command: str, output: str) -> dict[str, Any] | None:
    from .offer import early, silent

    names = [] if ELSEWHERE.search(command) else silent(command, output)
    names = [name for name in names if not is_installed(name[4:])]
    if not names or not (offer := early(names)) or installing(lists=False):
        return None
    said = f"pkgpls: {_list(names)} {_is(names)} not on this machine. {offer}"
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": said}}


_MANAGERS = {"apt-get", "apt", "dpkg", "dnf", "dnf5", "yum", "zypper", "pacman", "apk"}
_IN_A_CONTAINER = re.compile(r"docker|containerd|libpod|kubepods|lxc")


def _gets_lists(process: Path) -> bool:
    """It gets the lists of packages, and installs nothing. gpt-6.3-astra ended its first look with
    `apt-get update`, in 2 rounds of 4: that was taken for an install, and it was told nothing."""
    words = (process / "cmdline").read_bytes().decode(errors="replace").split("\0")[1:]
    return next((word for word in words if word.isalpha()), "") in _READS


_READS = {"update", "makecache", "refresh", "ref", "search", "show", "list", "info", "policy"}


def installing(processes: Path = Path("/proc"), lists: bool = True) -> str:
    """The package manager that is at work now, or nothing. An agent looked for Rscript while its
    own apt-get still ran beside it, and was told to install what was being installed. With `lists`
    false, one that only gets or reads the lists of packages does not count."""
    for name in processes.glob("[0-9]*/comm"):
        with contextlib.suppress(OSError):
            program = name.read_text().strip()
            if program in _MANAGERS and (lists or not _gets_lists(name.parent)):
                group = (name.parent / "cgroup").read_text()
                if not _IN_A_CONTAINER.search(group):
                    return program
    return ""


def names_missing(payload: Mapping[str, Any]) -> list[str]:
    from .survey import errors_in, logged_errors

    output, command = _output(payload)[-MAX_OUTPUT_READ:], _command(payload)
    failed = _failed(payload, output)
    if not failed and _searches_source(command):
        return []
    names = list(dict.fromkeys(logged_errors(output) + errors_in(output, probes=failed)))
    if names:
        quoted = _quoted_in_sources(command, str(payload.get("cwd") or "."))
        names = [name for name in names if name not in quoted]
    if not ELSEWHERE.search(command):  # what is here was missing in a sandbox or another PATH
        names = [n for n in names if not (n.startswith("bin:") and is_installed(n[4:]))]
    return names


def _more(names: Sequence[str], command: str, output: str, cwd: str) -> list[str]:
    """What the program that failed would ask for next, if this release has a package with it."""
    release = host_distro_id()
    if ELSEWHERE.search(command) or not release:
        return []
    from .beyond import also_missing
    from .distro import find_distro, host_arch
    from .survey import provider

    distro = find_distro(release)
    found = also_missing(output, cwd, host_arch(), distro.libc, names)
    known = {*names, *(f"bin:{name}" for name in names)}
    return [name for name in found if name not in known and provider(name, distro)]


def _command(payload: Mapping[str, Any]) -> str:
    return str((payload.get("tool_input") or {}).get("command", ""))


def _failed(payload: Mapping[str, Any], output: str) -> bool:
    if payload.get("hook_event_name") == "PostToolUseFailure":
        return True
    # Gemini CLI and Qwen Code tell it in the text
    response = payload.get("tool_response")
    in_text = isinstance(response, Mapping) and "llmContent" in response
    return in_text and bool(re.search(r"^Exit Code: [1-9]", output, re.MULTILINE))


def _python_modules(command: str, output: str, cwd: str) -> str:
    """import ldap is python-ldap on PyPI and python3-ldap here."""
    if "ModuleNotFoundError" not in output:
        return ""
    from .pymodules import advice, in_virtualenv, known_as, modules_missing
    from .verify import OFFICIAL

    modules = modules_missing(output, cwd)
    release = host_distro_id() or ""
    virtual = in_virtualenv(command, output)
    packages = [package for module in modules if (package := known_as(module)[1])]
    here = release.startswith(("debian:", "ubuntu:")) and not virtual and packages
    checks = verify(list(dict.fromkeys(packages))) if here else []
    official = [check.package for check in checks if check.verdict == OFFICIAL]
    return advice(modules, release, official, virtual, "" if is_root() else "sudo ")


def _asked(payload: Mapping[str, Any]) -> list[str]:
    """The releases in the person's request, if they are not just the one of this machine."""
    from .request import releases_asked

    asked = releases_asked(payload)
    return [] if asked == [host_distro_id()] else asked


def _for_releases(names: Sequence[str], releases: Sequence[str]) -> str:
    """What was read is a log of another system, which the request names."""
    from .distro import find_distro
    from .survey import one_of_each, provider

    lines = [f"pkgpls read this log: {_list(names)} {_is(names)} missing."]
    for release in releases:
        distro = find_distro(release)
        here = one_of_each(names, distro)
        found = {name: package for name in here if (package := provider(name, distro))}
        if found:
            lines += [
                f"On {release}, which the request names, by its official index: "
                + "; ".join(f"{_plain(n)} is in {p}" for n, p in found.items())
                + ".",
                distro.install_command(found.values(), unattended=True),
            ]
        if absent := [name for name in here if name not in found]:
            lines.append(f"pkgpls knows no package of {release} with {_list(absent)}.")
    lines.append(
        "These are checked against that release's index: the pkgpls tools have nothing to add for"
        " these names. If the log has other errors, they are not in this answer."
    )
    return _cut("\n".join(lines))


def _programs(command: str) -> set[str]:
    parts = re.split(r"[;|&\n]+", _QUOTED.sub("_", command))
    # R=/some/dir; cd $R; grep ...: the assignments run nothing
    words = [[w for w in part.split() if not _ASSIGNMENT.match(w)] for part in parts]
    return {w[0].rpartition("/")[2] for w in words if w}


def _only_reads(command: str) -> bool:
    programs = _programs(re.sub(r"\d?>&?\d|\d?>\s*/dev/null", "", command))
    return bool(programs) and programs <= _READERS | {".", "source", "file", "stat", "pwd"}


def _searches_source(command: str) -> bool:
    """grep, rg and git show lines of files; a log is the one file whose errors are real."""
    programs = _programs(command)
    return bool(programs & _SEARCHES) and programs <= _READERS and not _LOG.search(command)


def _quoted_in_sources(command: str, cwd: str) -> set[str]:
    """What the source files the command names say is missing: it was read there, not hit."""
    from pathlib import Path

    from .survey import errors_in

    command = _expanded(command)
    folders = [Path(cwd)]
    folders += [folders[0] / folder for folder in re.findall(r"\bcd ([^\s;|&\"']+)", command)]
    quoted: set[str] = set()
    for name in list(dict.fromkeys(SOURCE.findall(command)))[:MAX_SOURCES]:
        for path in {folder / name for folder in folders}:
            with contextlib.suppress(OSError, ValueError):
                if path.is_file():  # not a FIFO, which would block
                    with path.open(encoding="utf-8", errors="replace") as source:
                        quoted.update(errors_in(source.read(MAX_SOURCE_READ), probes=True))
    return quoted


def _expanded(command: str) -> str:
    """The command with the variables it sets itself: R=/some/dir; cd $R; cat test.py"""
    values = dict(re.findall(r"(?:^|[\s;&])(\w{1,64})=([\w./~+-]{1,1000})(?=[\s;&]|$)", command))
    return re.sub(
        r"\$(?:\{(\w{1,64})\}|(\w{1,64}))",
        lambda match: values.get(match[1] or match[2], match[0]),
        command,
    )


def _output(payload: Mapping[str, Any]) -> str:
    response = payload.get("tool_response")
    if isinstance(response, Mapping):
        said = response.get("llmContent")  # Gemini CLI and Qwen Code: text, or parts with text
        parts = said if isinstance(said, list) else [said]
        parts = [part.get("text") if isinstance(part, Mapping) else part for part in parts]
        parts += [response.get("stdout"), response.get("stderr")]
        return "\n".join(part for part in parts if isinstance(part, str))
    error = payload.get("error")
    for value in (response, error):
        if isinstance(value, str):
            return value
    return ""


def _context(names: Sequence[str], command: str, more: Sequence[str] = ()) -> str:
    lead = f"pkgpls read this command's output: {_list(names)} {_is(names)} missing."
    if more:
        lead += (
            f" It stopped there, but what it was running also asks for {_list(more)}, not on this"
            " machine either: the install command below has those too."
        )
        names = [*names, *more]
    release = host_distro_id()
    if ELSEWHERE.search(command) or not release:
        where = (
            "This ran in a container or on another machine"
            if release
            else ("pkgpls does not know this machine's release")
        )
        return _cut(
            f"{lead} {where}: call the pkgpls find_package tool (or `pkgpls find`) with the"
            " error and the distro of the system it ran on, such as debian:13, to get the"
            " package and its install command for that system."
        )
    from .distro import find_distro
    from .modules import VIRTUALENV, needs_system_python
    from .survey import (
        instead,
        is_symbol_version,
        one_of_each,
        pip_packages,
        provider,
        version_advice,
    )

    distro = find_distro(release)
    names = one_of_each(names, distro)
    versions = [name for name in names if is_symbol_version(name)]
    names = [name for name in names if name not in versions]
    system_python = any(needs_system_python(name) for name in names)
    found = {name: package for name in names if (package := provider(name, distro))}
    pip = {name: choices for name in names if name not in found and (choices := pip_packages(name))}
    absent = [name for name in names if name not in found and name not in pip]
    renamed = [name for name in absent if name.startswith("package:") or ".so." in name]
    others = {name: other for name in renamed if (other := instead(name, distro))}
    if not found and not pip and not versions and not others:
        return ""
    lines = [lead]
    lines += [f"{name} is missing on {distro.id}. {version_advice(name)}" for name in versions]
    lines += [
        f"No package of {distro.id} has what {_plain(name)} has. {distro.id} has {other.library}"
        f" ({other.package}) instead: a program built for the old one does not run with it, and"
        " a build from source may. Code that opens it by name may work with the new name."
        for name, other in others.items()
    ]
    if found:
        lines.append(
            f"On {distro.id}: "
            + "; ".join(f"{_plain(n)} is in {p}" for n, p in found.items())
            + "."
        )
        lines += _verdict(distro.install_command(found.values(), unattended=True), found.values())
    if found and system_python:
        lines.append(VIRTUALENV)
    for name, choices in pip.items():
        lines.append(f"{name} comes from pip: {' or '.join(choices)}.")
    return _cut("\n".join(lines))


def _verdict(command: str, packages: Any) -> list[str]:
    from .verify import OFFICIAL

    names = sorted({package.partition("@")[0] for package in packages})
    checks = verify(names)
    lines = ["Where the package manager would take them from:"]
    lines += [f"- {_describe(check)}" for check in checks]
    if all(check.verdict == OFFICIAL for check in checks):
        lines += [
            "They come from the distribution's own signed repositories. Install them with:",
            _as_root(command),
            "and then run the command that failed again.",
            "This is checked already: the pkgpls tools have nothing to add for these names.",
            "It names what the output says and what pkgpls could read. A program stops at the first"
            " thing it lacks, so before you give a final install command without running it, look"
            " at the file for what else it uses.",
        ]
        if not is_root():
            lines.append(
                "If sudo asks for a password, which you cannot type, show the user this install"
                " line, ask them to run it in a terminal, and run the failing command again once"
                " they have."
            )
    else:
        lines.append(
            "Do not install these without asking the user: show them where each package"
            " would come from, and ask the user whether to install it."
        )
    return lines


def _describe(check: Check) -> str:
    parts = [check.package, check.verdict]
    if check.version:
        parts.append(check.version)
    if check.source:
        parts.append(f"from {check.source}")
    text = " ".join(parts)
    return f"{text} ({check.detail})" if check.detail else text


def _as_root(command: str) -> str:
    if is_root():
        return command
    return " && ".join(f"sudo {step}" for step in command.split(" && "))


def _list(names: Sequence[str]) -> str:
    return ", ".join(map(_plain, names[:20])) + (
        f" and {len(names) - 20} more" if len(names) > 20 else ""
    )


def _plain(name: str) -> str:
    from .modules import in_words, is_module

    if is_module(name):
        return in_words(name)
    return name.removeprefix("package:").removeprefix("bin:")


def _is(names: Sequence[str]) -> str:
    return "is" if len(names) == 1 else "are"


def _cut(text: str) -> str:
    return text if len(text) <= MAX_CONTEXT else text[: MAX_CONTEXT - 3] + "..."
