import importlib.util
import json
import os
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Hermes provides agent.memory_provider; stand in for it.
_agent = types.ModuleType("agent")
_mp = types.ModuleType("agent.memory_provider")
import abc
class MemoryProvider(abc.ABC):  # the abstract methods Hermes enforces
    @property
    @abc.abstractmethod
    def name(self): ...
    @abc.abstractmethod
    def is_available(self): ...
    @abc.abstractmethod
    def initialize(self, session_id, **kw): ...
    @abc.abstractmethod
    def get_tool_schemas(self): ...
_mp.MemoryProvider = MemoryProvider
sys.modules.setdefault("agent", _agent)
sys.modules["agent.memory_provider"] = _mp
_mp.spawn_context_thread = lambda target, *, name, daemon=True, args=(), kwargs=None: threading.Thread(
    target=target, args=args, kwargs=kwargs or {}, name=name, daemon=daemon)
_ss = types.ModuleType("agent.secret_scope")
_ss.get_secret = lambda name, default=None: os.environ.get(name, default)
sys.modules["agent.secret_scope"] = _ss
_ct = types.ModuleType("agent.credits_tracker")
class AgentNotice:
    def __init__(self, text, level="info", kind="sticky", key=None):
        self.text, self.level, self.key = text, level, key
_ct.AgentNotice = AgentNotice
sys.modules["agent.credits_tracker"] = _ct
SAVED = {"config": [], "env": {}}
_hc = types.ModuleType("hermes_cli.config")
_hc.save_config = lambda c: SAVED["config"].append(c)
_hc.save_env_value = lambda k, v, p=None: SAVED["env"].__setitem__(k, (v, str(p)))
_hcp = types.ModuleType("hermes_cli")
sys.modules["hermes_cli"] = _hcp
sys.modules["hermes_cli.config"] = _hc

_root = Path(os.environ.get("HERMES_PLUGIN") or Path(__file__).resolve().parent.parent)
_spec = importlib.util.spec_from_file_location(
    "brainctx_hermes", _root / "__init__.py", submodule_search_locations=[str(_root)])
bl = importlib.util.module_from_spec(_spec)
sys.modules["brainctx_hermes"] = bl
_spec.loader.exec_module(bl)
from brainctx_hermes import view  # noqa: E402

# The word the code under test sends (ugglr/brainlink#972): hermes-brainctx says space, hermes
# keeps the old one.
WORD = "space" if hasattr(bl, "SPACE_ENV") else "domain"
SETTING = WORD.upper()
SAVED_ENV = getattr(bl, SETTING + "_ENV")
WORKING = "working" + WORD.title()

TEXT = "DOMAIN RULE\nUSER RULE\npickUpHere: resume \u00e9"
VIEW = {"prompt": TEXT, "rules": "DOMAIN RULE\nUSER RULE"}


class Fake:
    """Programmable in-process MCP server; records each request."""
    def __init__(self):
        self.calls = []
        self.status = 200
        self.body = None  # raw reply override
        self.sse = True   # production answers "event: message" frames
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                n = int(self.headers["content-length"])
                req = json.loads(self.rfile.read(n))
                fake.calls.append((self.headers.get("authorization"), req))
                self.send_response(fake.status)
                self.send_header("content-type", "application/json")
                self.end_headers()
                if fake.body is not None:
                    out = fake.body
                else:
                    out = json.dumps({"jsonrpc": "2.0", "id": 1,
                        "result": {"content": [{"type": "text", "text": json.dumps(fake.view)}]}})
                if fake.sse and out.lstrip().startswith("{"):
                    out = f"event: message\ndata: {out}\n\n"
                self.wfile.write(out.encode())
        self.view = VIEW
        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}/mcp"
        threading.Thread(target=lambda: self.srv.serve_forever(poll_interval=0.01), daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class ProviderTest(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.addCleanup(self.fake.close)
        self._env = dict(os.environ)
        os.environ.update({bl.KEY_ENV: "synapse_k", bl.DOMAIN_ENV: "t", bl.URL_ENV: self.fake.url})
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self._env)))
        self.p = bl.BrainctxProvider()

    def test_unavailable_without_key_or_domain_names_what_is_missing(self):
        del os.environ[bl.KEY_ENV]
        self.assertFalse(self.p.is_available())
        self.assertIn("the API key not set", self.p.unavailable_reason())
        os.environ[bl.KEY_ENV] = "k"
        del os.environ[bl.DOMAIN_ENV]
        self.assertFalse(self.p.is_available())
        self.assertIn("the space not set", self.p.unavailable_reason())
        del os.environ[bl.KEY_ENV]
        self.assertIn("the API key and the space not set", self.p.unavailable_reason())
        os.environ.update({bl.KEY_ENV: "k", bl.DOMAIN_ENV: "d"})
        self.assertTrue(self.p.is_available())

    def test_settings_are_read_through_get_secret_not_os_environ(self):
        seen = []
        old = bl.get_secret
        bl.get_secret = lambda n, d=None: (seen.append(n), {bl.KEY_ENV: "scoped", bl.DOMAIN_ENV: "dom",
                                                            bl.URL_ENV: self.fake.url}.get(n, d))[1]
        self.addCleanup(setattr, bl, "get_secret", old)
        os.environ.clear()
        self.assertTrue(self.p.is_available())
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.LOADED)
        self.assertEqual(self.fake.calls[0][0], "Bearer scoped")
        self.assertIn(bl.URL_ENV, seen)

    def test_json_reply_is_read_too(self):
        self.fake.sse = False
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.LOADED)

    def test_rejected_by_tool_level_key_unknown(self):
        self.fake.body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
            "isError": True, "content": [{"type": "text", "text": json.dumps({"code": "key_unknown", "message": "x"})}]}})
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.REJECTED)

    def test_tool_level_403_without_key_unknown_is_not_a_rejection(self):
        self.fake.body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
            "isError": True, "content": [{"type": "text", "text": json.dumps({"message": "x", "statusCode": 403})}]}})
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.ERROR)

    def test_api_key_text_in_an_error_is_not_a_rejection(self):
        self.fake.body = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"message": "Missing API key"}})
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.ERROR)

    def test_malformed_url_is_error_not_unreachable(self):
        os.environ[bl.URL_ENV] = "not a url"
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.ERROR)
        self.assertIn("malformed URL", self.p.system_prompt_block())

    def test_notice_callback_on_rejected(self):
        got = []
        self.fake.status, self.fake.body = 401, "{}"
        self.p.initialize("s1234567", notice_callback=got.append)
        self.assertEqual(len(got), 1)
        self.assertIn("rejected", got[0].text)

    def test_no_callback_is_fine(self):
        self.fake.status, self.fake.body = 401, "{}"
        self.p.initialize("s1234567")

    def test_unexpected_exception_is_error_with_type(self):
        from brainctx_hermes import client
        old = client.get_started
        def boom(*a): raise KeyError("x")
        client.get_started = boom
        self.addCleanup(setattr, client, "get_started", old)
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.ERROR)
        self.assertIn("KeyError", self.p.system_prompt_block())

    def test_loaded_one_call_with_shape(self):
        self.assertTrue(self.p.is_available())
        self.p.initialize("2026-12-09-abcdefghij-3cffd8")
        self.assertEqual(self.p.state, bl.State.LOADED)
        self.assertEqual(len(self.fake.calls), 1)
        auth, req = self.fake.calls[0]
        self.assertEqual(auth, "Bearer synapse_k")
        self.assertEqual(req["method"], "tools/call")
        self.assertEqual(req["params"]["name"], "get_started")
        self.assertEqual(req["params"]["arguments"],
                         {WORD: "t", "agent": "hermes/3cffd8", "promptBytes": view.room("t", "hermes/3cffd8")})
        self.assertEqual(self.p.system_prompt_block(), self.p.system_prompt_block())
        self.assertEqual(len(self.fake.calls), 1)

    def test_the_text_reaches_the_prompt_as_sent_under_the_header(self):
        self.p.initialize("s1234567")
        self.assertEqual(self.p.system_prompt_block(), f"{view.header('t', 'hermes/234567')}\n{TEXT}")

    def test_the_bytes_asked_for_and_the_header_stay_within_the_cap(self):
        os.environ[bl.DOMAIN_ENV] = "\u00e9\u20ac" * 20
        self.p.initialize("s-\u00e9\u20ac\u00e9\u20ac")
        asked = self.fake.calls[0][1]["params"]["arguments"]["promptBytes"]
        self.fake.view = {"prompt": "x" * asked, "rules": ""}
        self.p.on_session_switch("s-\u00e9\u20ac\u00e9\u20ac")
        self.assertEqual(len(self.p.system_prompt_block().encode()), view.CAP_BYTES)

    def test_a_reply_without_prompt_is_an_error_that_names_the_call(self):
        for reply in ({WORKING: {"rules": []}}, {WORKING: {}, "prompt": ""}, {WORKING: {}, "prompt": 7}):
            self.fake.view = reply
            self.p.initialize("s1234567")
            self.assertEqual(self.p.state, bl.State.ERROR, reply)
            self.assertIn("no prompt", self.p.system_prompt_block())
            self.assertIn("get_started(", self.p.system_prompt_block())

    def test_key_rejected(self):
        for code in (401, 403):
            self.fake.status = code
            self.fake.body = "{}"
            self.p.initialize("s1234567")
            self.assertEqual(self.p.state, bl.State.REJECTED)
            self.assertIn("rejected", self.p.system_prompt_block())

    def test_unreachable_5xx(self):
        self.fake.status = 503
        self.fake.body = "oops"
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.UNREACHABLE)
        self.assertIn("brainctx: could not be reached", self.p.system_prompt_block())
        self.assertIn("get_started", self.p.system_prompt_block())

    def test_unreachable_dead_port(self):
        os.environ[bl.URL_ENV] = "http://127.0.0.1:1/mcp"
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.UNREACHABLE)

    def test_silent_server_is_too_slow(self):
        from brainctx_hermes import client
        old = client.START_TIMEOUT_S
        client.START_TIMEOUT_S = 0.2
        self.addCleanup(setattr, client, "START_TIMEOUT_S", old)
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)  # accepts the connection, never answers
        self.addCleanup(s.close)
        os.environ[bl.URL_ENV] = f"http://127.0.0.1:{s.getsockname()[1]}/mcp"
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.TOO_SLOW)

    def test_error_reply_names_it(self):
        self.fake.body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
            "isError": True, "content": [{"type": "text", "text": "unknown domain nope"}]}})
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.ERROR)
        self.assertIn("unknown domain nope", self.p.system_prompt_block())

    def test_garbage_reply_never_raises(self):
        self.fake.body = "<html>"
        self.p.initialize("s1234567")
        self.assertEqual(self.p.state, bl.State.ERROR)

    def test_refreshed(self):
        self.p.initialize("s1234567")
        self.fake.view = {"prompt": "NEW RULE", "rules": "NEW RULE"}
        self.p.on_session_switch("s7654321", reset=True)
        self.assertEqual(self.p.state, bl.State.LOADED)
        self.assertIn("NEW RULE", self.p.system_prompt_block())
        self.assertEqual(self.fake.calls[-1][1]["params"]["arguments"]["agent"], "hermes/654321")

    def test_refresh_failed_keeps_previous(self):
        self.p.initialize("s1234567")
        before = self.p.system_prompt_block()
        self.fake.status, self.fake.body = 503, "x"
        self.p.on_session_switch("s7654321")
        self.assertEqual(self.p.state, bl.State.LOADED)
        self.assertEqual(self.p.system_prompt_block(), before)

    def test_refresh_failed_without_previous_shows_failure(self):
        self.fake.status, self.fake.body = 503, "x"
        self.p.initialize("s1234567")
        self.p.on_session_switch("s7654321")
        self.assertEqual(self.p.state, bl.State.UNREACHABLE)
        self.assertIn("could not be reached", self.p.system_prompt_block())


if __name__ == "__main__":
    unittest.main()
