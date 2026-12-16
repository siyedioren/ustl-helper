> 当前开发版已迁移至**自建 FastAPI + SQLite 后端**（`server/`），前端通过 `src/utils/backend.ts` 调用自建 API。公网入口、443 复用、微信合法域名和线上 `TARO_APP_API_BASE` 构建配置尚未完成线上验收，**不能视为公网或生产已打通**；上线前请按 [上线检查清单](docs/上线检查清单.md) 逐项确认。`cloudfunctions/` 与 `src/config/cloud.ts` 仅作微信云开发历史参考，当前部署不再依赖云函数（仅 `import_exams.py` 默认读取 `cloudfunctions/dataInit/index.js` 的考试种子数据）。

# 了科小站 · 辽科大校园助手

<p align="center">
  基于 Taro 3 与自建 FastAPI + SQLite 后端的辽宁科技大学校园生活助手小程序
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Taro-3.6.19-0f5fff" alt="Taro 3.6.19">
  <img src="https://img.shields.io/badge/React-17-61dafb" alt="React 17">
  <img src="https://img.shields.io/badge/TypeScript-5.1-3178c6" alt="TypeScript 5.1">
  <img src="https://img.shields.io/badge/后端-FastAPI-009688" alt="FastAPI">
  <img src="https://img.shields.io/badge/数据库-SQLite-003b57" alt="SQLite">
</p>

---

## 简介

「了科小站」是面向辽宁科技大学在校师生的校园助手微信小程序，集校园地图、资讯聚合、学业工具、生活服务为一体，让新生不迷路、老生更高效。

> **小程序搜索**：微信搜索「了科小站」可找到现有线上版本；自建后端版本的上线状态以 [上线检查清单](docs/上线检查清单.md) 的线上验证结果为准。

## 功能模块

| 模块 | 说明 | 状态 |
|---|---|---|
| **首页聚合** | 精选校园风光、天气、公告、快捷入口 | ✅ |
| **校园地图** | 辽科大主要建筑标注，支持定位与导航 | ✅ |
| **校园导览** | 校园路线、建筑介绍、卫星图坐标 | ✅ |
| **新生攻略** | 入学流程、必看事项、常见问题 | ✅ |
| **校历** | 学期时间节点、假期安排 | ✅ |
| **校园公交** | 校内公交线路与站点导航 | ✅ |
| **GPA 计算器** | 绩点快速计算 | ✅ |
| **倒计时** | 考试、纪念日倒计时（考试来自 `exams` 表） | ✅ |
| **公告** | 学校公告聚合与分类筛选 | ✅ |
| **校园风光** | 照片投稿墙、精选展示、管理员审核 | ✅ |
| **常用网站** | 教务、图书馆、官网等快捷入口 | ✅ |
| **电话簿** | 校内常用电话 | ✅ |
| **周边生活** | 校园周边生活服务 | ✅ |
| **我的收藏/历史** | 个人收藏与浏览记录 | ✅ |

> **说明**：依赖后端的登录、纠错提交、照片投稿与审核、公告管理、访问统计、天气、校历云端更新和考试数据，需要配置 `TARO_APP_API_BASE` 且后端入口可达后使用。本地开发默认连接 `http://127.0.0.1:18081`；后端不可达或未接通时，校园基础名录仍回退展示内置数据（动态同步与提交不可用）。
>
> **课表 / 成绩**：学校使用超星云教务系统，暂无法自动对接，后续将持续探索对接方案。
>
> **考试数据**：存放在 SQLite `exams(name, month, day, sort)` 表，`/api/getExams` 按 `sort,name` 返回。可用 `server/import_exams.py` 从 `cloudfunctions/dataInit/index.js` 的 4 条种子数据幂等导入（默认保留已有值，`--replace` 才更新；`--db` 必填，写入 `/var` 下需 `--allow-var`）；未导入时考试列表为空，小程序倒计时页显示“暂无考试数据”。

## 技术栈

- **前端**：[Taro 3.6.19](https://taro.zone/) + React 17 + TypeScript 5.1
- **状态管理**：Zustand 3.7
- **样式**：SCSS / CSS Modules
- **构建工具**：Webpack 5（`npm run build:wx` / `build:h5` 等），`TARO_APP_API_BASE` 经 `config/index.ts` 的 `defineConstants` 注入
- **自建后端**：FastAPI + Uvicorn + SQLite（`server/app.py`），图片压缩使用 Pillow，天气使用 Open-Meteo
- **边缘接入**：独立解包版 Nginx（`server/ustl-edge.conf`、`server/ustl-edge.service`）+ certbot 续期单元
- **历史方案**：微信云开发（云函数 + 云数据库 + 云存储），源码保留在 `cloudfunctions/`，仅作历史参考

## 项目结构

```text
ustl-helper/
├── src/                      # 小程序前端源码
│   ├── app.tsx               # 小程序入口
│   ├── app.config.ts         # 全局页面/TabBar 配置
│   ├── config/               # 内置校园名录（电话/网址/周边/校历等）
│   ├── hooks/                # 校园数据同步、纠错入口等
│   ├── pages/                # 页面（首页、功能页、学业工具/资讯/生活、我的）
│   ├── components/           # 公共组件
│   ├── store/                # Zustand 状态管理
│   ├── utils/                # 工具函数（backend.ts 为自建 API 客户端）
│   └── static/               # 静态资源
├── server/                   # 自建后端与运维资产
│   ├── app.py                # FastAPI 应用（路由、鉴权、SQLite）
│   ├── manage.html           # 网页管理后台（/manage）
│   ├── backup.py             # 每日 SQLite 备份脚本（完整性校验、锁、原子替换）
│   ├── restore_drill.py      # 备份完整性校验与临时目录恢复演练
│   ├── import_exams.py       # 考试种子数据幂等导入脚本
│   ├── configure-wechat.py   # 交互式设置 WX_SECRET 并重启服务（重启失败回滚）
│   ├── catalog.cjs / catalog.json  # 名录导出脚本与导出结果
│   ├── deploy.sh             # 部署脚本（范围详见 docs/自建后端.md）
│   ├── ustl-edge.conf        # 本机 HTTPS 边缘 Nginx 配置
│   ├── ustl-*.service / *.timer    # systemd 单元
│   ├── test_api.py / test_backup.py  # 后端与备份测试
│   └── requirements.in / requirements.lock
├── cloudfunctions/           # 历史微信云函数（仅参考；dataInit 的考试种子仍供导入脚本使用）
├── docs/                     # 项目文档
├── test/                     # 前端 Jest 测试
├── config/                   # Taro 构建配置
├── .env / .env.development / .env.preview / .env.production / .env.example
│                            # 前端环境配置（TARO_APP_API_BASE 等）
├── project.config.json       # 微信小程序项目配置
├── package.json
└── CHANGELOG.md
```

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/siyedioren/ustl-helper.git
cd ustl-helper
```

### 2. 安装前端依赖

```bash
npm install
```

### 3. 配置

1. **小程序 AppID**：`project.config.json`、`server/app.py`、`.env`、`.env.example` 与 tracked 的 `.env.dev` / `.env.prod` / `.env.test` 中的 `TARO_APP_ID` 已统一为 `wxe9892702f2a9a5a8`（主人已确认）；上线前仍应在重新构建后的 `dist/project.config.json` 与真机登录中核对一致（见 [上线检查清单](docs/上线检查清单.md)）。
2. **自建 API 地址 `TARO_APP_API_BASE`**：通过 Taro 环境文件或构建命令环境变量配置，最终由 `src/utils/backend.ts` 的 `resolveApiBase`/`ensureApiBase` 读取并校验，`config/index.ts` 会优先注入构建命令中的 `TARO_APP_API_BASE`：
   - 加载顺序：`.env` → `.env.local` → `.env.<mode>` → `.env.<mode>.local`（后者覆盖前者）；`.env.local`、`.env.*.local` 已被 `.gitignore` 忽略，用于本机/生产敏感覆盖，不要提交。
   - 开发（`npm run dev:wx` / `dev:h5`）：默认回退 `http://127.0.0.1:18081`；可用 `.env.development.local` 或环境变量覆盖。
   - 预览（`npx taro build --type weapp --mode preview`）：必须显式配置 HTTPS 地址，见 `.env.preview` / `.env.preview.local`。
   - 生产（`npm run build:wx`）：必须显式配置 HTTPS 地址，写入 `.env.production.local`，或构建时传入：
     ```bash
     TARO_APP_API_BASE=https://ustl.fwyl.asia npm run build:wx
     ```
   - 校验行为：生产/预览缺少配置会抛出“后端地址 API_BASE 未配置：请在构建时设置 TARO_APP_API_BASE，或写入 .env.production.local / .env.preview.local”；生产/预览使用 `http://` 会抛出“生产/预览环境 API_BASE 必须使用 HTTPS”；开发环境使用非回环 HTTP 地址会打印警告。校验失败不会提前发送微信登录码。详见 `test/backend.test.js`。
   - 仓库当前 `.env`、`.env.preview`、`.env.production` 的 `TARO_APP_API_BASE` 均为空占位，`.env.development` 为本地默认地址，`.env.example` 为示例；**不要把真实生产地址或密钥提交到仓库**。
3. **服务端配置**：环境变量、`/etc/ustl-helper.env`、`WX_SECRET`、`PANEL_KEY`、`USTL_URL` 等见 [自建后端](docs/自建后端.md)。密钥只能在服务器受保护终端配置，禁止提交到仓库、前端代码或聊天记录。

### 4. 本地开发

```bash
# 微信小程序（watch，默认 development）
npm run dev:wx

# H5（watch）
npm run dev:h5

# 生产构建（微信小程序产物在 dist/）
npm run build:wx
```

使用微信开发者工具导入项目根目录（`project.config.json` 已指定 `miniprogramRoot: "dist/"`），或按工具要求导入 `dist/` 后预览。

### 5. 本地检查与测试

前端：

```bash
npx tsc --noEmit
npx jest --runInBand
```

后端（在 `server/` 下运行；临时库测试不会触碰正式数据库，也不会调用真实微信接口）：

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
.venv/bin/python -m unittest test_api test_backup test_migrations test_import_exams test_catalog -v

# 仅标准库测试（不依赖 fastapi）：
python3 -m unittest -v test_backup test_migrations test_import_exams test_catalog
```

> 依赖文件与版本：`server/requirements.lock` 现为 19 个包、257 条 SHA-256 hash，要求 **Python ≥ 3.11**（`pillow==13.0.0` 修复 12.3.0 的 42 条已知漏洞；其余 18 个版本不变），新环境请用 `pip install --require-hashes -r requirements.lock` 安装；服务器已使用独立 Python 3.12.16 运行时 + venv 部署并通过 pip check、72 项后端测试与 pip-audit 无漏洞检查（系统 `/usr/bin/python3` 未改）。本地被忽略的 `server/.venv` 为 Python 3.14，版本与 lock 略有差异。详见 [依赖审计](docs/依赖审计.md)。
>
> 本地复跑结果（第二轮整合后工作区）：`npx tsc --noEmit` 通过；`npx jest --runInBand` 5 个测试套件 36 项通过；`server/.venv` 下 `python -m unittest test_api test_backup test_migrations test_import_exams test_catalog` 86 项全部通过（`test_api` 31、`test_backup` 21、`test_migrations` 13、`test_import_exams` 12、`test_catalog` 9）；系统 `python3` 四项标准库测试 55 项通过；按 `requirements.lock` 新建 venv 后 `test_api` 31 项通过。完整 `taro build` 本地未完成（主机可用内存不足被 OOM Kill，见 [构建与依赖](docs/构建与依赖.md)），线上与真机项未验证，详见 [上线检查清单](docs/上线检查清单.md)。
>
> 另：`bash -n server/deploy.sh`、`USTL_HELPER_VENV="$PWD/server/.venv" bash server/deploy.sh --check`（预检通过、未修改系统）、`python3 -m py_compile` 通过；`python3 server/import_exams.py --db /tmp/ustl-import-dryrun.db --dry-run` 输出 `source=4 inserted=4 ...`；`systemd-analyze verify` 在开发机仅提示 `/opt/...` 可执行文件不存在（属预期路径警告）。

配置与脚本检查（在仓库根目录）：

```bash
node server/catalog.cjs          # 重新导出 server/catalog.json（需 esbuild；运行后检查 git diff）
bash -n server/deploy.sh         # 部署脚本语法检查
USTL_HELPER_VENV="$PWD/server/.venv" bash server/deploy.sh --check   # 只读部署预检，不修改系统
python3 -m py_compile server/app.py server/migrations.py server/backup.py server/restore_drill.py server/import_exams.py server/configure-wechat.py
```

完整的部署前检查、备份/恢复演练与回滚步骤见 [自建后端](docs/自建后端.md)。

### 6. 文档导航

- [自建后端](docs/自建后端.md)：架构、环境变量、转发规则、测试、维护与回滚
- [校园数据维护](docs/校园数据维护.md)：纠错、审核、发布、校历、考试数据与名录维护
- [上线检查清单](docs/上线检查清单.md)：上线阻塞项、凭据/权限、验证方法、回滚与当前状态
- [部署与HTTPS接入](docs/部署与HTTPS接入.md)：服务器部署、HTTPS 入口、443 复用方案与阻塞项
- [备份与恢复](docs/备份与恢复.md)：备份策略、完整性校验、恢复演练与异地备份建议
- [数据库迁移](docs/数据库迁移.md)：`PRAGMA user_version` schema 版本、幂等/回滚与上线前检查
- [构建与依赖](docs/构建与依赖.md)：Node/Python 依赖声明、可复现安装、OOM 原因与低内存构建方案
- [安全审查](docs/安全审查.md)：安全审查结论、本地加固、精确补丁与需主人决策项
- [依赖审计](docs/依赖审计.md)：带 hash 的 requirements.lock、pip check/pip-audit 结果与 Pillow 风险
- [上线变更记录](docs/上线变更记录.md)：2026-12-17 线上接入的备份位置、验证输出与回滚命令
- [新生必读文案](docs/新生必读文案.md)：业务文案

> `server/deploy.sh` 默认在脚本所在目录（生产 `/opt/ustl-helper`）执行：先只读预检必需交付文件（含 `migrations.py`、`restore_drill.py`、`import_exams.py`、`test_backup.py`、`test_migrations.py`、`catalog.cjs`、`requirements.in`/`requirements.lock`、各单元）与 `venv/bin/python`、`venv/bin/uvicorn` 及系统命令，再统一设置 `root:root 644`、运行 `test_api`/`test_backup`/`test_migrations`；在解包 Nginx 可执行文件与 `/etc/ustl-tls/live/ustl.fwyl.asia/{fullchain,privkey}.pem` 都存在时会安装并启用 `ustl-edge.service`、`ustl-renew.service`、`ustl-renew.timer`，否则只安装 API 与备份单元并提示跳过。`bash server/deploy.sh --check`（或 `DEPLOY_CHECK=1`）只预检并打印计划，不修改系统；脚本仍不会创建 venv、安装依赖、复制仓库文件，也不负责解包 Nginx、证书签发和公网 443 切换。公网接入需按 [部署与HTTPS接入](docs/部署与HTTPS接入.md) 在获得授权后另行执行。

## 管理入口

- **网页管理后台**：`https://<入口域名>/manage`，使用 `PANEL_KEY` 登录，可维护校园资料、待核实反馈、公告、照片审核、访问统计和 `managers`（添加/移除管理员微信 OpenID）。边缘配置当前会转发 `/manage`、`/api/managers` 与 `/api/admin/catalog`，公网入口上线前必须决定管理面的暴露策略（见上线检查清单）。
- **小程序内管理页**：管理员微信 OpenID 通过 `checkAdmin` 校验后，可使用小程序内的校园资料维护、反馈处理、公告管理、照片审核和访问统计页面。只有网页后台的 `managers` 接口（需要 `PANEL_KEY` 会话）可以增删管理员 OpenID。

## 历史：微信云开发

`cloudfunctions/` 下保留了 14 个历史云函数（`campus`、`checkAdmin`、`dataInit`、`getBuildings`、`getExams`、`getFileURL`、`homeAggregate`、`login`、`newsDetail`、`photoManage`、`postManage`、`resolveFiles`、`userStats`、`weather`），以及 `src/config/cloud.ts` 中的历史云环境常量。当前前端通过 `src/utils/backend.ts` 调用自建 API，部署不再需要上传云函数；历史云函数测试使用模拟数据库，不能替代自建服务测试或真机验收。`cloudfunctions/dataInit/index.js` 中的 4 条考试种子数据仍被 `server/import_exams.py` 作为默认导入源。

## 更新日志

详见 [CHANGELOG.md](./CHANGELOG.md)。

## 贡献

欢迎提交 Issue 或 Pull Request。如有功能建议或 Bug 反馈，也可以直接联系作者。

## 作者

- **Czy** — 项目开发与维护

## 许可证

本项目仅供学习交流使用，转载请注明出处。

---

> 辽科大校园助手，一「站」搞定校园生活。
