"""Client MCP stdio minimal pour découvrir et appeler des outils configurés."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2024-11-05"
TIMEOUT_SECONDS = 30
MAX_MESSAGE = 2_000_000

def config_paths(cwd: Path) -> list[Path]:
    return [Path.home() / ".darkcodex" / "mcp.json", cwd / ".darkcodex" / "mcp.json"]

def charger(cwd: Path) -> dict[str, dict[str, Any]]:
    servers: dict[str, dict[str, Any]] = {}
    for path in config_paths(cwd):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        raw = data.get("mcpServers", {}) if isinstance(data, dict) else {}
        if not isinstance(raw, dict):
            continue
        for name, config in raw.items():
            if not isinstance(config, dict) or not config.get("command"):
                continue
            if not isinstance(config.get("args", []), list):
                continue
            servers[str(name)] = config
    return servers

def ajouter(name: str, command: str, args: list[str], cwd: Path) -> Path:
    name = name.strip()
    if not name or len(name) > 64 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_." for ch in name):
        raise ValueError("Nom de serveur MCP invalide.")
    if not command.strip():
        raise ValueError("Commande du serveur MCP manquante.")
    path = config_paths(cwd)[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    data.setdefault("mcpServers", {})[name] = {"command": command.strip(), "args": args}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path

class _MCPProcess:
    def __init__(self, config: dict[str, Any]):
        command = [str(config["command"]), *[str(x) for x in config.get("args", [])]]
        env = os.environ.copy()
        for key, value in (config.get("env") or {}).items():
            env[str(key)] = str(value)
        self.proc = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
            errors="replace", bufsize=1, env=env,
        )
        self.lines: queue.Queue[str | None] = queue.Queue()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        self.request_id = 0

    def _read(self) -> None:
        try:
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                if len(line) > MAX_MESSAGE:
                    self.lines.put(None)
                    return
                self.lines.put(line)
        finally:
            self.lines.put(None)

    def _send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _receive(self, expected_id: int) -> dict[str, Any]:
        while True:
            try:
                line = self.lines.get(timeout=TIMEOUT_SECONDS)
            except queue.Empty as exc:
                raise TimeoutError("Délai dépassé en attendant la réponse MCP.") from exc
            if line is None:
                raise RuntimeError("Le serveur MCP a fermé sa sortie.")
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == expected_id:
                if "error" in message:
                    raise RuntimeError(str(message["error"]))
                return message.get("result") or {}

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.request_id += 1
        ident = self.request_id
        payload = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            payload["params"] = params
        self._send(payload)
        return self._receive(ident)

    def initialize(self) -> None:
        self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "DarkCodex", "version": "2.2.0"},
        })
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def close(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                self.proc.kill()
            except OSError:
                pass

def lister(cwd: Path) -> list[tuple[str, str]]:
    return [(name, str(config.get("command"))) for name, config in charger(cwd).items()]

def outils(name: str, cwd: Path) -> list[dict[str, Any]]:
    config = charger(cwd).get(name)
    if not config:
        raise ValueError(f"Serveur MCP introuvable : {name}")
    client = _MCPProcess(config)
    try:
        client.initialize()
        result = client.request("tools/list")
        tools = result.get("tools") or []
        return [tool for tool in tools if isinstance(tool, dict)]
    finally:
        client.close()

def appeler(name: str, tool: str, arguments: dict[str, Any], cwd: Path) -> str:
    config = charger(cwd).get(name)
    if not config:
        raise ValueError(f"Serveur MCP introuvable : {name}")
    client = _MCPProcess(config)
    try:
        client.initialize()
        result = client.request("tools/call", {"name": tool, "arguments": arguments})
        if result.get("isError"):
            raise RuntimeError("L'outil MCP a signalé une erreur.")
        parts = result.get("content") or []
        texts = [str(part.get("text")) for part in parts if isinstance(part, dict) and part.get("text")]
        return "\n".join(texts) or json.dumps(result, ensure_ascii=False)[:12000]
    finally:
        client.close()
