import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess as sp
import sync


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        env = patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        env.start()
        self.addCleanup(env.stop)
        self.repo = root / "repo"
        self.origin = root / "origin"
        p = patch.multiple(sync, CONFIG=self.repo, STATE=root / "state", ready=lambda: True)
        p.start()
        self.addCleanup(p.stop)
        sp.run(["git", "init", "-q", "-b", "main", self.repo], check=True)
        sp.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True)
        sync.git("config", "user.name", "Test")
        sync.git("config", "user.email", "test@example.org")
        self.cfg = self.repo / "printer.cfg"
        self.cfg.write_text("original\n")
        sync.git("add", "printer.cfg")
        sync.git("commit", "-m", "initial")
        sync.git("remote", "add", "origin", str(self.origin))
        sync.git("push", "origin", "main")

    def test_roundtrip(self):
        self.cfg.write_text("changed\n")
        sync.sync("push", sync.review()["token"], "Change")
        self.assertEqual(sync.remote(), sync.review()["head"])
        sync.git("switch", "-c", "upstream")
        self.cfg.write_text("new\n")
        sync.git("commit", "-am", "Remote")
        sync.git("push", "origin", "HEAD:main")
        sync.git("switch", "main")
        inc = sync.incoming()
        self.cfg.write_text("local\n")
        with self.assertRaises(RuntimeError):
            sync.sync("pull", sync.review()["token"], tip=inc["tip"])
        with self.assertRaises(RuntimeError):
            sync.sync("push", sync.review()["token"], "Conflict")
        self.assertEqual(self.cfg.read_text(), "local\n")
        sync.git("restore", "printer.cfg")
        sync.sync("pull", sync.review()["token"], tip=inc["tip"])
        self.assertEqual(self.cfg.read_text(), "new\n")

    def test_guards(self):
        token = sync.review()["token"]
        self.cfg.write_text("edited\n")
        with self.assertRaises(RuntimeError):
            sync.sync("push", token, "Stale")
        self.cfg.write_text("password: test\n")
        self.assertFalse(sync.review()["safe"])
        self.cfg.write_text("original\n")
        (self.repo / "secret.txt").write_text("private")
        self.assertFalse(sync.review()["safe"])

    def test_untracked_menu_prevents_partial_release(self):
        menu = self.repo / ".theme/navi.json"
        menu.parent.mkdir()
        menu.write_text("[]")
        self.cfg.write_text("calibration")
        result = sync.review()
        self.assertFalse(result["safe"])
        self.assertIn("?? .theme/navi.json", result["files"])
        self.assertIn("+calibration", result["diff"])
