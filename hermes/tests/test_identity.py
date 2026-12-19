"""The install's name (plugin.yaml beside the code) and everything that follows from it.

Each test loads a fresh copy of this plugin's code into a folder of its own, with a
plugin.yaml of the name under test, so it does not depend on what this folder is called.
"""
import contextlib
import importlib.util
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_provider as tp  # noqa: F401  (stubs agent.* and hermes_cli)
from test_skills import FakeBrain, skill_text  # noqa: E402

CODE = tp._root                                   # the folder under test
REPO = Path(__file__).resolve().parent.parent.parent
PY = ("__init__.py", "client.py", "skills.py", "view.py")
OLD, NEW = "brainlink", "brainctx"
_ids = itertools.count(1)


class IdentityTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.addCleanup(lambda: [sys.modules.pop(k) for k in list(sys.modules) if k.startswith("hx_")])

    def copy(self, name, folder="plug", yaml=None):
        """A copy of the code in a folder called `folder`, claiming to be `name`."""
        d = self.tmp / str(next(_ids)) / folder
        d.mkdir(parents=True)
        for f in PY:
            shutil.copy(CODE / f, d / f)
        if yaml is not False:
            (d / "plugin.yaml").write_text(yaml if yaml is not None else f"name: {name}\nversion: 0.2.0\n")
        return d

    def load(self, name=None, folder="plug", path=None, **kw):
        d = path or self.copy(name, folder, **kw)
        mod = f"hx_{next(_ids)}"
        spec = importlib.util.spec_from_file_location(mod, d / "__init__.py", submodule_search_locations=[str(d)])
        m = importlib.util.module_from_spec(spec)
        sys.modules[mod] = m
        spec.loader.exec_module(m)
        return m

    def env(self, **kv):
        p = mock.patch.dict(os.environ, kv, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def server(self):
        f = tp.Fake()
        self.addCleanup(f.close)
        return f

    def brain(self):
        b = FakeBrain()
        self.addCleanup(b.close)
        return b

    def sync(self, m, brain, home, key="k"):
        m.skills.sync(brain.url, key, "d", "hermes/abc123", str(home))
        return m.skills.take_pending(brain.url, "d", str(home))

    def home(self):
        h = self.tmp / f"home{next(_ids)}"
        h.mkdir()
        return h

    # --- the name ---
    def test_name_comes_from_plugin_yaml_through_links_and_other_folder_names(self):
        for yaml_name in (OLD, NEW):
            for folder in ("hermes", "brainlink", "brainctx", "whatever"):
                m = self.load(yaml_name, folder)
                self.assertEqual((m.client.NAME, m.BrainctxProvider().name), (yaml_name, yaml_name), folder)
            real = self.copy(yaml_name, "real")
            for link in (OLD, NEW, "hermes"):
                ln = real.parent / link
                ln.symlink_to(real, target_is_directory=True)
                self.assertEqual(self.load(path=ln).client.NAME, yaml_name, link)

    def test_an_unknown_or_missing_name_is_an_error_when_loading(self):
        for yaml in ("name: other\n", "version: 1\n", False):
            with self.assertRaises(Exception, msg=repr(yaml)) as cm:
                self.load(OLD, yaml=yaml)
            for word in ("plugin.yaml", OLD, NEW):
                self.assertIn(word, str(cm.exception))

    # --- settings ---
    def test_schema_and_setting_names_follow_the_install(self):
        for name, prefix in ((OLD, "BRAINLINK_"), (NEW, "BRAINCTX_")):
            m = self.load(name)
            schema = m.BrainctxProvider().get_config_schema()
            self.assertEqual([c["env_var"] for c in schema], [prefix + s for s in ("API_KEY", "DOMAIN", "URL")])
            self.assertEqual((m.KEY_ENV, m.DOMAIN_ENV, m.URL_ENV), tuple(c["env_var"] for c in schema))

    def test_old_install_with_only_old_settings_works(self):
        srv, m = self.server(), self.load(OLD)
        self.env(BRAINLINK_API_KEY="old_key", BRAINLINK_DOMAIN="t", BRAINLINK_URL=srv.url)
        p = m.BrainctxProvider()
        self.assertTrue(p.is_available())
        p.initialize("s1234567")
        self.assertEqual(p.state, m.State.LOADED)
        self.assertEqual(srv.calls[0][0], "Bearer old_key")
        self.assertIn("USER RULE", p.system_prompt_block())

    def test_old_install_ignores_new_settings_in_the_environment(self):
        srv, m = self.server(), self.load(OLD)
        self.env(BRAINLINK_API_KEY="old_key", BRAINLINK_DOMAIN="t", BRAINLINK_URL=srv.url,
                 BRAINCTX_API_KEY="new_key", BRAINCTX_DOMAIN="other", BRAINCTX_URL="http://127.0.0.1:1/mcp")
        p = m.BrainctxProvider()
        p.initialize("s1234567")
        self.assertEqual(p.state, m.State.LOADED)
        self.assertEqual([c[0] for c in srv.calls], ["Bearer old_key"])
        self.assertEqual(srv.calls[0][1]["params"]["arguments"]["domain"], "t")
        # nothing is mixed in the other direction either
        self.env(BRAINCTX_API_KEY="k", BRAINCTX_DOMAIN="t")
        self.assertFalse(m.BrainctxProvider().is_available())

    def test_new_install_ignores_old_settings(self):
        m = self.load(NEW)
        self.env(BRAINLINK_API_KEY="k", BRAINLINK_DOMAIN="t")
        self.assertFalse(m.BrainctxProvider().is_available())

    def test_setup_writes_and_names_per_install(self):
        for name in (OLD, NEW):
            srv, m = self.server(), self.load(name)
            tp.SAVED["config"].clear(), tp.SAVED["env"].clear()
            home, cfg = self.home(), {}
            self.env()
            with mock.patch("getpass.getpass", return_value="k"), \
                    mock.patch("builtins.input", side_effect=["dom", srv.url]), contextlib.redirect_stdout(io.StringIO()):
                m.BrainctxProvider().post_setup(str(home), cfg)
            prefix = name.upper() + "_"
            self.assertEqual(sorted(tp.SAVED["env"]), sorted(prefix + s for s in ("API_KEY", "DOMAIN", "URL")))
            self.assertEqual(cfg["memory"]["provider"], name)
            self.assertEqual(cfg["skills"]["create_dir"], str(home / f"skills-{name}"))

    def test_the_notice_key_is_the_name(self):
        for name in (OLD, NEW):
            srv, m = self.server(), self.load(name)
            srv.status, srv.body = 401, "{}"
            self.env(**{f"{name.upper()}_API_KEY": "k", f"{name.upper()}_DOMAIN": "t", f"{name.upper()}_URL": srv.url})
            got = []
            m.BrainctxProvider().initialize("s1234567", notice_callback=got.append)
            self.assertEqual([n.key for n in got], [name])

    # --- files ---
    def test_state_file_locks_and_skills_folder_per_install(self):
        for name in (OLD, NEW):
            m, brain, home = self.load(name), self.brain(), self.home()
            self.assertEqual((m.skills.STATE_FILE, m.skills.LOCK_FILE, m.skills.SYNC_LOCK_FILE, m.skills.SKILLS_DIR),
                             (f"{name}-skills.json", f"{name}-skills.lock", f"{name}-skills.sync.lock", f"skills-{name}"))
            d = home / m.skills.SKILLS_DIR / "alpha"
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(skill_text("alpha"))
            brain.put("beta", skill_text("beta"))
            self.sync(m, brain, home)
            self.assertEqual(sorted(p.name for p in home.iterdir()),
                             sorted([f"{name}-skills.json", f"{name}-skills.lock", f"{name}-skills.sync.lock", f"skills-{name}"]))
            self.assertTrue((home / f"skills-{name}" / name / "beta" / "SKILL.md").exists())

    def test_an_old_state_file_survives_the_update_without_touching_a_page(self):
        brain, home = self.brain(), self.home()
        m1 = self.load(OLD, "brainlink")
        d = home / "skills-brainlink" / "alpha"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(skill_text("alpha"))
        brain.put("beta", skill_text("beta"))
        self.sync(m1, brain, home)
        before = (home / "brainlink-skills.json").read_bytes()
        brain.calls.clear()
        m2 = self.load(OLD, "brainlink")                      # the updated code, same name
        self.assertEqual(self.sync(m2, brain, home), "")
        self.assertEqual([n for n, _ in brain.calls], ["list_pages"])
        self.assertEqual((home / "brainlink-skills.json").read_bytes(), before)
        modes = [r["mode"] for r in json.loads(before)["scopes"][m2.skills._scope_key(brain.url, "d")]["skills"].values()]
        self.assertEqual(set(modes), {"synced"})

    # --- a bot key ---
    def test_bot_key_with_nothing_to_upload_downloads_and_says_nothing(self):
        m, brain, home = self.load(NEW), self.brain(), self.home()
        brain.bot_key = True
        brain.put("beta", skill_text("beta"))
        self.assertEqual(self.sync(m, brain, home, "bot"), "")
        self.assertTrue((home / "skills-brainctx" / "brainctx" / "beta" / "SKILL.md").exists())
        self.assertEqual(brain.count("create_page") + brain.count("update_page"), 0)

    def test_bot_key_with_a_local_skill_stops_before_any_download_once_then_a_full_key_finishes(self):
        m, brain, home = self.load(NEW), self.brain(), self.home()
        brain.bot_key = True
        d = home / "skills-brainctx" / "zeta"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(skill_text("zeta"))
        brain.put("aaa", skill_text("aaa"))                       # sorts before the local skill
        note = self.sync(m, brain, home, "bot")
        self.assertEqual(note.count("bot key"), 1)
        self.assertEqual(brain.count("get_page"), 0)
        self.assertFalse((home / "skills-brainctx" / "brainctx").exists())
        n = len(brain.calls)
        self.assertEqual(self.sync(m, brain, home, "bot"), "")     # no retry with the same key
        self.assertEqual(len(brain.calls), n)
        brain.bot_key = False
        self.assertEqual(self.sync(m, brain, home, "full"), "")
        self.assertTrue((home / "skills-brainctx" / "brainctx" / "aaa" / "SKILL.md").exists())
        self.assertIn("zeta", brain.pages)

    # --- what is read ---
    def test_a_new_install_shows_brainlink_nowhere(self):
        srv, brain, home, m = self.server(), self.brain(), self.home(), self.load(NEW)
        seen = [json.dumps(m.BrainctxProvider().get_config_schema()), m.BrainctxProvider().unavailable_reason()]
        self.env(BRAINCTX_API_KEY="k", BRAINCTX_DOMAIN="t", BRAINCTX_URL=srv.url)
        p = m.BrainctxProvider()
        p.initialize("s1234567")
        seen.append(p.system_prompt_block())
        for status, body in ((401, "{}"), (200, "not json"), (500, "{}")):
            srv.status, srv.body = status, body
            q = m.BrainctxProvider()
            q.initialize("s1234567")
            seen.append(q.system_prompt_block())
        srv.status = 200
        srv.body = None
        with contextlib.redirect_stdout(io.StringIO()) as out, mock.patch("getpass.getpass", return_value="k"), \
                mock.patch("builtins.input", side_effect=["dom", srv.url]):
            m.BrainctxProvider().post_setup(str(home), {})
        seen.append(out.getvalue())
        brain.bot_key = True
        d = home / "skills-brainctx" / "zeta"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(skill_text("zeta"))
        seen.append(self.sync(m, brain, home, "bot"))
        for f in home.rglob("*"):
            seen.append(f.name + (f.read_text() if f.is_file() else ""))
        self.assertNotIn("brainlink", "\n".join(seen).lower())

    def test_an_old_install_reads_brainctx_in_prompt_and_notices(self):
        srv, brain, home, m = self.server(), self.brain(), self.home(), self.load(OLD)
        self.env(BRAINLINK_API_KEY="k", BRAINLINK_DOMAIN="t", BRAINLINK_URL=srv.url)
        seen = []
        for status, body in ((200, None), (401, "{}"), (200, "not json")):
            srv.status, srv.body = status, body
            p = m.BrainctxProvider()
            p.initialize("s1234567")
            seen.append(p.system_prompt_block())
        brain.bot_key = True
        d = home / "skills-brainlink" / "zeta"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(skill_text("zeta"))
        seen.append(self.sync(m, brain, home, "bot"))
        self.assertNotIn("brainlink", "\n".join(seen).lower())

    # --- the two folders ---
    def test_the_two_folders_are_identical_and_named(self):
        a, b = REPO / "hermes", REPO / "hermes-brainctx"
        if not (a.is_dir() and b.is_dir()):
            self.skipTest("run from a checkout with both folders")
        for f in PY:
            self.assertEqual((a / f).read_bytes(), (b / f).read_bytes(), f)
        self.assertEqual(self.load(path=a).client.NAME, OLD)
        self.assertEqual(self.load(path=b).client.NAME, NEW)

    def test_the_whole_suite_passes_for_each_folder(self):
        if os.environ.get("HERMES_PLUGIN"):
            self.skipTest("already the nested run")
        here = Path(__file__).resolve().parent
        for d in (REPO / "hermes", REPO / "hermes-brainctx"):
            if not d.is_dir() or d.resolve() == CODE.resolve():
                continue
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(here)], cwd=here,
                               env={**os.environ, "HERMES_PLUGIN": str(d)}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{d.name}\n{r.stderr[-1500:]}")


if __name__ == "__main__":
    unittest.main()
