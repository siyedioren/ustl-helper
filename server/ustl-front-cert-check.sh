#!/bin/bash
# 证书文件发生变化时重启 ustl-front，使其重新加载 LoadCredential 证书（主站与 ustl 证书续期后均生效）。
set -euo pipefail
STATE=/var/lib/ustl-front
FILES=(
  /etc/letsencrypt/live/fwyl.asia/fullchain.pem
  /etc/letsencrypt/live/fwyl.asia/privkey.pem
  /etc/ustl-tls/live/ustl.fwyl.asia/fullchain.pem
  /etc/ustl-tls/live/ustl.fwyl.asia/privkey.pem
)
mkdir -p "$STATE"
chmod 700 "$STATE"
current=""
for f in "${FILES[@]}"; do
  [ -r "$f" ] || { echo "missing cert file: $f" >&2; exit 1; }
  current+="$(sha256sum "$f" | awk '{print $1}') "
done
current="$(printf '%s' "$current" | sha256sum | awk '{print $1}')"
stored="$(cat "$STATE/certs.sha256" 2>/dev/null || true)"
if [ -f /etc/systemd/system/ustl-front.service ]; then
  if [ "$current" != "$stored" ]; then
    if systemctl is-active --quiet ustl-front.service || systemctl is-enabled --quiet ustl-front.service 2>/dev/null; then
      systemctl restart ustl-front.service
      printf '%s\n' "$current" > "$STATE/certs.sha256"
      echo "certificate changed; restarted ustl-front.service"
    fi
  else
    echo "certificates unchanged"
  fi
else
  echo "ustl-front.service not installed; skipped"
fi
