import runpy
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import firmware as fw


class AutomaticBuild(TestCase):
    def test_update_once_when_idle(self):
        worker = runpy.run_path(str(Path(__file__).with_name("mamont")))["auto_build"]
        with tempfile.TemporaryDirectory() as tmp, patch.object(fw, "STATE", Path(tmp)), \
                patch.object(fw, "source", return_value="new"), \
                patch.object(fw, "query", return_value={"software_version": "new", "queued_jobs":[]}), patch.object(fw,"maintenance_window"), \
                patch.object(fw, "status", side_effect=[{"idle": False}, {"idle": True}]), \
                patch.object(fw, "build") as build, patch.object(fw, "review_build") as verify, \
                patch.object(fw, "update") as flash, patch("time.sleep", side_effect=[None]*3+[StopIteration]):
            work = Path(tmp) / "build-abcdefgh"
            work.mkdir()
            manifest = work / "manifest.json"
            manifest.write_text('{"source":"old"}')

            def complete(progress):
                manifest.write_text('{"source":"new"}')
                return work

            build.side_effect = complete
            with self.assertRaises(StopIteration):
                worker()
            build.assert_called_once()
            verify.assert_called_once_with(work.name)
            flash.assert_not_called()

    def test_full_update_notification(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(fw, "STATE", Path(tmp)):
            module = runpy.run_path(str(Path(__file__).with_name("mamont")))
            event = dict(application="full", complete=True, message="Error updating system")
            msg = dict(method="notify_update_response", params=[event])
            module["update_event"](msg)
            self.assertFalse(module["pending"].exists())
            event["message"] = "Full Update Complete"
            module["update_event"](msg)
            self.assertTrue(module["pending"].exists())

    def test_print_guard(self):
        from mamont_guard import PrintGuard
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp, patch.object(fw, "STATE", Path(tmp)), \
                patch.object(fw, "ready"), patch.object(fw, "query") as query:
            status = {"mamont_guard":{"enabled":True}, "virtual_sdcard":{"is_active":False}}
            data = {"status":status, "queued_jobs":[]}
            query.return_value = data
            guard = PrintGuard(Mock())
            guard.path = Path(tmp) / "print.lock"
            cmd = Mock(error=RuntimeError)
            original = Mock()
            start = guard.guard(original)
            with fw.maintenance_window():
                with self.assertRaisesRegex(RuntimeError, "Firmware maintenance"):
                    start(cmd)
                original.assert_not_called()
            start(cmd)
            original.assert_called_once_with(cmd)
            for busy in ["active", "queue", "missing"]:
                data["queued_jobs"] = [1] if busy == "queue" else []
                status["virtual_sdcard"]["is_active"] = busy == "active"
                status["mamont_guard"]["enabled"] = busy != "missing"
                with self.assertRaises(RuntimeError), fw.maintenance_window():
                    self.fail("Unsafe maintenance window")

            def concurrent_start(gcmd):
                with self.assertRaises(BlockingIOError), fw.maintenance_window():
                    self.fail("Build raced with print start")
            guard.guard(concurrent_start)(cmd)
