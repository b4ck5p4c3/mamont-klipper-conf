#!/bin/bash
# Run as root from a reviewed release, never from a web request.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(hostname) == mamont && $(id -u) == 0 ]]
site=/etc/nginx/sites-available/mainsail
app=/opt/mamont
cfg=/home/bksp/printer_data/config
state=/home/bksp/.local/state/mamont
[[ -d $state ]] || install -d -o bksp -g bksp -m 700 "$state"
install -d -m 755 "$app" "$app/firmware-build-config"
install -d -m 700 /etc/mamont
install -m 644 .theme/navi.json "$app/"
install -m 644 maintenance/mamont_guard.py /home/bksp/klipper/klippy/plugins/
install -m 755 maintenance/mamont "$app/"
install -m 644 maintenance/{firmware.py,recovery.py,sync.py,dashboard.js,index.html,nginx.conf} "$app/"
install -m 644 firmware-build-config/klipper-*.config "$app/firmware-build-config/"
install -m 644 maintenance/mamont.service /etc/systemd/system/
if [[ ! -e /usr/local/bin/mamont ]]; then ln -s "$app/mamont" /usr/local/bin/mamont; fi
if [[ -e "$cfg/.theme/navi.json" ]]; then cmp .theme/navi.json "$cfg/.theme/navi.json"; fi
install -m 755 maintenance/host-mcu "$app/"
install -D -m 644 maintenance/90-mamont.conf /etc/systemd/system/klipper-mcu.service.d/90-mamont.conf
systemctl daemon-reload
systemctl enable mamont.service
systemctl restart mamont.service
curl --retry 5 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:8765/ >/dev/null
if ! grep -Fq 'include /opt/mamont/nginx.conf;' "$site"; then
    cp -a "$site" /etc/mamont/mainsail.before
    sed -i '/^server {$/a\    include /opt/mamont/nginx.conf;' "$site"
    if ! nginx -t || ! systemctl reload nginx; then
        cp -a /etc/mamont/mainsail.before "$site"
        exit 1
    fi
fi
nginx -t && systemctl reload nginx
curl -fsS http://127.0.0.1/maintenance/ >/dev/null
if [[ ! -e "$cfg/.theme/navi.json" ]]; then
    install -m 644 -o bksp -g bksp .theme/navi.json "$cfg/.theme/"
fi
