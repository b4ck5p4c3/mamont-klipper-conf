import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import firmware as fw
import recovery


class RecoveryTest(unittest.TestCase):
    def test_offline(self):
        module = runpy.run_path(str(Path(__file__).with_name("mamont")))
        with patch.object(fw, "status", side_effect=RuntimeError), \
                patch.object(fw, "query", side_effect=OSError), \
                patch.object(module["sync"], "review", return_value={"files": []}):
            result = module["snapshot"]()
            self.assertTrue(result["firmware"]["offline"])
            self.assertFalse(result["firmware"]["idle"])
            self.assertIsNone(result["plan"])

    def test_retention_and_archive(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(fw, "STATE", Path(tmp)):
            import os
            roots = []
            for i in range(7):
                root = Path(tmp) / f"build-{i:08d}"
                roots.append(root)
                info = dict(source="older" if i == 0 else "current", boards={})
                for name, (_, _, _, offset) in fw.BOARDS.items():
                    image = root / name / ("klipper.bin" if offset else "klipper.elf")
                    image.parent.mkdir(parents=True)
                    image.write_bytes(b"firmware")
                    cfg = image.parent / "config"
                    cfg.write_bytes(b"settings")
                    info["boards"][name] = dict(address=name, sha256=fw.digest(image), config=fw.digest(cfg))
                manifest = root / "manifest.json"
                manifest.write_text(json.dumps(info))
                os.utime(manifest, (i, i))
            (roots[1] / "before-test").mkdir()
            (roots[2] / "SB2040" / "notes").write_text("keep")
            (roots[3] / "Octopus" / "klipper.bin").write_bytes(b"corrupt")
            recovery.prune()
            self.assertEqual([i for i, root in enumerate(roots) if not root.exists()], [4])
            with self.assertRaises(ValueError):
                recovery.archive(roots[3].name)
            with zipfile.ZipFile(io.BytesIO(recovery.archive(roots[2].name))) as bundle:
                self.assertEqual(len(bundle.namelist()), 5)
                self.assertNotIn("SB2040/notes", bundle.namelist())
                self.assertIsNone(bundle.testzip())
