"""ugglr/brainlink#972: hermes-brainctx says space. The hermes folder, for installs under the old
name, is left as it was, so these load hermes-brainctx whatever folder the other tests run on."""
import contextlib
import io
import json
import re
import unittest
from unittest import mock

import test_identity as ti
import test_provider as tp
from test_skills import skill_text

NEW_DIR = ti.REPO / "hermes-brainctx"


NEW_REPLY = {"guidance": "start",
             "you": {"rules": [{"content": "USER RULE"}]},
             "workingSpace": {"slug": "t", "rules": [{"content": "T RULE"}]},
             "otherSpaces": ["beta"]}
# What a server that does not know `space` answers: it drops the argument, so only the map.
NO_SPACE_REPLY = {"guidance": "call again", "you": {"rules": [{"content": "USER RULE"}]}, "otherDomains": ["t"]}


class SpaceTest(ti.Helpers):
    def server(self):
        f = super().server()
        f.view = NEW_REPLY
        return f

    def load_new(self):
        return self.load(path=NEW_DIR)

    def loaded(self, m, srv, **settings):
        self.env(BRAINCTX_API_KEY="k", BRAINCTX_URL=srv.url, **settings)
        p = m.BrainctxProvider()
        p.initialize("s1234567")
        return p

    def test_a_server_that_drops_space_loads_nothing_and_syncs_no_skills(self):
        srv, m, home = self.server(), self.load_new(), self.home()
        srv.view = NO_SPACE_REPLY
        self.env(BRAINCTX_API_KEY="k", BRAINCTX_URL=srv.url, BRAINCTX_SPACE="t")
        p = m.BrainctxProvider()
        p.initialize("s1234567", hermes_home=str(home), agent_context="primary")
        p.on_session_end([])
        self.assertEqual(p.state, m.State.NO_SPACE)
        self.assertIn("did not load space 't'", p.system_prompt_block())
        self.assertNotIn("USER RULE", p.system_prompt_block())
        self.assertEqual([c[1]["params"]["name"] for c in srv.calls], ["get_started"])
        with contextlib.redirect_stdout(io.StringIO()) as out, mock.patch("getpass.getpass", return_value="k"), \
                mock.patch("builtins.input", side_effect=["t", srv.url]):
            tp.SAVED["env"].clear()
            m.BrainctxProvider().post_setup(str(home), {})
        self.assertIn("Nothing was changed", out.getvalue())
        self.assertEqual(tp.SAVED["env"], {})

    def test_a_server_rolled_back_mid_session_stops_the_skill_sync(self):
        srv, m, home = self.server(), self.load_new(), self.home()
        self.env(BRAINCTX_API_KEY="k", BRAINCTX_URL=srv.url, BRAINCTX_SPACE="t")
        p = m.BrainctxProvider()
        p.initialize("s1234567", hermes_home=str(home), agent_context="primary")
        p._sync_thread.join()
        srv.view = NO_SPACE_REPLY
        p.on_session_switch("s7654321")
        srv.calls.clear()
        p.on_session_end([])
        self.assertEqual((p.state, srv.calls), (m.State.NO_SPACE, []))

    def test_the_space_setting_new_name_first(self):
        srv, m = self.server(), self.load_new()
        for settings, want in (({"BRAINCTX_SPACE": "one"}, "one"), ({"BRAINCTX_DOMAIN": "two"}, "two"),
                               ({"BRAINCTX_SPACE": "one", "BRAINCTX_DOMAIN": "two"}, "one")):
            srv.calls.clear()
            self.assertEqual(self.loaded(m, srv, **settings).state, m.State.LOADED, settings)
            self.assertEqual(srv.calls[0][1]["params"]["arguments"], {"space": want, "agent": "hermes/234567"})
        self.env(BRAINCTX_API_KEY="k", BRAINLINK_DOMAIN="t", BRAINLINK_SPACE="t")
        self.assertFalse(m.BrainctxProvider().is_available())

    def test_skill_sync_sends_space(self):
        brain, m, home = self.brain(), self.load_new(), self.home()
        d = home / "skills-brainctx" / "alpha"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(skill_text("alpha"))
        self.sync(m, brain, home)
        self.assertTrue(brain.calls)
        for name, args in brain.calls:
            self.assertEqual((args.get("space"), "domain" in args), ("d", False), name)

    def test_nothing_it_says_has_the_old_word(self):
        srv, brain, home, m = self.server(), self.brain(), self.home(), self.load_new()
        seen = [json.dumps(m.BrainctxProvider().get_config_schema()), m.BrainctxProvider().unavailable_reason()]
        seen.append(self.loaded(m, srv, BRAINCTX_SPACE="t").system_prompt_block())
        for srv.status, srv.body in ((401, "{}"), (200, "not json"), (500, "{}")):
            seen.append(self.loaded(m, srv, BRAINCTX_SPACE="t").system_prompt_block())
        self.env()
        for srv.status, srv.body, space in ((200, None, ""), (200, None, "t"), (200, "not json", "t"),
                                            (401, "{}", "t"), (500, "{}", "t")):
            with contextlib.redirect_stdout(io.StringIO()) as out, mock.patch("getpass.getpass", return_value="k"), \
                    mock.patch("builtins.input", side_effect=[space, srv.url]) as asked:
                m.BrainctxProvider().post_setup(str(home), {})
            seen += [out.getvalue(), *(str(c.args[0]) for c in asked.call_args_list)]
        self.assertIn("Connected to brainctx.", "".join(seen))
        d = home / "skills-brainctx" / "zeta"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(skill_text("zeta"))
        brain.bot_key = True
        seen.append(self.sync(m, brain, home, "bot"))
        seen.append((NEW_DIR / "plugin.yaml").read_text())
        seen.append(re.sub(r"BRAIN(CTX|LINK)_DOMAIN", "", (NEW_DIR / "README.md").read_text()))
        for text in seen:
            self.assertNotIn("domain", text.lower())

    def test_setup_asks_for_a_space_and_writes_the_new_name(self):
        srv, m, home = self.server(), self.load_new(), self.home()
        tp.SAVED["env"].clear()
        self.env(BRAINCTX_DOMAIN="kept", BRAINCTX_API_KEY="k", BRAINCTX_URL=srv.url)
        with contextlib.redirect_stdout(io.StringIO()), mock.patch("getpass.getpass", return_value=""), \
                mock.patch("builtins.input", side_effect=["", ""]):
            m.BrainctxProvider().post_setup(str(home), {})
        self.assertEqual(tp.SAVED["env"]["BRAINCTX_SPACE"][0], "kept")
        self.assertNotIn("BRAINCTX_DOMAIN", tp.SAVED["env"])
        self.assertEqual([c["env_var"] for c in m.BrainctxProvider().get_config_schema()],
                         ["BRAINCTX_API_KEY", "BRAINCTX_SPACE", "BRAINCTX_URL"])


if __name__ == "__main__":
    unittest.main()
