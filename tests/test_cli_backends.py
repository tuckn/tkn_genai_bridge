import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from tkn_genai_bridge import CliSettings, ImageInput, Profile, ProviderError, Runtime
from tkn_genai_bridge.providers import cli


@pytest.mark.parametrize("provider", ["codex", "claude-code", "github-copilot"])
@pytest.mark.parametrize("effort", [None, "low", "high"])
def test_commands_stdin_and_private_directory(provider, effort, request_object, monkeypatch):
    captures = []

    def run(command, prompt, cwd, timeout, **kwargs):
        captures.append((command, prompt, cwd, timeout))
        assert cwd != Path.cwd()
        assert request_object.prompt not in command
        if provider == "codex":
            schema_path = Path(command[command.index("--output-schema") + 1])
            assert json.loads(schema_path.read_text(encoding="utf-8")) == request_object.output_schema
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"summary":"日本語"}', encoding="utf-8"
            )
            return '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}\n'
        if provider == "claude-code":
            assert command[command.index("--tools") + 1] == ""
            assert "--no-session-persistence" in command
            return json.dumps(
                {
                    "structured_output": {"summary": "日本語"},
                    "is_error": False,
                    "usage": {"input_tokens": 3, "output_tokens": 2},
                    "modelUsage": {"actual": {}},
                }
            )
        assert "--deny-tool=shell" in command and "--no-auto-update" in command
        assert "Return only one JSON object" in prompt
        return '{"summary":"日本語"}'

    monkeypatch.setattr(cli, "run_process", run)
    profile = Profile(
        provider=provider,
        model="selected",
        reasoning_effort=effort,
        cli=CliSettings(executable=sys.executable),
        timeout_seconds=17,
    )
    result = Runtime(profile).generate(request_object)
    assert result.data == {"summary": "日本語"}
    assert result.record.reasoning_effort == effort
    assert len(captures) == 1
    command, prompt, cwd, timeout = captures[0]
    assert command[command.index("--model") + 1] == "selected"
    assert request_object.prompt in prompt
    assert not cwd.exists()
    assert timeout == 17
    if provider == "codex":
        settings = [command[i + 1] for i, item in enumerate(command) if item == "-c"]
        assert settings == ([f"model_reasoning_effort={json.dumps(effort)}"] if effort else [])
    elif effort:
        assert command[command.index("--effort") + 1] == effort
    else:
        assert "--effort" not in command
    if provider == "codex":
        assert "--ephemeral" in command and "--ignore-user-config" in command
        assert result.record.usage.input_tokens == 10
    elif provider == "claude-code":
        assert result.record.response_model == "actual"
    else:
        assert result.record.usage.input_tokens is None


def test_codex_missing_output_is_failure(request_object, monkeypatch):
    monkeypatch.setattr(cli, "run_process", lambda *args, **kwargs: "")
    with pytest.raises(ProviderError, match="output file"):
        Runtime(Profile(cli=CliSettings(executable=sys.executable))).generate(request_object)


@pytest.mark.parametrize("with_images", [False, True])
@pytest.mark.parametrize("selected_model", [False, True])
def test_copilot_current_cli_command(with_images, selected_model, request_object, monkeypatch):
    images = [ImageInput(data=b"\xff\xd8\xffsynthetic", media_type="image/jpeg")] if with_images else []
    request = request_object.model_copy(update={"images": images})
    calls = []

    def run(command, prompt, cwd, timeout, **kwargs):
        calls.append(cwd)
        expected = [
            cli.resolve_executable(profile),
            "-s",
            "--no-ask-user",
            "--no-color",
            "--no-auto-update",
            "--no-custom-instructions",
            "--disable-builtin-mcps",
            "--sync-session=off",
            "--deny-tool=shell",
            "--deny-tool=write",
            "--deny-tool=read",
            "--deny-tool=url",
            "--deny-tool=memory",
        ]
        if with_images:
            path = cwd / "image-0001.jpg"
            assert path.read_bytes() == images[0].data
            expected += ["--output-format", "json", "--attachment", str(path)]
        if selected_model:
            expected += ["--model", "selected", "--effort", "low"]
        assert command == expected
        assert prompt == cli.schema_prompt(request)
        assert kwargs == {"provider": "github-copilot"}
        assert cwd != Path.cwd()
        assert timeout == 17
        if with_images:
            return (
                '{"type":"assistant.message","data":{"content":"{\\"summary\\":\\"ok\\"}"}}\n'
                '{"type":"result","exitCode":0}\n'
            )
        return '{"summary":"ok"}'

    monkeypatch.setattr(cli, "run_process", run)
    profile = Profile(
        provider="github-copilot",
        model="selected" if selected_model else None,
        reasoning_effort="low" if selected_model else None,
        cli=CliSettings(executable=sys.executable),
        timeout_seconds=17,
    )
    assert Runtime(profile).generate(request).data == {"summary": "ok"}
    assert len(calls) == 1
    assert not calls[0].exists()


@pytest.mark.parametrize("with_images", [False, True])
def test_copilot_argument_failure_preserves_private_diagnostics(
    with_images, request_object, monkeypatch, caplog
):
    stderr = (
        "error: --no-remote was removed. Use /remote off in a session; "
        "manage incoming connections in /environments.\n"
    )
    images = [ImageInput(data=b"\xff\xd8\xffsynthetic", media_type="image/jpeg")] if with_images else []
    request = request_object.model_copy(update={"images": images})
    calls = []
    records = []

    class Process:
        returncode = 1

        def communicate(self, prompt, timeout):
            assert prompt == cli.schema_prompt(request)
            return "private generated body", stderr

    def popen(command, **kwargs):
        calls.append(command)
        assert kwargs["shell"] is False
        assert kwargs["stdin"] == cli.subprocess.PIPE
        assert kwargs["stdout"] == cli.subprocess.PIPE
        assert kwargs["stderr"] == cli.subprocess.PIPE
        return Process()

    monkeypatch.setattr(cli.subprocess, "Popen", popen)
    runtime = Runtime(
        Profile(provider="github-copilot", cli=CliSettings(executable=sys.executable)),
        observer=records.append,
    )
    with pytest.raises(ProviderError) as exc:
        runtime.generate(request)
    error = exc.value
    assert error.code == "process_exit"
    assert error.process_diagnostics.exit_code == 1
    assert error.process_diagnostics.stderr == stderr
    assert not error.process_diagnostics.stderr_truncated
    assert error.process_diagnostics.error_events == ""
    assert "CLI arguments" in str(error) and "process_diagnostics" in str(error)
    assert len(calls) == 1
    assert records == [error.record]
    assert error.record.status == "failed"
    assert len(error.record.images) == len(images)
    public = str(error) + repr(error) + repr(error.process_diagnostics) + caplog.text
    public += error.record.model_dump_json()
    assert stderr.strip() not in public
    assert "private generated body" not in public
    assert request.prompt not in public


@pytest.mark.parametrize(
    "envelope",
    [
        {"is_error": True, "structured_output": {"summary": "fake success"}},
        {"subtype": "error_max_turns", "structured_output": {"summary": "fake success"}},
        {"result": "no structured output"},
    ],
)
def test_claude_unsuccessful_envelope(request_object, envelope, monkeypatch):
    monkeypatch.setattr(cli, "run_process", lambda *args, **kwargs: json.dumps(envelope))
    profile = Profile(provider="claude-code", cli=CliSettings(executable=sys.executable))
    with pytest.raises(ProviderError):
        Runtime(profile).generate(request_object)


def test_shell_shim_is_rejected(tmp_path):
    shim = tmp_path / "codex.cmd"
    shim.write_text("@echo off", encoding="utf-8")
    with pytest.raises(ProviderError, match="native executable"):
        cli.resolve_executable(Profile(cli=CliSettings(executable=str(shim))))


def test_missing_executable_is_rejected():
    with pytest.raises(ProviderError):
        cli.resolve_executable(Profile(cli=CliSettings(executable="no-such-executable-12345")))


def test_process_exit_does_not_leak_stdout_stderr(tmp_path):
    with pytest.raises(ProviderError) as exc:
        cli.run_process(
            [
                sys.executable,
                "-c",
                "import sys; print('private-body'); print('private-key', file=sys.stderr); sys.exit(3)",
            ],
            "private-prompt",
            tmp_path,
            5,
        )
    assert "private" not in str(exc.value)
    assert "status 3" in str(exc.value)
    assert exc.value.process_diagnostics.exit_code == 3
    assert exc.value.process_diagnostics.stderr.strip() == "private-key"
    assert "private" not in repr(exc.value.process_diagnostics)
    assert exc.value.process_diagnostics.error_events == ""


def test_process_diagnostics_are_bounded_and_exclude_success_output():
    stdout = "\n".join(
        [
            json.dumps({"type": "item.completed", "item": {"text": "private generated body"}}),
            json.dumps({"type": "turn.failed", "error": {"message": "request rejected"}}),
        ]
    )
    result = cli.process_diagnostics(7, "x" * 20000 + "error tail", stdout, "codex")
    assert len(result.stderr) == 16384 and result.stderr.endswith("error tail")
    assert result.stderr_truncated
    assert "request rejected" in result.error_events
    assert "private generated body" not in result.error_events
    assert not result.error_events_truncated


def test_timeout_diagnostics_retain_stderr(tmp_path):
    script = (
        "import sys,time; print('diagnostic before timeout', file=sys.stderr, flush=True); time.sleep(10)"
    )
    with pytest.raises(ProviderError) as exc:
        cli.run_process([sys.executable, "-u", "-c", script], "", tmp_path, 1)
    assert exc.value.code == "timeout"
    assert "diagnostic before timeout" in exc.value.process_diagnostics.stderr
    assert "diagnostic before timeout" not in str(exc.value)


def test_process_timeout(tmp_path):
    with pytest.raises(ProviderError) as exc:
        cli.run_process([sys.executable, "-c", "import time; time.sleep(5)"], "", tmp_path, 0.05)
    assert exc.value.code == "timeout"
    assert exc.value.submission_unknown


def test_process_stdin_handles_metacharacters_without_shell(tmp_path):
    prompt = '日本語 & | $(echo no) "quoted" \nsecond line'
    output = cli.run_process(
        [sys.executable, "-X", "utf8", "-c", "import sys; print(sys.stdin.read(), end='')"],
        prompt,
        tmp_path,
        5,
    )
    assert output == prompt


@pytest.mark.parametrize("valid", [True, False])
def test_claude_example_schema_omits_only_root_dialect_and_keeps_validation(monkeypatch, valid):
    from copy import deepcopy

    from tkn_genai_bridge import GenerationRequest, OutputValidationError
    from tkn_genai_bridge.validation import fingerprints

    example = Path(__file__).resolve().parents[1] / "examples/output.schema.json"
    schema = json.loads(example.read_text(encoding="utf-8"))
    # A user property named "$schema" is data, not a dialect declaration.
    schema["properties"]["$schema"] = {"type": "string", "const": "literal-value"}
    original = deepcopy(schema)
    request = GenerationRequest(prompt="Synthetic summary.", output_schema=schema)
    expected_hash = fingerprints(request)[1]
    data = {"summary": "valid" if valid else "", "$schema": "literal-value"}

    def run(command, *args, **kwargs):
        forwarded = json.loads(command[command.index("--json-schema") + 1])
        assert "$schema" not in forwarded
        assert forwarded == {k: v for k, v in original.items() if k != "$schema"}
        assert forwarded["properties"]["$schema"] == original["properties"]["$schema"]
        assert "--tools" in command and "--strict-mcp-config" in command
        return json.dumps(
            {"is_error": False, "structured_output": data, "usage": {"input_tokens": 3, "output_tokens": 2}}
        )

    monkeypatch.setattr(cli, "run_process", run)
    profile = Profile(provider="claude-code", cli=CliSettings(executable=sys.executable))
    if valid:
        result = Runtime(profile).generate(request)
        assert result.data == data
        record = result.record
    else:
        with pytest.raises(OutputValidationError) as exc:
            Runtime(profile).generate(request)
        assert exc.value.code == "schema_mismatch"
        record = exc.value.record
    assert record.schema_sha256 == expected_hash
    assert record.usage.input_tokens == 3
    assert request.output_schema == original
    assert schema == original


@pytest.mark.parametrize("provider", ["claude-code", "codex", "github-copilot", "antigravity", None])
def test_only_claude_child_disables_auto_memory(provider, tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_DISABLE_AUTO_MEMORY", raising=False)
    monkeypatch.setenv("TKN_BRIDGE_TEST_INHERITED", "kept")
    script = (
        "import json, os; print(json.dumps([os.environ.get(name) for name in "
        "('CLAUDE_CODE_DISABLE_AUTO_MEMORY', 'TKN_BRIDGE_TEST_INHERITED')]))"
    )
    output = cli.run_process([sys.executable, "-c", script], "", tmp_path, 10, provider=provider)
    # Other providers inherit the environment unchanged; the parent is never modified.
    assert json.loads(output) == ["1" if provider == "claude-code" else None, "kept"]
    assert "CLAUDE_CODE_DISABLE_AUTO_MEMORY" not in os.environ


def make_link(target, link):
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_generation_removes_folders_left_by_ended_processes(request_object, tmp_path, monkeypatch):
    root = Path(tempfile.gettempdir())  # Isolated per test by conftest.
    ended, running = 4_000_001, 4_000_002
    abandoned = root / f"tkn-genai-bridge-pid{ended}-abc_1234"
    abandoned.mkdir()
    (abandoned / "image-0001.png").write_bytes(b"private image")
    kept = [
        root / f"tkn-genai-bridge-pid{running}-live0000",  # Its creator still runs.
        root / f"tkn-genai-bridge-pid{os.getpid()}-own00000",  # This process may still use it.
        root / "tkn-genai-bridge-abcd1234",  # An older name without the creating process.
        root / f"tkn-genai-bridge-pid0{ended}-zero0000",
        root / f"other-tool-pid{ended}-abcd1234",
    ]
    for folder in kept:
        folder.mkdir()
        (folder / "keep.txt").write_text("keep", encoding="utf-8")
    not_folder = root / f"tkn-genai-bridge-pid{ended}-file0000"
    not_folder.write_text("keep", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    make_link(outside, root / f"tkn-genai-bridge-pid{ended}-link0000")
    monkeypatch.setattr(cli, "_process_exists", lambda pid: pid != ended)
    monkeypatch.setattr(cli, "_abandoned_folders_checked_by", None)
    folders = []

    def run(command, prompt, cwd, timeout, **kwargs):
        folders.append(cwd)
        return json.dumps({"structured_output": {"summary": "ok"}, "is_error": False})

    monkeypatch.setattr(cli, "run_process", run)
    runtime = Runtime(Profile(provider="claude-code", cli=CliSettings(executable=sys.executable)))
    runtime.generate(request_object)
    assert not abandoned.exists()
    assert all((folder / "keep.txt").is_file() for folder in kept)
    assert not_folder.is_file() and (outside / "keep.txt").is_file()
    assert folders[0].parent == root
    assert folders[0].name.startswith(f"tkn-genai-bridge-pid{os.getpid()}-")
    assert not folders[0].exists()
    # The check runs once per process, not before every call.
    abandoned.mkdir()
    runtime.generate(request_object)
    assert abandoned.exists()
    # A forked child inherits the state of its parent but has its own ID, so it checks again.
    monkeypatch.setattr(cli, "_abandoned_folders_checked_by", os.getpid() + 1)
    runtime.generate(request_object)
    assert not abandoned.exists()


@pytest.mark.parametrize(
    ("error", "expected"),
    [(ProcessLookupError, False), (PermissionError, True), (OverflowError, True)],
)
def test_posix_process_check_keeps_folders_when_uncertain(error, expected, monkeypatch):
    def kill(pid, signal):
        assert signal == 0
        raise error()

    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli.os, "kill", kill)
    # 2**31 does not fit a signed 32-bit pid_t; os.kill then raises OverflowError.
    assert cli._process_exists(2**31) is expected


def test_process_exists_reports_running_and_ended_processes():
    assert cli._process_exists(os.getpid())
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert cli._process_exists(child.pid)
    finally:
        child.kill()
        child.wait()
    # The Popen object keeps the ended process, so its ID is not reused during this check.
    assert not cli._process_exists(child.pid)
    # Values that cannot be checked count as running, so nothing is deleted for them.
    assert cli._process_exists(0) and cli._process_exists(2**40)


def fail_folder_removal(monkeypatch, error=PermissionError):
    """Make the removal of a private folder fail, as Windows does while another process uses it.

    RecursionError is what Python before 3.11.8 raises there instead of PermissionError.
    """

    def cleanup(self):
        self._finalizer.detach()  # The real cleanup also detaches before it deletes.
        raise error(13, "synthetic: used by another process", self.name)

    monkeypatch.setattr(tempfile.TemporaryDirectory, "cleanup", cleanup)


@pytest.fixture
def broken_log():
    """Make every warning of the adapter fail, as a log file that cannot be opened does.

    Yields the records that reached the failing handler.
    """
    seen = []

    class Broken(logging.Handler):
        def emit(self, record):
            seen.append(record)
            raise PermissionError(13, "synthetic: log file", "private log path")

    logger = logging.getLogger("tkn_genai_bridge.providers.cli")
    handler, level = Broken(), logger.level
    logger.addHandler(handler)
    # Tests of the helper CLI may leave the parent logger at ERROR; warnings must reach the handler.
    logger.setLevel(logging.WARNING)
    yield seen
    logger.removeHandler(handler)
    logger.setLevel(level)


def answer(provider, command):
    """Return the standard output of a successful synthetic provider run."""
    if provider == "codex":
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"summary":"ok"}', encoding="utf-8"
        )
        return '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}\n'
    return json.dumps(
        {
            "structured_output": {"summary": "ok"},
            "is_error": False,
            "usage": {"input_tokens": 10, "output_tokens": 2},
        }
    )


@pytest.mark.parametrize("provider", ["codex", "claude-code"])
@pytest.mark.parametrize("removal_error", [PermissionError, RecursionError])
def test_failed_folder_removal_keeps_answer_and_success_record(
    provider, removal_error, request_object, monkeypatch, caplog
):
    folders, records = [], []

    def run(command, prompt, cwd, timeout, **kwargs):
        folders.append(cwd)
        return answer(provider, command)

    monkeypatch.setattr(cli, "run_process", run)
    # Tests of the helper CLI stop this logger from reaching the root logger that caplog reads.
    monkeypatch.setattr(logging.getLogger("tkn_genai_bridge"), "propagate", True)
    runtime = Runtime(
        Profile(provider=provider, cli=CliSettings(executable=sys.executable)), observer=records.append
    )
    with monkeypatch.context() as patch, caplog.at_level(logging.WARNING, logger="tkn_genai_bridge"):
        fail_folder_removal(patch, removal_error)
        result = runtime.generate(request_object)
    assert result.data == {"summary": "ok"}
    assert result.record.status == "succeeded" and result.record.error_code is None
    assert result.record.usage.input_tokens == 10
    assert records == [result.record]
    left = folders[0]
    assert left.is_dir()
    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1 and left.name in warnings[0] and removal_error.__name__ in warnings[0]
    assert str(left.parent) not in warnings[0] and "synthetic" not in warnings[0]
    # A later call of the same process works in another folder and leaves this one alone.
    monkeypatch.setattr(cli, "_abandoned_folders_checked_by", None)
    assert runtime.generate(request_object).record.status == "succeeded"
    assert folders[1] != left and not folders[1].exists() and left.is_dir()
    # After this process has ended, the first call of another process removes the folder.
    monkeypatch.setattr(cli, "_process_exists", lambda pid: False)
    monkeypatch.setattr(cli, "_abandoned_folders_checked_by", None)
    runtime.generate(request_object)
    assert not left.exists()


def test_failed_folder_removal_and_failed_warning_keep_answer(
    request_object, monkeypatch, broken_log
):
    monkeypatch.setattr(cli, "run_process", lambda command, *args, **kwargs: answer("claude-code", command))
    fail_folder_removal(monkeypatch)
    profile = Profile(provider="claude-code", cli=CliSettings(executable=sys.executable))
    result = Runtime(profile).generate(request_object)
    assert result.data == {"summary": "ok"} and result.record.status == "succeeded"
    assert len(broken_log) == 1


@pytest.mark.parametrize("log_fails", [False, True])
def test_failed_folder_removal_keeps_provider_error(log_fails, request_object, monkeypatch, request):
    stdout = '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}\n'

    class Process:
        returncode = 1

        def communicate(self, prompt, timeout):
            return stdout, "synthetic stderr"

    monkeypatch.setattr(cli.subprocess, "Popen", lambda command, **kwargs: Process())
    fail_folder_removal(monkeypatch)
    seen = request.getfixturevalue("broken_log") if log_fails else None
    records = []
    runtime = Runtime(Profile(cli=CliSettings(executable=sys.executable)), observer=records.append)
    with pytest.raises(ProviderError) as exc:
        runtime.generate(request_object)
    error = exc.value
    assert error.code == "process_exit" and error.submission_unknown
    assert error.process_diagnostics.exit_code == 1
    assert error.process_diagnostics.stderr == "synthetic stderr"
    # A failed process may have stopped early, so its counts are a known subtotal.
    assert error.metadata.usage.known_subtotal.input_tokens == 10
    assert error.record.status == "failed" and error.record.error_code == "process_exit"
    assert error.record.usage.known_subtotal.input_tokens == 10
    assert records == [error.record]
    assert seen is None or len(seen) == 1


def test_failed_folder_removal_keeps_output_error(request_object, monkeypatch):
    # The provider ran, but Codex wrote no output file; that failure is the one to report.
    monkeypatch.setattr(
        cli,
        "run_process",
        lambda *args, **kwargs: '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}\n',
    )
    fail_folder_removal(monkeypatch)
    with pytest.raises(ProviderError) as exc:
        Runtime(Profile(cli=CliSettings(executable=sys.executable))).generate(request_object)
    assert exc.value.code == "missing_output"
    assert exc.value.record.error_code == "missing_output"
    assert exc.value.record.usage.input_tokens == 10


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to delete a folder in use")
def test_folder_used_by_another_process_keeps_answer(request_object, tmp_path, monkeypatch):
    folders, children = [], []
    ready = tmp_path / "child-ready"

    def run(command, prompt, cwd, timeout, **kwargs):
        folders.append(cwd)
        # Like a child that the provider CLI left behind: the folder stays its working folder.
        script = "import pathlib, sys; pathlib.Path(sys.argv[1]).touch(); sys.stdin.read()"
        child = subprocess.Popen(
            [sys.executable, "-c", script, str(ready)], cwd=cwd, stdin=subprocess.PIPE, text=True
        )
        children.append(child)
        deadline = time.monotonic() + 30
        while not ready.exists():
            assert child.poll() is None and time.monotonic() < deadline, "the child did not start"
            time.sleep(0.05)
        return answer("claude-code", command)

    monkeypatch.setattr(cli, "run_process", run)
    runtime = Runtime(Profile(provider="claude-code", cli=CliSettings(executable=sys.executable)))
    try:
        result = runtime.generate(request_object)
        assert result.data == {"summary": "ok"} and result.record.status == "succeeded"
        assert folders[0].is_dir()
    finally:
        for child in children:
            try:
                child.communicate("", timeout=30)  # Closing its input ends the child.
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate(timeout=30)
    monkeypatch.setattr(cli, "_process_exists", lambda pid: False)
    monkeypatch.setattr(cli, "_abandoned_folders_checked_by", None)
    cli._remove_abandoned_folders()
    assert not folders[0].exists()


class UnreadableResources:
    """Bundled resources that can be located but not read."""

    def joinpath(self, name):
        return self

    def read_text(self, encoding):
        raise PermissionError(13, "private package path")


@pytest.mark.parametrize(
    ("provider", "stage"),
    [
        ("github-copilot", "executable"),
        ("github-copilot", "folder"),
        ("github-copilot", "instruction"),
        ("github-copilot", "image"),
        ("codex", "image"),
        ("antigravity", "image"),
        ("codex", "schema"),
        ("antigravity", "schema"),
    ],
)
def test_io_failure_before_start_is_local_io_and_nothing_is_submitted(
    provider, stage, request_object, monkeypatch
):
    def fail(*args, **kwargs):
        raise PermissionError(13, "private directory path")

    write_bytes = Path.write_bytes

    def write(path, data):
        # Fail only the file of this stage, so that each write is checked on its own.
        if path.name.startswith(stage):
            fail()
        return write_bytes(path, data)

    if stage == "executable":
        monkeypatch.setattr(cli, "resolve_executable", fail)
    elif stage == "folder":
        monkeypatch.setattr(tempfile, "mkdtemp", fail)
    elif stage == "instruction":
        monkeypatch.setattr(cli, "files", lambda package: UnreadableResources())
    else:
        monkeypatch.setattr(Path, "write_bytes", write)
    monkeypatch.setattr(cli, "run_process", lambda *args, **kwargs: pytest.fail("must not run"))
    request = request_object.model_copy(
        update={"images": [ImageInput(data=b"\xff\xd8\xffsynthetic", media_type="image/jpeg")]}
    )
    records = []
    runtime = Runtime(
        Profile(provider=provider, cli=CliSettings(executable=sys.executable)),
        observer=records.append,
    )
    with pytest.raises(ProviderError) as exc:
        runtime.generate(request)
    error = exc.value
    assert error.code == "local_io"
    # The caller can try again without a second charge: the provider never started.
    assert not error.submission_unknown and "no generation was submitted" in str(error)
    assert not error.retryable and error.process_diagnostics is None
    assert "private" not in str(error)
    assert error.record.status == "failed" and error.record.error_code == "local_io"
    assert records == [error.record]
    assert not list(Path(tempfile.gettempdir()).glob("tkn-genai-bridge-pid*"))
