# -*- coding: utf-8 -*-
"""CodexWingman MCP stdio server: multi-subagent dispatcher (stdlib only)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from store import AgentStore, TOOL_NAME, MCP_SERVER_KEY, VERSION, app_home


def open_streams():
    # GUI executables may receive inherited pipes without CRT descriptors 0 and 1.
    for name, mode, code in (("stdin", "r", -10), ("stdout", "w", -11)):
        stream = getattr(sys, name)
        if stream is None and os.name == "nt":
            import _winapi, msvcrt
            h = _winapi.GetStdHandle(code)
            if not h or h == -1:
                raise SystemExit(2)
            fd = msvcrt.open_osfhandle(h, os.O_BINARY | (os.O_RDONLY if mode == "r" else os.O_WRONLY))
            stream = os.fdopen(fd, mode, encoding="utf-8", errors="replace", newline="\n")
            setattr(sys, name, stream)
        else:
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")


def find_codex():
    override = os.getenv("CODEXWINGMAN_CODEX_BIN")
    if override and Path(override).is_absolute() and Path(override).is_file():
        return [override]
    exe = shutil.which("codex.exe", path=os.environ.get("PATH",""))
    if exe and Path(exe).is_absolute() and Path(exe).parent != Path.cwd():
        return [exe]
    local = os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    for root in (local, os.getenv("ProgramFiles"), os.getenv("ProgramFiles(x86)")):
        if not root:
            continue
        base = Path(root)
        try:
            candidates = sorted((base/"OpenAI/Codex/bin").glob("*/codex.exe"), key=lambda p:p.stat().st_mtime, reverse=True)
            candidates.extend(base/d/"resources/codex.exe" for d in ("Programs/Codex","Programs/OpenAI/Codex","Codex","OpenAI/Codex"))
            for p in candidates:
                if p.is_file():
                    return [str(p)]
        except OSError:
            continue
    return []


def build_tools(agents: list) -> list:
    names = "、".join(a["name"] for a in agents) if agents else "（尚未添加，请先打开 CodexWingman 图形界面添加）"
    return [
        {
            "name": TOOL_NAME,
            "description": (
                "Run an independent subagent via CodexWingman. Available agent nicknames: " + names + ". "
                "Each call launches an isolated Codex worker with its own context and sandboxed tools "
                "and returns its final answer. The worker cannot see this conversation, so write a "
                "self-contained prompt with context, absolute file paths, and expected output. "
                "Multiple independent calls can run in parallel."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "agent": {
                        "type": "string",
                        "description": "Nickname of the subagent to run (must be one of: " + names + ").",
                    },
                    "prompt": {
                        "type": "string",
                        "description": "Self-contained task instructions, context, and acceptance criteria.",
                    },
                    "cwd": {
                        "type": "string",
                        "description": "Absolute path of the project working directory.",
                    },
                    "sandbox": {
                        "type": "string",
                        "enum": ["workspace-write", "read-only"],
                        "default": "read-only",
                        "description": "Default to read-only. Use workspace-write only for user-requested file edits in the project.",
                    },
                    "timeout_seconds": {
                        "type": "integer",
                        "default": 1200,
                        "minimum": 60,
                        "maximum": 3500,
                    },
                },
                "required": ["agent", "prompt", "cwd"],
                "additionalProperties": False,
            },
        }
    ]


_write_lock = threading.Lock()


def send(msg: dict) -> None:
    line = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
    with _write_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def tool_text(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def redact(text: str, key: str) -> str:
    if key and key in text:
        return text.replace(key, "****")
    return text


def run_worker(agent: dict, key: str, prompt: str, cwd: Path, sandbox: str, timeout: int) -> tuple:
    codex_cmd = find_codex()
    if not codex_cmd:
        return False, "找不到 codex.exe。请确认 Codex 桌面版或 Codex CLI 已安装。"

    # A separate provider and catalog per run also isolates concurrent tasks and model changes.
    root = app_home() / "workers"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="call-", dir=root, ignore_cleanup_errors=True) as tmp:
        worker_home = Path(tmp)
        models_json = worker_home / "models.json"
        catalog = {
            "models": [{
                "slug": agent["model"],
                "display_name": agent["model"],
                "prefer_websockets": False,
                "support_verbosity": True,
                "default_verbosity": "low",
                "apply_patch_tool_type": "freeform",
                "web_search_tool_type": "text",
                "input_modalities": ["text"],
                "truncation_policy": {"mode": "tokens", "limit": 10000},
                "supports_parallel_tool_calls": True,
                "tool_mode": None,
                "multi_agent_version": "v1",
                "use_responses_lite": False,
                "context_window": 131072,
                "max_context_window": 131072,
                "effective_context_window_percent": 90,
                "comp_hash": "3000",
                "reasoning_summary_format": "experimental",
                "default_reasoning_summary": "none",
                "description": "CodexWingman subagent model",
                "default_reasoning_level": "medium",
                "supported_reasoning_levels": [
                    {"effort": "low", "description": "Fast responses"},
                    {"effort": "medium", "description": "Balanced depth"},
                    {"effort": "high", "description": "Deep reasoning"},
                ],
                "shell_type": "shell_command",
                "visibility": "list",
                "supported_in_api": True,
                "priority": 1,
                "experimental_supported_tools": [],
                "supports_search_tool": False,
                "default_service_tier": None,
                "supports_reasoning_summaries": False,
                "base_instructions": "You are a focused coding subagent sharing a workspace with a lead agent. Complete the assigned task thoroughly, verify your work, and return a clear concise final report of what you changed or found.",
            }]
        }
        models_json.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

        def esc(s):
            return json.dumps(str(s), ensure_ascii=False)
        cfg = f"""model = {esc(agent['model'])}
model_provider = "codexwingman_provider"
model_catalog_json = {esc(models_json)}
approval_policy = "never"
web_search = "disabled"
[analytics]
enabled = false
[shell_environment_policy]
exclude = ["CODEXWINGMAN_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "CODEX_API_KEY"]
[model_providers.codexwingman_provider]
name = "CodexWingman"
base_url = {esc(agent['base_url'])}
wire_api = "responses"
env_key = "CODEXWINGMAN_API_KEY"
supports_websockets = false
"""
        (worker_home / "config.toml").write_text(cfg, encoding="utf-8")
        env = os.environ.copy()
        for k in ("OPENAI_API_KEY","DEEPSEEK_API_KEY","CODEX_API_KEY","OPENAI_BASE_URL","CODEX_THREAD_ID"):
            env.pop(k, None)
        env["CODEX_HOME"] = tmp
        env["CODEXWINGMAN_API_KEY"] = key
        out_file = worker_home / "last_message.txt"
        cmd = codex_cmd + [
            "exec", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", sandbox, "--cd", str(cwd),
            "-m", agent["model"],
            "--output-last-message", str(out_file),
            "-",
        ]
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            proc = subprocess.run(
                cmd, input=prompt, text=True, encoding="utf-8", errors="replace",
                capture_output=True, timeout=timeout, cwd=str(cwd), env=env, **kw,
            )
        except subprocess.TimeoutExpired:
            return False, f"子代理运行超过 {timeout} 秒已停止。"
        except Exception as exc:
            return False, redact(f"启动子代理失败：{exc}", key)
        last = out_file.read_text(encoding="utf-8", errors="replace").strip() if out_file.is_file() else ""

    err_tail = "\n".join((proc.stderr or "").strip().splitlines()[-12:])
    if proc.returncode == 0 and last:
        return True, redact(last, key)
    detail = redact(last or err_tail or (proc.stdout or ""), key)[-1200:]
    low = detail.lower()
    hint = ""
    if "401" in low or "unauthorized" in low:
        hint = "\n提示：API Key 无效或过期，请打开 CodexWingman 图形界面修改 Key。"
    elif "402" in low or "insufficient" in low or "余额" in detail:
        hint = "\n提示：账户余额不足，请充值或更换模型。"
    return False, f"子代理（{agent['name']}）异常退出（代码 {proc.returncode}）。\n{detail}{hint}"


def handle_call(args: dict) -> dict:
    store = AgentStore()
    agents = store.list_agents()
    if not agents:
        return tool_text("还没有任何子代理。请先打开 CodexWingman 图形界面添加一个子代理。", True)
    nick = (args.get("agent") or "").strip()
    if not nick:
        return tool_text("缺少 agent 参数（子代理昵称）。可用昵称：" + "、".join(a["name"] for a in agents), True)
    agent = None
    for a in agents:
        if str(a.get("name", "")).strip().lower() == nick.lower():
            agent = a
            break
    if agent is None:
        return tool_text(f"没有叫「{nick}」的子代理。可用昵称：" + "、".join(a["name"] for a in agents), True)

    prompt = (args.get("prompt") or "").strip()
    if not prompt:
        return tool_text("prompt 不能为空。", True)
    cwd = Path(args.get("cwd") or "").expanduser()
    if not cwd.is_absolute():
        return tool_text("请指定项目的绝对路径。", True)
    if not cwd.is_dir():
        return tool_text(f"项目目录不存在：{cwd}", True)
    sandbox = args.get("sandbox") or "read-only"
    if sandbox not in ("workspace-write", "read-only"):
        return tool_text("sandbox 只能是 workspace-write 或 read-only。", True)
    try:
        timeout = max(60, min(3500, int(args.get("timeout_seconds") or 1200)))
    except (TypeError, ValueError):
        timeout = 1200

    try:
        key = store.read_key(agent)
    except ValueError as exc:
        return tool_text(str(exc), True)
    if not key:
        return tool_text(f"子代理「{nick}」的 Key 丢失，请打开 CodexWingman 图形界面重新填写。", True)

    ok, text = run_worker(agent, key, prompt, cwd.resolve(), sandbox, timeout)
    return tool_text(text, not ok)


def handle(msg):
    try:
        dispatch(msg)
    except Exception:
        if isinstance(msg, dict) and msg.get("id") is not None:
            send({"jsonrpc":"2.0", "id":msg["id"], "error":{"code":-32603,"message":"无法读取子代理配置或执行任务。请打开 CodexWingman 检查。"}})


def dispatch(msg: dict) -> None:
    method = msg.get("method")
    req_id = msg.get("id")
    if method == "initialize":
        p = msg.get("params") or {}
        send({"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": p.get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": MCP_SERVER_KEY, "version": VERSION},
        }})
    elif method in ("notifications/initialized", "notifications/cancelled"):
        return
    elif method == "ping":
        send({"jsonrpc": "2.0", "id": req_id, "result": {}})
    elif method == "tools/list":
        store = AgentStore()
        send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": build_tools(store.list_agents())}})
    elif method == "tools/call":
        p = msg.get("params") or {}
        if p.get("name") != TOOL_NAME:
            send({"jsonrpc": "2.0", "id": req_id, "result": tool_text(f"未知工具: {p.get('name')}", True)})
            return
        send({"jsonrpc": "2.0", "id": req_id, "result": handle_call(p.get("arguments") or {})})
    elif req_id is not None:
        send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})


def main() -> None:
    open_streams()
    threads = []
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(msg,dict):
            continue
        if msg.get("method") == "tools/call" and msg.get("id") is not None:
            th = threading.Thread(target=handle, args=(msg,))
            th.start()
            threads = [t for t in threads if t.is_alive()] + [th]
        else:
            handle(msg)
    for th in threads:
        th.join()


if __name__ == "__main__":
    main()
