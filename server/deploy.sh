#!/bin/bash
# 部署了科小站自建后端：预检必需交付文件/权限主体/系统命令，运行测试，创建用户/目录/环境文件，安装 systemd 单元并做健康检查。
# 不负责：创建 venv/安装依赖、从仓库复制文件、解包 Nginx、签发证书、公网 443 切换；对已运行服务不会自动重启。
set -euo pipefail

usage() {
  cat <<'EOF'
用法: bash deploy.sh [--check]

  --check, --dry-run    仅做部署前预检并打印计划，不修改系统
  -h, --help            显示帮助

环境变量:
  USTL_HELPER_ROOT      部署根目录（默认脚本所在目录；生产即 /opt/ustl-helper）
  USTL_HELPER_VENV      虚拟环境目录（默认 $USTL_HELPER_ROOT/venv）
  DEPLOY_CHECK=1        等价于 --check
EOF
}

CHECK_ONLY=0
if [[ "${DEPLOY_CHECK:-0}" == "1" ]]; then
  CHECK_ONLY=1
fi
for arg in "$@"; do
  case "$arg" in
    --check|--dry-run) CHECK_ONLY=1 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "错误：未知参数 '$arg'（支持 --check / --help）" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="${USTL_HELPER_ROOT:-$SCRIPT_DIR}"
VENV_DIR="${USTL_HELPER_VENV:-$ROOT_DIR/venv}"

if ! cd "$ROOT_DIR"; then
  echo "错误：无法进入部署目录 $ROOT_DIR" >&2
  exit 1
fi

DISPLAY_ROOT="$ROOT_DIR"
display_path() {
  local p="$1"
  if [[ "$p" == "$DISPLAY_ROOT/"* ]]; then
    printf '%s' "${p#"$DISPLAY_ROOT"/}"
  else
    printf '%s' "$p"
  fi
}

# 部署目录内必须齐备的交付/运行时文件（扁平部署到 /opt/ustl-helper）
REQUIRED_FILES=(
  app.py migrations.py manage.html catalog.json catalog.cjs
  backup.py configure-wechat.py import_exams.py restore_drill.py
  test_api.py test_backup.py test_migrations.py
  requirements.in requirements.lock
  ustl-helper.service ustl-backup.service ustl-backup.timer
  ustl-edge.conf ustl-edge.service ustl-renew.service ustl-renew.timer
  ustl-front.conf ustl-front.service ustl-front-cert-check.sh
  ustl-front-cert-check.service ustl-front-cert-check.timer
)

MISSING_FILES=()
for f in "${REQUIRED_FILES[@]}"; do
  if [[ ! -f "$f" || ! -r "$f" ]]; then
    MISSING_FILES+=("$f")
  fi
done

VENV_PY="$VENV_DIR/bin/python"
VENV_UVICORN="$VENV_DIR/bin/uvicorn"

# 仅在需要时校验的依赖：用户不存在需要 useradd，环境文件不存在需要 openssl
NEED_USERADD=0
if ! id ustl-helper >/dev/null 2>&1; then
  NEED_USERADD=1
fi
NEED_OPENSSL=0
if [[ ! -e /etc/ustl-helper.env ]]; then
  NEED_OPENSSL=1
fi

REQUIRED_CMDS=(chown chmod install id systemctl curl)
if (( NEED_USERADD )); then
  REQUIRED_CMDS+=(useradd)
fi
if (( NEED_OPENSSL )); then
  REQUIRED_CMDS+=(openssl)
fi
MISSING_CMDS=()
for c in "${REQUIRED_CMDS[@]}"; do
  if ! command -v "$c" >/dev/null 2>&1; then
    MISSING_CMDS+=("$c")
  fi
done

EDGE=0
EDGE_SKIP_REASON="缺少解包 Nginx 或证书，按 docs/部署与HTTPS接入.md 配置后启用"
if test -x edge/nginx/usr/sbin/nginx \
  && test -s /etc/ustl-tls/live/ustl.fwyl.asia/fullchain.pem \
  && test -s /etc/ustl-tls/live/ustl.fwyl.asia/privkey.pem; then
  EDGE=1
fi

ERRORS=()
if (( ${#MISSING_FILES[@]} > 0 )); then
  ERRORS+=("缺少必需文件（工作目录 $ROOT_DIR）: ${MISSING_FILES[*]}")
fi
if [[ ! -x "$VENV_PY" ]]; then
  ERRORS+=("缺少可执行的 venv Python: $(display_path "$VENV_PY")（请先按 requirements.lock 创建 venv 并安装依赖）")
fi
if [[ ! -x "$VENV_UVICORN" ]]; then
  ERRORS+=("缺少可执行的 venv uvicorn: $(display_path "$VENV_UVICORN")（请先按 requirements.lock 安装依赖）")
fi
if [[ ! -d /etc/systemd/system ]]; then
  ERRORS+=("缺少目录 /etc/systemd/system（systemd 单元安装目标）")
fi
if (( ${#MISSING_CMDS[@]} > 0 )); then
  ERRORS+=("缺少必需命令: ${MISSING_CMDS[*]}")
fi
if (( ! CHECK_ONLY )) && [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  ERRORS+=("实际部署需要 root 权限，请用 sudo bash deploy.sh；仅预检可运行 bash deploy.sh --check")
fi

if (( ${#ERRORS[@]} > 0 )); then
  echo "部署预检失败（未修改系统）:" >&2
  for e in "${ERRORS[@]}"; do
    echo "  - $e" >&2
  done
  exit 1
fi

echo "部署预检通过：根目录 $ROOT_DIR，venv $VENV_DIR"
if (( NEED_USERADD )); then
  echo "  - 系统用户 ustl-helper 不存在，将创建"
else
  echo "  - 系统用户 ustl-helper 已存在"
fi
if (( NEED_OPENSSL )); then
  echo "  - /etc/ustl-helper.env 不存在，将创建（0600，含随机 PANEL_KEY）"
else
  echo "  - /etc/ustl-helper.env 已存在，将保留不覆盖"
fi
if (( EDGE )); then
  echo "  - 边缘单元：将安装并启用 ustl-edge.service、ustl-renew.service、ustl-renew.timer"
else
  echo "跳过 ustl-edge/ustl-renew：$EDGE_SKIP_REASON" >&2
fi

if (( CHECK_ONLY )); then
  EDGE_PLAN="跳过 ustl-edge/ustl-renew（$EDGE_SKIP_REASON）"
  if (( EDGE )); then
    EDGE_PLAN="安装并启用 ustl-edge.service、ustl-renew.service、ustl-renew.timer"
  fi
  cat <<EOF
部署计划（--check 模式，仅预检与打印，不修改系统）：
1. chown root:root 并对全部交付文件 chmod 644: ${REQUIRED_FILES[*]}
   （ustl-front 系列文件仅在 EDGE=1 时安装单元，不自动启用/启动：443 SNI 切换见 docs/部署与HTTPS接入.md）
2. 在 $ROOT_DIR 运行 $VENV_PY -m unittest test_api test_backup test_migrations
3. 系统用户 ustl-helper 如缺失则创建；创建 /var/backups/ustl-helper（700，ustl-helper）
4. /etc/ustl-helper.env 如缺失则以 0600 创建（WX_SECRET 空、USTL_URL、随机 PANEL_KEY）
5. 安装 /etc/systemd/system/ustl-helper.service、ustl-backup.service、ustl-backup.timer；$EDGE_PLAN
6. systemctl daemon-reload；enable --now ustl-helper.service；sleep 2 后 curl http://127.0.0.1:18081/health；enable --now ustl-backup.timer；start ustl-backup.service
7. 若启用边缘：enable --now ustl-edge.service ustl-renew.timer，并检查 systemctl is-active ustl-edge
8. 最终检查 active：ustl-helper、ustl-backup.timer、sunrun-saas、sunrun-saas-https，以及 443 入口服务（ustl-front 或 sunrun-saas-ssl443 之一）
EOF
  echo "预检完成：未修改系统（--check）。"
  exit 0
fi

echo "预检通过，开始部署..."
chown root:root "${REQUIRED_FILES[@]}"
chmod 644 "${REQUIRED_FILES[@]}"

"$VENV_PY" -m unittest test_api test_backup test_migrations

id ustl-helper >/dev/null 2>&1 || useradd --system --home-dir /var/lib/ustl-helper --shell /usr/sbin/nologin ustl-helper
install -d -m 700 -o ustl-helper -g ustl-helper /var/backups/ustl-helper
if ! test -e /etc/ustl-helper.env; then
  (umask 077; printf 'WX_SECRET=\nUSTL_URL=https://ustl.fwyl.asia\nPANEL_KEY=%s\n' "$(openssl rand -hex 32)" >/etc/ustl-helper.env)
fi
install -m644 ustl-helper.service ustl-backup.service ustl-backup.timer /etc/systemd/system/
if test "$EDGE" = 1; then
  install -m644 ustl-edge.service ustl-renew.service ustl-renew.timer /etc/systemd/system/
  install -m644 ustl-front.service ustl-front-cert-check.service ustl-front-cert-check.timer /etc/systemd/system/
fi
systemctl daemon-reload
systemctl enable --now ustl-helper.service
sleep 2
curl -fsS http://127.0.0.1:18081/health
systemctl enable --now ustl-backup.timer
systemctl start ustl-backup.service
if test "$EDGE" = 1; then
  systemctl enable --now ustl-edge.service ustl-renew.timer
  systemctl is-active ustl-edge
fi
systemctl is-active ustl-helper ustl-backup.timer sunrun-saas sunrun-saas-https
if systemctl is-active --quiet ustl-front.service; then
  systemctl is-active ustl-front.service
elif systemctl is-active --quiet sunrun-saas-ssl443.service; then
  systemctl is-active sunrun-saas-ssl443.service
else
  echo "错误：443 入口服务（ustl-front 或 sunrun-saas-ssl443）均未 active" >&2
  exit 1
fi
