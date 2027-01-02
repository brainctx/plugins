"""brainctx memory provider for Hermes Agent.

Loads the user's binding rules and resume point into the system prompt at session
start. Lifecycle only: brainctx's tools reach the model through its MCP server.
"""
import getpass
import logging
from enum import Enum
from pathlib import Path
from typing import NamedTuple

from agent.memory_provider import MemoryProvider, spawn_context_thread
from agent.secret_scope import get_secret

from . import client, skills, view

log = logging.getLogger(__name__)

# DOMAIN_ENV is the old name of SPACE_ENV, still read.
KEY_ENV, SPACE_ENV, DOMAIN_ENV, URL_ENV = (client.PREFIX + s for s in ("API_KEY", "SPACE", "DOMAIN", "URL"))


class State(Enum):
    LOADED = "loaded"
    REJECTED = "key rejected"
    UNREACHABLE = "unreachable"
    TOO_SLOW = "too slow"
    ERROR = "error"
    NO_SPACE = "space not loaded"


class Block(NamedTuple):
    """The session-start state: a named state and the text it renders."""
    state: State
    text: str


def _secret(name: str) -> str:
    """A setting as this profile holds it. Never os.environ directly: on a multiplexed
    gateway or a routed cron run that holds another profile's values."""
    return (get_secret(name) or "").strip()


def _space() -> str:
    return _secret(SPACE_ENV) or _secret(DOMAIN_ENV)


def _notice(state: State, domain: str, agent: str, detail: str = "") -> str:
    call = view.get_started_call(domain, agent)
    if state is State.REJECTED:
        return ("[brainctx: the API key was rejected, so no memory was loaded this session. "
                "Ask the owner to issue a new key; do not treat memory as empty.]")
    if state is State.UNREACHABLE:
        return (f"[brainctx: could not be reached, so no memory was loaded this session. "
                f"Call {call} yourself; do not treat memory as empty.]")
    if state is State.TOO_SLOW:
        return (f"[brainctx: too slow to answer, so no memory was loaded this session. "
                f"Call {call} yourself; do not treat memory as empty.]")
    if state is State.NO_SPACE:
        return f"[brainctx: {detail}. No memory was loaded and skills are not synced; do not treat memory as empty. Tell the user.]"
    return (f"[brainctx: get_started failed ({detail}), so no memory was loaded. "
            f"Check the space, then call {call} yourself; do not treat memory as empty.]")


def _tell_user(callback, text: str) -> None:
    if not callback:
        return
    try:
        from agent.credits_tracker import AgentNotice
        callback(AgentNotice(text=text, level="error", key=client.NAME))
    except Exception as e:  # a notice is a courtesy
        log.debug("brainctx notice not delivered: %s", e)


class BrainctxProvider(MemoryProvider):
    def __init__(self):
        self._block = Block(State.ERROR, "")
        self._skills_notice = ""
        self._sync_thread = None
        self._key = ""
        self._domain = ""
        self._url = client.DEFAULT_URL
        self._session_id = ""
        self._home = ""
        self._syncs = True

    @property
    def name(self) -> str:
        return client.NAME     # Hermes looks a provider up by its folder name, so it answers to that

    @property
    def state(self) -> State:
        return self._block.state

    @staticmethod
    def _missing() -> str:
        return " and ".join(n for n, v in (("the API key", _secret(KEY_ENV)), ("the space", _space())) if not v)

    def is_available(self) -> bool:
        return not self._missing()

    def unavailable_reason(self) -> str:
        return f"{self._missing()} not set. Run `hermes memory setup {client.NAME}`."

    def _agent(self) -> str:
        # The id's tail: its head is a prefix such as `local-` or a date.
        return f"hermes/{self._session_id[-6:]}"

    def _fetch(self, timeout: float | None = None) -> Block:
        """One get_started call mapped to a Block. Never raises."""
        agent = self._agent()
        try:
            text = client.get_started(self._url, self._key, self._domain, agent, view.room(self._domain, agent), timeout)
            return Block(State.LOADED, f"{view.header(self._domain, agent)}\n{text}")
        except client.Rejected:
            return Block(State.REJECTED, _notice(State.REJECTED, self._domain, agent))
        except client.TooSlow:
            return Block(State.TOO_SLOW, _notice(State.TOO_SLOW, self._domain, agent))
        except client.Unreachable:
            return Block(State.UNREACHABLE, _notice(State.UNREACHABLE, self._domain, agent))
        except client.NoSpace as e:
            return Block(State.NO_SPACE, _notice(State.NO_SPACE, self._domain, agent, str(e)))
        except client.BadReply as e:
            return Block(State.ERROR, _notice(State.ERROR, self._domain, agent, str(e)))
        except Exception as e:  # a provider fails open
            log.warning("brainctx get_started: %s", e)
            return Block(State.ERROR, _notice(State.ERROR, self._domain, agent, type(e).__name__))

    def initialize(self, session_id: str, **kwargs) -> None:
        self._session_id = session_id or ""
        self._key = _secret(KEY_ENV)
        self._domain = _space()
        self._url = _secret(URL_ENV) or client.DEFAULT_URL
        self._home = kwargs.get("hermes_home") or ""
        # Hermes skips automatic writes outside the primary agent (cron, flush, subagent).
        self._syncs = kwargs.get("agent_context") == "primary"
        self._skills_notice = ""
        self._block = self._fetch()
        if self._block.state is State.REJECTED:
            _tell_user(kwargs.get("notice_callback"), "brainctx rejected the API key; no memory was loaded.")
        self._start_skill_sync()

    def _can_sync(self) -> bool:
        return bool(self._syncs and self._home and self._block.state is State.LOADED)

    def _start_skill_sync(self) -> None:
        """Part B, off the session-start path. Its notices go to the state file's pending
        list and show at the next prompt build or session start. Only after a good
        get_started: the key and space are then known to work."""
        if not self._can_sync():
            return
        self._skills_notice = skills.take_pending(self._url, self._domain, self._home)
        args = (self._url, self._key, self._domain, self._agent(), self._home)
        try:
            self._sync_thread = spawn_context_thread(skills.sync, name="brainctx-skill-sync", args=args)
            self._sync_thread.start()
        except Exception as e:  # never block or break the session over skills
            log.warning("brainctx skill sync not started: %s", e)

    def system_prompt_block(self) -> str:
        b = self._block
        if self._can_sync():
            more = skills.take_pending(self._url, self._domain, self._home)
            if more:
                self._skills_notice = f"{self._skills_notice}\n{more}".strip()
        return f"{b.text}\n{self._skills_notice}" if self._skills_notice else b.text

    def on_session_end(self, messages) -> None:
        if not self._can_sync():
            return
        if self._sync_thread is not None:
            self._sync_thread.join(timeout=skills.BUDGET_S)   # one sync at a time
        skills.sync(self._url, self._key, self._domain, self._agent(), self._home)

    def on_session_switch(self, new_session_id: str, *, parent_session_id: str = "",
                          reset: bool = False, rewound: bool = False, **kwargs) -> None:
        self._session_id = new_session_id or self._session_id
        # A compression and an undo come in the middle of a chat: not a start, so the short limit.
        mid_chat = rewound or kwargs.get("reason") == "compression"
        fresh = self._fetch(client.TIMEOUT_S if mid_chat else client.START_TIMEOUT_S)
        # A failed refresh keeps the previous view; with none, it shows the failure. A server
        # that lost the space replaces it, so the skill sync stops.
        if fresh.state in (State.LOADED, State.NO_SPACE) or self._block.state is not State.LOADED:
            self._block = fresh

    def get_tool_schemas(self):
        return []  # lifecycle only: brainctx's tools come from its MCP server

    def get_config_schema(self):
        return [
            {"key": "api_key", "description": "brainctx API key", "secret": True,
             "required": True, "env_var": KEY_ENV},
            {"key": "space", "description": "Working space", "required": True, "env_var": SPACE_ENV},
            {"key": "url", "description": "brainctx MCP URL", "env_var": URL_ENV,
             "default": client.DEFAULT_URL},
        ]

    def post_setup(self, hermes_home, config):
        """Own the whole setup: prompt (current values as defaults), check the connection,
        write .env, turn off the built-in memory, point skills.create_dir at a brainctx-owned
        dir (skill sync reads it), activate."""
        from hermes_cli.config import save_config, save_env_value
        cur_key, cur_domain, cur_url = _secret(KEY_ENV), _space(), _secret(URL_ENV)
        hint = f" (current: ...{cur_key[-4:]}, blank to keep)" if len(cur_key) > 4 else ""
        key = getpass.getpass(f"  brainctx API key{hint}: ").strip() or cur_key
        domain = input(f"  Working space{f' [{cur_domain}]' if cur_domain else ''}: ").strip() or cur_domain
        url_default = cur_url or client.DEFAULT_URL
        url = input(f"  brainctx MCP URL [{url_default}]: ").strip() or url_default
        missing = " and ".join(n for n, v in (("an API key", key), ("a working space", domain)) if not v)
        if missing:
            print(f"\n  brainctx needs {missing}. Nothing was changed; run setup again.\n")
            return
        try:
            client.get_started(url, key, domain, "hermes/setup", view.room(domain, "hermes/setup"))
            print("  Connected to brainctx.")
        except client.TooSlow:
            print("  Warning: brainctx was too slow to answer, so the key and space were not checked. Saving anyway.")
        except client.Unreachable:
            print("  Warning: brainctx could not be reached (offline?), so the key and space were not checked. Saving anyway.")
        except client.Rejected:
            print("\n  brainctx rejected this key. Nothing was changed; run setup again.\n")
            return
        except client.NoSpace as e:
            print(f"\n  get_started failed: {e}. Nothing was changed; run setup again once the server is updated.\n")
            return
        except client.BadReply as e:
            print(f"\n  get_started failed ({e}), for example an unknown space. Nothing was changed; run setup again.\n")
            return
        for env_key, val in ((KEY_ENV, key), (SPACE_ENV, domain), (URL_ENV, url)):
            save_env_value(env_key, val, Path(hermes_home) / ".env")
        mem = config.setdefault("memory", {})
        mem["provider"] = client.NAME
        mem["memory_enabled"] = False
        mem["user_profile_enabled"] = False
        config.setdefault("skills", {})["create_dir"] = str(Path(hermes_home) / skills.SKILLS_DIR)
        save_config(config)
        print(f"\n  Memory provider: {client.NAME}\n  Start a new session to activate.\n")


def register(ctx):
    ctx.register_memory_provider(BrainctxProvider())
