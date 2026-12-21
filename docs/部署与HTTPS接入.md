# 部署与 HTTPS 接入

本文覆盖「了科小站」反向代理、HTTPS、systemd 部署与验证。**2026-12-17 已在授权维护窗口完成线上接入**：DNS A 记录、443 SNI 前端代理（`ustl-front`）、nginx 配置校验与重启、服务器 venv 按 lock 重建均已执行并验证，主站 `fwyl.asia`/`www.fwyl.asia` 仍返回 200；每一步的验证输出与回滚原则见 [上线变更记录](上线变更记录.md)。微信公众平台配置、AppSecret 输入、真机扫码/验收等仍由管理员本人操作。管理入口按主人决策继续公网可达，但必须始终要求管理员鉴权（未登录 403）、保留限流、不做 IP 白名单。

> 脱敏说明：本文中的 `DEPLOY_DIR`、`SERVER_IP`、`ECS_INSTANCE_ID`、`ROOT_ONLY_DIR`、`ROOT_ONLY_DNS_CREDENTIALS`、`SHA256_REDACTED`、`BACKUP_*` 等为公开文档占位符，不代表真实地址/路径或凭据。

## 1. 当前拓扑

| 层 | 位置 | 说明 |
|---|---|---|
| 小程序 / 管理浏览器 | 公网 | `https://ustl.fwyl.asia`（443） |
| 主站（原有项目） | `sunrun-saas-https`，`127.0.0.1:8443` | Python/FastAPI，证书 `/etc/letsencrypt/live/fwyl.asia/`（覆盖 `fwyl.asia`、`www.fwyl.asia`）；由 `ustl-front` 代理，**主站配置不应被 USTL 改动** |
| USTL 前端代理 | `ustl-front.service`，`0.0.0.0:443` TLS | Nginx 按 SNI 分流：`fwyl.asia`/`www.fwyl.asia` → `https://127.0.0.1:8443`，`ustl.fwyl.asia` → `https://127.0.0.1:18443`；传递/覆盖 `X-Forwarded-For`；证书由 systemd `LoadCredential` 提供 |
| USTL 边缘代理 | `ustl-edge.service`，`127.0.0.1:18443` TLS | 独立解包 Nginx（`DEPLOY_DIR/edge/nginx/usr/sbin/nginx`），配置 `server/ustl-edge.conf`，证书来自 `/run/credentials/ustl-edge.service/{chain,key}`（systemd 从 `/etc/ustl-tls/live/ustl.fwyl.asia/{fullchain,privkey}.pem` 加载） |
| USTL 后端 | `ustl-helper.service`，`127.0.0.1:18081` | FastAPI `server/app.py`，uvicorn 启动参数 `--host 127.0.0.1 --port 18081 --no-access-log --no-proxy-headers` |
| 数据库与备份 | `/var/lib/ustl-helper/campus.db`；`/var/backups/ustl-helper/` | 备份由 `ustl-backup.timer` 每日 03:25 触发，`server/backup.py` 处理 |
| 证书续期 | `ustl-renew.timer` 每日 04:10（随机延迟 30 分钟）；`ustl-front-cert-check.timer` 每日 05:15 | `ustl-renew` 调用 `certbot renew --config-dir /etc/ustl-tls --cert-name ustl.fwyl.asia` 并重启 `ustl-edge`；`ustl-front-cert-check` 检测主站/USTL 证书变化并重启 `ustl-front` 重新加载凭据 |

已完成接入的事实（详见 [上线变更记录](上线变更记录.md) 与 [上线检查清单](上线检查清单.md)）：

- 服务器 `ECS_INSTANCE_ID`（cn-heyuan，公网 IP `SERVER_IP`），部署目录 `DEPLOY_DIR`；DNS A 记录已添加并验证、主站与 `ustl.fwyl.asia` 443/证书正常。
- `ustl.fwyl.asia` 证书签发于 2026-12-16，到期 2027-03-16，SAN 为 `ustl.fwyl.asia`；`certbot renew --dry-run` 已成功，`ustl-front-cert-check.service` 的只读路径缺陷已修复并复跑通过（见上线变更记录第 12 节）。
- 仍待负责人/管理员：ICP 备案状态与是否开放 80 端口（见 [ICP备案与80端口核查](ICP备案与80端口核查.md)）、微信合法域名/AppSecret/真机验收等。

## 2. 路由表（以 `server/app.py` 为准）

FastAPI 已关闭 `/docs`、`/redoc`、`/openapi.json`（`docs_url=None` 等）。Edge 只放行下表路径，其余一律 `location / { return 404; }`。

| 路径 | 方法 | Edge 匹配 | 登录/权限要求（由 app 校验） | 上游与限制 |
|---|---|---|---|---|
| `/health` | GET | 正则白名单 | 公开 | 后端健康检查，返回 `wechatConfigured`（仅表示密钥是否非空） |
| `/api/login` | POST | `location = /api/login` | 公开；未配置 `WX_SECRET` 返回 503 | 单独限流 `signin`：2 r/s，burst 6；调用微信 `jscode2session`（超时 5s）；会话 24h |
| `/api/upload` | POST（multipart，`?avatar=` 可选） | `location = /api/upload` | 已登录用户（Bearer token） | Nginx 请求体上限 6m；后端读文件上限 5MB，单用户 24h 最多 10 次；仅 JPEG/PNG/WEBP，≤1200 万像素；`avatar=true` 上传后状态为 `avatar`（可直接经 `/media` 访问，无需审核） |
| `/api/campus` | POST | 正则白名单 | 混合：`list` 公开；`report` 需登录；`inbox`/`close`/`reset`/`save` 需管理员 | `report` 同用户 60s 内仅 1 次（429）；`save` 校验各类字段（`term` 需周一且 1≤vacationstart≤weekcount≤36 等） |
| `/api/checkAdmin` | POST | 正则白名单 | 公开（仅返回 isAdmin/openid） | 无 |
| `/api/userStats` | POST | 正则白名单 | 混合：`track`/`pageView` 需登录；`pageStats`/`stats` 需管理员 | 写入按 `(day,uid,page)` 聚合；其余动作在管理员校验后返回全局统计 |
| `/api/newsFetch` | POST | 正则白名单 | 公开 | 读取公告，最多 50 条，可按 `category` 过滤 |
| `/api/photoManage` | POST | 正则白名单 | 混合：`submit` 需登录；`listApproved` 公开；`listPending`/`approve`/`reject`/`delete`/`setFeatured` 需管理员 | `list` 类分页参数 `1≤limit≤50`、`0≤skip≤100000`；`submit` 仅能提交本人 draft |
| `/api/homeAggregate` | POST | 正则白名单 | 公开 | 首页聚合：最多 5 张已通过照片（含 featured）+ 最新公告 |
| `/api/getExams` | POST | 正则白名单 | 公开 | 从 SQLite `exams` 表按 `sort,name` 返回 `name/month/day`；表空时返回 `[]` |
| `/api/resolveFiles` | POST | 正则白名单 | 公开 | 返回与 `body.list` 等长的空字符串数组 |
| `/api/weather` | POST | 正则白名单 | 公开 | 外部 Open-Meteo 超时 5s，缓存 15 分钟，失败返回 503 |
| `/api/postManage` | POST | 正则白名单 | 管理员 | 公告增/改/删；`content` ≤6000 字符、`summary` ≤500、`url` 仅允许 `/pages/` 开头 |
| `/api/admin/catalog` | POST | 正则白名单 | 管理员 | 返回 `catalog.json` 名录 |
| `/api/managers` | POST | 正则白名单 | **仅 `PANEL_KEY`（console）**；普通微信管理员也会 403 | 增/删/查管理员 OpenID（格式 `[a-zA-Z0-9_-]{20,64}`） |
| `/api/{其他}` | POST | 不匹配，Edge 返回 404 | — | 未暴露；直连 18081 时非管理员会先得到 403、管理员得到 404，因此不要开放 18081 |
| `/media/{key}` | GET | 正则 `media/[a-f0-9]{48}` | 公开可看 `approved`/`avatar`；`draft`/`pending` 仅本人或管理员 | `key` 必须为 48 位小写十六进制（`secrets.token_hex(24)`）；响应 `Cache-Control: private, no-store`；不匹配格式的 key 由 Edge 直接 404 |
| `/manage` | GET | `location = /manage` | 页面本身公开，进入后需输入 `PANEL_KEY` | 返回 `manage.html`，带 `Cache-Control: no-store`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer`；页面自带 CSP/referrer meta，Edge 另加 CSP/Permissions-Policy |

补充说明：

- 管理员身份来源：`PANEL_KEY`（返回 `uid="console"`，拥有全部管理员权限）或 `USTL_ADMINS` / `managers` 表中的微信 OpenID（不是 console，不能调用 `/api/managers`）。`manage.html` 登录时先调用 `POST /api/managers` 验证 `PANEL_KEY`。
- Edge 正则为：`^/(health|api/(campus|checkAdmin|userStats|newsFetch|photoManage|homeAggregate|getExams|weather|resolveFiles|postManage|admin/catalog|managers)|media/[a-f0-9]{48})$`，覆盖当前 `app.py` 全部合法路径；静态核对结果：11 个 `/api/{name}` 分支全部匹配，`/api/unknown`、`/docs` 被拒绝。
- Edge 仅允许 `GET`、`HEAD`、`POST` 三种方法，其他方法（如 `PUT`/`DELETE`）由 Edge 直接返回 405；放行路径内的其他方法错误仍由 FastAPI 返回 405（例如 `GET /api/campus`）；`/`、`/favicon.ico`、未知路径由 Edge 404。
- Host 校验：`if ($host != ustl.fwyl.asia) { return 404; }`。任何前置代理转发到 18443 时必须把 `Host` 设为 `ustl.fwyl.asia`，否则会 404；直接用 `--resolve` 测试时同理。

### 请求体、限流与安全头

| 项目 | 当前配置 | 说明 |
|---|---|---|
| 请求体上限 | 全局 `client_max_body_size 64k`；`/api/upload` 为 `6m` | 公告正文 6000 字符经 UTF-8 + JSON 转义后仍小于 64k；后端上传上限为 5MB，6m 留出 multipart 余量。若放宽公告长度需同步调整 64k |
| 限流 | `campus`：`15r/s`，`burst 40 nodelay`；`signin`：`2r/s`，`burst 6 nodelay`；超限 429 | Nginx 继承规则：`/api/login` 自己声明了 `limit_req`，因此**只**使用 `signin`；其余所有位置继承 server 级 `campus`。按 `$binary_remote_addr` 计数 |
| TLS | `TLSv1.2 TLSv1.3`；`server_tokens off` | 证书由 systemd `LoadCredential` 注入，不放进 `/opt` |
| 安全头 | Nginx：`X-Content-Type-Options: nosniff`、`Strict-Transport-Security: max-age=31536000`、`Content-Security-Policy`（`default-src 'self'`、inline script/style、`img-src 'self' blob:`、`frame-ancestors 'none'` 等）、`Permissions-Policy`；`/manage` 另有 app 返回的 `X-Frame-Options: DENY`、`Referrer-Policy: no-referrer`，`manage.html` 自带 CSP/referrer meta | HSTS 未加 `includeSubDomains`，避免影响主站其他子域。CSP 保留 `'unsafe-inline'`（页面为内联脚本/样式）；若调整页面脚本需同步核对 CSP |
| 日志与密钥 | Edge `access_log off`，`error_log stderr warn`；后端 `--no-access-log` | 不会记录 `Authorization` 与 `PANEL_KEY`。不要在没有脱敏配置的情况下开启访问日志 |
| 代理头 | 后端 `--no-proxy-headers`；Edge 未显式设置 `X-Forwarded-*` | 应用不使用客户端 IP/协议，绝对地址来自 `USTL_URL`。保持关闭可避免伪造；若以后需要真实客户端 IP 做限流，见第 3 节阻塞项 |

### systemd 沙箱核对

| 单元 | 关键配置 | 核对结论 |
|---|---|---|
| `ustl-helper.service` | `User/Group=ustl-helper`；`StateDirectory=ustl-helper`（0700）；`ProtectSystem=strict`、`ProtectHome=yes`、`PrivateTmp=yes`、`NoNewPrivileges=yes`、`UMask=0077`、`MemoryMax=512M` | `/var/lib/ustl-helper` 由 `StateDirectory` 自动可写，无需额外 `ReadWritePaths`；`DEPLOY_DIR` 只读满足运行；`/etc/ustl-helper.env` 在启动时读取。沙箱与只读需求一致 |
| `ustl-edge.service` | `DynamicUser=yes`；`RuntimeDirectory=ustl-edge`；`WorkingDirectory=DEPLOY_DIR/edge`；`LoadCredential=chain/key:...`；`ProtectSystem=strict`、`ProtectHome=yes`、`NoNewPrivileges=yes`、`PrivateTmp=yes` | pid 与全部 temp 路径都在 `/run/ustl-edge`（由 `RuntimeDirectory` 提供可写）；证书从 `/run/credentials/ustl-edge.service/` 读取；服务只读取 `/opt`。依赖解包 Nginx 二进制与证书存在，否则启动失败 |
| `ustl-backup.service` | `User/Group=ustl-helper`；`ProtectSystem=strict`；`ReadWritePaths=/var/backups/ustl-helper`；`NoNewPrivileges=yes` | 备份脚本的锁文件、临时文件都在 `/var/backups/ustl-helper/` 内，可写；源库只读访问。与 `server/backup.py` 当前实现兼容 |
| `ustl-renew.service` | root oneshot，调用 `certbot renew ...`，部署钩子重启 `ustl-edge.service` | 需要 `/etc/ustl-tls/renewal/` 中保存的 dns-aliyun 凭据路径（`ROOT_ONLY_DNS_CREDENTIALS`）可读；`ustl-renew.timer` 每日触发。待线上确认续期配置完整 |

## 3. 当前阻塞项与前置条件（不要跳过）

1. **DNS 记录待核实（P0）**
   - 目标 `A` 记录：`ustl.fwyl.asia -> SERVER_IP`，TTL 建议 600。上次会话的添加脚本输出未回收，**不能假设已存在**。
   - 核实方式（在 ECS 或任意有 dig 的机器，查权威 NS）：
     ```bash
     dig +noall +answer ustl.fwyl.asia A @dns27.hichina.com
     dig +noall +answer ustl.fwyl.asia AAAA @dns27.hichina.com
     dig +noall +answer ustl.fwyl.asia CNAME @dns28.hichina.com
     dig +noall +answer fwyl.asia A @dns27.hichina.com
     ```
   - 若缺失，通过阿里云 DNS 控制台或服务器现有 `ROOT_ONLY_DNS_CREDENTIALS` 凭据添加（不要打印凭据内容），等待 TTL 生效后从公网复测。
2. **443 端口由原主站直接占用，需要按域名/SNI 分流方案（P0，需主人拍板）**
   - 现状：`sunrun-saas-ssl443.service` 以 root 运行 Python/FastAPI 直接监听 `0.0.0.0:443`，证书仅覆盖 `fwyl.asia`、`www.fwyl.asia`。
   - `ustl-edge` 目前只监听 `127.0.0.1:18443`，公网不可达。要接入 443，必须在同一 IP 上按 SNI/Host 分流，可选方案：
     - **方案 A（推荐，风险可控）**：在 443 放 TLS 终止反向代理（可扩展现有解包 Nginx 或另装/授权的前置代理），用两个 `server` 块分别加载 `ustl` 证书与主站证书（SNI 各用各的证书，无需合并证书）；`ustl.fwyl.asia` 转发到 `127.0.0.1:18443` 或直接到 `127.0.0.1:18081`，`fwyl.asia`/`www` 转发到主站新的本地端口。代价是要改主站监听端口/服务单元并短暂中断 443，需要备份、维护窗口和回滚方案。
     - **方案 B**：申请同时覆盖 `fwyl.asia`、`www.fwyl.asia`、`ustl.fwyl.asia` 的合并证书，并让 443 前置反代统一持证；注意不能影响主站现有 certbot 续期（`/etc/letsencrypt`）。
     - **方案 C**：让主站应用自行按 Host 分发；需要改主站 `app.py` 并处理 TLS 单证书限制，不推荐。
   - 无论哪种方案，都要保留主站原有 443/8443 可用；**本轮未做任何线上切换**。另外前置代理到 18443 时必须设置 `Host: ustl.fwyl.asia`。
3. **前置代理下限流会退化为全局限流（P1）**
   - Edge 的 `limit_req_zone` 使用 `$binary_remote_addr`。如果主站/前置代理从 `127.0.0.1` 转发到 18443 且未传递真实 IP，所有用户会共享 `campus 15r/s`、`signin 2r/s` 一个桶，正常流量就可能 429。
   - 需要在前置代理**覆盖写入** `X-Forwarded-For`（不要直接拼接客户端传入值），并在 Edge 配置受信来源的真实 IP 还原（如 `set_real_ip_from 127.0.0.1; real_ip_header X-Forwarded-For;`，需确认解包 Nginx 编译了 `http_realip_module`），或使用 PROXY protocol。该改动尚未做，待分流方案确定后一并评审。
4. **证书与续期待线上复核（P1）**
   - 核对 `/etc/ustl-tls/live/ustl.fwyl.asia/fullchain.pem` 主体、SAN、有效期（记录为至 2027-03-16），以及 `ustl-renew.timer` 处于 active。
   - 续期钩子目前只重启 `ustl-edge.service`。如果将来 443 由新的前置 Nginx 终止 TLS，续期钩子需要同时重载/重启持证的代理，且主站证书的既有续期（`/etc/letsencrypt` 与现有续期任务）不能受影响。
   - 续期依赖 `ROOT_ONLY_DNS_CREDENTIALS` 的阿里云 DNS 凭据；权限应为 root 600，禁止外传或写入仓库。
5. **管理后台暴露面（决策已确认：公网可达，要求鉴权与限流，无 IP 白名单）**
   - 上次改动把 `/manage`、`api/admin/catalog`、`api/managers` 加进 Edge 白名单，因此域名一旦公网可达，管理页和管理员接口也会公网可达。当前防护是强随机 `PANEL_KEY`（部署脚本生成 32 字节 hex）、TLS、限流和应用内权限校验；没有 IP 白名单。
   - 主人已确认：管理入口继续公网可达，必须始终要求管理员鉴权（未登录返回 403）、保留限流、不允许匿名访问或默认口令，**不做 IP 白名单**。`docs/自建后端.md` 与 `docs/上线检查清单.md` 已按当前 `ustl-edge.conf` 更新为“管理页与管理接口经边缘转发”；线上需实测未登录访问 `/api/managers`、`/api/admin/catalog`、`/api/postManage` 等返回 403 且限流生效。
6. **备案与微信平台域名（P0/P1，需主人确认）**
   - 旧交接文档提到 `fwyl.asia`（`.asia`）存在备案问题、80 端口走不通；本轮未核实。微信小程序服务器域名通常要求 HTTPS 且已备案，需先在工信部/阿里云确认备案状态，再决定是否继续使用 `ustl.fwyl.asia` 或改用已备案域名。
   - 接入后还需在微信公众平台配置 request/upload/download 合法域名，并在构建时设置 `TARO_APP_API_BASE`（写入 `.env.production.local` 或构建命令环境变量；不要硬编码进源码），具体见 [上线检查清单](上线检查清单.md) I 项与 `src/utils/backend.ts`。
7. **微信登录密钥与公网地址（P1）**
   - 上次观测 `wechatConfigured:false`。需在 ECS root 交互终端运行 `python3 DEPLOY_DIR/configure-wechat.py` 设置 `WX_SECRET`，再用真实微信账号验证登录。
   - `USTL_URL` 必须设置为最终公网 HTTPS 地址（当前默认 `https://ustl.fwyl.asia`），它决定接口返回的图片/媒体绝对地址。
8. **线上最终状态待验证（P0）**
   - 上次上传 `ustl-edge.conf` 与重启 `ustl-edge` 的命令被中断，需重新检查线上配置是否含 `/manage`/`admin/catalog`/`managers` 并做本机 HTTPS 验证（见第 5 节）。
   - 解包 Nginx 二进制不在仓库中，版本不会随系统包升级；需人工关注安全更新并记录版本。

## 4. 环境变量与密钥设置

后端（`ustl-helper.service`）通过 `EnvironmentFile=/etc/ustl-helper.env` 加载，文件必须 `root:root`、`0600`，不得提交仓库或发到聊天。

| 变量 | 必填/默认 | 用途与设置方式 |
|---|---|---|
| `WX_SECRET` | 必填（未设则 `/api/login` 返回 503） | 微信小程序 AppSecret。用 `python3 DEPLOY_DIR/configure-wechat.py` 在 root 交互终端隐藏输入；脚本校验格式、写回文件、重启 `ustl-helper`，失败自动回滚。不要用命令行参数或聊天传递 |
| `PANEL_KEY` | 必填，deploy 首次运行时自动随机生成 | `/manage` 浏览器登录与控制台管理接口的 Bearer 令牌；拥有全部管理员权限且可调用 `/api/managers`。轮换时用 `sudoedit /etc/ustl-helper.env` 替换为新的 `openssl rand -hex 32`，重启 `ustl-helper`；不要回显或留存明文 |
| `USTL_URL` | 默认 `https://ustl.fwyl.asia` | 对外 HTTPS 基地址，不带末尾 `/`；用于 `/api/upload` 返回的 `fileID` 和照片列表 `image`。域名/入口变化时必须同步修改并重启 |
| `USTL_ADMINS` | 可选，逗号分隔 | 初始微信管理员 OpenID 白名单；其余管理员在 `/manage` 里维护并存入数据库 `managers` 表 |
| `USTL_DATA` | 默认 `/var/lib/ustl-helper` | 生产环境不要改；`ProtectSystem=strict` 下只有 `StateDirectory=ustl-helper` 指向的路径自动可写。若要改目录，必须同时调整 systemd `StateDirectory`/`ReadWritePaths` 和权限 |

其他凭据位置：

- `/etc/ustl-tls/live/ustl.fwyl.asia/privkey.pem`：子域证书私钥，仅 root 可读；由 `ustl-edge.service` 通过 `LoadCredential` 注入 `/run/credentials/ustl-edge.service/`。
- `ROOT_ONLY_DNS_CREDENTIALS`：certbot dns-aliyun 插件使用的阿里云 DNS 凭据，仅 root 可读，仅续期与 DNS 记录操作用。
- 备份默认使用 `/var/lib/ustl-helper/campus.db` 与 `/var/backups/ustl-helper/`，环境变量仅在测试/演练时覆盖（`USTL_DB`/`USTL_DATA`、`USTL_BACKUP_DIR`、`USTL_BACKUP_KEEP`）；生产若覆盖，必须同步更新 `ustl-backup.service` 的 `ReadWritePaths` 与目录属主。

## 5. 部署与验证命令

### 5.1 本地（无需连接生产）

```bash
cd "仓库根目录"

# Shell 与 Python 语法
bash -n server/deploy.sh
python3 -m py_compile server/configure-wechat.py

# systemd 单元静态检查（本机没有 DEPLOY_DIR 与 MAIN_SITE_DIR 下的可执行文件时，
# 会出现 “Command ... is not executable” 的路径告警；用 /bin/true 替换 ExecStart 后可零告警核对指令）
systemd-analyze verify server/ustl-helper.service server/ustl-edge.service \
  server/ustl-backup.service server/ustl-backup.timer \
  server/ustl-renew.service server/ustl-renew.timer

# Nginx 配置语法：本机没有 nginx 二进制，也没有解包副本，无法本地执行 nginx -t；
# 已用脚本静态核对 location 白名单与 app.py 路由一致、花括号配平。到 ECS 上用 5.2 的方式检查。
```

若有已安装依赖的本地虚拟环境，可在 `server/` 下运行 `python -m unittest test_api`；本轮未改动后端代码与测试。

### 5.2 在 ECS 上执行（只读/本机验证，不改变公网）

> 以下命令需在 ECS 上执行，标注“需 root”的在 root 终端执行。不要在未获主人/lead 同意时执行部署、重启、DNS 或 443 切换。

```bash
# 服务与端口现状（root）
systemctl is-active ustl-helper ustl-edge ustl-renew.timer ustl-backup.timer
systemctl status ustl-edge --no-pager
ss -ltnp | grep -E ':(443|18081|18443)\b'

# 证书与续期核对（root）
openssl x509 -in /etc/ustl-tls/live/ustl.fwyl.asia/fullchain.pem -noout -subject -issuer -dates -ext subjectAltName
ls -l /etc/ustl-tls/live/ustl.fwyl.asia/
systemctl list-timers --all --no-pager | grep -E 'ustl-(backup|renew)'
grep -E '^(authenticator|dns_.*credentials)' /etc/ustl-tls/renewal/ustl.fwyl.asia.conf

# root 直接对生产配置执行 nginx -t 或 -T 可能创建临时目录或将属主改为
# 编译默认用户（如 nobody），导致 DynamicUser 服务无法写入。-p 不会改写绝对路径。
# front 和 edge 都应使用副本，替换凭据路径、pid 和所有 *_temp_path 后再检查。
# 以下子 shell 分别检查两个隔离副本。任一步失败即停止，不要继续重载。
# 凭据路径按对应 unit 的 LoadCredential 来源替换，不复制密钥。
(
  set -eu
  tmp=$(mktemp -d /tmp/ustl-nginx.XXXXXXXX)
  trap 'rm -r -- "$tmp"' EXIT
  for svc in ustl-edge ustl-front; do
    mkdir "$tmp/$svc"
    sed -e "s#/run/$svc/#$tmp/$svc/#g" \
        -e 's#/run/credentials/ustl-edge\.service/chain;#/etc/ustl-tls/live/ustl.fwyl.asia/fullchain.pem;#' \
        -e 's#/run/credentials/ustl-edge\.service/key;#/etc/ustl-tls/live/ustl.fwyl.asia/privkey.pem;#' \
        -e 's#/run/credentials/ustl-front\.service/main_chain;#/etc/letsencrypt/live/fwyl.asia/fullchain.pem;#' \
        -e 's#/run/credentials/ustl-front\.service/main_key;#/etc/letsencrypt/live/fwyl.asia/privkey.pem;#' \
        -e 's#/run/credentials/ustl-front\.service/ustl_chain;#/etc/ustl-tls/live/ustl.fwyl.asia/fullchain.pem;#' \
        -e 's#/run/credentials/ustl-front\.service/ustl_key;#/etc/ustl-tls/live/ustl.fwyl.asia/privkey.pem;#' \
        "DEPLOY_DIR/$svc.conf" > "$tmp/$svc.conf"
    awk -v prefix="$tmp/$svc/" '
      /\/run\/(ustl-front|ustl-edge|credentials)\// { exit 1 }
      $1 == "pid" || $1 ~ /_temp_path$/ { if (index($2, prefix) != 1) exit 1 }
    ' "$tmp/$svc.conf"
    DEPLOY_DIR/edge/nginx/usr/sbin/nginx -t -c "$tmp/$svc.conf" -p "$tmp/$svc/"
  done
)

# 本机 HTTPS 路由验证（在 ECS 上，root 或普通用户均可）
R="--resolve ustl.fwyl.asia:18443:127.0.0.1"
curl -fsS $R https://ustl.fwyl.asia:18443/health; echo
curl -sS -o /dev/null -w 'manage=%{http_code}\n' $R https://ustl.fwyl.asia:18443/manage
curl -sS -o /dev/null -w 'campus(list)=%{http_code}\n' $R -H 'Content-Type: application/json' \
  -d '{"action":"list"}' https://ustl.fwyl.asia:18443/api/campus
curl -sS -o /dev/null -w 'managers(noauth)=%{http_code}\n' $R -H 'Content-Type: application/json' \
  -d '{"action":"list"}' https://ustl.fwyl.asia:18443/api/managers
curl -sS -o /dev/null -w 'catalog(noauth)=%{http_code}\n' $R -H 'Content-Type: application/json' \
  -d '{}' https://ustl.fwyl.asia:18443/api/admin/catalog
curl -sS -o /dev/null -w 'unknown=%{http_code}\n' $R -H 'Content-Type: application/json' \
  -d '{}' https://ustl.fwyl.asia:18443/api/unknown
curl -sS -o /dev/null -w 'docs=%{http_code}\n' $R https://ustl.fwyl.asia:18443/docs
curl -sS -o /dev/null -w 'wronghost=%{http_code}\n' -k -H 'Host: wrong.example' \
  https://127.0.0.1:18443/health
```

预期：`/health` 为 200 且 `status=ok`；`/manage` 为 200（含安全响应头）；`campus(list)` 为 200；`managers` 与 `catalog` 无认证均为 403；`unknown` 与 `docs` 为 404；`wronghost` 为 404。另可验证：`GET /api/campus` 应 405，`PUT`/`DELETE` 请求在 Edge 即返回 405；超大请求体在非 upload 路径应 413，`/api/upload` 上限 6m。`/manage` 页面的 `X-Frame-Options`、`Referrer-Policy` 由后端返回，HSTS、nosniff、CSP 与 Permissions-Policy 由 Edge 返回。

### 5.3 上线部署 / 更新（需 root，需主人或 lead 批准）

1. 将 `server/` 下文件同步到 ECS `DEPLOY_DIR/`（至少包含 `deploy.sh` 预检清单中的 26 个文件，含 `migrations.py`、`restore_drill.py`、`import_exams.py`、`test_backup.py`、`test_migrations.py`、`requirements.in/lock`、`ustl-front.*` 等；不包含真实密钥，`/etc/ustl-helper.env` 单独保留）。
2. 确认解包 Nginx 位于 `DEPLOY_DIR/edge/nginx/usr/sbin/nginx`，证书文件存在；否则 `deploy.sh` 会跳过 edge 相关单元并提示。
3. 备份当前 `DEPLOY_DIR/ustl-edge.conf` 和 `/etc/systemd/system/ustl-*.service`、`ustl-*.timer`。
4. 执行部署脚本（首次安装/同步；先预检再部署，会跑单元测试、安装单元、启动/重启服务、校验健康与旧服务状态）：
   ```bash
   cd DEPLOY_DIR
   bash -n deploy.sh
   bash deploy.sh --check   # 只读预检必需交付文件、venv、系统命令并打印计划，不修改系统
   sudo bash deploy.sh      # 需 root；预检通过后统一设置权限、运行 test_api/test_backup/test_migrations、安装单元
   ```
   `deploy.sh` 统一对 26 个必需交付文件设置 `root:root 644`，并运行 `test_api`、`test_backup`、`test_migrations`；在解包 Nginx 与证书存在时安装 `ustl-edge.service`、`ustl-renew.service`、`ustl-renew.timer` 并启用 edge/renew，同时安装 `ustl-front.service`、`ustl-front-cert-check.service/.timer`（**不自动启用/启动 ustl-front**，443 SNI 切换需按 [上线变更记录](上线变更记录.md) 手动执行）；否则只装主后端与备份并提示跳过。脚本不会创建 venv、安装依赖、从仓库复制文件或安装解包 Nginx/证书。脚本末尾会检查 `ustl-helper`、`ustl-backup.timer`、`sunrun-saas`、`sunrun-saas-https`、`sunrun-saas-ssl443` 仍为 active（接管 443 后脚本会检查 `ustl-front` 或 `sunrun-saas-ssl443` 至少一个 active）。
5. 仅更新 Edge 配置时：
   ```bash
   # 先做 5.2 的临时 nginx -t
   cp -a DEPLOY_DIR/ustl-edge.conf DEPLOY_DIR/ustl-edge.conf.bak-$(date +%Y%m%d%H%M%S)
   install -m644 DEPLOY_DIR/ustl-edge.conf.new DEPLOY_DIR/ustl-edge.conf
   systemctl restart ustl-edge
   systemctl is-active ustl-edge
   journalctl -u ustl-edge -n 20 --no-pager
   # 再执行 5.2 的 curl 验证
   ```
6. 设置/轮换密钥（root 交互终端）：
   ```bash
   python3 DEPLOY_DIR/configure-wechat.py   # 仅设置 WX_SECRET 并重启 ustl-helper
   systemctl is-active ustl-helper
   curl -fsS http://127.0.0.1:18081/health
   ```
   `PANEL_KEY`、`USTL_URL`、`USTL_ADMINS` 修改用 `sudoedit /etc/ustl-helper.env`，保存后 `systemctl restart ustl-helper` 并复测 `/health` 与页面。
7. 若后续调整 443 分流/接入（首次接入已于 2026-12-17 完成，需另立维护窗口并获授权）：先备份主站与前端单元/配置，按第 3 节确认方案后切换并验证；切换前后均检查主站与 `ustl.fwyl.asia` 为 200，并验证 `openssl s_client -connect SERVER_IP:443 -servername ustl.fwyl.asia` 返回正确证书与域名。不要在未完成 DNS、证书、443 分流与备案确认前宣称新增接入完成。

## 6. 回滚

### 6.1 Edge 配置或 `ustl-edge` 服务回滚

```bash
# root，在 ECS 上
ls -lt DEPLOY_DIR/ustl-edge.conf.bak-* | head
cp -a DEPLOY_DIR/ustl-edge.conf.bak-YYYYMMDDHHMMSS DEPLOY_DIR/ustl-edge.conf
systemctl restart ustl-edge && systemctl is-active ustl-edge
# 若新配置无法启动，可先停用 Edge，不影响 18081 后端与主站 443：
# systemctl disable --now ustl-edge.service
```

还原后执行 5.2 的 health/manage/鉴权检查。若 `deploy.sh` 装入了新的单元文件，可从备份恢复 `/etc/systemd/system/ustl-*.service|timer` 后 `systemctl daemon-reload`。

### 6.2 密钥/环境变量回滚

`configure-wechat.py` 重启失败会自动写回原 `/etc/ustl-helper.env` 并再次重启。手动修改前建议 `cp -a /etc/ustl-helper.env ROOT_BACKUP_DIR/ustl-helper.env.bak-$(date +%Y%m%d%H%M%S)`（保持 0600），回滚时恢复该文件、保持 `root:root 0600` 并 `systemctl restart ustl-helper`。不要把备份发到聊天或复制进仓库。

### 6.3 未来 443 分流切换的回滚（当前尚未切换）

切换前必须：

1. 备份 `MAIN_SITE_APP`、`MAIN_SITE_ENV`、`/etc/systemd/system/sunrun-saas-ssl443.service` 以及新代理配置；记录当前 main 证书路径与 `sunrun-saas-ssl443` 运行状态。
2. 切换后若主站 443 异常或证书不匹配：停止新代理，恢复原 `sunrun-saas-ssl443.service` 配置与端口 443，`systemctl daemon-reload && systemctl restart sunrun-saas-ssl443`，确认 `https://fwyl.asia`（443）与 `https://fwyl.asia:8443` 恢复 200，再检查 `ustl-edge` 与 `ustl-helper` 未受影响。
3. 如需撤销公网子域：删除阿里云 DNS 中 `ustl` 的 A 记录并等待 TTL 600 过期；保留 `/etc/ustl-tls` 证书与 `ustl-edge` 本机服务不影响主站。主站证书 `/etc/letsencrypt` 与既有续期任务始终不要删除或覆盖。

### 6.4 备份与数据库恢复

恢复数据库前先停止 `ustl-backup.timer`、`ustl-helper` 与 `ustl-edge`，保留原库及 WAL/SHM 文件；对选定备份副本执行 `PRAGMA integrity_check` 确认为 `ok` 后，以 `ustl-helper:ustl-helper`、`0600` 恢复到 `/var/lib/ustl-helper/campus.db`，再启动服务并核对 `/health` 与 `/manage`。详细说明见 `docs/自建后端.md`。

## 7. 本轮已做的本地修改

- `server/ustl-edge.conf`：新增 `Strict-Transport-Security: max-age=31536000`、`Content-Security-Policy`、`Permissions-Policy` 安全头，并限制方法为 `GET`/`HEAD`/`POST`（其他方法 405）；路由白名单、限流、请求体限制与 `/manage`、管理接口匹配关系已核对。
- `server/manage.html`：增加 `referrer` 与 CSP meta 标签（不改既有页面逻辑）。
- `server/deploy.sh`：增加 `--check`/`DEPLOY_CHECK=1` 预检（26 个必需交付文件、venv 可执行文件、系统命令与 root 校验，只读打印计划）；统一对全部交付文件（含 `migrations.py`、`ustl-edge.conf`、`configure-wechat.py`、`restore_drill.py`、`import_exams.py`、`test_backup.py`、`test_migrations.py`、`ustl-front.*`、系统单元/定时器与 requirements 文件）设置 `root:root 644`；测试步骤运行 `test_api`、`test_backup`、`test_migrations`；在解包 Nginx 与证书存在时安装并启用 `ustl-edge.service`、`ustl-renew.service`、`ustl-renew.timer`，并安装（不启动）`ustl-front.service`、`ustl-front-cert-check.service/.timer`。
- `server/ustl-front.conf` / `ustl-front.service` / `ustl-front-cert-check.*`：新增 443 SNI 前端代理（主站 → 127.0.0.1:8443，ustl → 127.0.0.1:18443，设置 X-Forwarded-For），按证书哈希变化每日检查并重启 front；2026-12-17 已上线验证，详见 [上线变更记录](上线变更记录.md)。
- `server/configure-wechat.py`：重启 `ustl-helper` 后检查 `systemctl is-active --quiet ustl-helper`，服务未起来则回滚环境文件并再次重启。
- 数据库迁移：新增 `server/migrations.py` 与 `PRAGMA user_version` 版本机制（当前版本 1，基线 8 表，可重复运行、失败回滚），见 [数据库迁移](数据库迁移.md)。
- 本文件：补齐路由表、阻塞项、环境变量、部署验证与回滚说明；安全加固详情见 [安全审查](安全审查.md)。
