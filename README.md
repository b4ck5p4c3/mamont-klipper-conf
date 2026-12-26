# Mamont · Voron 2.4 250

[Kalico](https://github.com/KalicoCrew/kalico) and [Moonraker](https://moonraker.readthedocs.io/) configuration for Mamont. For slicing, install the [OrcaSlicer profiles](https://github.com/b4ck5p4c3/orca-profiles#install).

[Mamont wiki](https://wiki.bksp.in/s/public/doc/mamont-mamont-WFchH823Zv) · [Mainsail](http://mamont.int.bksp.in/) · [Voron Design](https://vorondesign.com/voron2.4)

## Contents

| File | Purpose |
| --- | --- |
| [printer.cfg](printer.cfg) | MCU connections, heaters, Cartographer, gantry leveling and saved calibration |
| [stepper.cfg](stepper.cfg) · [fan.cfg](fan.cfg) · [bed_mesh.cfg](bed_mesh.cfg) | Motion, cooling and bed mesh |
| [macro.cfg](macro.cfg) · [filament.cfg](filament.cfg) | Print sequence, filament changes and nozzle cleaning |
| [moonraker.conf](moonraker.conf) · [crowsnest.conf](crowsnest.conf) | API, notifications, timelapse and camera |
| [Mainsail](.theme/default.json) | Interface defaults for new clients |
| [Orange Pi](host) · [MCU builds](firmware-build-config) | Host setup and firmware build settings |

## Usage

### Apply configuration changes

1. Wait until the printer is idle and cold. Back up `~/printer_data/config`, the Moonraker database and secrets.
2. Compare the files with `~/printer_data/config` on Mamont. Copy only the changed configuration files. Preserve the printer’s current `SAVE_CONFIG` block in [printer.cfg](printer.cfg).
3. Restart the affected service. Check [Mainsail](http://mamont.int.bksp.in/) for errors and confirm all four MCUs are connected. Restore the backup if startup fails.

### Dependencies

- Keep the links to `mainsail-config/mainsail.cfg` and `moonraker-timelapse/klipper_macro/timelapse.cfg`. Install the Moonraker timelapse component as well.
- Under `klipper/klippy/plugins`, link `autotune_tmc.py`, `motor_constants.py` and `motor_database.cfg` from klipper_tmc_autotune. Link eddy-ng as `probe_eddy_ng`.
- Set `notifications.print_done_url` to the full Apprise URL in [Moonraker secrets](https://moonraker.readthedocs.io/en/latest/configuration/#secrets) at `~/printer_data/moonraker.secrets` with mode 0600. Omit the `[notifier print_done]` section on hosts without notifications.

### OrcaSlicer

The [Mamont preset](https://github.com/b4ck5p4c3/orca-profiles) passes `NOZZLE`, `EXTRUDER`, `BED` and `LAYER_HEIGHT` to `PRINT_START`. Mamont uses 0.2 and 0.4 mm stainless steel nozzles. After a hardware change, set `[extruder] nozzle_diameter` in [printer.cfg](printer.cfg) to match and restart Kalico. The start macro rejects a mismatched preset. Each job runs gantry leveling, [Eddy-NG tap](https://github.com/vvuk/eddy-ng/blob/main/docs/tap.md) and bed meshing. The slicer calls `TIMELAPSE_TAKE_FRAME` at layer changes and `PRINT_END` after the last layer.
