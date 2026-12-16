#!/bin/bash
set -euo pipefail
cd /opt/ustl-helper
chown root:root app.py manage.html catalog.json test_api.py backup.py ustl-*.service ustl-backup.timer
chmod 644 app.py manage.html catalog.json test_api.py backup.py
venv/bin/python -m unittest test_api
id ustl-helper >/dev/null 2>&1 || useradd --system --home-dir /var/lib/ustl-helper --shell /usr/sbin/nologin ustl-helper
install -d -m 700 -o ustl-helper -g ustl-helper /var/backups/ustl-helper
if ! test -e /etc/ustl-helper.env; then
  (umask 077; printf 'WX_SECRET=\nUSTL_URL=https://ustl.fwyl.asia\nPANEL_KEY=%s\n' "$(openssl rand -hex 32)" >/etc/ustl-helper.env)
fi
install -m644 ustl-helper.service ustl-backup.service ustl-backup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now ustl-helper.service
sleep 2
curl -fsS http://127.0.0.1:18081/health
systemctl enable --now ustl-backup.timer
systemctl start ustl-backup.service
systemctl is-active ustl-helper ustl-backup.timer sunrun-saas sunrun-saas-https sunrun-saas-ssl443
