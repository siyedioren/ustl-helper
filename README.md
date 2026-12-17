# 了科小站 · 辽科大校园助手

<p align="center">
  基于 Taro 3.6 与自建 FastAPI + SQLite 后端的辽宁科技大学校园生活助手微信小程序
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Taro-3.6.19-0f5fff" alt="Taro 3.6.19">
  <img src="https://img.shields.io/badge/React-17-61dafb" alt="React 17">
  <img src="https://img.shields.io/badge/TypeScript-5.1-3178c6" alt="TypeScript 5.1">
  <img src="https://img.shields.io/badge/后端-FastAPI-009688" alt="FastAPI">
  <img src="https://img.shields.io/badge/数据库-SQLite-003b57" alt="SQLite">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License: MIT">
</p>

---

## 简介

「了科小站」是面向辽宁科技大学在校师生的校园助手微信小程序，集校园地图、资讯聚合、学业工具、生活服务与校园数据维护于一体，让新生不迷路、老生更高效。

当前版本：**2.0.1**。前端采用 Taro 3.6.19 + React 17 + TypeScript 5.1 + Zustand + Sass；后端由微信云开发迁移为自建 **FastAPI + SQLite** 服务（`server/`），支持管理员后台、纠错审核、照片投稿/头像、访问统计、每日备份与恢复演练。

## 当前状态（2.0.1）

**已完成并有记录**

- 自建 FastAPI + SQLite 后端上线：后端 `/health`、核心接口与主站已做过线上验证（含未登录管理接口 403、考试种子数据返回、主站 200）。
- 依赖与运行时安全：`server/requirements.lock` 使用带 SHA-256 hash 的锁定版本；服务器已切换至独立 CPython 3.12.16 运行时并升级 `pillow==13.0.0`（系统 Python 未改动，本地/服务器 `pip-audit` 无已知漏洞、后端测试通过）。
- HTTPS 与证书：公网 HTTPS 入口、443 SNI 分流与主站隔离已验证；证书续期 `certbot renew --dry-run` 通过，证书变更检查服务缺陷已修复并复跑通过。
- 前端构建：GitHub Actions 工作流 [`.github/workflows/taro-build.yml`](.github/workflows/taro-build.yml) 在 `ubuntu-latest` + Node 22 上执行 `npx taro build --type weapp`，校验 `dist/app.js`、AppID 与生产 API 地址后上传 artifact `ustl-helper-dist`；`dist/` 不提交仓库。
- 校园数据与测试：本地前端/后端测试通过，考试导入、备份/恢复、数据库迁移、名录差异校验与异地备份准备脚本均有本地测试/演练记录。
- 安全清理：旧管理员 OpenID 已在当前工作树与全部 git 历史中替换为占位符 `REPLACE_WITH_ADMIN_OPENID`（2026-12-17 历史改写并重新指向 `main`/tag `v2.0.1`；外部 fork、缓存或旧克隆可能仍保留旧对象，详见 [历史管理员OpenID处置决策](docs/历史管理员OpenID处置决策.md)）。

**尚未完成 / 待管理员或负责人**

- 微信侧：`WX_SECRET`（AppSecret）输入、真机微信登录与核心业务验收、微信公众平台合法域名配置、小程序上传/审核/发布（需管理员本人）。
- 数据与合规：校历新学期/基础名录扩充是否发布、历史微信云数据迁移、ICP 备案状态核对与是否开放 80 端口、异地备份目标与凭据。
- 因此本仓库**不代表完整生产闭环**；逐项状态、验证方法与回滚见 [上线检查清单](docs/上线检查清单.md)。

## 功能模块

| 模块 | 说明 | 状态 |
|---|---|---|
| **首页聚合** | 精选校园风光、天气、公告、快捷入口 | 已实现 |
| **校园地图** | 辽科大主要建筑标注，支持定位与导航 | 已实现 |
| **校园导览** | 校园路线、建筑介绍、卫星图坐标 | 已实现 |
| **新生攻略** | 入学流程、必看事项、常见问题 | 已实现 |
| **校历** | 学期时间节点、假期安排 | 已实现 |
| **校园公交** | 校内公交线路与站点导航 | 已实现 |
| **GPA 计算器** | 绩点快速计算 | 已实现 |
| **倒计时** | 考试、纪念日倒计时（考试数据来自 `exams` 表） | 已实现 |
| **公告** | 学校公告聚合与分类筛选 | 已实现 |
| **校园风光** | 照片投稿墙、精选展示、管理员审核 | 已实现 |
| **常用网站** | 教务、图书馆、官网等快捷入口 | 已实现 |
| **电话簿** | 校内常用电话 | 已实现 |
| **周边生活** | 校园周边生活服务 | 已实现 |
| **我的收藏/历史** | 个人收藏与浏览记录 | 已实现 |

> 依赖后端的登录、纠错提交、照片投稿与审核、公告管理、访问统计、天气、校历云端更新和考试数据，需要配置可用的 `TARO_APP_API_BASE` 且后端可达；后端不可达时校园基础名录仍回退展示内置数据。
>
> 学校教务使用超星云教务系统，当前未自动对接课表/成绩；考试种子数据可由 `server/import_exams.py` 从 `cloudfunctions/dataInit/index.js` 幂等导入 SQLite `exams` 表。

## 技术栈

- **前端**：Taro 3.6.19 + React 17 + TypeScript 5.1 + Zustand 3.7 + SCSS/CSS Modules + Webpack 5
- **后端**：FastAPI + Uvicorn + SQLite（`server/app.py`），图片处理使用 Pillow，天气使用 Open-Meteo
- **部署/运维**：systemd 单元、Nginx 反向代理/边缘配置、certbot 证书续期、SQLite 每日备份与恢复演练脚本
- **测试**：Jest（前端）、Python `unittest`（后端临时库测试，不依赖真实微信接口）
- **CI 构建**：GitHub Actions（`ubuntu-latest`、Node 22、`TARO_APP_API_BASE=https://ustl.fwyl.asia`），产物通过 artifact 提供
- **历史方案**：微信云开发（云函数 + 云数据库 + 云存储）源码保留在 `cloudfunctions/`，仅作历史参考

## 项目结构

```text
ustl-helper/
├── src/                      # 小程序前端源码（页面、组件、状态、API 客户端）
├── server/                   # 自建 FastAPI 后端、数据脚本、测试与运维资产
│   ├── app.py                # FastAPI 应用（路由、鉴权、SQLite）
│   ├── migrations.py         # 数据库 schema 版本迁移
│   ├── backup.py / restore_drill.py  # 每日备份与恢复演练
│   ├── import_exams.py       # 考试种子数据幂等导入
│   ├── catalog.cjs / catalog.json  # 基础名录导出与数据
│   ├── deploy.sh             # 部署预检与安装脚本（详见 docs/自建后端.md）
│   ├── ustl-*.conf / ustl-*.service / ustl-*.timer  # 代理与 systemd 资产
│   └── requirements.in / requirements.lock
├── cloudfunctions/           # 历史微信云函数（legacy reference，不部署）
│   └── dataInit/index.js     # 保留供 import_exams.py 读取考试种子
├── config/                   # Taro 构建配置
├── docs/                     # 项目文档（见下方文档导航）
├── scripts/ test/ public/    # 辅助脚本、前端测试、静态资源
├── .github/workflows/taro-build.yml  # GitHub Actions 构建与产物校验
├── project.config.json       # 微信小程序项目配置（AppID 已统一）
├── package.json / package-lock.json
├── CHANGELOG.md
└── .env / .env.* / .env.example  # 非敏感前端环境配置与模板
```

> 文档中的 `DEPLOY_DIR`、`SERVER_IP`、`INSTANCE_ID`、`ROOT_ONLY_*`、`SHA256_REDACTED`、`BACKUP_*` 等为脱敏占位符，不代表真实服务器地址、绝对路径或凭据。

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/siyedioren/ustl-helper.git
cd ustl-helper
```

### 2. 安装前端依赖

仓库使用 `package-lock.json` 锁定依赖。由于 `react@17` 与 `@tarojs/test-utils-react` 声明的 peer `react@^18` 存在冲突，安装时使用仓库既定方式 `--legacy-peer-deps`：

```bash
npm ci --legacy-peer-deps --no-audit --no-fund
```

### 3. 配置环境

- 小程序 AppID 已统一为 `wxe9892702f2a9a5a8`（`project.config.json`、`server/app.py`、`.env`、`.env.example`、`.env.dev`、`.env.prod`、`.env.test` 一致）。
- `TARO_APP_API_BASE` 通过环境文件或构建命令注入，`config/index.ts` 会优先使用构建命令中的值：
  - 加载顺序：`.env` → `.env.local` → `.env.<mode>` → `.env.<mode>.local`（后者覆盖前者）。
  - 开发模式（`npm run dev:wx`）默认回退本地 FastAPI 地址（见 `.env.development` 与 [自建后端](docs/自建后端.md)）。
  - 预览/生产构建必须显式提供 HTTPS 地址，例如构建时传入 `TARO_APP_API_BASE=https://ustl.fwyl.asia`；缺失或非 HTTPS 会在发请求前抛出可读错误。
- `.env.local`、`.env.*.local` 已被 `.gitignore` 忽略，用于本机/生产覆盖；**不要提交真实密钥、`WX_SECRET`、`PANEL_KEY` 等凭据**。
- 服务端环境变量与密钥配置见 [自建后端](docs/自建后端.md)，密钥只允许在受保护终端配置。

### 4. 本地开发

```bash
npm run dev:wx     # 微信小程序 watch（development）
npm run dev:h5     # H5 watch
npm run build:wx   # 生产构建（dist/，需提供 TARO_APP_API_BASE）
```

使用微信开发者工具导入项目根目录（`project.config.json` 已指向 `dist/`），或导入 `dist/` 后预览。

### 5. 前端构建（微信小程序）

推荐使用 GitHub Actions 构建：推送/PR 到 `main` 或手动触发 `workflow_dispatch`，workflow 会执行：

```bash
npm ci --legacy-peer-deps --no-audit --no-fund
TARO_APP_API_BASE=https://ustl.fwyl.asia npx taro build --type weapp
```

并在上传前校验 `dist/app.js`/`dist/app.json`/`dist/project.config.json`、AppID `wxe9892702f2a9a5a8`、生产 API 地址 `https://ustl.fwyl.asia`，且递归确认 `dist` 不含 `localhost`、`127.0.0.1`、`api.example.com` 等错误地址，然后上传 artifact `ustl-helper-dist`。`dist/` 被 `.gitignore` 忽略，不提交到仓库。

本机内存不足时不要在本地强行运行完整构建；可在资源充足环境或直接使用 Actions 产物。

### 6. 后端本地运行与测试

要求 Python ≥ 3.11（`server/requirements.lock` 含 `pillow==13.0.0`）：

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
.venv/bin/python -m unittest test_api test_backup test_migrations test_import_exams test_catalog

# 仅标准库测试（不依赖 fastapi）：
python3 -m unittest -v test_backup test_migrations test_import_exams test_catalog
```

本地检查（仓库根目录）：

```bash
npx tsc --noEmit
npx jest --runInBand
python3 -m py_compile server/app.py server/migrations.py server/backup.py server/restore_drill.py server/import_exams.py server/configure-wechat.py
bash -n server/deploy.sh
USTL_HELPER_VENV="$PWD/server/.venv" bash server/deploy.sh --check   # 只读预检
python3 server/import_exams.py --db /tmp/ustl-import-dryrun.db --dry-run
```

`server/.venv` 为本机忽略目录，版本可能与 lock 略有差异；以 `--require-hashes` 按 lock 重建的环境为准。备份/恢复演练与部署步骤见 [备份与恢复](docs/备份与恢复.md)、[自建后端](docs/自建后端.md)。

## 文档导航

- [上线检查清单](docs/上线检查清单.md)：上线项状态、微信管理员操作、验证方法与回滚
- [部署与HTTPS接入](docs/部署与HTTPS接入.md)：拓扑、路由、HTTPS/SNI、部署与回滚
- [自建后端](docs/自建后端.md)：架构、环境变量、接口、测试与维护
- [依赖审计](docs/依赖审计.md)：带 hash 的依赖 lock、Pillow 漏洞审计与独立 Python 3.12 升级
- [构建与依赖](docs/构建与依赖.md)：Node/Python 依赖、构建与 GitHub Actions 验证
- [数据库迁移](docs/数据库迁移.md)：schema `user_version` 迁移与上线前检查
- [校园数据维护](docs/校园数据维护.md)：纠错审核、名录导出、校历与考试数据准备
- [备份与恢复](docs/备份与恢复.md)：每日备份、完整性校验、恢复演练与异地备份接入点
- [安全审查](docs/安全审查.md)：安全审查结论、加固与历史决策记录
- [配置与敏感信息清理](docs/配置与敏感信息清理.md)：旧 OpenID/AppID 清理与 `.env*` 检查
- [上线变更记录](docs/上线变更记录.md)：2026-12-17 线上接入、Pillow 切换、证书演练与构建记录
- [第三轮验收证据](docs/第三轮验收证据.md)：第三轮证据历史快照（Pillow/构建结论已按后续更新标注）
- [ICP备案与80端口核查](docs/ICP备案与80端口核查.md)：DNS、443/80 只读核查与待确认项
- [历史管理员OpenID处置决策](docs/历史管理员OpenID处置决策.md)：历史旧 OpenID 替换结果、验证记录与外部副本限制
- [新生必读文案](docs/新生必读文案.md)：业务文案

## 管理入口

- **网页管理后台**：`https://ustl.fwyl.asia/manage`，使用 `PANEL_KEY` 登录，可维护校园资料、待核实反馈、公告、照片审核、访问统计与管理员 OpenID（`managers`）。
- **小程序内管理页**：管理员微信 OpenID 通过 `checkAdmin` 校验后，可维护校园资料、处理反馈、管理公告/照片与查看统计。
- 管理入口保持鉴权与限流，未登录管理接口返回 403；不要使用默认口令，真实 `PANEL_KEY`/管理员 OpenID 只在服务器受保护配置中维护。

## 历史：微信云开发

`cloudfunctions/` 下保留了 14 个历史云函数（`campus`、`checkAdmin`、`dataInit`、`getBuildings`、`getExams`、`getFileURL`、`homeAggregate`、`login`、`newsDetail`、`photoManage`、`postManage`、`resolveFiles`、`userStats`、`weather`）作为 **legacy reference**，当前前端通过 `src/utils/backend.ts` 调用自建 API，部署不再上传云函数。`cloudfunctions/dataInit/index.js` 中的 4 条考试种子数据仍被 `server/import_exams.py` 作为默认导入源，请勿删除该文件；旧云函数测试使用模拟数据库，不能替代自建服务测试。

## 更新日志

详见 [CHANGELOG.md](./CHANGELOG.md)。

## 贡献

欢迎提交 Issue 或 Pull Request；也可以直接联系作者反馈建议或问题。提交前请确保本地测试与文档链接检查通过。

## 免责声明

本项目为校园信息聚合与工具类小程序，非辽宁科技大学官方项目；校历、电话、网站、周边信息等以学校官方发布为准，如有错误可通过小程序纠错功能反馈。

## 作者与致谢

- **Czy** — 项目开发与维护
- 感谢 Taro、React、FastAPI、SQLite 等开源项目及社区文档。

## 许可证

本项目代码采用 [MIT License](./LICENSE) 发布，Copyright (c) 2026 siyedioren。

第三方依赖仍遵循各自许可证；微信平台素材、校园数据及其他第三方内容不因本项目的 MIT 许可证而自动适用，请遵循原权利人的授权与使用条款。

---

> 辽科大校园助手，一「站」搞定校园生活。
