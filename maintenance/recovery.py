"""Retain reproducible MCU builds and export only checksummed binaries."""
import hashlib
import io
import json
import re
import shutil
import zipfile

import firmware as fw


def builds():
    for path in sorted(fw.STATE.glob("build-*/manifest.json"),
                       key=lambda p: p.stat().st_mtime, reverse=True):
        root = path.parent
        if not re.fullmatch(r"build-[a-z0-9_]{8}", root.name) or root.is_symlink():
            continue
        try:
            if path.is_symlink():
                continue
            info = json.loads(path.read_text())
            images = {}
            for name, (_, _, _, offset) in fw.BOARDS.items():
                image = root / name / ("klipper.bin" if offset else "klipper.elf")
                if image.is_symlink() or image.parent.is_symlink():
                    break
                record = info["boards"][name]
                if not image.is_file() or not 0 < image.stat().st_size <= 8_000_000 or not isinstance(record["address"], str):
                    break
                if fw.digest(image) != record["sha256"] or fw.digest(image.parent / "config") != record["config"]:
                    break
                images[name] = image
            if len(images) == len(fw.BOARDS) and isinstance(info["source"], str):
                yield root, info, images
        except (OSError, KeyError, TypeError, ValueError):
            continue


def prune():
    # Keep two builds per source and configuration. Never touch pre-flash backups.
    counts = {}
    for root, info, images in builds():
        key = (info["source"], tuple((info["boards"][n]["address"], info["boards"][n]["config"])
                                     for n in images))
        counts[key] = counts.get(key, 0) + 1
        if counts[key] <= 2 or {p.name for p in root.iterdir()} != set(images) | {"manifest.json"}:
            continue
        if all(all(f.is_file() and not f.is_symlink() and f.name in
                   {image.name, "config", "klipper.dict", "make.log", "defconfig"}
                   for f in image.parent.iterdir()) for image in images.values()):
            shutil.rmtree(root)


def archive(build_id):
    for root, info, images in builds():
        if root.name != build_id:
            continue
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr("manifest.json", json.dumps(info, indent=2))
            for name, image in images.items():
                data = image.read_bytes()
                fw.require(hashlib.sha256(data).hexdigest() == info["boards"][name]["sha256"],
                           "Image changed")
                out.writestr(name + "/" + image.name, data)
        return buf.getvalue()
    raise ValueError("No verified build")
