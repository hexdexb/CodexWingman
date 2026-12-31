"""CodexWingman local data and the two managed sections of Codex configuration."""
import base64
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import tomllib
import uuid

from protection import protect

VERSION = "3.0.0"
MCP_SERVER_KEY = "codexwingman"
TOOL_NAME = "codexwingman_agent"


def app_home():
    return Path(os.getenv("CODEXWINGMAN_HOME") or Path.home()/".codexwingman").resolve()


def main_codex_home():
    return Path(os.getenv("CODEX_HOME") or Path.home()/".codex").resolve()


def contents(p):
    try:
        return p.read_bytes()
    except FileNotFoundError:
        return None


def atomic_write(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("wb", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def config_bytes(raw):
    text = (raw or b"").decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    frozen = getattr(sys, "frozen", False)
    args = ["--mcp-server"] if frozen else [str(Path(__file__).with_name("mcp_server.py").resolve())]
    fields = dict(command=str(Path(sys.executable).resolve()), args=args,
                  startup_timeout_sec=30, tool_timeout_sec=3600)
    try:
        parsed = tomllib.loads(text)
        servers = parsed.setdefault("mcp_servers", {})
        existing = servers.get(MCP_SERVER_KEY)
        if existing is not None:
            program = Path(existing.get("command", "")).name.lower()
            is_wingman = (program.startswith("codexwingman") or program == Path(sys.executable).name.lower()) and program.endswith(".exe") and existing.get("args")==["--mcp-server"]
            if not is_wingman and not any(str(a).endswith("mcp_server.py") for a in existing.get("args", [])):
                raise ValueError("已有其他同名 MCP 服务，已停止同步。")
            if existing.get("enabled") is False:
                raise ValueError("Codex 配置已停用 CodexWingman，请先启用该服务。")
            if all(existing.get(k) == v for k, v in fields.items()):
                return raw
            # Only update owned lines; refuse ambiguous TOML or any semantic change outside them.
            match = re.search(r"(?ms)^\s*\[mcp_servers\.codexwingman\][ \t]*(?:#[^\r\n]*)?\r?\n(.*?)(?=^[ \t]*\[|\Z)", text)
            if not match:
                raise ValueError("无法安全更新同名服务，请检查 config.toml。")
            block = re.sub(r"(?m)^[ \t]*(command|args|startup_timeout_sec|tool_timeout_sec)[ \t]*=[^\n]*\n?", "", match[1])
            start, end = match.span(1)
            head, tail = text[:start], block + text[end:]
        else:
            head = text + (nl if text and not text.endswith("\n") else "") + (nl if text else "")
            head += "[mcp_servers.codexwingman]" + nl
            tail = ""
        new = head + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}{nl}" for k, v in fields.items()) + tail
        servers.setdefault(MCP_SERVER_KEY, {}).update(fields)
        if tomllib.loads(new) != parsed:
            raise ValueError("检测到其他配置可能被改变，已取消同步。")
    except (tomllib.TOMLDecodeError, AttributeError, TypeError):
        raise ValueError("无法安全读取 config.toml，请检查文件格式。") from None
    return new.encode("utf-8-sig" if (raw or b"").startswith(b"\xef\xbb\xbf") else "utf-8")


def instructions_bytes(raw, agents):
    data = raw or b""
    enc = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        text = data.decode(enc)
    except UnicodeDecodeError:
        text = data.decode("gbk")
    nl = "\r\n" if "\r\n" in text else "\n"
    rules = [
        "## CodexWingman 子代理",
        "仅在用户明确点名下列子代理时调用 MCP 服务 codexwingman 的工具 codexwingman_agent。",
        "传入昵称 agent、独立完整的任务 prompt 和当前项目绝对路径 cwd。默认 sandbox 为 read-only。",
        "仅当用户明确要求子代理修改文件时，才允许使用 workspace-write。完成后核对结果。",
    ]
    names = ["- " + json.dumps(a["name"], ensure_ascii=False) for a in sorted(agents, key=lambda a:a["name"])]
    for suffix, lines in [("", rules), ("-TOOLS", ["### 可用昵称"] + names)]:
        begin, end = (f"<!-- {tag} CODEXWINGMAN{suffix} -->" for tag in ("BEGIN", "END"))
        block = nl.join([begin, *(lines if agents else []), end])
        if begin in text or end in text:
            if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
                raise ValueError("AGENTS.md 中的管理标记不完整，已取消同步。")
            text = text[:text.index(begin)] + block + text[text.index(end)+len(end):]
        else:
            text += (nl if text and not text.endswith("\n") else "") + (nl if text else "") + block + nl
    return text.encode(enc)


def validate_name(name, agents, aid=None):
    if not name or len(name) > 30 or re.search(r'[\x00-\x1f<>\x60\x7f]', name):
        raise ValueError("昵称需为 1 到 30 个字符，请勿使用换行、尖括号或反引号。")
    if any(a["id"] != aid and a["name"].casefold() == name.casefold() for a in agents):
        raise ValueError("已有同名子代理，请换个昵称。")


class AgentStore:
    def __init__(self):
        self.home = app_home()
        self.path = self.home / "agents.json"
        self.main = main_codex_home()
        self.cfg = self.main / "config.toml"
        self.rules = self.main / "AGENTS.md"
        self.reload()

    def reload(self):
        self.original = contents(self.path)
        if self.original is None:
            self.agents, self.approved = [], False
            return
        try:
            obj = json.loads(self.original)
            agents = obj["agents"]
            if obj.get("version", 1) not in (1, 2) or not isinstance(agents, list):
                raise ValueError()
            for a in agents:
                if str(uuid.UUID(a["id"])) != a["id"] or not all(isinstance(a[k], str) and a[k] for k in ("name", "base_url", "model")):
                    raise ValueError()
            self.agents = agents
            self.approved = obj.get("approved_home") == str(self.main)
        except (KeyError, ValueError, AttributeError, TypeError):
            raise ValueError("本地 agents.json 无法读取，已保留原文件。请检查文件后重试。") from None

    def list_agents(self):
        return self.agents

    def legacy(self, agent):
        p = self.home / ("key_" + agent["id"][:8] + ".txt")
        if not p.is_symlink() and str(p).casefold() == str(agent.get("key_file","")).casefold():
            return p

    def read_key(self, agent):
        try:
            if "protected_key" in agent:
                return protect(base64.b64decode(agent["protected_key"], validate=True), True).decode()
            p = self.legacy(agent)
            if p:
                return p.read_text(encoding="utf-8").strip()
        except (OSError, ValueError, TypeError):
            pass
        raise ValueError("密钥缺失或无法解密，请编辑子代理并重新填写。")

    def synced(self):
        if not self.approved:
            return False
        cfg, rules = contents(self.cfg), contents(self.rules)
        return cfg == config_bytes(cfg) and rules == instructions_bytes(rules, self.agents)

    def commit(self, *, fields=None, aid=None, key="", consent=False):
        """Prepare all changes before writing. Leaving out fields and aid only resyncs."""
        if not (self.approved or consent):
            raise ValueError("需要先确认同步到 Codex。")
        now = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        agents = [a.copy() for a in self.agents]
        current = next((a for a in agents if a["id"] == aid), None)
        if aid and not current:
            raise ValueError("子代理已变更，请刷新后重试。")
        if fields is not None:
            validate_name(fields["name"], agents, aid)
            if not current:
                current = dict(id=str(uuid.uuid4()), created_at=now)
                agents.append(current)
            current.update(fields, updated_at=now)
            if key:
                current["protected_key"] = base64.b64encode(protect(key.encode())).decode("ascii")
        elif aid:
            agents.remove(current)

        legacy_files = [p for a in self.agents if (p := self.legacy(a)) and p.is_file()]
        for agent in agents:
            if "protected_key" not in agent:
                secret = self.read_key(agent)
                agent["protected_key"] = base64.b64encode(protect(secret.encode())).decode("ascii")
            agent.pop("key_file", None)
        obj = dict(version=2, approved_home=str(self.main), agents=agents)
        data = json.dumps(obj, ensure_ascii=False, indent=2).encode()
        before = {p: contents(p) for p in (self.cfg, self.rules, self.path, *legacy_files)}
        if before[self.path] != self.original:
            raise ValueError("其他窗口已修改子代理，请刷新后重试。")
        after = {self.cfg: config_bytes(before[self.cfg]),
                 self.rules: instructions_bytes(before[self.rules], agents),
                 self.path: data, **{p:None for p in legacy_files}}
        if all(old == after[p] for p, old in before.items()):
            return
        backup = self.main/"codexwingman-backups"/now
        for p in (self.cfg, self.rules):
            if before[p] is not None:
                atomic_write(backup / p.name, before[p])
        written = []
        try:
            for p, new in after.items():
                if contents(p) != before[p]:
                    raise ValueError("保存时配置已被其他程序更改，请刷新后重试。")
                if new != before[p]:
                    atomic_write(p, new)
                    written.append(p)
        except Exception:
            for p in reversed(written):
                if contents(p) != after[p]:
                    raise ValueError(f"存在并发修改，请检查备份目录 {backup}") from None
                try:
                    atomic_write(p, before[p])
                except OSError:
                    raise ValueError(f"还原失败，请检查备份目录 {backup}") from None
            raise
        self.original, self.agents, self.approved = data, agents, True
