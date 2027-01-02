"""ugglr/brainlink#1107: a session's start waits longer than other calls, and slow is not unreachable."""
import contextlib
import io
import os
import socket
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

import test_provider as tp

bl = tp.bl
client = bl.client
DEAD = "http://127.0.0.1:1/mcp"


class Base(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self._env)))
        os.environ.update({bl.KEY_ENV: "k", bl.DOMAIN_ENV: "t"})
        tp.SAVED["config"].clear()
        tp.SAVED["env"].clear()

    def late(self, delay):
        """A server that answers after `delay` seconds."""
        fake = tp.Fake()
        self.addCleanup(fake.close)
        handle = fake.srv.RequestHandlerClass.do_POST

        def slow(h):
            time.sleep(delay)
            with contextlib.suppress(OSError):     # the client may have hung up
                handle(h)
        fake.srv.RequestHandlerClass.do_POST = slow
        os.environ[bl.URL_ENV] = fake.url
        return fake

    def limits(self, other, start):
        for name, value in (("TIMEOUT_S", other), ("START_TIMEOUT_S", start)):
            p = mock.patch.object(client, name, value)
            p.start()
            self.addCleanup(p.stop)

    def setup_says(self, url):
        with tempfile.TemporaryDirectory() as home, contextlib.redirect_stdout(io.StringIO()) as out, \
                mock.patch("getpass.getpass", return_value="k"), \
                mock.patch("builtins.input", side_effect=["t", url]):
            bl.BrainctxProvider().post_setup(home, {})
        return out.getvalue()


class LimitTest(Base):
    def test_the_limits(self):
        self.assertEqual((client.START_TIMEOUT_S, client.TIMEOUT_S), (20, 5))

    def test_session_start_and_setup_wait_past_the_other_limit(self):
        fake = self.late(0.4)
        self.limits(0.1, 5)
        p = bl.BrainctxProvider()
        p.initialize("s1234567")
        self.assertEqual(p.state, bl.State.LOADED)
        self.assertIn("Connected", self.setup_says(fake.url))
        with self.assertRaises(client.TooSlow):
            client.call_tool(fake.url, "k", "get_page", {}, timeout=10)

    def test_a_refetch_in_the_middle_of_a_chat_keeps_the_short_limit(self):
        self.late(0.4)
        self.limits(0.1, 5)
        p = bl.BrainctxProvider()
        p.initialize("s1234567")
        with mock.patch.object(client, "get_started", wraps=client.get_started) as spy:
            p.on_session_switch("s2", reason="compression")
            p.on_session_switch("s2", reset=False, rewound=True)   # /undo
            p.on_session_switch("s3", reset=True, reason="new_session")
        self.assertEqual([c.args[5] for c in spy.call_args_list], [0.1, 0.1, 5])
        self.assertEqual(p.state, bl.State.LOADED)


class MessageTest(Base):
    def notice(self):
        p = bl.BrainctxProvider()
        p.initialize("s1234567")
        return p.state, p.system_prompt_block()

    def assert_slow(self):
        state, text = self.notice()
        self.assertEqual(state, bl.State.TOO_SLOW)
        self.assertIn("too slow to answer, so no memory was loaded", text)
        self.assertNotIn("reached", text)
        said = self.setup_says(os.environ.get(bl.URL_ENV, DEAD))
        self.assertIn(f"too slow to answer, so the key and {tp.WORD} were not checked", said)
        self.assertNotIn("offline", said)

    def test_a_late_answer(self):
        self.late(0.4)
        self.limits(0.1, 0.1)
        self.assert_slow()

    def test_every_shape_of_timeout(self):
        os.environ[bl.URL_ENV] = DEAD
        for error in (TimeoutError(), socket.timeout(), urllib.error.URLError(TimeoutError()),
                      urllib.error.URLError(socket.timeout())):
            with self.subTest(error=repr(error)), mock.patch("urllib.request.urlopen", side_effect=error):
                self.assert_slow()                          # the connect
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.side_effect = error
            with self.subTest(read=repr(error)), mock.patch("urllib.request.urlopen", return_value=resp):
                self.assert_slow()                          # the read

    def test_a_refused_connection(self):
        os.environ[bl.URL_ENV] = DEAD
        state, text = self.notice()
        self.assertEqual(state, bl.State.UNREACHABLE)
        self.assertIn("could not be reached, so no memory was loaded", text)
        said = self.setup_says(DEAD)
        self.assertIn(f"could not be reached (offline?), so the key and {tp.WORD} were not checked", said)


if __name__ == "__main__":
    unittest.main()
