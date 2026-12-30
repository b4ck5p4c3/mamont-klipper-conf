"""Serialize print starts with firmware maintenance across processes."""
import fcntl
from pathlib import Path


class PrintGuard:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.path = Path.home() / ".local/state/mamont/print.lock"
        self.printer.register_event_handler("klippy:ready", self.register)

    def register(self):
        dispatch = self.printer.lookup_object("gcode")
        for name in ("SDCARD_PRINT_FILE", "M24", "PRINT_START"):
            original = dispatch.register_command(name, None)
            if original is None:
                raise self.printer.config_error("Missing print command " + name)
            dispatch.register_command(name, self.guard(original))

    def guard(self, original):
        def start(gcmd):
            with self.path.open("a") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise gcmd.error("Firmware maintenance in progress. Retry after it finishes.")
                return original(gcmd)
        return start

    def get_status(self, eventtime):
        return {"enabled": True}


def load_config(config):
    return PrintGuard(config)
