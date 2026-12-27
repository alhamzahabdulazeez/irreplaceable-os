"""Hardened, Durable Coding Agent from Scratch (Chapter 17 — Atlas Commerce 2027 Edition).

Security & Reliability Guarantees:
  1. Zero `shell=True`: parses commands with `shlex.split`, rejects shell metacharacters,
     and enforces an explicit command + subcommand allowlist.
  2. Strict Workspace Jail & Secret-File Guard: resolves symlinks via `Path.resolve()`,
     validates `Path.is_relative_to(workspace_root)`, and blocks reading/editing secret files
     (`.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa`, `credentials.json`, `.git/config`).
  3. Bounded Execution: enforces `MAX_STEPS`, command `timeout`, and `MAX_OUTPUT_CHARS`
     truncation to protect context windows and prevent runaway token loops.
  4. Durable Checkpointing & Human-in-the-Loop (HITL): persists full agent run state to disk
     and pauses with `status="waiting_approval"` before executing mutating tools (`edit_file`).

Threat Model & OS Isolation Boundary:
  Running `pytest` on a repository executes arbitrary Python inside the workspace (including
  any test file edited after HITL approval). Therefore, Python-level allowlists are defense-in-depth
  ONLY—OS/container isolation (non-root Docker container with `--network=none --read-only
  --cap-drop=ALL`) is the true security boundary. Because `--network=none` blocks outbound internet
  access, run the orchestrator/LLM API client on the host (or a separate proxy) and execute only
  sandboxed tools inside the air-gapped container.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

MAX_STEPS_DEFAULT = 15
MAX_OUTPUT_CHARS = 20_000
COMMAND_TIMEOUT_SECONDS = 60

FORBIDDEN_SHELL_TOKENS = (";", "&&", "||", "|", "`", "$(", ">", "<", "\n", "\r")

# Explicit allowlist: executable -> allowed first argument(s) or None if any safe flags allowed
ALLOWED_COMMANDS: dict[str, set[str] | None] = {
    "pytest": None,
    "ls": None,
    "git": {"status", "diff", "log"},
    "python": {"-m", "--version"},
    "python3": {"-m", "--version"},
}

FORBIDDEN_GIT_FLAG_PREFIXES = (
    "--no-index",
    "--output",
    "--ext-diff",
    "--textconv",
    "--git-dir",
    "--work-tree",
    "-c",
    "-C",
)

ALLOWED_PYTHON_MODULES: set[str] = {"pytest", "py_compile", "unittest"}

MUTATING_TOOLS: set[str] = {"edit_file"}

BLOCKED_SECRET_NAMES: set[str] = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
}
BLOCKED_SECRET_SUFFIXES: tuple[str, ...] = (".pem", ".key", ".p12", ".pfx", ".kdbx")

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "read_file",
        "description": (
            "Read a UTF-8 text file inside the project workspace. "
            "Use before editing any file or inspecting schema migrations and test fixtures."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Relative path inside the workspace, e.g. 'tests/test_stock.py'.",
                }
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "edit_file",
        "description": (
            "Replace one exact unique substring inside a UTF-8 text file in the workspace. "
            "Requires explicit Human-in-the-Loop approval before execution."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
            },
            "required": ["file_path", "old_text", "new_text"],
        },
    },
    {
        "name": "run_command",
        "description": (
            "Run an allowlisted read-only or test command (pytest, git status/diff/log, "
            "python -m pytest/py_compile) inside the workspace without a shell."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "cmd": {
                    "type": "string",
                    "description": "Command string without shell pipes or chaining, e.g. 'pytest -q'.",
                }
            },
            "required": ["cmd"],
        },
    },
]


@dataclass
class ToolCall:
    """Normalized representation of a model-requested tool call."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelTurn:
    """Normalized LLM response returned by any provider adapter."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"


class ModelClient(Protocol):
    """Provider-agnostic interface so the agent works with Anthropic, OpenRouter, or offline mocks."""

    def generate(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelTurn:
        ...


@dataclass
class PendingAction:
    """A sensitive tool invocation suspended awaiting human approval."""

    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]


@dataclass
class AgentRunState:
    """Durable checkpoint persisted after every step so crashed or paused runs can resume safely."""

    run_id: str
    task: str
    status: str  # running | waiting_approval | completed | max_steps | failed
    step: int = 0
    max_steps: int = MAX_STEPS_DEFAULT
    messages: list[dict[str, Any]] = field(default_factory=list)
    pending_actions: list[PendingAction] = field(default_factory=list)
    final_answer: str | None = None
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> AgentRunState:
        pending = [PendingAction(**item) for item in payload.get("pending_actions", [])]
        return cls(
            run_id=payload["run_id"],
            task=payload["task"],
            status=payload["status"],
            step=int(payload["step"]),
            max_steps=int(payload["max_steps"]),
            messages=list(payload.get("messages", [])),
            pending_actions=pending,
            final_answer=payload.get("final_answer"),
            updated_at=payload.get("updated_at", datetime.now(timezone.utc).isoformat()),
        )


class CheckpointStore:
    """Atomic JSON checkpoint storage for durable agent execution and HITL resumption."""

    def __init__(self, checkpoint_dir: Path) -> None:
        self.checkpoint_dir = checkpoint_dir.resolve()
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, run_id: str) -> Path:
        safe_id = "".join(ch for ch in run_id if ch.isalnum() or ch in ("-", "_"))
        if not safe_id or safe_id != run_id:
            raise ValueError(f"Invalid run_id: {run_id!r}")
        return self.checkpoint_dir / f"{safe_id}.json"

    def save(self, state: AgentRunState) -> Path:
        state.updated_at = datetime.now(timezone.utc).isoformat()
        target = self._path_for(state.run_id)
        tmp_path = target.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(state.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(target)
        return target

    def load(self, run_id: str) -> AgentRunState:
        target = self._path_for(run_id)
        if not target.exists():
            raise FileNotFoundError(f"No checkpoint found for run_id={run_id!r}")
        return AgentRunState.from_dict(json.loads(target.read_text(encoding="utf-8")))


class SecurityPolicyError(ValueError):
    """Raised when a tool call violates workspace jail or command allowlist rules."""


class HardenedToolbox:
    """Executes workspace-jailed file operations and shell-free allowlisted commands."""

    def __init__(self, workspace_root: Path, *, max_output_chars: int = MAX_OUTPUT_CHARS) -> None:
        self.workspace_root = workspace_root.resolve()
        self.max_output_chars = max_output_chars

    def resolve_safe_path(self, raw_path: str) -> Path:
        """Resolve a user/model path and reject escapes outside workspace_root or secret files."""
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise SecurityPolicyError("file_path must be a non-empty string")
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = self.workspace_root / candidate
        resolved = candidate.resolve()
        if not resolved.is_relative_to(self.workspace_root):
            raise SecurityPolicyError(f"path outside workspace jail: {raw_path}")

        rel_parts = resolved.relative_to(self.workspace_root).parts
        lower_name = resolved.name.lower()
        if (
            lower_name in BLOCKED_SECRET_NAMES
            or lower_name.startswith(".env.")
            or lower_name.endswith(BLOCKED_SECRET_SUFFIXES)
            or (len(rel_parts) >= 2 and rel_parts[0].lower() == ".git" and rel_parts[1].lower() == "config")
        ):
            raise SecurityPolicyError(f"access to secret or credential file blocked: {raw_path}")
        return resolved

    def validate_command(self, raw_cmd: str) -> list[str]:
        """Parse command with shlex.split and enforce strict allowlist with zero shell metacharacters."""
        if not isinstance(raw_cmd, str) or not raw_cmd.strip():
            raise SecurityPolicyError("cmd must be a non-empty string")
        for forbidden in FORBIDDEN_SHELL_TOKENS:
            if forbidden in raw_cmd:
                raise SecurityPolicyError(f"forbidden shell metacharacter detected: {forbidden!r}")

        try:
            argv = shlex.split(raw_cmd)
        except ValueError as exc:
            raise SecurityPolicyError(f"invalid command quoting: {exc}") from exc

        if not argv:
            raise SecurityPolicyError("empty command")

        binary = Path(argv[0]).name.lower()
        if binary not in ALLOWED_COMMANDS:
            raise SecurityPolicyError(f"command not in allowlist: {binary}")

        allowed_sub = ALLOWED_COMMANDS[binary]
        if allowed_sub is not None:
            if len(argv) < 2 or argv[1] not in allowed_sub:
                raise SecurityPolicyError(
                    f"subcommand/flag not allowed for {binary}: {argv[1] if len(argv) > 1 else '<none>'}"
                )

        if binary in ("python", "python3") and len(argv) >= 2 and argv[1] == "-m":
            if len(argv) < 3 or argv[2] not in ALLOWED_PYTHON_MODULES:
                mod = argv[2] if len(argv) > 2 else "<none>"
                raise SecurityPolicyError(f"python module not in allowlist: {mod}")

        # Prevent path traversal, symlink escapes, flag-embedded paths (--output=...), and dangerous git flags
        for token in argv[1:]:
            if binary == "git":
                flag_name = token.split("=", 1)[0]
                if flag_name in FORBIDDEN_GIT_FLAG_PREFIXES or token.startswith(FORBIDDEN_GIT_FLAG_PREFIXES):
                    raise SecurityPolicyError(f"forbidden git flag not allowed: {token}")

            # Inspect both bare tokens and `--flag=VALUE` suffixes for workspace escape
            candidate_values = [token.split("=", 1)[1]] if (token.startswith("-") and "=" in token) else [token]
            for val in candidate_values:
                if not val or (token.startswith("-") and "=" not in token):
                    continue
                val_path = Path(val)
                if ".." in val_path.parts:
                    raise SecurityPolicyError(f"parent directory traversal not allowed in command arg: {token}")
                if val.startswith(("/", "\\")) or val_path.is_absolute():
                    resolved = val_path.resolve()
                else:
                    resolved = (self.workspace_root / val_path).resolve()
                if not resolved.is_relative_to(self.workspace_root):
                    raise SecurityPolicyError(f"path outside workspace jail not allowed in command arg: {token}")

        # Normalize python executable to current interpreter for portability
        if binary in ("python", "python3"):
            argv[0] = sys.executable
        elif binary == "pytest":
            argv = [sys.executable, "-m", "pytest", *argv[1:]]
        elif binary == "git":
            # Disable external diff drivers & fsmonitor hooks from untrusted repo .git/config
            argv = ["git", "-c", "core.fsmonitor=false", "-c", "diff.external=", *argv[1:]]

        return argv

    def _safe_subprocess_env(self) -> dict[str, str]:
        """Minimal allowlisted environment so API keys and DB secrets never leak into subprocesses."""
        env: dict[str, str] = {
            "PATH": os.environ.get("PATH", ""),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        for key in (
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "HOME",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "VIRTUAL_ENV",
            "PYTHONPATH",
        ):
            if key in os.environ:
                env[key] = os.environ[key]
        return env

    def read_file(self, file_path: str) -> str:
        target = self.resolve_safe_path(file_path)
        if not target.exists() or not target.is_file():
            return f"ERROR: file not found: {file_path}"
        with target.open("r", encoding="utf-8", errors="replace") as fh:
            content = fh.read(self.max_output_chars + 1)
        if len(content) > self.max_output_chars:
            return content[: self.max_output_chars] + "\n[TRUNCATED]"
        return content

    def edit_file(self, file_path: str, old_text: str, new_text: str) -> str:
        target = self.resolve_safe_path(file_path)
        if not target.exists() or not target.is_file():
            return f"ERROR: file not found: {file_path}"
        if not old_text:
            return "ERROR: old_text must be non-empty"
        content = target.read_text(encoding="utf-8")
        occurrences = content.count(old_text)
        if occurrences == 0:
            return "ERROR: old_text not found; read the file first and copy exact lines"
        if occurrences > 1:
            return f"ERROR: old_text matched {occurrences} times; include more surrounding context"
        updated = content.replace(old_text, new_text, 1)
        target.write_text(updated, encoding="utf-8")
        return f"OK: updated {target.relative_to(self.workspace_root).as_posix()}"

    def run_command(self, cmd: str) -> str:
        argv = self.validate_command(cmd)
        proc = subprocess.run(
            argv,
            cwd=str(self.workspace_root),
            env=self._safe_subprocess_env(),
            shell=False,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
        combined = (proc.stdout or "") + (proc.stderr or "")
        if len(combined) > self.max_output_chars:
            combined = "[TRUNCATED]\n" + combined[-self.max_output_chars :]
        return f"EXIT_CODE={proc.returncode}\n{combined}".strip()

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        """Dispatch a tool call and always return errors as text so the model can self-correct."""
        try:
            if name == "read_file":
                return self.read_file(arguments["file_path"])
            if name == "edit_file":
                return self.edit_file(
                    arguments["file_path"],
                    arguments["old_text"],
                    arguments["new_text"],
                )
            if name == "run_command":
                return self.run_command(arguments["cmd"])
            return f"ERROR: unknown tool: {name}"
        except (KeyError, TypeError, ValueError, SecurityPolicyError, subprocess.TimeoutExpired, OSError) as exc:
            return f"ERROR: {exc}"


class DurableCodingAgent:
    """Stateful coding agent with persistent checkpoints and Human-in-the-Loop approval gates."""

    SYSTEM_PROMPT = (
        "You are a careful Atlas Commerce coding agent. "
        "Inspect files before editing, preserve docs/atlas_schema.md invariants, "
        "never weaken tests, and verify every fix by running pytest."
    )

    def __init__(
        self,
        *,
        client: ModelClient,
        toolbox: HardenedToolbox,
        checkpoint_store: CheckpointStore,
        require_human_approval: bool = True,
        max_steps: int = MAX_STEPS_DEFAULT,
    ) -> None:
        self.client = client
        self.toolbox = toolbox
        self.checkpoint_store = checkpoint_store
        self.require_human_approval = require_human_approval
        self.max_steps = max_steps

    def start(self, task: str, *, run_id: str | None = None) -> AgentRunState:
        """Create a new durable run and advance until completion, max_steps, or HITL pause."""
        state = AgentRunState(
            run_id=run_id or f"run-{uuid.uuid4().hex[:8]}",
            task=task,
            status="running",
            step=0,
            max_steps=self.max_steps,
            messages=[{"role": "user", "content": task}],
        )
        self.checkpoint_store.save(state)
        return self._advance(state)

    def resume(self, run_id: str, *, approved: bool, human_note: str = "") -> AgentRunState:
        """Resume a run paused at a Human-in-the-Loop approval checkpoint."""
        state = self.checkpoint_store.load(run_id)
        if state.status != "waiting_approval":
            raise RuntimeError(f"Run {run_id} is in status {state.status!r}, not 'waiting_approval'")

        results: list[dict[str, Any]] = []
        for action in state.pending_actions:
            if approved:
                output = self.toolbox.execute(action.tool_name, action.arguments)
            else:
                reason = human_note.strip() or "Operator rejected this mutating action."
                output = f"REJECTED_BY_HUMAN: {reason}"
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": action.tool_call_id,
                    "content": output,
                }
            )

        state.pending_actions = []
        state.messages.append({"role": "user", "content": results})
        state.status = "running"
        self.checkpoint_store.save(state)
        return self._advance(state)

    def _advance(self, state: AgentRunState) -> AgentRunState:
        while state.step < state.max_steps:
            state.step += 1
            turn = self.client.generate(
                system=self.SYSTEM_PROMPT,
                messages=state.messages,
                tools=TOOL_SCHEMAS,
            )

            assistant_blocks: list[dict[str, Any]] = []
            if turn.text:
                assistant_blocks.append({"type": "text", "text": turn.text})
            for call in turn.tool_calls:
                assistant_blocks.append(
                    {
                        "type": "tool_use",
                        "id": call.id,
                        "name": call.name,
                        "input": call.arguments,
                    }
                )
            state.messages.append({"role": "assistant", "content": assistant_blocks})

            if not turn.tool_calls or turn.stop_reason != "tool_use":
                state.status = "completed"
                state.final_answer = turn.text
                self.checkpoint_store.save(state)
                return state

            needs_approval = [
                call for call in turn.tool_calls if self.require_human_approval and call.name in MUTATING_TOOLS
            ]
            if needs_approval:
                # Execute read-only calls first only if no mutating call is mixed; otherwise pause whole batch cleanly
                state.pending_actions = [
                    PendingAction(tool_call_id=c.id, tool_name=c.name, arguments=c.arguments)
                    for c in turn.tool_calls
                ]
                state.status = "waiting_approval"
                self.checkpoint_store.save(state)
                return state

            tool_results = [
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": self.toolbox.execute(call.name, call.arguments),
                }
                for call in turn.tool_calls
            ]
            state.messages.append({"role": "user", "content": tool_results})
            self.checkpoint_store.save(state)

        state.status = "max_steps"
        state.final_answer = f"Stopped safely: step limit ({state.max_steps}) reached."
        self.checkpoint_store.save(state)
        return state


class AnthropicModelClient:
    """Optional live Anthropic API adapter (requires `pip install anthropic` and `ANTHROPIC_API_KEY`)."""

    def __init__(self, model: str | None = None) -> None:
        import anthropic  # Imported lazily so offline tests require zero third-party packages

        self._client = anthropic.Anthropic()
        self.model = model or os.environ.get("ATLAS_AGENT_MODEL", "claude-sonnet-4-6")

    def generate(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelTurn:
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=system,
            tools=tools,
            messages=messages,
        )
        text_parts: list[str] = []
        calls: list[ToolCall] = []
        for block in resp.content:
            if getattr(block, "type", None) == "text":
                text_parts.append(block.text)
            elif getattr(block, "type", None) == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, arguments=dict(block.input)))
        return ModelTurn(
            text="".join(text_parts),
            tool_calls=calls,
            stop_reason=getattr(resp, "stop_reason", "end_turn") or "end_turn",
        )


def main() -> int:
    """CLI entrypoint for running or resuming the hardened Atlas Commerce coding agent."""
    import argparse

    parser = argparse.ArgumentParser(description="Hardened Durable Coding Agent (Atlas Commerce)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace root jail directory")
    parser.add_argument("--checkpoints", type=Path, default=Path(".agent_checkpoints"), help="Checkpoint directory")
    parser.add_argument("--task", type=str, help="New task prompt to start")
    parser.add_argument("--resume", type=str, help="Existing run_id to resume after HITL review")
    parser.add_argument("--approve", action="store_true", help="Approve pending action when resuming")
    parser.add_argument("--reject-note", type=str, default="", help="Rejection explanation when not approving")
    args = parser.parse_args()

    agent = DurableCodingAgent(
        client=AnthropicModelClient(),
        toolbox=HardenedToolbox(args.workspace),
        checkpoint_store=CheckpointStore(args.checkpoints),
    )

    if args.resume:
        state = agent.resume(args.resume, approved=args.approve, human_note=args.reject_note)
    elif args.task:
        state = agent.start(args.task)
    else:
        parser.error("Provide either --task or --resume")
        return 2

    print(json.dumps({"run_id": state.run_id, "status": state.status, "step": state.step, "final_answer": state.final_answer}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
