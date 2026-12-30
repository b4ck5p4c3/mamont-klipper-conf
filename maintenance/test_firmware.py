from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
import tempfile
import json
import firmware as fw


class PlanTest(TestCase):
    def test_order_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(fw, 'STATE', Path(tmp)), \
                patch.object(fw, 'CONFIG', Path(__file__).resolve().parents[1]), \
                patch.object(fw, 'ready') as ready:
            root = Path(tmp) / "build-abcdefgh"
            boards = {}
            for name, (_, model, _, offset) in fw.BOARDS.items():
                image = root / name / ("klipper.bin" if offset else "klipper.elf")
                image.parent.mkdir(parents=True)
                image.write_bytes(b'example')
                cfg = fw.CONFIG / "firmware-build-config" / f"klipper-{model}.config"
                boards[name] = dict(address=name, version="old", sha256=fw.digest(image), config=fw.digest(cfg))
            info = dict(boards=boards, source="new")
            (root / "manifest.json").write_text(json.dumps(info))
            ready.return_value = info
            self.assertEqual([x[0] for x in fw.plan(root.name)], ["SB2040", "Cartographer", "Octopus", "OrangePi"])
            for board in boards.values():
                board["version"] = "new"
            self.assertEqual(fw.plan(root.name), [])
            image.write_bytes(b'changed')
            with self.assertRaises(RuntimeError):
                fw.plan(root.name)

    def test_confirmation(self):
        with patch.object(fw, "review_build", return_value={"boards":["Octopus"], "token":"latest"}), \
                patch.object(fw, "service") as service:
            with self.assertRaisesRegex(RuntimeError, "Verify"):
                fw.update("build-abcdefgh", "stale")
            service.assert_not_called()

    def test_matching_build_is_noop(self):
        with patch.object(fw, "review_build", return_value={"boards":[]}), \
                patch.object(fw, "service") as service:
            self.assertEqual(fw.update("build-abcdefgh", "reviewed"), [])
            service.assert_not_called()

    def test_flash_order_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(fw, "STATE", Path(tmp)), \
                patch.object(fw, "CONFIG", Path(tmp)), patch.object(fw, "FLASH", Path(__file__)), \
                patch.object(fw, "query", return_value={"software_version":"new"}), patch.object(fw, "source", return_value="new"), patch.object(fw, "service") as service, \
                patch.object(fw, "plan") as plan, patch.object(fw.sp, "run") as run, \
                patch.object(fw.sp, "check_output", return_value="path=/opt/mamont/host-mcu ;"), \
                patch.object(fw, "status", return_value={"boards":{"host":{"version":"new"}}}), \
                patch.object(fw.time, "sleep"), patch.object(Path, "exists", return_value=True):
            work = Path(tmp) / "build-abcdefgh"
            work.mkdir()
            (work / "manifest.json").write_text("{}")
            (Path(tmp) / "host-mcu").write_bytes(b"old")
            image = work / "image"
            image.write_bytes(b"new")
            plan.return_value = [(name, name, image) for name in fw.BOARDS]
            token = fw.review_build(work.name)["token"]
            run.side_effect = RuntimeError("offline")
            with self.assertRaisesRegex(RuntimeError, "SB2040"):
                fw.update(work.name, token)
            service.assert_called_once_with("klipper", "stop")
            service.reset_mock()
            run.reset_mock(side_effect=True)
            self.assertEqual(fw.update(work.name, token), list(fw.BOARDS))
            self.assertEqual([c.args[0][-3] for c in run.call_args_list], list(fw.BOARDS)[:3])
            self.assertEqual([c.args for c in service.call_args_list],
                             [("klipper","stop"), ("klipper-mcu","restart"), ("klipper","start")])
            self.assertEqual((Path(tmp) / "host-mcu").read_bytes(), b"new")
            backups = list(work.glob("before-*/klipper_mcu"))
            self.assertEqual(len(backups), 2)
            for binary in backups:
                self.assertEqual(binary.read_bytes(), b"old")
            backups[-1].replace(Path(tmp) / "host-mcu")
            self.assertEqual((Path(tmp) / "host-mcu").read_bytes(), b"old")
