# 知衡 · 知识问答与需求审阅

知衡是基于团队业务规范的知识问答与需求审阅应用。它将规范原文分块、向量化并按版本管理，在回答问题或评审需求时检索依据，保留引用、原文行号和历史结果，便于人工核对。

项目采用 React + FastAPI + PostgreSQL/pgvector，支持 Windows 本机开发及 Vercel 云端部署。目标、实施进度、决策和验收记录统一维护在[项目实施计划](docs/实施计划.md)；README 提供安装、运行、使用和协作入口。

## 目录

- [主要功能](#主要功能)
- [技术架构](#技术架构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [使用流程](#使用流程)
- [项目结构](#项目结构)
- [开发与检查](#开发与检查)
- [分支与发布](#分支与发布)
- [常见问题](#常见问题)
- [当前限制](#当前限制)
- [文档导航](#文档导航)
- [许可证与素材](#许可证与素材)

## 主要功能

| 功能       | 说明                                                                                      |
| ---------- | ----------------------------------------------------------------------------------------- |
| 规范管理   | 上传 UTF-8 Markdown/TXT，预览清洗和分块结果；发布、更新版本、停用及恢复规范，保留历史原文 |
| 知识问答   | 从生效规范检索依据并生成回答，支持引用定位；依据不足时提示无法确定                        |
| 需求评审   | 按“填写需求 → 检查单元 → 规范证据 → 核对结论”处理需求，保存评审及可选人工核对记录         |
| 检索与重排 | 默认纯向量检索，可选 BM25 + RRF 混合检索；知识问答混合模式可显式启用独立重排              |
| 效果评估   | 查看固定评测题、已有运行记录和对照结果，使用 BM25 检查关键词召回                          |
| 来源追溯   | 引用关联具体规范版本、块和原文行号；回看历史结果不会重新生成                              |

## 技术架构

| 层次     | 技术与职责                                                                            |
| -------- | ------------------------------------------------------------------------------------- |
| 前端     | Vite、React（JavaScript/JSX）、Tailwind CSS、Radix UI、Motion、Lucide                 |
| 后端     | Python、FastAPI、Uvicorn；HTTPX 调用模型服务                                          |
| 检索     | PostgreSQL + pgvector（1024 维）、BM25、RRF，可选文本重排                             |
| 模型服务 | 火山方舟 Agent Plan 提供 Embedding 和生成；独立重排支持硅基流动、Jina                 |
| 本机存储 | PostgreSQL 保存规范目录与向量，原文、进度及历史等文件保存在项目本机目录               |
| 云端部署 | Vercel Services 托管 Vite 前端与 FastAPI 后端，Neon/PostgreSQL 保存向量及持久文件记录 |

核心流程：

```mermaid
flowchart TD
    subgraph ingestion["规范入库"]
        source["规范原文"] --> chunks["清洗与分块"]
        chunks --> embedding["Embedding"]
        embedding --> store[("版本目录与向量库")]
    end

    subgraph application["知识问答与需求评审"]
        input["业务问题 / 需求单元"] --> retrieval["检索生效规范"]
        retrieval -->|默认纯向量| generation["生成回答 / 评审"]
        retrieval -->|按需启用| optional["混合召回与独立重排"]
        optional --> generation
        generation --> citations["引用定位原文"]
        generation --> history["历史回看"]
        generation --> review["人工核对（可选）"]
    end

    store --> retrieval
```

完整说明见[项目技术方案](docs/项目技术方案.md)。

## 环境要求

本地快速开始以 **Windows + PowerShell** 为准。

| 依赖         | 要求                                                                                      |
| ------------ | ----------------------------------------------------------------------------------------- |
| Git          | 用于克隆、分支管理及双远程同步                                                            |
| Node.js      | 22.18.0 或更高版本，包含 npm                                                              |
| Python       | 3.12，使用项目根目录 `.venv`                                                              |
| PostgreSQL   | 本机工具链使用 PostgreSQL 16，需安装 pgvector 扩展；已有安装记录为 16.15 / pgvector 0.8.6 |
| 模型服务凭证 | 执行 Embedding 或生成时需要方舟 Agent Plan 凭证；重排使用对应供应方的独立凭证             |
| DBeaver      | 可选，用于查看和管理 PostgreSQL，不参与应用请求链路                                       |

本机数据库管理脚本依赖项目内 `.tools/postgres/Library/bin/` 的 Windows 运行文件；该工具链不随 Git 仓库分发。其他系统需另行准备匹配的数据库及启动方式。

## 快速开始

### 1. 获取代码

日常开发使用 `dev`，当前生产代码使用 `master`。以下以开发分支和 Gitee 为例：

```powershell
git clone --branch dev https://gitee.com/coderzzpPro/requirement-reviewer-new.git
cd requirement-reviewer-new
git remote add github https://github.com/zzp-997/requirement-reviewer.git
```

本项目维护 Gitee（`origin`）和 GitHub（`github`）两个远程。已有工作目录先用 `git remote -v` 核对，无需重复添加。当前开发机路径为 `F:\AI\requirement-reviewer-new`，旧目录 `F:\AI\requirement-reviewer` 不用于本项目开发。

### 2. 安装依赖

在项目根目录执行：

```powershell
npm ci --prefix frontend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

前端依赖与锁文件位于 `frontend/`，根目录 npm 命令负责转发和编排。Python 命令会直接使用 `.venv`，无需手动激活环境；已有可用虚拟环境可跳过创建步骤。

### 3. 准备本机配置

首次安装且尚无 `.env` 时复制配置模板：

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

在本机编辑 `.env`，根据下一节填写模型及数据库配置。凭证只保存在服务端配置中，不写入前端、文档或 Git。

### 4. 准备数据库

先按[本机 PostgreSQL 与 pgvector 安装步骤](docs/03-pgvector持久化与DBeaver.md#其他机器重新安装)准备项目内运行文件；`pg:setup` **不下载 PostgreSQL**。

首次新库在运行文件安装完成后依次执行：

```powershell
npm run pg:setup
npm run rag:store -- init
npm run rag:catalog -- migrate
```

三条命令分别准备本机实例和数据库、初始化向量表、初始化文档目录。这些管理操作不调用模型；`pg:setup` 首次生成的数据库密码只写入本机 `.env`。已有可用环境无需重复初始化，不要用删除数据库目录的方式处理启动问题。

### 5. 启动应用

```powershell
npm run dev
```

| 入口       | 地址                                                     |
| ---------- | -------------------------------------------------------- |
| 本地工作台 | [http://127.0.0.1:5173](http://127.0.0.1:5173)           |
| API 文档   | [http://127.0.0.1:5173/docs](http://127.0.0.1:5173/docs) |

统一启动器检查端口、启动已有本机数据库，再启动 FastAPI 与 Vite。页面和 API 文档统一从 **5173** 访问，**8000** 仅提供内部 API，前端通过 Vite 代理调用。

在启动终端按 `Ctrl+C` 停止本次前后端进程，数据库继续运行。需要停库时执行 `npm run pg:stop`。启动不会自动迁移、清空数据库或执行模型；详细行为见[统一启动与停止](docs/统一启动与停止.md)。

## 配置说明

下表按[`.env.example`](.env.example)说明主要配置，示例值不代表本机或云端的实时运行状态。服务端读取根目录 `.env`，同名进程环境变量优先。

| 配置项                                                   | 用途及示例                                                                                             |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `ARK_API_KEY`                                            | 方舟 Agent Plan 凭证，Embedding 与生成使用；模板留空                                                   |
| `ARK_BASE_URL`、`ARK_EMBEDDING_MODEL`                    | 示例接入地址 `https://ark.cn-beijing.volces.com/api/plan/v3`，Embedding 别名 `doubao-embedding-vision` |
| `ARK_EMBEDDING_DIMENSIONS`                               | 当前向量结构为 `1024` 维                                                                               |
| `LLM_BASE_URL`、`LLM_MODEL`                              | 生成服务地址；示例模型为 `deepseek-v4.1-flash`                                                         |
| `PGHOST`、`PGPORT`、`PGDATABASE`、`PGUSER`、`PGPASSWORD` | 本机数据库连接；示例为 `127.0.0.1:5433`、数据库 `rag_learning`、用户 `rag_local`                       |
| `DATABASE_URL`                                           | 云端 PostgreSQL 连接串；非空时优先于本机 PG 字段                                                       |
| `RAG_STORAGE`                                            | 本机默认 `local`；Vercel 使用 `postgres`，将原文、进度和历史等文件持久化到数据库                       |
| `RERANK_ENABLED`、`RERANK_PROVIDER`                      | 模板默认关闭重排，供应方示例为 `siliconflow`                                                           |
| `SILICONFLOW_API_KEY`、`RERANK_API_KEY`                  | 分别用于硅基流动、Jina；不复用方舟凭证                                                                 |
| `RERANK_ENDPOINT`、`RERANK_MODEL`                        | 示例为 `https://api.siliconflow.cn/v1/rerank`、`BAAI/bge-reranker-v2-m3`                               |

模型接入受当前适配器支持范围约束，修改名称或地址不等于支持任意供应方。重排还需在知识问答的混合检索设置中显式勾选；服务端启用不会使页面自动执行重排。详见[硅基流动重排接入](docs/硅基流动重排接入.md)。

## 使用流程

1. **维护规范**：进入“规范管理”，上传 Markdown/TXT，检查原文、来源行号和分块，再执行发布。更新已有规范时选择对应文档，保留历史版本。
2. **进行问答**：输入业务问题，选择检索方式并执行。收到回答后点击引用，核对原文是否支持结论。
3. **审阅需求**：粘贴需求，依次检查单元、查找证据和生成结论。评审结果自动保存，人工核对为可选操作。
4. **回看与评估**：打开已有记录或固定题结果进行对照，按实际证据保存人工判断。

上传预览、刷新、轮询、历史回看和原文查看不调用模型。发布规范、新问题的语义检索、生成及显式重排会向对应服务发出请求；失败不会自动重试。首次发布和恢复说明见[首次使用与建库](docs/17-首次使用与首份规范建库.md)。

## 项目结构

```text
requirement-reviewer-new/
├── backend/                 # FastAPI、文档版本、上传入库、问答、评审及存储
│   └── rag/                 # 分块、Embedding、向量/BM25检索、融合、生成与重排
├── frontend/
│   ├── src/components/      # 公共界面组件
│   ├── src/features/        # 知识问答、需求评审、规范管理、效果评估
│   ├── src/lib/             # API、服务、状态与动效等公共逻辑
│   └── public/              # 本地托管字体与水墨素材
├── sql/                     # 向量表、迁移及只读检查SQL
├── scripts/                 # 统一启停、Python入口、打包和发布
├── knowledge/               # 仓库内规范资料
├── evals/                   # 固定评测题与业务夹具
├── docs/                    # 实施计划、技术方案、课程及验收记录
├── .agents/skills/          # 项目协作技能
├── .artifacts/              # 本机原文、缓存、历史、日志及数据库数据（不随Git分发）
├── .tools/                  # 本机数据库工具链（不随Git分发）
├── .env.example             # 配置模板，不含凭证
├── AGENTS.md                # 项目协作约定
└── package.json             # 根目录统一命令
```

运行中的知识库以数据库登记的版本和生效指针为准，修改 `knowledge/` 文件不会自动发布新规范。`.env`、`.artifacts/`、`.tools/` 和 `.venv/` 属于本机配置与数据，不应随代码提交；备份与迁移按[专门说明](docs/规范与向量云端迁移.md)进行。

## 开发与检查

以下命令均从项目根目录运行。

| 命令                                                         | 用途                                                                    |
| ------------------------------------------------------------ | ----------------------------------------------------------------------- |
| `npm run dev`                                                | 统一启动本机数据库、后端及前端                                          |
| `npm run dev:frontend`                                       | 单独启动 Vite，需要已有后端 API                                         |
| `npm run dev:backend`                                        | 单独启动 FastAPI，需要已有数据库                                        |
| `npm run check:frontend`                                     | 检查前端 Prettier 格式                                                  |
| `npm run format:frontend`                                    | 写入前端格式化结果                                                      |
| `npm run build:frontend`                                     | 生成 `frontend/dist` 静态构建产物                                       |
| `npm run preview:frontend`                                   | 预览前端构建产物；没有开发服务器的 API 代理，完整联调使用 `npm run dev` |
| `npm run pg:status` / `npm run pg:start` / `npm run pg:stop` | 查看、启动或停止项目本机数据库                                          |
| `npm run rag:catalog -- list`                                | 只读查看文档目录                                                        |
| `npm run rag:acceptance`                                     | 读取本机数据完整性并生成本地验收报告，不调用模型；不替代效果或人工验收  |
| `npm run deploy:prepare`                                     | 生成部署源码白名单与哈希清单，不执行上传部署                            |

当前仓库不提供 `npm test` 或历史测试源码；课程中的旧测试数量仅为当时证据。修改后按影响范围执行必要检查，将离线检查、真实模型验证和人工验收分别记录。

参与开发先阅读 [AGENTS.md](AGENTS.md) 和[实施计划](docs/实施计划.md)，复用现有模块，保持 JavaScript 前端及既有 API 契约。反馈问题时附上复现步骤、预期与实际结果、分支及脱敏日志，不附凭证或连接串。

## 分支与发布

### 分支约定

| 分支        | 用途                                 |
| ----------- | ------------------------------------ |
| `dev`       | 日常开发与测试发布分支               |
| `master`    | 生产分支                             |
| `agy-style` | 当前样式功能分支，原名 `style`       |
| `gpt-style` | 本轮样式合并前旧 `master` 的保留快照 |

功能分支先合入 `dev` 测试，经用户授权后合入 `master` 发布生产。保留快照与功能分支不承担固定环境的发布职责。

### 环境与命令

| 环境               | 分支     | 发布命令                  | 访问地址                                                                |
| ------------------ | -------- | ------------------------- | ----------------------------------------------------------------------- |
| Preview（测试）    | `dev`    | `npm run release:preview` | [测试工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app) |
| Production（生产） | `master` | `npm run release:prod`    | [生产工作台](https://requirement-reviewer-lilac.vercel.app)             |

首次使用发布工具需要本机 Git 对双远程的写权限、目标 Vercel 项目权限及 CLI 登录：

```powershell
npx --yes vercel@66.0.0 login
```

在对应分支发布，可指定提交说明：

```powershell
# dev 分支：发布测试
npm run release:preview -- "feat: 更新知识问答"

# master 分支：发布生产
npm run release:prod -- "release: 发布已验收版本"
```

发布脚本会校验分支，提交本地改动，依次推送 Gitee 和 GitHub，再从该提交导出部署源码。已有暂存内容时只提交暂存区，否则自动收集应用代码、文档和项目配置；工作区无新改动时复用现有提交。Git 自动部署保持关闭，旧命令 `npm run release` 仅在 `dev` 发测试。

两个远程的推送不是原子操作，部署失败也不会自动回滚已完成的提交和推送。脚本确认 READY、环境、提交号和固定域名后才报告发布完成。当前脚本绑定已有团队和项目，新环境需先按[部署交接](docs/Vercel部署与交接.md)完成项目、存储与服务端环境配置。

当前云端访问保留 Vercel 登录保护，Preview 与 Production 仍关联已有共享 Neon 资源；环境名称不同不代表数据已隔离。部署构建会执行既有幂等 schema 初始化，不自动迁移本机业务数据，不调用模型。

## 常见问题

| 问题                               | 处理方式                                                                        |
| ---------------------------------- | ------------------------------------------------------------------------------- |
| 提示缺少 `.venv` 或前端依赖        | 在根目录创建项目虚拟环境、安装 Python 依赖，并运行 `npm ci --prefix frontend`   |
| `pg:setup` 提示运行文件缺失        | 先完成项目内 PostgreSQL/pgvector 安装，确认 `.tools/postgres/Library/bin/` 存在 |
| 数据库能连接，但页面提示表未初始化 | 新环境按快速开始初始化向量表和目录；已有库先核对状态，不删除数据目录            |
| 5173 或 8000 端口被占用            | 在原终端停止旧服务后再启动；统一入口不会按端口强杀其他进程                      |
| 问答提示没有生效规范               | 在“规范管理”检查规范是否已成功发布或被停用，按页面状态处理                      |
| 模型调用失败或配置未就绪           | 检查服务端凭证、对应供应方配置及脱敏日志；修改后重启后端或重新部署，再手动执行  |
| 静态预览能打开，接口不可用         | `preview:frontend` 仅预览静态产物，完整本机流程使用 `npm run dev`               |
| 云端跳转 Vercel 登录页             | 使用具有项目访问权限的账号登录，当前部署保留访问保护                            |
| 构建提示 JS 包超过 500 kB          | 这是现有体积提示，不等于构建失败；当前尚未完成加载性能评估                      |

统一启动日志位于 `.artifacts/logs/dev-*.log`，数据库日志位于 `.artifacts/postgres/server.log`。更多处理步骤见[统一启动与停止](docs/统一启动与停止.md)。

## 当前限制

- 上传支持 UTF-8 `.md` / `.txt`，单文件最大 2 MiB；尚不支持 PDF、Word 或 OCR 入库。
- 当前向量表为 1024 维，模型或维度变更需评估兼容性并显式迁移。
- 本机以单进程、仅监听回环地址的方式运行；云端尚无应用内多用户权限体系，访问依赖 Vercel 保护。
- 模型结果仍需核对引用和业务语境，历史样例或技术检查不能证明全库准确率，也不代表人工验收通过。
- 现有云端发布不等于完整生产化：数据环境隔离、多人权限、全量质量与性能评估仍需按实际需求推进。

## 文档导航

| 主题                       | 文档                                                                                                              |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| 目标、阶段、决策与最新状态 | [项目实施计划](docs/实施计划.md)                                                                                  |
| 协作与代码修改约定         | [AGENTS.md](AGENTS.md)                                                                                            |
| 架构、接口、检索与存储     | [项目技术方案](docs/项目技术方案.md)                                                                              |
| 本机安装与数据库管理       | [PostgreSQL 与 pgvector](docs/03-pgvector持久化与DBeaver.md)                                                      |
| 启动、停止及故障排查       | [统一启动与停止](docs/统一启动与停止.md)                                                                          |
| 首次建库与首份规范发布     | [首次使用与建库](docs/17-首次使用与首份规范建库.md)                                                               |
| 需求评审操作               | [需求评审分步交互](docs/需求评审分步交互.md) · [产品交互收敛](docs/产品交互收敛.md)                               |
| 检索学习                   | [分块](docs/01-原始文档与分块.md) · [混合检索与 RRF](docs/13-混合检索与RRF.md) · [重排](docs/硅基流动重排接入.md) |
| 前端组织与视觉             | [前端工程化](docs/前端工程化与交互重构.md) · [风格与动画](docs/界面风格与动画优化.md)                             |
| 验收范围与历史质量记录     | [本机版交付与验收](docs/本机版交付与验收.md) · [固定用例与质量基线](docs/18-固定用例与质量基线.md)                |
| 云端部署、数据迁移与恢复   | [Vercel 部署与交接](docs/Vercel部署与交接.md) · [规范与向量云端迁移](docs/规范与向量云端迁移.md)                  |

课程文档保留学习过程和历史验证；遇到阶段、功能或配置描述不一致时，以当前实现、配置和实施计划的最新记录核对。

## 许可证与素材

仓库根目录目前未声明统一的 `LICENSE`，不预设项目采用 MIT 等开源许可。第三方依赖遵循各自许可证。

自托管字体 Noto Serif SC、Geist Mono 使用 SIL Open Font License 1.1，见[字体说明](frontend/public/fonts/README.md)、[Noto Serif SC 许可](frontend/public/fonts/OFL-NotoSerifSC.txt)及[Geist Mono 许可](frontend/public/fonts/OFL-GeistMono.txt)。水墨素材的生成与使用记录见[界面风格与动画优化](docs/界面风格与动画优化.md)。
