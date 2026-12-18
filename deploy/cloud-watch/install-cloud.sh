#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
W="$HOME/.config/aura-watch"
U="$HOME/.config/systemd/user"
test "$(id -u)" != 0
test -x /usr/sbin/smartctl
test -f "$W/telegram.json"
for name in hdd test-hdd review; do
    unit="aura-vault-$name.timer"
    test "$(systemctl --user is-enabled "$unit" || true)" = disabled
    test "$(systemctl --user is-active "$unit" || true)" = inactive
done
for name in cloud test-cloud; do
    systemctl --user is-active --quiet "aura-vault-$name.timer"
done
if ! cmp -s aura_watch.py "$W/aura_watch.py"; then
    echo "c1f58bbfb44e32b64b57eaaa1f04c0a418c4676ba0ccbb596ae9a430a209e963  $W/aura_watch.py" | sha256sum -c -
fi
python3 -m unittest test_aura_watch
sudo systemd-analyze verify ./aura-ssd.service ./aura-ssd.timer
systemd-analyze --user verify ./aura-vault-review-cloud.service ./aura-vault-review-cloud.timer
B=$(mktemp -d "$W/before-cloud.XXXXXXXX")
cp -p "$W/aura_watch.py" "$B/"
echo "Backup $B"
sudo install -d -m 755 /usr/local/lib/aura-ssd
sudo install -m 644 ssd_probe.py /usr/local/lib/aura-ssd/probe.py
sudo install -m 644 aura-ssd.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
if ! sudo systemctl start aura-ssd.service; then
    sudo journalctl -u aura-ssd.service -n 18 --no-pager -o cat
    exit 1
fi
cat /run/aura-ssd/status
echo
sudo systemctl enable --now aura-ssd.timer
install -m 600 review_cloud.py "$W/"
install -m 600 aura-vault-review-cloud.{service,timer} "$U/"
systemctl --user daemon-reload
systemctl --user enable --now aura-vault-review-cloud.timer
systemctl --user start --no-block aura-vault-review-cloud.service
install -m 700 aura_watch.py "$W/.watch-next"
mv -T "$W/.watch-next" "$W/aura_watch.py"
systemctl --user enable --now aura-watch.timer
python3 "$W/aura_watch.py" report
