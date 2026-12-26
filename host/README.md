# Orange Pi Zero 3

| File | Destination |
| --- | --- |
| [80-can.network](80-can.network) | `/etc/systemd/network/80-can.network` |
| [11-can0-increase-txqueuelen.rules](11-can0-increase-txqueuelen.rules) | `/etc/udev/rules.d/11-can0-increase-txqueuelen.rules` |
| [w1-gpio.dts](w1-gpio.dts) | Compile with `dtc -@ -I dts -O dtb` to `/boot/overlay-user/w1-gpio.dtbo` |
| [10-mamont](10-mamont) | `/etc/update-motd.d/10-mamont`, root-owned, mode 0755 |

In `/boot/armbianEnv.txt`, use `user_overlays=w1-gpio`, `overlay_prefix=sun50i-h616`, `param_w1_pin=PC10` and `param_w1_pin_int_pullup=0`. The Armbian fixup changes the source default PC7 to PC10. Verify both 1-Wire sensors after boot.

Part cooling uses PH2, line 226 on `300b000.pinctrl`. Linux 6.18.70 assigns it to gpiochip1. Check the mapping after kernel changes.

For the compact banner set `MOTD_DISABLE="clear header ip-info sysinfo tips commands"` and `STORAGE=/dev/mmcblk0p2` in `/etc/default/armbian-motd`. Disable the executable bit on `10-mainsailos`.
