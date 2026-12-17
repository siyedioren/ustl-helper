# 了科小站 · ICP 备案状态与 80 端口现状只读核查

> **核查日期/时间**：2026-12-17 09:49–09:53 CST（UTC+08:00）
> **核查环境**：本地主机 `hajimi-Bellator-N176`（Ubuntu，工作目录 `/home/hajimi/moring flower/ustl-helper`），通过本地网络与公开信息查询；随后主会话通过本机 workbench CLI 在 ECS 上执行只读命令以补齐 80 端口监听/防火墙与主站证书续期方式证据（不修改任何配置）。**未修改服务器、防火墙、监听、Nginx、DNS 或代码/配置；未读取或导出任何私钥/密钥。**
> **核查对象**：`fwyl.asia`、`www.fwyl.asia`、`ustl.fwyl.asia`，ECS 公网 IP `47.115.231.38`。
> **关联文档**：[上线检查清单](上线检查清单.md)（A 项、B 项、C 项、第 6 项）、[上线变更记录](上线变更记录.md)（第 4、7、8 节）、[部署与HTTPS接入](部署与HTTPS接入.md)（第 1、3、6 项）。

## 0. 结论摘要

| 项目 | 本轮实测结果 | 结论/状态 |
|---|---|---|
| DNS A 记录 | `fwyl.asia`、`www.fwyl.asia`、`ustl.fwyl.asia` 在权威 NS `dns27.hichina.com`、`@8.8.8.8`、`@223.5.5.5` 和系统解析均返回 `47.115.231.38` | 解析一致、生效；未配置 AAAA/CAA/CNAME/TXT |
| 公网 80 端口 | 本地直连 `curl` 在请求发出约 5.0 秒后收到空响应（exit 52，HTTP `000`）；经本地 HTTP 代理返回 `502`；公共检查节点（意大利/荷兰/波兰/加拿大/西班牙）均 `Connection timed out`；ECS 只读检查：仅监听 443/8443/18443/18081，**无 80 监听**，`iptables -S` INPUT ACCEPT、`ufw` inactive、`nft` 无规则输出 | **公网 80 当前不可用**；主机侧无 80 监听且本机防火墙未拦截，外部连接超时表明阿里云 ECS 安全组（或上游网络）未放行 TCP 80 的可能性最大，需在阿里云控制台确认安全组入方向规则 |
| 443 端口与主站 | `https://fwyl.asia/`、`https://www.fwyl.asia/`、`https://ustl.fwyl.asia/health` 连续 3 轮均返回 `200`；外部节点对 ustl 443 也返回 `200` | 443 正常，主站未受影响 |
| TLS 证书 | `fwyl.asia` 证书 SAN 覆盖 `fwyl.asia`、`www.fwyl.asia`，到期 `2027-02-09`；`ustl.fwyl.asia` 证书到期 `2027-03-16`；两者均 `Verify return code: 0 (ok)` | 证书与 SNI 匹配正常；未导出私钥 |
| ICP 备案 | 工信部备案系统首页返回 HTTP `521` 与 JS 反爬挑战，当前环境无法查询；仓库、可抓取主页和公开搜索均未发现备案号 | **无法从当前环境核验备案状态**；备案号、主体、接入商、有效性均未知，需负责人本人在工信部系统/接入商侧确认 |

## 1. 核查边界与环境限制

- 本轮仅执行只读网络命令（`dig`、`curl`、`openssl s_client`、`getent`、只读 Python socket 探测）、公开网页/公开 API 查询和仓库文本检索；没有执行 POST、上传、登录、配置写入或任何变更操作。
- **本地网络经过 Clash TUN**：`ip route get 47.115.231.38` 显示 `via 198.18.0.2 dev FlClash table 2022 src 198.18.0.1`。因此本地 socket 建连在 `198.18.0.1` 上瞬间成功，不能直接代表 ECS 端 TCP 握手真实完成；80 端口结论结合了本地行为、代理行为和外部检查节点结果。
- 环境变量中存在本地代理 `HTTP_PROXY/HTTPS_PROXY=http://127.0.0.1:7890/`。下面分别记录“默认走代理”和 `--noproxy '*'` 的结果，避免把代理故障误判为服务器行为。
- 首次 HTTPS 直连测试中 `https://fwyl.asia/` 与 `https://ustl.fwyl.asia/health` 各出现一次 6 秒超时（`curl` exit 28），随后连续 3 轮共 9 次请求全部 `200`；该短暂波动是否与本地 Clash 通道有关尚未定位，已作为观察项记录。

## 2. DNS 核查

### 2.1 实际执行的命令

```bash
timeout 8 dig +time=3 +tries=1 +noall +answer +comments <name> <A|AAAA|CAA|TXT> @8.8.8.8
timeout 8 dig +time=3 +tries=1 +noall +answer +comments <name> <A|AAAA|CAA|TXT> @223.5.5.5
timeout 8 dig +time=3 +tries=1 +noall +answer +comments <name> <A|AAAA|CAA|TXT> @dns27.hichina.com
timeout 8 dig +time=3 +tries=1 +noall +answer +comments fwyl.asia <NS|CNAME> @8.8.8.8
timeout 8 dig +time=3 +tries=1 +noall +answer +comments fwyl.asia <NS|CNAME> @223.5.5.5
timeout 8 getent ahosts <name>
```

### 2.2 实际结果摘要

| 名称 | 类型 | 解析器 | 实际答案 | 退出码/状态 |
|---|---|---|---|---|
| `fwyl.asia` | A | `@8.8.8.8` | `fwyl.asia. 1 IN A 47.115.231.38` | exit 0，NOERROR，ANSWER 1 |
| `fwyl.asia` | A | `@223.5.5.5` | `fwyl.asia. 598 IN A 47.115.231.38` | exit 0，NOERROR，ANSWER 1 |
| `fwyl.asia` | A | `@dns27.hichina.com`（权威） | `fwyl.asia. 475 IN A 47.115.231.38` | exit 0，NOERROR，ANSWER 1 |
| `www.fwyl.asia` | A | `@8.8.8.8` / `@223.5.5.5` / `@dns27.hichina.com` | 均为 `47.115.231.38`（权威 TTL 475） | exit 0，NOERROR，ANSWER 1 |
| `ustl.fwyl.asia` | A | `@8.8.8.8` / `@223.5.5.5` / `@dns27.hichina.com` | 均为 `47.115.231.38`（TTL 分别 439/438/314） | exit 0，NOERROR，ANSWER 1 |
| `fwyl.asia`、`www.fwyl.asia`、`ustl.fwyl.asia` | AAAA | 上述三个解析器 | 无答案 | exit 0，NOERROR，ANSWER 0 |
| `fwyl.asia`、`www.fwyl.asia`、`ustl.fwyl.asia` | CAA | 上述三个解析器（含权威） | 无答案（NOERROR/NODATA） | exit 0，NOERROR，ANSWER 0，AUTHORITY 1 |
| `fwyl.asia`、`www.fwyl.asia`、`ustl.fwyl.asia` | TXT | `@dns27.hichina.com` | 无答案 | exit 0，NOERROR，ANSWER 0 |
| `fwyl.asia` | NS | `@8.8.8.8`、`@223.5.5.5` | `dns28.hichina.com.`、`dns27.hichina.com.`（TTL 3600/3599） | exit 0，NOERROR，ANSWER 2 |
| `fwyl.asia` | CNAME | `@8.8.8.8`、`@223.5.5.5` | 无答案 | exit 0，NOERROR，ANSWER 0 |
| 三个域名 | 系统解析 | `getent ahosts` | 均为 `47.115.231.38` | 三次 exit 0 |

### 2.3 证据小结

- 三域名 A 记录与既有记录一致，均指向 `47.115.231.38`；权威解析与公共解析一致。
- 未配置 AAAA（无 IPv6 入口）、未配置 CAA（不限制可签发 CA）、未配置 CNAME、未发现 TXT 记录。
- 域名注册信息（RDAP，见第 5 节）显示 NS 为 `dns27.hichina.com` / `dns28.hichina.com`，与 DNS 查询一致。

## 3. 80 端口现状与 443 对照

### 3.1 本地命令与结果

执行命令（HEAD 与 GET 均测试，`--max-time 8`，`timeout 12`）：

```bash
# 默认走本地 HTTP 代理
timeout 12 curl -sS -I --max-time 8 -o /dev/null \
  -w 'http_code=%{http_code} time_total=%{time_total} remote_ip=%{remote_ip} remote_port=%{remote_port}\n' \
  http://fwyl.asia/

# 绕过代理直连
timeout 12 curl --noproxy '*' -sS -I --connect-timeout 6 --max-time 8 -o /dev/null \
  -w 'http_code=%{http_code} time_total=%{time_total} remote_ip=%{remote_ip} remote_port=%{remote_port}\n' \
  http://ustl.fwyl.asia/
```

实际结果：

| 请求目标 | 方式 | HTTP 状态/curl 退出码 | 观察现象 |
|---|---|---|---|
| `http://fwyl.asia/` | 默认代理（127.0.0.1:7890） | `http_code=502`，exit 0（收到代理响应） | `HTTP/1.1 502 Bad Gateway`，`Content-Length: 0`，`time_total≈5.03s` |
| `http://www.fwyl.asia/` | 默认代理 | `http_code=502`，exit 0 | 同上，`time_total≈5.03s` |
| `http://ustl.fwyl.asia/` | 默认代理 | `http_code=502`，exit 0 | 同上，`time_total≈5.02s` |
| `http://47.115.231.38/` | 默认代理 | `http_code=502`，exit 0 | 同上，`time_total≈5.03s` |
| `http://fwyl.asia/`（GET/HEAD） | `--noproxy '*'` | `http_code=000`，**exit 52** | 报 `curl: (52) Empty reply from server`；`remote_ip=47.115.231.38`、`remote_port=80`，约 5.03 秒后空响应 |
| `http://www.fwyl.asia/`（GET/HEAD） | `--noproxy '*'` | `http_code=000`，exit 52 | 同上，约 5.02–5.04 秒 |
| `http://ustl.fwyl.asia/`（GET/HEAD） | `--noproxy '*'` | `http_code=000`，exit 52 | 同上，约 5.03 秒；详细输出显示 `Request completely sent off` 后等待约 5 秒报 `Empty reply from server` |
| `http://47.115.231.38/`（GET/HEAD） | `--noproxy '*'` | `http_code=000`，exit 52 | 同上，约 5.03 秒 |
| 直连 `47.115.231.38:80` 只读 Python socket | 本地 | 连接后 `recv()` 返回 `b''` | 连接瞬间成功（本地 TUN，见下），发送 `GET / HTTP/1.1` 后 5.029 秒收到空数据 |

补充观察：

- `ip route get 47.115.231.38` 输出：`47.115.231.38 via 198.18.0.2 dev FlClash table 2022 src 198.18.0.1 uid 1000`，说明本地直连测试仍经过本地 Clash TUN；因此“本地 TCP 瞬间连接成功”不代表远端 80 端口真实监听。
- 默认代理路径下代理返回 `502 Bad Gateway` 且同样约 5 秒后才返回，说明代理向上游 80 发起连接也未获得 HTTP 响应。
- 仓库现有 Nginx 配置中没有任何 `listen ... 80`：`server/ustl-front.conf` 仅监听 `443 ssl`（两个 SNI server 块），`server/ustl-edge.conf` 仅监听 `127.0.0.1:18443 ssl`；在 `server/` 与 `docs/` 中检索 `listen 80`/`:80` 未发现 80 监听配置。

### 3.2 外部只读节点验证（独立于本地 Clash 通道）

使用公开只读 HTTP 检查服务 check-host.net（GET 方式提交，仅请求目标 URL，不写入目标）：

| 目标 | 检查节点与结果 | 报告链接 |
|---|---|---|
| `http://fwyl.asia/` | 意大利 `it3`、荷兰 `nl2`、波兰 `pl1` 均 `Connection timed out`（约 3.39–3.62 秒），无 HTTP 响应 | <https://check-host.net/check-report/6045dc89k9ee> |
| `http://ustl.fwyl.asia/` | 加拿大 `ca1`、西班牙 `es2`、意大利 `it3` 均 `Connection timed out`（约 3.32–3.51 秒），无 HTTP 响应 | <https://check-host.net/check-report/6045df27k260> |
| `https://ustl.fwyl.asia/health`（443 对照） | 阿塞拜疆 `az1`、俄罗斯 `ru2`、美国 `us4` 均 `OK`、HTTP `200`，解析到 `47.115.231.38`（约 1.19–2.21 秒） | <https://check-host.net/check-report/6045e71ek13f> |

结论：从多个境外公网节点看，IPv4 80 端口连接超时，而 443 正常返回 200；与本地观察一致。**具体原因（ECS 安全组未放行 80、主机防火墙丢弃，或主机无监听）无法从本地/外部探测确定**，需要按第 7 节在 ECS 或阿里云控制台做只读核实。

### 3.3 443 端口对照（健康检查与响应头）

执行：

```bash
timeout 15 curl --noproxy '*' -sS --connect-timeout 6 --max-time 8 -o /dev/null \
  -w 'code=%{http_code} connect=%{time_connect} tls=%{time_appconnect} total=%{time_total} ip=%{remote_ip} verify=%{ssl_verify_result}\n' \
  <url>
```

连续 3 轮结果：

| URL | 3 轮结果 |
|---|---|
| `https://fwyl.asia/` | 均 `code=200`，`connect≈0.0007–0.0011s`，`tls≈0.20–0.23s`，`total≈0.31–0.34s`，`ip=47.115.231.38`，`verify=0` |
| `https://www.fwyl.asia/` | 均 `code=200`，耗时同上，`verify=0` |
| `https://ustl.fwyl.asia/health` | 均 `code=200`，耗时同上，`verify=0` |

`https://ustl.fwyl.asia/health` 实际响应头与正文摘要：

- `HTTP/1.1 200 OK`
- `Server: nginx`（无版本号）
- `Content-Type: application/json`，`Content-Length: 40`
- `X-Content-Type-Options: nosniff`
- `Strict-Transport-Security: max-age=31536000`
- `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-src 'none'; frame-ancestors 'none'`
- `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()`
- 正文：`{"status":"ok","wechatConfigured":false}`

主站 `https://fwyl.asia/` 与 `https://www.fwyl.asia/` 返回 `200 OK`、`Content-Type: text/html; charset=utf-8`、`Content-Length: 8370`，页面标题为“跑步任务台”；主站仍正常服务。

## 4. 443/TLS 证书元数据

### 4.1 实际执行的命令

```bash
timeout 12 bash -c "echo | openssl s_client -connect 47.115.231.38:443 \
  -servername <host> -showcerts 2>/tmp/ssl_<host>.err \
  | openssl x509 -noout -subject -issuer -dates -fingerprint -sha256 -ext subjectAltName"
# 仅输出证书公开字段；未读取/导出私钥，未执行任何证书写入
timeout 12 bash -c "echo | openssl s_client -connect 47.115.231.38:443 \
  -servername <host> 2>&1 | grep -E 'Verify return code|Protocol|Cipher'"
```

### 4.2 实际结果

| SNI / 域名 | Subject | Issuer | notBefore（GMT） | notAfter（GMT） | SAN | 校验结果 |
|---|---|---|---|---|---|---|
| `fwyl.asia` | `CN=fwyl.asia` | `C=US, O=Let's Encrypt, CN=YE1` | `Nov 11 01:25:24 2026` | `Feb  9 01:25:23 2027` | `DNS:fwyl.asia, DNS:www.fwyl.asia` | `Verify return code: 0 (ok)` |
| `www.fwyl.asia` | `CN=fwyl.asia`（同一张证书） | 同上 | 同上 | 同上 | 同上 | `Verify return code: 0 (ok)` |
| `ustl.fwyl.asia` | `CN=ustl.fwyl.asia` | `C=US, O=Let's Encrypt, CN=YE1` | `Dec 16 10:01:36 2026` | `Mar 16 10:01:35 2027` | `DNS:ustl.fwyl.asia` | `Verify return code: 0 (ok)` |

证书 SHA-256 指纹（公开元数据）：

- `fwyl.asia` / `www.fwyl.asia`：`6B:31:11:00:6C:0D:A1:F2:14:09:4D:DF:87:36:75:C1:9B:28:CE:94:61:FC:7F:39:9B:D2:49:6B:E6:C2:6F:59`
- `ustl.fwyl.asia`：`8C:12:6C:B6:2C:A5:A7:7A:4C:15:09:07:A6:56:6C:10:AA:CC:78:6B:1F:1F:B9:1C:DD:E1:F2:07:B7:C5:3E:68`

TLS 连接摘要：`TLSv1.3`，`TLS_AES_256_GCM_SHA384`。以 2026-12-17 计，主站证书剩余约 54 天，`ustl.fwyl.asia` 证书剩余约 89 天；与 [上线变更记录](上线变更记录.md) 第 8.3 节记录一致。

## 5. ICP 备案核查

### 5.1 工信部官方渠道尝试

```bash
timeout 20 curl --noproxy '*' -sS -I --connect-timeout 8 --max-time 15 https://beian.miit.gov.cn/
timeout 20 curl --noproxy '*' -sS --connect-timeout 8 --max-time 15 \
  -o /tmp/beian.html -w 'http_code=%{http_code} size=%{size_download} content_type=%{content_type}\n' \
  https://beian.miit.gov.cn/
```

实际结果：

- HEAD：`HTTP/2 521`，`server: nginx`，`set-cookie: __jsluid_s=...`，exit 0（收到 HTTP 响应）。
- GET：`http_code=521`、`size=884`、`content_type=`，exit 0。
- 响应正文是 JS 挑战脚本（`document.cookie=...__jsl_clearance_s...`），属于站点反爬/人机校验，未能进入公开查询页面。
- 未使用 POST 或任何写入接口，也未尝试绕过验证码。

**结论：当前环境无法从工信部备案系统核验 `fwyl.asia` 或 `ustl.fwyl.asia` 的备案状态；本报告不推测也不声明任何备案号或备案主体。**

### 5.2 仓库与主页线索

- 仓库全文检索（排除 `node_modules`、`.git`、`.temp`、`.swc`、`server/.venv`）使用关键词 `ICP|备案|beian|备案号|fwyl.asia`：
  - 未发现任何已记录的 ICP 备案号、备案主体或备案查询结果；
  - 仅在文档中记录为“待负责人确认/旧记录提到可能存在备案问题”：
    - [上线检查清单](上线检查清单.md) A 项（第 16、44–59 行）及第 6 项（第 391 行）：`fwyl.asia`（`.asia`）ICP 备案状态与是否需要 80 端口待负责人确认；
    - [上线变更记录](上线变更记录.md) 第 7.6 节（第 115 行）：备案主体、接入商与备案有效状态需负责人到工信部备案系统确认；
    - [部署与HTTPS接入](部署与HTTPS接入.md) 第 3 节第 6 项（第 103–104 行）：旧交接文档提到 `fwyl.asia`（`.asia`）存在备案问题、80 端口走不通，**本轮之前未核实**。
- 主页 HTML 只读抓取：`https://fwyl.asia/` 和 `https://www.fwyl.asia/` 均返回 HTTP 200、8370 字节，`<title>跑步任务台</title>`；对正文检索 `ICP|备案|beian` 无匹配。**这只说明当前抓取到的主页 HTML 未展示备案号，不等同于该域名未备案**（备案号可能只在其他页面、资源或由负责人持有材料中体现）。

### 5.3 公开搜索与第三方查询（非权威，仅作线索）

- `web_search` 查询 `"fwyl.asia" 备案`、`"fwyl.asia" ICP`、`site:beian.miit.gov.cn fwyl.asia`、`"fwyl.asia"`、`"ustl.fwyl.asia"`、`fwyl.asia whois`，返回结果均为其他域名或无关内容，未找到与 `fwyl.asia` 直接相关的备案信息。
- `https://icp.chinaz.com/fwyl.asia`：`curl` exit 28，8 秒连接超时（未取得内容）。
- `https://www.aizhan.com/cha/fwyl.asia/`：HTTP 200、69542 字节；页面未包含“备案”字段或备案结果（页面中未发现 `备案` 字样）。
- `https://icp.aizhan.com/fwyl.asia/`：HTTP 200、3714 字节，页面正文为“维护中 - 爱站网 站点功能正在更新维护中”。
- 以上第三方站点均非工信部权威渠道，且未给出可用备案结论，**不能据此认定已备案或未备案**。

### 5.4 域名注册公开信息（RDAP）

来源：`https://rdap.identitydigital.services/rdap/domain/fwyl.asia`（HTTP 200，exit 0）。实际字段摘要：

| 字段 | 值 |
|---|---|
| `ldhName` | `fwyl.asia` |
| `status` | `active` |
| 注册时间 (`registration`) | `2026-09-09T13:32:58.715Z` |
| 到期时间 (`expiration`) | `2027-09-09T13:32:58.715Z` |
| 最近变更 (`last changed`) | `2026-11-11T00:22:37.799Z` |
| 注册商 (`registrar`) | `Alibaba Cloud Computing Ltd. d/b/a HiChina (www.net.cn)` |
| NS | `dns27.hichina.com`、`dns28.hichina.com` |
| 注册人 (`registrant`) | RDAP 已脱敏，`fn` 为空 |

观察：该域名注册时间较新（约 3 个月），到期日为 2027-09-09；注册商为阿里云/万网（HiChina）。域名状态本身为 `active`，但这与 ICP 备案是否有效是两回事，不能互相替代。

## 6. 未知项

1. `fwyl.asia`（以及子域 `ustl.fwyl.asia`）是否存在有效 ICP 备案、备案号、备案主体名称/性质、接入商、审核日期与当前状态（正常/取消/注销/空壳等）。
2. `.asia` 后缀在当前备案与微信小程序域名审核中的具体要求/限制（需以工信部备案系统、接入商和微信公众平台实际反馈为准）。
3. 阿里云 ECS 安全组（或上游网络）是否放行了 TCP 80：ECS 内只读已确认无 80 监听、`iptables`/`ufw` 未拦截，具体安全组入方向规则需在阿里云控制台确认；无法从 ECS 内部直接证明安全组规则。
4. 主站 `fwyl.asia` 的续期触发机制：已在 ECS 只读确认 `/etc/letsencrypt/renewal/fwyl.asia.conf` 的 `authenticator = dns-aliyun`（不依赖 80 端口），但未发现独立的 certbot systemd timer/cron 任务；其实际触发/续期方式仍需主人确认。
5. 微信公众平台当前是否已配置合法域名，以及平台侧对备案状态的校验结果。
6. 第一次直连测试中两次 6 秒瞬时超时的原因（本地 Clash 链路波动或远端瞬时限流/拥塞）。

## 7. 风险与建议

### 7.1 备案未确认/可能未备案的风险

- **上线阻塞**：微信小程序服务器合法域名通常要求 HTTPS 且域名已完成 ICP 备案；在备案状态确认前配置微信合法域名或提交审核可能被拒，甚至影响已发布版本。
- **合规与替换成本**：若 `fwyl.asia` 实际未备案或备案异常，继续对外提供 mainland 服务存在合规风险；改用已备案域名会连带影响 DNS A 记录、TLS 证书、`ustl-front.conf` 的 `server_name`、`USTL_URL`、微信合法域名及前端构建配置，需重新规划与验收。
- **域名时效**：`.asia` 域名注册于 2026-09-09、到期 2027-09-09，距今约 9 个月；若决定继续使用，应确认自动续费/到期提醒，避免证书与业务因域名到期失效。

### 7.2 80 端口不可达的影响

- **证书续期**：`ustl.fwyl.asia` 与主站 `fwyl.asia` 的续期配置均为 `authenticator = dns-aliyun` DNS-01 方式（ECS 只读确认 `/etc/letsencrypt/renewal/fwyl.asia.conf` 与 `/etc/ustl-tls/renewal/ustl.fwyl.asia.conf`），**均不依赖 80 端口**；主站续期的实际触发机制（未发现独立 certbot timer/cron）仍需确认，但 80 不可达不是续期阻塞。
- **微信合法域名/校验**：合法域名配置通常使用 HTTPS；80 关闭本身未必阻止微信域名配置，但若后续任何平台校验、域名归属验证要求纯 HTTP 访问，可能失败。
- **用户访问与 SEO**：用户手动输入 `http://` 或旧链接时，当前不会得到 301/302 跳转到 HTTPS，而是约 5 秒后连接失败/空响应，影响体验和搜索引擎抓取（搜索引擎对未备案/80 不可达站点也较不友好）。
- **主站不受影响的现状**：443 与主站 8443 目前正常；80 端口若将来要开放，必须作为独立变更处理，不能改动现有 443 SNI 分流与主站服务。

### 7.3 需主人/管理员本人查询或决定的事项

1. **工信部备案人工核验（必须）**：由负责人本人打开 <https://beian.miit.gov.cn/>，在“ICP备案查询”中分别核对 `fwyl.asia`（并确认 `ustl.fwyl.asia` 子域是否随主域备案覆盖）的：备案号、主体名称、主体性质、网站/APP 备案信息、接入商、审核通过时间、当前状态；同时可在阿里云备案控制台核对本账号下的备案与接入信息，并保存截图/记录归档。
2. **域名取舍决定**：确认备案有效后决定继续使用 `ustl.fwyl.asia`；若备案缺失/异常，决定是否改用已备案域名，并明确由此产生的证书、DNS、`USTL_URL`、Nginx `server_name`、微信域名配置变更范围。
3. **是否需要 80 端口**：决定是否仅保持 HTTPS-only（当前状态，无需 80），还是需要 80 做 HTTP→HTTPS 跳转、平台验证或用户便利。若需要，授权在维护窗口实施最小变更（包含阿里云安全组放行 TCP 80 与 ustl-front 独立 80 server 块）。
4. **确认主站证书续期触发机制**：ECS 只读确认主站证书配置 `authenticator = dns-aliyun`（不依赖 80 端口），但未发现独立 certbot systemd timer/cron；请主人确认其实际自动续期机制或安排观察。
5. **微信公众平台侧确认**：备案确认通过后，由小程序管理员在公众平台确认并要求提交 `https://ustl.fwyl.asia` 合法域名，记录平台审核结果。

### 7.4 ECS 只读核实结果（本轮已通过 workbench CLI 执行）与剩余控制台检查

2026-12-17 约 09:56 CST 在 ECS 上执行的只读命令（未修改任何配置）：

```bash
ss -ltnp | grep -E ':(80|443|8443|18443|18081)\b'
# 结果：仅 0.0.0.0:443 (nginx ustl-front)、0.0.0.0:8443 (sunrun-saas python)、
#       127.0.0.1:18443 (nginx ustl-edge)、127.0.0.1:18081 (uvicorn)；无 :80 监听。

iptables -S                 # -P INPUT ACCEPT / FORWARD ACCEPT / OUTPUT ACCEPT，无额外拦截规则
ufw status verbose          # Status: inactive
nft list ruleset            # 无规则输出
grep -E '^(authenticator|installer|server)' /etc/letsencrypt/renewal/fwyl.asia.conf
# 结果：authenticator = dns-aliyun；server = https://acme-v02.api.letsencrypt.org/directory
# （/etc/ustl-tls/renewal/ustl.fwyl.asia.conf 也为 dns-aliyun）
systemctl list-timers --all | grep -iE 'certbot|renew'   # 仅 ustl-renew.timer；无独立主站 certbot timer
ls /etc/cron.d; grep -rn certbot /etc/cron.d /etc/crontab  # 未见主站 certbot 定时任务
```

结论：主机侧**无 80 监听**且本机防火墙未拦截；公网 80 超时的最可能原因是**阿里云 ECS 安全组/上游未放行 TCP 80**。剩余需在阿里云控制台确认（本轮无法从 ECS 内部读取安全组规则）：

```text
阿里云控制台 → ECS 实例 i-f8zgiuavy48dnavkeba8 → 安全组 → 入方向规则：
确认是否放行 TCP 80；若不放行，则当前公网 80 超时与配置一致，保持 HTTPS-only 即可。
```

### 7.5 最小后续操作建议（仅建议，本轮不执行）

- **若备案有效且不需要 80**：保持现状即可，不新增 80 监听、不改安全组；继续观察 443 与证书续期；仅在维护窗口按 C 项进行 `certbot renew --dry-run` 演练。
- **若决定开放 80（需单独授权和备份）**：
  1. 变更前备份 `ustl-front.conf`、`ustl-front.service`、当前 443/健康检查结果与主站服务状态；
  2. 在 `ustl-front` 中增加独立 `server { listen 80; ... }` 块，按域名做 301 到 `https://$host$request_uri`（明确处理 `fwyl.asia`/`www.fwyl.asia`/`ustl.fwyl.asia`，不影响现有 443 server 块和主站 8443 上游）；不得改主站 `/etc/letsencrypt` 与主站单元；
  3. 使用现有临时回环/nginx 配置校验方法验证 `nginx -t` 后，再在维护窗口重载/重启 `ustl-front`；同时在阿里云安全组仅新增所需的 TCP 80 入方向规则；
  4. 验证三域名 HTTP 301 到 HTTPS、主站 `https://fwyl.asia/` 与 `https://www.fwyl.asia/` 仍 200、`https://ustl.fwyl.asia/health` 仍 200。
  - **回滚**：恢复备份的 `ustl-front.conf` 并 `nginx -t` 后重启 `ustl-front`；删除安全组新增的 TCP 80 入方向规则；确认 443 主站与 ustl 健康检查恢复 200，未触碰主站 8443 与 `/etc/letsencrypt`。
- **若备案无效需换域名**：先由负责人确定新域名与备案信息，再另立变更任务处理 DNS、证书、Nginx、`USTL_URL`、前端构建与微信平台配置；在确定前不要对外宣传或绑定微信合法域名。
- **可选低优先级**：如确定证书签发只使用特定 CA，可后续评估添加 CAA 记录；当前未配置 CAA，不是阻塞项。

## 8. 本轮边界声明与仓库状态

- **本轮未做任何配置修改**：未修改服务器、ECS 安全组、防火墙、监听、Nginx、DNS、应用代码或配置文件；未执行任何 POST、上传、重启、证书签发/续期操作；未读取或打印任何私钥、密钥、环境变量值。ECS 侧只读检查通过 workbench CLI 执行（未 SSH、未改配置）；本文件随后纳入本地文档提交。
- 本轮仅新增本文件 `docs/ICP备案与80端口核查.md`（后续更新了 ECS 只读补充证据）。
- 核查开始时 `git status --short` 已显示工作区存在其他任务产生的未提交改动/未跟踪文件（包括 `docs/备份与恢复.md`、`docs/校园数据维护.md` 及若干新增文档/服务示例文件）；这些不是本轮改动，本轮未触碰、未回滚、未提交。新增本文件后，本轮自身产生的变更仅为该文档。
