# Mamont maintenance

Open **Maintenance** in Mainsail to sync the shared configuration and build firmware. Anyone with access to this page can publish reviewed changes as the printer.

Dashboard → Miscellaneous shows fan speeds and chamber lighting at Off, 50% or 100%. Part Cooling controls the CPAP blower. Hotend Fan cools the heat break. The electronics fans on PA4 and PA5 follow the host CPU temperature. Percentages show commanded speed. RPM appears only when a tachometer reports it.

## Configuration

Edit files in Mainsail, restart the affected service and test the change. After calibration, wait for `SAVE_CONFIG` to finish. Review the diff before publishing. Opening Maintenance or selecting **Refresh** fetches the latest commit on main. **Pull from main** only fast-forwards a clean checkout and leaves running services alone.

The CLI uses the same checks and the printer's existing Git identity.

```sh
mamont git status
mamont git diff
mamont git push "Adjust Cartographer TAP calibration"
mamont git pull
```

Only tracked configuration edits are eligible for publication. Handle new files, staged changes and divergent history in a local checkout. If a push fails after the commit, the local commit remains on the printer. Inspect `git status` and `git log` before retrying. Each sync saves a Git archive and local patch under `~/.local/state/mamont/`.

## Firmware

After a successful **Update all** or a Kalico version change, Maintenance waits for the running version to match the checkout and for a cold, idle printer. It builds and verifies all four targets in separate directories. **Rebuild & verify** repeats this manually. Flashing always requires confirmation. Builds and flashing take an exclusive lock shared with the Kalico print guard. A queued job defers automatic builds. Print starts during maintenance are rejected and must be submitted again. The lock is released when the process exits. A matching version does not prove that two binaries were built with identical options.

```sh
mamont firmware status
mamont firmware build
mamont firmware update BUILD_ID
```

Select **Flash firmware** after verification and confirm at the printer with recovery equipment. The button is enabled only for verified builds with mismatched controller versions. The printer must be cold and idle with all controllers connected. The optional CLI accepts the build ID returned by the build command. Both paths stop Kalico through Moonraker after confirmation. The SB2040 and Cartographer precede the Octopus USB–CAN bridge. The Linux MCU runs as bksp from ~/.local/state/mamont/host-mcu after its first update. Moving that file aside restores the original executable on the next service start. Katapult bootloaders are left intact.

### Recovery

**Recovery** offers ZIP downloads even when Kalico cannot connect. Each archive contains four build outputs and a manifest with their SHA-256 checksums. These are compiled images, not readbacks from the boards. After a successful build, Maintenance keeps the two newest verified builds for each source version, controller mapping and build configuration. Pre-flash backups are preserved.

If a flash fails, leave printing stopped. Check the last reported controller and CAN connectivity before attempting recovery. The updater stops at the first failure. A partial update may leave incompatible versions on the bus.

Each attempt saves the previous Linux MCU executable and top-level configuration files in `~/.local/state/mamont/build-*/before-*/`. For a failed Linux MCU update, restore the previous executable as `host-mcu` with mode 0700 while the services are stopped. If the previous version was the system binary, move the override aside instead. Start the Linux MCU before Kalico.

CAN flash memory is not backed up. Retain the matching Kalico revision and known working binaries separately. If a board is unreachable, use [Katapult recovery](https://github.com/Arksine/katapult) at the printer. Confirm all four versions and sensor readings before enabling heaters or movement.

## Installation

From a reviewed checkout on Mamont, run `sudo bash maintenance/install.sh`. This installs the program under `/opt/mamont`, the systemd unit and an nginx location. The service runs as `bksp` without sudo. The host launcher uses the original executable until an update is activated. Reinstall after reviewing changes to the program or board build profiles. Restart Kalico while cold and idle after installing the print guard. Reload Mainsail to pick up the navigation entry.
