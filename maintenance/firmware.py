"""Build Mamont firmware in isolated output directories. Never flash during build."""
import hashlib
import fcntl
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile
import time
from urllib.request import Request, urlopen

HOME = Path.home()
CONFIG = HOME / "printer_data/config"
KALICO = HOME / "klipper"
STATE = HOME / ".local/state/mamont"
FLASH = HOME / "katapult/scripts/flashtool.py"
# The Octopus carries can0. Flash it after both downstream nodes.
BOARDS = {
    "SB2040": ("mcu SB2040", "fly-sb2040-v3", "rp2040", "0x10004000"),
    "Cartographer": ("mcu carto", "cartographer-v3", "stm32f042x6", "0x8002000"),
    "Octopus": ("mcu", "octopus-v1", "stm32h723xx", "0x8020000"),
    "OrangePi": ("mcu OrangePi", "hostmcu", "linux", None),
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def query(endpoint):
    with urlopen("http://127.0.0.1:7125/" + endpoint, timeout=5) as response:
        return json.load(response)["result"]


def source():
    def git(*args):
        return sp.check_output(["git", "-C", KALICO, *args], text=True).strip()
    require(not git("status", "--porcelain", "--untracked-files=no"), "Kalico has local edits")
    return git("describe", "--always", "--tags", "--long")


@contextmanager
def maintenance_window():
    with (STATE / "print.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active = query("printer/objects/query?mamont_guard&virtual_sdcard")["status"]
        require(active.get("mamont_guard", {}).get("enabled"), "Load the print guard first")
        require(not active["virtual_sdcard"]["is_active"], "A print has started")
        require(not query("server/job_queue/status")["queued_jobs"], "Print queue is not empty")
        ready()
        yield


def status():
    keys = ["configfile", "virtual_sdcard", "print_stats", "idle_timeout", "extruder", "heater_bed", "webhooks"]
    keys.extend(b[0].replace(" ", "%20") for b in BOARDS.values())
    s = query("printer/objects/query?" + "&".join(keys))["status"]
    require(s["webhooks"]["state"] == "ready", "Kalico is not ready")
    cfg = s["configfile"]["settings"]
    boards = {}
    seen = set()
    for name, (section, _, chip, offset) in BOARDS.items():
        settings = cfg[section.lower()]
        require(s[section]["mcu_constants"]["MCU"] == chip, "Wrong MCU for " + name)
        if offset:
            addr = settings["canbus_uuid"]
            require(settings["canbus_interface"] == "can0" and re.fullmatch("[0-9a-f]{12}", addr)
                    and addr not in seen, "Unexpected CAN address")
            seen.add(addr)
        else:
            addr = settings["serial"]
            require(addr == "/tmp/klipper_host_mcu", "Unexpected host MCU")
        boards[name] = dict(address=addr, version=s[section]["mcu_version"])
    idle = (s["print_stats"]["state"] in ("standby", "complete", "cancelled")
            and not s["virtual_sdcard"]["is_active"]
            and s["idle_timeout"]["state"] != "Printing"
            and not s["configfile"].get("save_config_pending")
            and all(s[k]["target"] == 0 and s[k]["temperature"] < 45 for k in ("extruder", "heater_bed")))
    return dict(boards=boards, source=source(), idle=idle)


def ready():
    info = status()
    require(info["idle"], "Wait for a cold, idle printer with no pending SAVE_CONFIG")
    return info


def compact(work):
    manifest = json.loads((work / "manifest.json").read_text())
    for name in BOARDS:
        out = work / name
        record = manifest["boards"][name]
        require(digest(out / record["image"]) == record["sha256"], "Image checksum mismatch")
        keep = {record["image"], "config", "klipper.dict", "make.log", "defconfig"}
        for path in out.iterdir():
            if path.name not in keep:
                if path.is_symlink() or path.is_file():
                    path.unlink()
                elif path.is_dir():
                    shutil.rmtree(path)


def build(progress=None):
    info = ready()
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    work = Path(tempfile.mkdtemp(dir=STATE, prefix="build-"))
    try:
        for name, (_, model, chip, offset) in BOARDS.items():
            if progress:
                progress(name)
            print("Building", name, flush=True)
            out = work / name
            out.mkdir()
            cfg = out / "config"
            shutil.copyfile(CONFIG / f"firmware-build-config/klipper-{model}.config", cfg)
            approved = Path(__file__).resolve().parent / "firmware-build-config" / f"klipper-{model}.config"
            require(digest(cfg) == digest(approved), "Review and reinstall changed build profiles first")
            lines = cfg.read_text().splitlines()
            if offset:
                require(f'CONFIG_MCU="{chip}"' in lines and f"CONFIG_FLASH_APPLICATION_ADDRESS={offset}" in lines
                        and "CONFIG_CANBUS_FREQUENCY=1000000" in lines and "CONFIG_CANBUS=y" in lines
                        and ("CONFIG_USBCANBUS=y" in lines) == (name == "Octopus"), "Wrong build config")
            else:
                require("CONFIG_MACH_LINUX=y" in lines, "Wrong host config")
            image = out / ("klipper.bin" if offset else "klipper.elf")
            with (out / "make.log").open("w") as log:
                sp.run(["make", "-C", KALICO, "-j2", f"OUT={out}/", f"KCONFIG_CONFIG={cfg}", "all"],
                       stdout=log, stderr=sp.STDOUT, check=True, timeout=600)
            meta = json.loads((out / "klipper.dict").read_text())
            require(meta["config"]["MCU"] == chip and meta["version"] == info["source"]
                    and image.stat().st_size > 0, "Invalid build for " + name)
            info["boards"][name].update(image=image.name, sha256=digest(image), config=digest(cfg))
            print(name, image.stat().st_size, meta["version"], flush=True)
        require(ready()["source"] == info["source"], "Kalico changed during build")
        (work / "manifest.json").write_text(json.dumps(info, indent=2))
        compact(work)
        return work
    except Exception:
        print("Build failed. Inspect", work, flush=True)
        raise


def plan(build_id):
    require(re.fullmatch(r"build-[a-z0-9_]{8}", build_id), "Invalid build ID")
    work = STATE / build_id
    info = json.loads((work / "manifest.json").read_text())
    current = ready()
    require(current["source"] == info["source"], "Rebuild after Kalico changes")
    steps = []
    for name, (_, model, _, offset) in BOARDS.items():
        record = info["boards"][name]
        address = current["boards"][name]["address"]
        require(record["address"] == address, "MCU identity changed")
        cfg = CONFIG / f"firmware-build-config/klipper-{model}.config"
        image = work / name / ("klipper.bin" if offset else "klipper.elf")
        require(digest(cfg) == record["config"] and digest(image) == record["sha256"],
                "Build or configuration changed")
        if current["boards"][name]["version"] != info["source"]:
            steps.append((name, address, image))
    return steps


def service(name, action):
    require((name, action) in {("klipper", "stop"), ("klipper", "start"),
                               ("klipper-mcu", "restart")}, "Invalid service operation")
    req = Request("http://127.0.0.1:7125/machine/services/" + action,
                  data=json.dumps({"service": name}).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=30) as response:
        require(json.load(response)["result"] == "ok", "Service operation failed")
    expected = "inactive" if action == "stop" else "active"
    for _ in range(30):
        state = sp.check_output(["systemctl", "show", "-p", "ActiveState", "--value", name],
                                text=True, timeout=5).strip()
        if state == expected:
            return
        time.sleep(0.5)
    raise RuntimeError(name + " did not reach " + expected)


def review_build(build_id):
    steps = plan(build_id)
    manifest = STATE / build_id / "manifest.json"
    names = [name for name, _, _ in steps]
    token = hashlib.sha256(manifest.read_bytes() + json.dumps(names).encode()).hexdigest()
    return dict(boards=names, build=build_id, token=token)


def update(build_id, reviewed=None):
    review = review_build(build_id)
    if not review["boards"]:
        return []
    if reviewed is None:
        require(os.isatty(0), "Interactive confirmation required")
        print("Update in order:", ", ".join(review["boards"]))
        require(input("At the printer? Type the build ID to flash: ") == build_id, "Cancelled")
    else:
        require(reviewed == review["token"], "Verify the build again")
    require(query("printer/info")["software_version"] == source(), "Wait for Kalico to restart")
    require(FLASH.is_file() and Path("/sys/class/net/can0").exists(), "Missing Katapult or can0")
    work = STATE / build_id
    host = STATE / "host-mcu"
    if "OrangePi" in review["boards"]:
        cmd = sp.check_output(["systemctl", "show", "-p", "ExecStart", "klipper-mcu"], text=True)
        require("path=/opt/mamont/host-mcu ;" in cmd, "Install the host MCU launcher first")
    backup = Path(tempfile.mkdtemp(dir=work, prefix="before-"))
    shutil.copy2(host if host.exists() else "/usr/local/bin/klipper_mcu", backup / "klipper_mcu")
    for f in CONFIG.glob("*.cfg"):
        shutil.copy2(f, backup / f.name)
    steps = plan(build_id)
    target = source()
    require(review_build(build_id) == review and [x[0] for x in steps] == review["boards"],
            "Update plan changed")
    service("klipper", "stop")
    stage = "preflight"
    try:
        for name, address, image in steps:
            stage = name
            print("Updating", name, flush=True)
            if name == "OrangePi":
                with tempfile.NamedTemporaryFile(dir=STATE, delete=False) as tmp:
                    tmp.write(image.read_bytes())
                os.chmod(tmp.name, 0o700)
                os.replace(tmp.name, host)
                service("klipper-mcu", "restart")
            else:
                sp.run(["/usr/bin/python3", FLASH, "-i", "can0", "-u", address, "-f", image],
                       check=True, timeout=180)
        stage = "Kalico restart"
        service("klipper", "start")
    except Exception as err:
        raise RuntimeError(f"Stopped at {stage}. Inspect the printer before restarting.") from err
    for _ in range(30):
        time.sleep(2)
        try:
            live = status()
        except (KeyError, OSError, RuntimeError):
            continue
        if all(v["version"] == target for v in live["boards"].values()):
            return review["boards"]
    raise RuntimeError("Check Kalico and MCU versions before printing")
