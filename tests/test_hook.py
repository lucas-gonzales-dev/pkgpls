"""`pkgpls hook`: Claude Code hands it each shell result; it speaks up when a package is missing."""

import io
import json
import subprocess
from pathlib import Path

import pytest
from elfbuilder import write_elf
from mapbuilder import write_map

from pkgpls import cli, distro, hook
from pkgpls.verify import Check

INSTALLING = hook.installing

FUSE_ERROR = (
    "Exit code 127\n./MyApp.AppImage: error while loading shared libraries: libfuse.so.2:"
    " cannot open shared object file: No such file or directory"
)


@pytest.fixture(autouse=True)
def fake_system(tmp_path_factory, monkeypatch):
    data = tmp_path_factory.mktemp("data")
    write_map(data / "ubuntu-24.04.txt.gz", {"libfuse.so.2": "libfuse2t64", "libGL.so.1": "libgl1"})
    monkeypatch.setattr(distro, "DATA", data)
    monkeypatch.setattr(hook, "host_distro_id", lambda: "ubuntu:24.04")
    monkeypatch.setattr(hook, "is_root", lambda: False)
    monkeypatch.setattr(hook, "installing", lambda **_: "")
    monkeypatch.setattr(hook, "is_installed", lambda name: False)
    monkeypatch.setattr(hook, "only_read", lambda command, output, failed: False)
    checked = []

    def fake_verify(packages):
        checked.append(list(packages))
        return [
            Check(
                p,
                "official",
                "2.9.9-8.1build1",
                "http://archive.ubuntu.com/ubuntu noble/universe",
                "Ubuntu archive, signatures checked by apt",
            )
            for p in packages
        ]

    monkeypatch.setattr(hook, "verify", fake_verify)
    return checked


def call(payload, capsys):
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    code = hook.main(io.StringIO(stdin))
    out = capsys.readouterr().out
    return code, (json.loads(out) if out else None)


def failure(error, command="./MyApp.AppImage"):
    return {
        "hook_event_name": "PostToolUseFailure",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "error": error,
    }


def test_a_failed_command_gets_the_package_checked_and_the_command(capsys):
    code, out = call(failure(FUSE_ERROR), capsys)
    assert code == 0
    assert out["hookSpecificOutput"]["hookEventName"] == "PostToolUseFailure"
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "libfuse.so.2" in context and "libfuse2t64" in context
    assert "official" in context and "http://archive.ubuntu.com/ubuntu noble/universe" in context
    assert "sudo apt-get install -y --no-remove --no-install-recommends libfuse2t64" in context
    assert "run the command that failed again" in context
    assert "password" in context  # sudo may ask for one, which the agent cannot type


def test_output_piped_through_tail_still_counts(capsys):
    """`cmd 2>&1 | tail` exits 0, so the error arrives with PostToolUse."""
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "python app.py 2>&1 | tail -5"},
        "tool_response": {
            "stdout": "OSError: libGL.so.1: cannot open shared object file",
            "stderr": "",
        },
    }
    _, out = call(payload, capsys)
    assert "libgl1" in out["hookSpecificOutput"]["additionalContext"]
    assert out["hookSpecificOutput"]["hookEventName"] == "PostToolUse"


def test_root_needs_no_sudo(monkeypatch, capsys):
    monkeypatch.setattr(hook, "is_root", lambda: True)
    context = call(failure(FUSE_ERROR), capsys)[1]["hookSpecificOutput"]["additionalContext"]
    assert "\napt-get install -y" in context and "sudo" not in context
    assert "password" not in context


def test_a_package_not_from_the_distribution_is_not_to_be_installed_unasked(monkeypatch, capsys):
    monkeypatch.setattr(
        hook,
        "verify",
        lambda packages: [
            Check(p, "third-party", "1", "https://ppa.example/x", "LP-PPA-x") for p in packages
        ],
    )
    context = call(failure(FUSE_ERROR), capsys)[1]["hookSpecificOutput"]["additionalContext"]
    assert "third-party" in context
    assert "Do not install" in context and "ask the user" in context
    assert "sudo apt-get install" not in context


@pytest.mark.parametrize(
    "payload",
    [
        failure("Exit code 1\nAssertionError: 2 != 3"),
        failure("Exit code 1\nfatal error: myproject/config.h: No such file or directory"),
        {**failure(FUSE_ERROR), "tool_name": "Edit"},
        {**failure(FUSE_ERROR), "is_interrupt": True},
        "not json",
        "[1, 2]",
        "",
        {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_response": 7},
        # Names in output that is not an error: a listing, a log of probes that were fine.
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "ls /usr/lib"},
            "tool_response": {"stdout": "libGL.so.1\nlibfuse.so.2\n", "stderr": ""},
        },
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "./configure"},
            "tool_response": {"stdout": "checking for fuse.h... no\nconfigure: done", "stderr": ""},
        },
    ],
)
def test_stays_quiet_otherwise(payload, capsys, fake_system):
    assert call(payload, capsys) == (0, None)
    assert fake_system == []


@pytest.mark.parametrize(
    "runner", ["docker run --rm app", "bwrap --bind root / --", "sudo chroot /mnt", "unshare -r"]
)
def test_in_a_container_it_does_not_answer_for_this_machine(runner, capsys, fake_system):
    _, out = call(failure(FUSE_ERROR, command=f"{runner} ./MyApp.AppImage"), capsys)
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "libfuse.so.2" in context and "find_package" in context
    assert "sudo" not in context
    assert fake_system == []


def test_an_unsupported_machine_is_sent_to_find_package(monkeypatch, capsys, fake_system):
    monkeypatch.setattr(hook, "host_distro_id", lambda: None)
    context = call(failure(FUSE_ERROR), capsys)[1]["hookSpecificOutput"]["additionalContext"]
    assert "find_package" in context and "sudo" not in context


def test_never_fails_the_agent(monkeypatch, capsys):
    def broken(_):
        raise RuntimeError("boom")

    monkeypatch.setattr(hook, "verify", broken)
    assert call(failure(FUSE_ERROR), capsys)[0] == 0


def test_context_stays_under_claude_codes_limit(capsys):
    log = "\n".join(
        f"error while loading shared libraries: libfuse.so.{i}: cannot open" for i in range(4000)
    )
    _, out = call(failure(FUSE_ERROR + "\n" + log), capsys)
    assert len(out["hookSpecificOutput"]["additionalContext"]) <= hook.MAX_CONTEXT


def test_cli_runs_the_hook(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(failure(FUSE_ERROR))))
    assert cli.main(["hook"]) == 0
    assert "libfuse2t64" in capsys.readouterr().out


def test_every_error_the_reader_knows_passes_the_quick_look():
    """The hook looks for these words before it loads anything, so none may be missed."""
    from pkgpls import survey

    for pattern, _ in survey._ERRORS:
        assert any(sign in pattern.pattern.replace("\\", "") for sign in hook.SIGNS), pattern


def test_quick_look_skips_ordinary_output():
    assert not hook.might_be_missing("total 8\n-rw-r--r-- 1 lucas lucas 12 README.md\n")
    assert hook.might_be_missing(FUSE_ERROR)


def test_a_failed_gem_gets_what_its_mkmf_log_lacks(capsys, tmp_path, monkeypatch):
    write_map(distro.DATA / "ubuntu-24.04.txt.gz", {"pc:libzstd": "libzstd-dev"})
    log = tmp_path / "mkmf.log"
    log.write_text("checking for -lgit2\n/usr/bin/ld: cannot find -lzstd: No such file\n")
    error = (
        "ERROR: Failed to build gem native extension.\nchecking for -lgit2... *** extconf.rb "
        f"failed ***\nplease check the mkmf.log which can be found here:\n\n  {log}\n"
    )
    context = call(failure(error, "gem install rugged"), capsys)[1]["hookSpecificOutput"]
    assert "libzstd-dev" in context["additionalContext"]


def test_quick_look_sees_errors_in_other_languages():
    assert hook.might_be_missing("bash: linha 1: protoc: comando não encontrado\n")
    assert hook.might_be_missing("error fatal: zlib.h: No existe el archivo o el directorio\n")


def test_a_symbol_version_is_explained_not_installed(capsys, fake_system):
    write_map(
        distro.DATA / "ubuntu-24.04.txt.gz", {"libGL.so.1": "libgl1"}, "GLIBC=2.39 GLIBCXX=3.4.33"
    )
    error = "./app: /lib/x86_64-linux-gnu/libstdc++.so.6: version `CXXABI_1.3.17' not found"
    _, out = call(failure(error, "./app"), capsys)
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "CXXABI_1.3.17" in context and "libstdc++ comes with the release" in context
    assert "apt-get" not in context and fake_system == []


WRONG = "Package 'glib-2.0' has version '2.84.4', required version is '>= 2.990'"


@pytest.mark.parametrize("command", ["./configure", "docker run app ./configure"])
def test_a_wrong_version_is_explained_not_installed(command, capsys, fake_system):
    _, out = call(failure(WRONG, command), capsys)
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "glib-2.0" in context and "2.84.4" in context and ">= 2.990" in context
    assert "apt-get" not in context and "missing" not in context and fake_system == []


def test_a_command_that_worked_despite_a_wrong_version_is_left_alone(capsys):
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "cmake -B build"},
        "tool_response": {"stdout": WRONG, "stderr": ""},
    }
    assert call(payload, capsys) == (0, None)


def test_quick_look_sees_every_wrong_version():
    from test_survey import WRONG_VERSION

    assert all(hook.might_be_missing(text) for text, _ in WRONG_VERSION)


GL_ERROR = "OSError: libGL.so.1: cannot open shared object file"


def success(command, stdout, **more):
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "tool_response": {"stdout": stdout, "stderr": ""},
        **more,
    }


@pytest.mark.parametrize(
    "command",
    [
        "cat app.py",
        "cd sub && sed -n 1,9p app.py; python3 x",
        "head {root}/sub/app.py",
        "R={root}/sub; cd $R; cat app.py",
        "R={root}; cat ${{R}}/sub/app.py",
    ],
)
def test_an_error_written_in_a_source_file_was_read_not_hit(tmp_path, capsys, command):
    """A session that read this project's own source was told to install libgl1."""
    (tmp_path / "sub").mkdir()
    for folder in (tmp_path, tmp_path / "sub"):
        (folder / "app.py").write_text(f"# {GL_ERROR}\n")
    payload = success(command.format(root=tmp_path), f"# {GL_ERROR}", cwd=str(tmp_path))
    assert call(payload, capsys) == (0, None)


def test_an_error_that_a_program_hit_still_counts_when_its_source_is_named(tmp_path, capsys):
    (tmp_path / "app.py").write_text("import cv2\n")
    _, out = call(success("python3 app.py | tail", GL_ERROR, cwd=str(tmp_path)), capsys)
    assert "libgl1" in out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize(
    "command",
    [
        "grep -rn 'cannot open|x' src | head",
        "git diff",
        "cd a && git log -p | head -50",
        "rg libGL",
    ],
)
def test_searching_the_source_is_not_an_error(command, capsys):
    assert call(success(command, GL_ERROR), capsys) == (0, None)


@pytest.mark.parametrize("command", ["cat build.log", "grep -n error build.log", "tail -5 out.txt"])
def test_reading_a_log_still_counts(command, capsys):
    assert call(success(command, GL_ERROR), capsys)[1]


def test_a_program_that_is_here_is_not_missing(monkeypatch, capsys):
    """It was missing somewhere else: in a sandbox, a chroot or another PATH."""
    monkeypatch.setattr(hook, "is_installed", lambda name: name == "gcc")
    assert call(failure("bash: line 1: gcc: command not found"), capsys) == (0, None)


def test_a_fifo_named_like_source_does_not_hang_the_hook(tmp_path, capsys):
    import os

    os.mkfifo(tmp_path / "app.py")
    assert call(success("cat app.py", GL_ERROR, cwd=str(tmp_path)), capsys)[1]


# The same hook under other agents, in the shapes their documentation and source give.
OTHER_AGENTS = {
    "codex": success("python3 app.py", "") | {"tool_response": GL_ERROR},
    "gemini": {
        "hook_event_name": "AfterTool",
        "tool_name": "run_shell_command",
        "tool_input": {"command": "python3 app.py"},
        "tool_response": {"llmContent": f"Output: {GL_ERROR}\nExit Code: 1", "returnDisplay": ""},
    },
    "qwen": {
        "hook_event_name": "PostToolUse",
        "tool_name": "run_shell_command",
        "tool_input": {"command": "python3 app.py"},
        "tool_response": {"llmContent": [{"text": GL_ERROR}], "returnDisplay": ""},
    },
}


@pytest.mark.parametrize("agent", OTHER_AGENTS)
def test_other_agents_get_the_same_answer(agent, capsys):
    payload = OTHER_AGENTS[agent]
    out = call(payload, capsys)[1]["hookSpecificOutput"]
    assert out["hookEventName"] == payload["hook_event_name"]
    assert (
        "sudo apt-get install" in out["additionalContext"] and "libgl1" in out["additionalContext"]
    )


def test_a_configure_that_failed_under_gemini_counts_its_probes(capsys):
    probe = "checking for fuse.h... no\nconfigure: error: stop"
    for code, expected in ((1, True), (0, False)):
        payload = json.loads(json.dumps(OTHER_AGENTS["gemini"]))
        text = f"Output: {probe}\n" + (f"Exit Code: {code}" if code else "")
        payload["tool_response"]["llmContent"] = text.replace("fuse.h", "GL-config")
        names = hook.names_missing(payload)
        assert bool(names) is expected


def test_a_renamed_package_gets_its_name_here(capsys):
    write_map(distro.DATA / "ubuntu-24.04.txt.gz", {"libasound.so.2": "libasound2t64"})
    write_map(distro.DATA / "ubuntu-22.04.txt.gz", {"libasound.so.2": "libasound2"})
    _, out = call(failure("E: Unable to locate package libasound2"), capsys)
    said = out["hookSpecificOutput"]["additionalContext"]
    assert "package:" not in said
    assert "libasound2 is in libasound2t64" in said


def test_a_package_with_only_a_newer_version_here_says_so(capsys):
    write_map(distro.DATA / "ubuntu-24.04.txt.gz", {"libtiff.so.6": "libtiff6"})
    write_map(distro.DATA / "ubuntu-22.04.txt.gz", {"libtiff.so.5": "libtiff5"})
    _, out = call(failure("E: Unable to locate package libtiff5"), capsys)
    said = out["hookSpecificOutput"]["additionalContext"]
    assert "ubuntu:24.04 has libtiff.so.6 (libtiff6) instead" in said
    assert "apt-get install" not in said


def test_the_gate_can_silence_it(monkeypatch, capsys):
    asked = []

    def gate(command, output, failed):
        asked.append((command, failed))
        return True

    monkeypatch.setattr(hook, "only_read", gate)
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "./MyApp.AppImage"},
        "tool_response": {"stdout": FUSE_ERROR},
    }
    hook.main(io.StringIO(json.dumps(payload)))
    assert capsys.readouterr().out == ""
    assert asked == [("./MyApp.AppImage", False)]


def test_the_gate_is_not_asked_about_output_with_nothing_missing(monkeypatch, capsys):
    monkeypatch.setattr(hook, "only_read", lambda *_: pytest.fail("asked"))
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "ls"},
        "tool_response": {"stdout": "a.txt  b.txt"},
    }
    hook.main(io.StringIO(json.dumps(payload)))
    assert capsys.readouterr().out == ""


def test_a_file_turns_the_hook_off(capsys, tmp_path, monkeypatch):
    error = failure(FUSE_ERROR)
    monkeypatch.setattr(hook, "OFF", tmp_path / "hook-off")
    assert call(error, capsys)[1]
    (tmp_path / "hook-off").touch()
    assert call(error, capsys) == (0, None)


# A program stops at the first thing that is missing. gpt-6-luna, in Codex, then answered with one
# package of the three that the program needed.
@pytest.fixture
def three_libraries(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    named = {"libaa.so.1": "aa1", "libbb.so.2": "bb2t64", "libcc.so.3": "cc3"}
    headers = {"aa.h": "aa-dev", "bb/bb.h": "bb-dev", "cc.h": "cc-dev"}
    write_map(data / "ubuntu-24.04.txt.gz", named | headers)
    monkeypatch.setattr(distro, "DATA", data)
    project = tmp_path / "project"
    project.mkdir()
    return project


def context_of(output, folder, capsys, command="run it"):
    _, out = call(success(command, output, cwd=str(folder)), capsys)
    return out["hookSpecificOutput"]["additionalContext"] if out else ""


NOT_OPENED = "OSError: libaa.so.1: cannot open shared object file: No such file or directory"


def traceback(path):
    return f'Traceback (most recent call last):\n  File "{path}", line 2, in <module>\n{NOT_OPENED}'


def test_all_that_a_python_program_opens_is_answered_at_once(three_libraries, capsys):
    app = three_libraries / "app.py"
    app.write_text('import ctypes\na = ctypes.CDLL("libaa.so.1")\nb = ctypes.CDLL("libbb.so.2")\n')
    context = context_of(traceback(app), three_libraries, capsys)
    assert "libbb.so.2, not on this machine either" in context
    assert "--no-install-recommends aa1 bb2t64\n" in context and "cc3" not in context


def test_what_a_project_from_pip_opens_is_not_added(three_libraries, capsys):
    folder = three_libraries / "site-packages" / "x"
    folder.mkdir(parents=True)
    (folder / "app.py").write_text('ctypes.CDLL("libbb.so.2")')
    context = context_of(traceback(folder / "app.py"), three_libraries, capsys)
    assert "aa1" in context and "bb2t64" not in context


def test_all_that_a_program_is_linked_with_is_answered_at_once(three_libraries, capsys):
    write_elf(three_libraries / "app", ["libaa.so.1", "libcc.so.3", "libunknown.so.9"])
    error = "./app: error while loading shared libraries: libaa.so.1: cannot open shared object"
    context = context_of(f"{error} file: No such file or directory", three_libraries, capsys)
    assert "--no-install-recommends aa1 cc3\n" in context and "unknown" not in context


def test_the_headers_that_a_source_always_reads_are_answered_at_once(three_libraries, capsys):
    (three_libraries / "main.c").write_text(
        "#include <aa.h>\n#include <bb/bb.h>\n#ifdef WITH_CC\n#include <cc.h>\n#endif\n"
        '#include <stdio.h>\n#include "cc.h"\n'
    )
    error = "main.c:1:10: fatal error: aa.h: No such file or directory\ncompilation terminated."
    context = context_of(error, three_libraries, capsys, "make")
    assert "--no-install-recommends aa-dev bb-dev\n" in context and "cc-dev" not in context


def test_a_header_that_is_there_is_not_missing(three_libraries, monkeypatch, capsys):
    from pkgpls import beyond

    (three_libraries / "usr" / "sub").mkdir(parents=True)
    (three_libraries / "usr" / "sub" / "cc.h").touch()
    monkeypatch.setattr(beyond, "HEADERS", (three_libraries / "usr",))
    (three_libraries / "m.h").write_text(
        "#ifndef M_H\n#include <aa.h>\n#include <bb/bb.h>\n#include <cc.h>\n#endif\n"
    )
    error = "In file included from x.c:1:\nm.h:2:10: fatal error: aa.h: No such file or directory"
    context = context_of(error, three_libraries, capsys, "make")
    assert "aa-dev bb-dev\n" in context and "cc-dev" not in context


@pytest.mark.parametrize("command", ["docker run x python3 app.py", "ssh host python3 app.py"])
def test_files_here_say_nothing_of_another_system(command, three_libraries, capsys):
    app = three_libraries / "app.py"
    app.write_text('import ctypes\nb = ctypes.CDLL("libbb.so.2")\n')
    assert "libbb" not in context_of(traceback(app), three_libraries, capsys, command)


def test_a_fifo_that_an_error_names_does_not_hang_the_hook(three_libraries, capsys):
    import os

    os.mkfifo(three_libraries / "app.py")
    assert "aa1" in context_of(traceback(three_libraries / "app.py"), three_libraries, capsys)


def test_without_make_the_project_itself_is_read(three_libraries, tmp_path, capsys):
    data = tmp_path / "data"
    named = {"-lbb": "bb-dev", "aa.h": "aa-dev", "-lcc": "cc-dev"}
    write_map(data / "ubuntu-24.04.txt.gz", named)
    (data / "programs").mkdir()
    programs = {"bin:make": "make", "bin:gcc": "gcc"}
    write_map(data / "programs" / "ubuntu-24.04.txt.gz", programs)
    (three_libraries / "Makefile").write_text(
        "app: main.c\n\tgcc -o app main.c -lbb # -lcc\nifdef WITH_CC\nLIBS += -lcc\nendif\n"
    )
    (three_libraries / "main.c").write_text("#include <aa.h>\n")
    error = "/bin/bash: line 1: make: command not found\n"
    context = context_of(error, three_libraries, capsys, "make")
    line = next(x for x in context.splitlines() if x.startswith("sudo apt-get"))
    assert {"make", "aa-dev", "bb-dev"} <= set(line.split()) and "cc-dev" not in line
    assert "stops at the first" in context


def test_a_library_with_a_new_name_is_said_with_it(three_libraries, tmp_path, capsys):
    """libaio.so.1 is libaio.so.1t64 on Ubuntu 24.04, and no package has the old name."""
    write_map(tmp_path / "data" / "ubuntu-24.04.txt.gz", {"libaio.so.1t64": "libaio1t64"})
    error = "OSError: libaio.so.1: cannot open shared object file: No such file or directory"
    context = context_of(error, three_libraries, capsys)
    assert "has libaio.so.1t64 (libaio1t64) instead" in context
    assert "apt-get install" not in context


def antigravity(result, name="run_command", **more):
    """What Antigravity's agy 1.6.4 hands a PostToolUse hook, captured from a real run."""
    return {
        "hookEventName": "PostToolUse",
        "cwd": "/work",
        "error": "",
        "result": result,
        "stepIdx": 2,
        "toolCall": {"args": {"CommandLine": "./MyApp.AppImage"}, "id": "call_1", "name": name},
        **more,
    }


AGY_FAILURE = "Command exited with code 127.\n\nCommand output:\r\n" + FUSE_ERROR + "\r\n"


def test_antigravity_gets_its_result_back_with_the_answer_after_it(capsys):
    code, out = call(antigravity(AGY_FAILURE), capsys)
    assert code == 0
    assert list(out) == ["overwriteResult"]  # it refuses any other key
    assert out["overwriteResult"].startswith(AGY_FAILURE.rstrip())
    assert "libfuse2t64" in out["overwriteResult"]


@pytest.mark.parametrize(
    "payload",
    [
        antigravity("Command exited with code 0.\n\nCommand output:\r\nall good\r\n"),
        antigravity(AGY_FAILURE, name="view_file"),
        antigravity(None),
        antigravity(""),
        antigravity(AGY_FAILURE, hookEventName="PreToolUse"),
        antigravity(AGY_FAILURE, toolCall=None),
    ],
)
def test_antigravity_keeps_its_result_when_there_is_nothing_to_add(payload, capsys):
    assert call(payload, capsys) == (0, None)


def test_antigravitys_hooks_file_always_answers_with_json(tmp_path):
    """Its hooks must print JSON even with nothing to say, or when pkgpls is not installed."""
    hooks = json.loads((Path(__file__).parents[1] / "hooks.json").read_text())
    (group,) = hooks["pkgpls"]["PostToolUse"]
    assert group["matcher"] == "run_command"
    command = group["hooks"][0]["command"]
    folder = tmp_path / "bin"
    folder.mkdir()
    for body, expected in ((None, {}), ("cat >/dev/null", {}), ("cat", {"a": "x\n\\y"})):
        if body:
            (folder / "pkgpls-hook").write_text(f"#!/bin/sh\n{body}\n")
            (folder / "pkgpls-hook").chmod(0o755)
        ran = subprocess.run(
            ["sh", "-c", command],
            input=json.dumps({"a": "x\n\\y"}),
            env={"PATH": f"{folder}:/usr/bin:/bin", "HOME": str(tmp_path)},
            capture_output=True,
            text=True,
            check=True,
        )
        assert json.loads(ran.stdout) == expected


@pytest.fixture
def programs(three_libraries, monkeypatch):
    from pkgpls import beyond

    names = {"pc:aa": "aa-dev", "aa.h": "aa-dev", "cc.h": "cc-dev"}
    programs = {"aa": "aa-bin", "bb": "bb-bin", "cc3": "cc3-bin", "gcc": "gcc"}
    programs = {f"bin:{name}": package for name, package in programs.items()}
    programs["bin:pkg-config"] = "pkgconf"
    modules = {"perl:Aa::B": "libaa-b-perl", "perl:Cc": "libcc-perl"}
    modules |= {"typelib:Aa-1.0": "gir-aa", "typelib:Bb-2": "gir-bb"}
    for folder, found in (("", names), ("programs", programs), ("modules", modules)):
        (distro.DATA / folder).mkdir(exist_ok=True)
        write_map(distro.DATA / folder / "ubuntu-24.04.txt.gz", found)
    monkeypatch.setattr(beyond, "which", lambda name: None)
    return three_libraries


@pytest.mark.parametrize(
    "said", ["run.sh: 3: aa: not found", "run.sh: line 3: aa: command not found"]
)
def test_all_that_a_shell_script_always_runs_is_answered_at_once(said, programs, capsys):
    (programs / "run.sh").write_text(
        "#!/bin/sh\nset -e\naa --version\nX=1 bb 'cc3 x' | cat  # cc3\n"
        "if true; then\n  cc3 only here\nfi\n"
    )
    context = context_of(said, programs, capsys, "sh run.sh")
    assert "--no-install-recommends aa-bin bb-bin\n" in context and "cc3-bin" not in context


def test_what_a_script_looks_for_itself_or_only_writes_is_not_added(programs, capsys):
    (programs / "run.sh").write_text(
        "aa\ncommand -v bb >/dev/null && bb\ncat <<EOF\ncc3 text\nEOF\nf() {\n  cc3\n}\n"
    )
    context = context_of("run.sh: 1: aa: not found", programs, capsys, "sh run.sh")
    assert "aa-bin\n" in context and "bb-bin" not in context and "cc3-bin" not in context


def test_a_script_that_builds_is_read_with_its_modules_and_sources(programs, capsys):
    (programs / "build.sh").write_text("flags=$(pkg-config --libs aa)\ngcc main.c $flags -o app\n")
    (programs / "main.c").write_text("#include <cc.h>\n")
    context = context_of("build.sh: 1: pkg-config: not found", programs, capsys, "sh build.sh")
    line = next(line for line in context.splitlines() if "apt-get install" in line)
    assert line.endswith("aa-dev cc-dev gcc libc6-dev pkgconf")


def test_all_that_a_perl_script_uses_is_answered_at_once(programs, capsys):
    script = programs / "r.pl"
    script.write_text("use strict;\nuse Aa::B;\nuse Cc 1.2;\nuse Here;\n__END__\nuse Dd;\n")
    (programs / "Here.pm").touch()
    error = (
        "Can't locate Aa/B.pm in @INC (you may need to install the Aa::B module) (@INC entries"
        f" checked: {programs}) at {script} line 2.\n"
        f"BEGIN failed--compilation aborted at {script} line 2."
    )
    context = context_of(error, programs, capsys, "perl r.pl")
    assert "--no-install-recommends libaa-b-perl libcc-perl\n" in context


def test_all_the_typelibs_a_program_asks_for_are_answered_at_once(programs, capsys):
    app = programs / "app.py"
    app.write_text('import gi\ngi.require_version("Aa", "1.0")\ngi.require_version("Bb", "2")\n')
    error = f'Traceback (most recent call last):\n  File "{app}", line 2, in <module>\n'
    context = context_of(error + "ValueError: Namespace Aa not available", programs, capsys)
    assert "--no-install-recommends gir-aa gir-bb\n" in context


def test_the_answer_says_that_it_is_checked_and_may_not_be_all(capsys):
    _, out = call(failure(FUSE_ERROR), capsys)
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "checked already" in context and "stops at the first" in context


def test_what_is_being_installed_is_waited_for(monkeypatch, capsys):
    monkeypatch.setattr(hook, "installing", lambda **_: "apt-get")
    context = call(failure(FUSE_ERROR), capsys)[1]["hookSpecificOutput"]["additionalContext"]
    assert "libfuse.so.2" in context and "Wait until it ends" in context
    assert "install -y" not in context


def test_a_package_manager_at_work_is_seen_and_not_that_of_a_container(tmp_path):
    for number, program, group in (
        ("12", "bash", "0::/user.slice"),
        ("13", "apt-get", "0::/system.slice/docker-1.scope"),
    ):
        (tmp_path / number).mkdir()
        (tmp_path / number / "comm").write_text(f"{program}\n")
        (tmp_path / number / "cgroup").write_text(f"{group}\n")
    assert INSTALLING(tmp_path) == ""
    (tmp_path / "13/cgroup").write_text("0::/user.slice\n")
    assert INSTALLING(tmp_path) == "apt-get"


def test_apt_get_update_is_no_install(tmp_path):
    # gpt-6.3-astra ended its first look with it, and was then told nothing of `get`
    (tmp_path / "13").mkdir()
    (tmp_path / "13/comm").write_text("apt-get\n")
    (tmp_path / "13/cgroup").write_text("0::/user.slice\n")
    for words, seen in (
        ("-qq update", ""),
        ("-o A=b update", ""),
        ("-y install r-base", "apt-get"),
    ):
        line = "\0".join(["apt-get", *words.split(), ""])
        (tmp_path / "13/cmdline").write_text(line)
        assert INSTALLING(tmp_path, lists=False) == seen
        assert INSTALLING(tmp_path) == "apt-get"


# Of the run of gpt-6-luna in set 13: with any of the last three lines left out it was read rightly
_REPORT = "\n".join(
    (
        "cpan:Redis::Fast        loads, 0.37, debian:13, ready; not tried",
        "all 6 loaded just now, 92 s, log /tmp/pkgpls-get-nr64c56u.log",
        "  | spec <- matern.spec(wave=spate.init(n=n,T=1)$wave,n=n,rho0=0.05,sigma2=1,norm=TRUE)",
        "cpan:Redis::Fast talks to redis-server, which nobody asked for and was not installed for"
        " it. If it is to be tried with one, in a single command: apt-get install -y"
        " --no-install-recommends redis-server; redis-server --port 6390 --save '' --daemonize yes;"
        " YOUR TEST at 127.0.0.1:6390; redis-cli -p 6390 shutdown nosave",
        "installed: g++ gcc gfortran libblas-dev libfftw3-dev libgsl-dev liblapack-dev make pkgconf"
        " r-base-core r-cran-lattice r-cran-matrix r-cran-mvtnorm r-cran-truncnorm cpanminus"
        " libextutils-depends-perl libredis-fast-perl libxml2-dev patch perl-modules-5.40"
        " r-cran-rserve ruby ruby-dev ruby-pkg-config ruby-rubygems",
        "",
    )
)


def _after_get(after=""):
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "pkgpls get cpan:Redis::Fast"},
        "tool_response": {"stdout": _REPORT + after, "stderr": ""},
    }


def _knows_redis():
    names = {"libGL.so.1": "libgl1", "bin:redis-server": "redis-server"}
    write_map(distro.DATA / "ubuntu-24.04.txt.gz", names)


def test_the_report_of_get_is_not_read_as_an_error(capsys):
    _knows_redis()
    # luna and Haiku 5.5 installed redis-server, which nobody had asked for, because of this answer
    assert call(_after_get(), capsys) == (0, None)


def test_what_failed_beside_a_report_of_get_is_still_read(capsys):
    _knows_redis()
    lacks = (
        "./app: error while loading shared libraries: libGL.so.1: cannot open shared object file:"
        " No such file or directory\n"
    )
    _, said = call(_after_get(after=lacks), capsys)
    assert "libGL.so.1" in json.dumps(said)
    assert "redis-server" not in json.dumps(said)
