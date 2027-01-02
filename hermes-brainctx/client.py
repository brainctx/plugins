"""One JSON-RPC tools/call to brainctx's stateless /mcp endpoint. Stdlib only."""
import json
import socket
import urllib.error
import urllib.request
from pathlib import Path

def _name() -> str:
    """What this install is called: `name:` in the plugin.yaml beside this file, which is also
    Hermes's memory.provider value. An install made under the old name says brainlink and
    keeps its settings and files; a new one says brainctx."""
    try:
        text = (Path(__file__).parent / "plugin.yaml").read_text(encoding="utf-8")
        name = next((ln[5:].strip() for ln in text.splitlines() if ln.startswith("name:")), "")
    except OSError:
        name = ""
    if name not in ("brainlink", "brainctx"):
        raise RuntimeError(f"plugin.yaml beside the code must say 'name: brainlink' or 'name: brainctx', not {name or 'nothing'!r}")
    return name


NAME = _name()
PREFIX = NAME.upper() + "_"      # BRAINLINK_ or BRAINCTX_: the setting names follow the install

DEFAULT_URL = "https://mcp.brainctx.com/mcp"
TIMEOUT_S = 5
START_TIMEOUT_S = 20     # get_started when a session starts, and setup's check


class Rejected(Exception):
    """The key was refused (401 or 403)."""


class ReadOnly(Exception):
    """The key can read but not write (tool-level 403, code key_read_only)."""


class BotKey(Exception):
    """A bot key cannot write this (tool-level 403, code key_bot): skill pages, rules, facts about people."""


class Unreachable(Exception):
    """Timeout, network failure, or a 5xx."""


class TooSlow(Unreachable):
    """No answer within the limit."""


class BadReply(Exception):
    """brainctx answered, but with a tool error or an unusable body.

    `status` is the HTTP-style code inside an error body (409 slug taken, 403 not
    the owner), or 0 when there is none."""

    def __init__(self, text: str, status: int = 0):
        super().__init__(text)
        self.status = status


class NoSpace(BadReply):
    """get_started answered without the space. Reads drop an argument they do not know, so
    nothing else can be trusted to stay inside the space either."""


def _payload(raw: str) -> dict:
    # Without a protocol-version header the endpoint answers an SSE frame
    # ("event: message", "data: {...}"); a plain JSON body is tolerated too.
    raw = raw.strip()
    if raw.startswith("event:") or raw.startswith("data:"):
        raw = next((ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")), "")
    return json.loads(raw)


def call_tool(url: str, key: str, name: str, args: dict, timeout: float | None = None) -> dict:
    """One bearer tools/call; the tool's text result parsed as a JSON object."""
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": args},
    }).encode()
    limit = START_TIMEOUT_S if name == "get_started" else TIMEOUT_S
    try:
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
            "authorization": f"Bearer {key}",
        })
        with urllib.request.urlopen(req, timeout=limit if timeout is None else max(0.1, min(timeout, limit))) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        e.close()
        if e.code in (401, 403):
            raise Rejected() from e
        if e.code >= 500:
            raise Unreachable() from e
        raise BadReply(f"HTTP {e.code}") from e
    except OSError as e:  # URLError, a refused connection and a timeout are all OSErrors
        # A timeout comes bare, or wrapped in a URLError; socket.timeout is its own class before 3.10.
        if isinstance(getattr(e, "reason", e), (TimeoutError, socket.timeout)):
            raise TooSlow() from e
        raise Unreachable() from e
    except ValueError as e:  # a malformed URL: a configuration error, not an outage
        raise BadReply("malformed URL") from e
    try:
        msg = _payload(raw)
    except ValueError as e:
        raise BadReply("unreadable reply") from e
    if not isinstance(msg, dict):
        raise BadReply("unreadable reply")
    if "error" in msg:
        err = msg["error"] if isinstance(msg["error"], dict) else {}
        raise BadReply(str(err.get("message", "error"))[:200])
    result = msg.get("result") or {}
    parts = result.get("content") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if result.get("isError"):
        status = data.get("statusCode") if isinstance(data, dict) else 0
        code = data.get("code") if isinstance(data, dict) else None
        if code == "key_unknown":
            raise Rejected()
        if code == "key_read_only":
            raise ReadOnly()
        if code == "key_bot":
            raise BotKey()
        raise BadReply(text[:200] or f"{name} failed", status if isinstance(status, int) else 0)
    if not isinstance(data, dict):
        raise BadReply(f"{name} returned no JSON object")
    return data


def get_started(url: str, key: str, domain: str, agent: str, prompt_bytes: int, timeout: float | None = None) -> str:
    """The entry as prompt text of at most `prompt_bytes` UTF-8 bytes, rules first."""
    view = call_tool(url, key, "get_started", {"space": domain, "agent": agent, "promptBytes": prompt_bytes}, timeout)
    prompt = view.get("prompt")
    if isinstance(prompt, str) and prompt:
        return prompt
    if "workingSpace" not in view:     # a server that does not know `space` drops it
        raise NoSpace(f"the server did not load space '{domain}'; it may not know spaces yet")
    raise BadReply("get_started returned no prompt")
