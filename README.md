# RAG 学习项目

进度、决策和后续安排统一维护在[项目实施计划](docs/实施计划.md)，根目录不再单独维护学习进度文件。

**界面更新（plan-v1.61 / F07.4，2026-11-18）** 「知衡」四个工作区共用墨色页头按钮和远山孤舟图。已补齐按压墨点、切页墨晕与确认印记，调整窄屏山水层次。生产构建、格式和四档宽度的 Edge 隔离检查通过。见[界面记录](docs/界面风格与动画优化.md)。

在 `master` 分支的项目根目录运行一条命令，即可提交本地代码，依次推送 Gitee 和 GitHub，并更新[受保护的 Vercel 工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app)。

```powershell
npm run release -- "feat: 更新知衡界面"
```

已有暂存内容时只提交暂存区。暂存区为空时自动收集应用源码、项目配置和文档。提交说明可省略。脚本从推送的提交导出部署源码，由 Vercel CLI 分文件上传并构建受保护的 Preview 部署，构建就绪后切换并核对原有固定域名。中途失败可用同一命令重试，工作区无新改动时复用原提交。首次在新机器上使用，先执行 `npx --yes vercel@66.0.0 login` 并完成官方登录。

仓库采用两个独立远程：`origin`为Gitee，`github`为GitHub，当前分支`master`继续跟踪`origin/master`。提交一次后分别推送：

```powershell
git push origin master
git push github master
```

这两次推送分别执行，不会自动互相同步；任一失败修复后单独重推。GitHub仓库为[zzp-997/requirement-reviewer](https://github.com/zzp-997/requirement-reviewer)，已完成本机登录与首次master同步；未提交的本地改动需要先提交才会被推送。新克隆时如仅有Gitee远程，可用`git remote add github https://github.com/zzp-997/requirement-reviewer.git`添加。本机GitHub代理配置仅保留在.git/config，切换网络/代理端口时按本机情况更新。Vercel目前仍为直接源码部署，尚未绑定GitHub自动部署。

维护记录（plan-v1.55）：已清理旧单次脚本、冗余日志、无引用截图和本地构建产物，见[文件清单](docs/project-cleanup-20261113.json)。源码、规范/历史、恢复包及运行环境保留；需要预览构建时先运行`npm run build:frontend`。本轮没有GitHub推送或云端重新部署。

**最新plan-v1.54 / D01.2：本机规范与向量已迁移到云端。** [云端工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app)已有6份生效规范、9个版本、65个总向量块（生效44块）和9份版本原文。逐表摘要、原文与来源行号核对通过；保留原ID、生效指针和本机全部资料，未迁移草稿/问答/评审/人工历史。已切换至不含迁移包的READY部署，登录保护保留；本轮0模型调用。见[迁移与恢复说明](docs/规范与向量云端迁移.md)及[实际验证](docs/knowledge-transfer-verification.json)。下方空库状态为历史记录。

**最新plan-v1.53 / D01.1：模型配置后已重新部署。** 用户添加ARK_API_KEY、SILICONFLOW_API_KEY后，只核对Secret元数据并重新构建；固定[试用地址](https://requirement-reviewer-zzp-997s-projects.vercel.app)已更新，页面、资源、数据库及重排配置检查通过。未读取密钥值、未调用模型，线上仍为空库，本机数据未迁移。见[本轮记录](docs/vercel-credentials-verification.json)和[部署交接](docs/Vercel部署与交接.md)。

**plan-v1.52 / D01：Vercel受保护试用版。** 已配置同项目Vite/FastAPI与Neon持久化，云端健康/API及页面资源检查通过。用户选择模型凭证稍后填写；线上暂为空库，本机6份规范、9版本、65块和旧记录未迁移或更改。访问地址、Secret配置和重新部署见[部署交接](docs/Vercel部署与交接.md)及[线上状态](docs/vercel-preview-verification.json)。此次直接从本机部署，不要求先传GitHub；没有Git自动部署。

**plan-v1.51 / F06：产品交互收敛。** 评审查找与生成直接执行，结果自动保存、人工核对可选；新建规范直接发布，更新版本保留一次确认。重复提醒与技术次数收进详情，侧栏保留指南，检索实验改称效果评估。11项隔离交互及构建/格式通过，本轮0真实模型/业务写入，无截图，视觉待用户。当前操作见[产品交互说明](docs/产品交互收敛.md)，覆盖以下历史二次确认安排。

**plan-v1.50：评审结果的标题与内容归属已整理。** 需求单元、需求原文、评审结论、问题与建议、引用放到各自明确的边界内，去掉重复引用与悬浮的小标签。刷新已有评审记录即可查看，0真实API/模型调用，3项隔离渲染及构建/格式通过，视觉待人工。见[结果展示说明](docs/需求评审分步交互.md#f051结果标签与内容归属2026-11-12)。

**plan-v1.49：需求评审改为四步操作。** 填写需求→检查单元→规范证据→核对结论；输入区扩宽，底部保留当前主操作，完成后进入下一步，可返回查看，模型调用前仍需确认。14项隔离交互及构建/格式检查通过，本轮0真实模型/业务写入，视觉待人工。刷新页面后进入“需求评审”即可查看，见[操作与验收](docs/需求评审分步交互.md)。

目录：`F:\AI\requirement-reviewer-new`。通过本机工作台和Python命令学习、使用规范问答与需求评审。规范由页面维护，检索以数据库登记的生效版本为准；数量以页面/API为准，历史原文和版本保留，代码不要求填写业务条款编号或固定元信息。

**plan-v1.48：硅基流动重排已接入并启用。** 本机选用`BAAI/bge-reranker-v2-m3`，26项离线检查及1次真实重排成功（新增0Embedding、0生成、不重试）。在知识问答展开“检索设置”→“语义与关键词混合”→勾选“使用独立重排”；服务已重启，旧页面可点“刷新配置”。页面默认不勾选，刷新/回看不调用模型。详见[接入与使用](docs/硅基流动重排接入.md)，本状态覆盖下文历史“重排继续关闭”安排。

界面实现记录 **plan-v1.43 / F04.1–F04.2** 已补齐紧凑下拉/溢出Tooltip与四步操作指南，统一细滚动条、纸纹淡墨背景和Lucide图标。顶部流程或侧栏“操作指南”可打开指南并直达实际页面，保留当前上传更新目标。14项无截图交互及构建/格式检查通过，视觉待人工；0模型调用。详见[界面与流程记录](docs/界面风格与动画优化.md)。

此前 **plan-v1.42 / F04** 已参考Motion Prompt补齐下拉、折叠、导航/Tab、弹窗和真实加载反馈，修复下拉长文字换行；12项无截图交互、构建/格式检查通过，待用户人工验收。工作台仍为5173，0模型调用。见[动画更新记录](docs/界面风格与动画优化.md)。

此前 **plan-v1.41 / F03** 已完成前端组件、Tailwind样式、接口调用和依赖目录整理，待人工界面验收。下拉与折叠统一基于Radix；安装依赖用`npm ci --prefix frontend`，根目录仍用`npm run dev`启动。测试源码、临时文件和根目录旧依赖已按要求清理，旧报告保留。见[本轮整理与验证](docs/前端组件与依赖规范化.md)。本轮0模型请求，无截图/录屏。

## 统一实施与模型交接

业务场景写法示例：[订单取消与退款业务规范](docs/examples/订单取消与退款业务规范示例.md)，以同一场景串联业务规则、交互、技术依据和验收；为独立假设草案，未加入当前知识库。

[项目技术方案](docs/项目技术方案.md)：系统架构、技术栈、RAG处理流程、数据存储、接口分组与本机运行边界。文档已按当前代码整理，并核对本机服务供应商、接口地址、启用状态，以及编码AI的工具和具体模型；最新总计划为plan-v1.56，云端部署/持久化与迁移以[部署交接](docs/Vercel部署与交接.md)为准，界面人工验收状态沿用F04记录。

开发先读[AGENTS.md](AGENTS.md)和[项目总实施计划](docs/实施计划.md)。总计划统一项目目标、技术选择、阶段顺序、验收标准与当前状态；各课是历史学习记录。

此前plan-v1.40记录：**本机版基础功能与本轮技术交付已集中收尾，可以进入试用。** 统一入口为[本机版交付与验收](docs/本机版交付与验收.md)，包括操作、证据和集中人工清单；[集中报告](docs/p18-final-verification.json)说明验证范围。后续按实际反馈修复，不再默认分拆连续开发小步。

最后边界发现“问账号、只答手机号”的范围遗漏，已升级通用QA Prompt v3，经单独授权复用证据对照，新回答明确账号条件未规定。236项Python回归、最终只读完整性及重启回看通过，原数据/.env未改。本轮新增1次Embedding＋2次生成（额外1次独立授权），P18累计7次Embedding＋4次生成，0重排/自动重试。见[边界记录](docs/p18b6-verification.json)。

虚拟列表评审已有用户实际保存的人工pass，结果哈希匹配，原4条pass也保留；B5当时人工为空的[历史摘要](docs/p18b5-verification.json)保留。其余视觉/业务样例/版本专项及真实重排单列，不以技术收尾冒充全库或生产验收。

P18-B4邮箱问答结果保留：未规定联系邮箱最大字符数、无法确定，空引用无数字，实际1次Embedding＋1次生成。见[单题结果](docs/p18b4-verification.json)。

P18-B3的5份原文核对保留：邮箱长度、虚拟列表仍无支持，验证码5次锁手机号不等于锁账号；旧题库/人工结论未改。见[源条款核对](docs/p18b3-verification.json)。

P18-B1/B2两题纯向量/混合对照已完成，累计4次Embedding、0生成/重排：两题主证据均第1，混合把手机号补充流程由第3排到第2；不据此宣称全库更优，默认纯向量。历史证据见[纯向量摘要](docs/p18b1-verification.json)、[混合对照摘要](docs/p18b2-verification.json)。

P18-A固定用例整理已完成：6个问答、4个评审可追溯到原记录、证据与配置；保留13条旧问答（含1条失败）、6份导出和4条原人工pass，0新人工结论。旧密码v1题仍阻断，旧结果不能代表当前5份规范全库质量。见[用例清单](docs/p18a-cases.json)和[验证摘要](docs/p18a-verification.json)。

P17-B首份规范发布与失败恢复已完成技术实现和隔离验证：完整向量/v1/生效指针同事务提交，失败保留成功缓存、重复确认不重复发布。236项Python、8项前端逻辑等是上一轮记录，本轮文档整理不重计。见[第十七课](docs/17-首次使用与首份规范建库.md)。

P17-A状态引导继续保留；P17-B已开放配置就绪的首份发布，缺配置/未就绪/失效确认仍拦截。现有库无需重新建库。用户要求界面优化先到这里，F02暂收尾，楷体、600/700字重和动画保留；本轮未截图/录屏，不新增人工视觉通过结论。

统一打开5173，8000仅提供后台API、旧首页跳转；npm run dev统一启动，无需预构建。见[统一启动说明](docs/统一启动与停止.md)。

P16本机学习服务、重排关闭范围的验收记录继续保留。历史密码原文已备份后恢复；数据库、原文/向量/人工记录在本次前端重构前后指纹一致。P16历史证据见[第十六课](docs/16-整体验收与交接.md)及[原验收摘要](docs/p16-verification.json)。真实云重排和全库质量不包含在该完成结论中。

当前进入日常试用与人工确认，见[交付清单](docs/本机版交付与验收.md)；最新重排配置与验证见总计划第50节，P18本机交付历史见第44节。旧课程的“下一小步”为当时记录，不据此重新执行模型。原规划保留在[第31节](docs/实施计划.md#31-后续规划完善首次使用与扩大质量验证2026-11-09)。

新版页面分为“知识问答、需求评审、规范管理、检索实验”，移除课程实验编号和重复大段说明。需求评审依次预览单元、确认检索（最多N次Embedding，N≤5）、预览范围、确认生成（整份最多1次），最后人工核对。预览、刷新、回看/导出和保存人工记录均不调用模型；重复/失效/失败保护保留。重排服务端已启用，知识问答混合模式可按需勾选；需求评审尚未增加重排开关。页面入口见[前端重构说明](docs/前端工程化与交互重构.md)，旧课程保留算法与历史过程。

交给其他模型时可复制总计划第10节的交接文本。Cursor还会读取`.cursor/rules/project-plan.mdc`；其他工具请显式让模型读取AGENTS.md和总计划。

11月9日交互更新：需求评审先显示醒目的结果摘要与单元数量，冲突优先展示，无法判定明确提示补充规范/业务确认；运行参数和检索过程可展开。人工选项改为“评审正确 / 评审需改进”，仍使用原pass/improve值。刷新后点免费回看已有评审即可看到新展示，无需重新生成。本轮只改前端，不改评审Prompt、判断、接口或历史记录，0真实模型调用；证据docs/p15b-ui-verification.json。

历史回看：进入“需求评审”，左侧“已保存的评审记录”可按需求摘要/人工状态选择记录，点“打开所选记录”恢复原需求、结果和核对；刷新列表/打开/刷新页面均0模型调用。最多列出最近50条可读草稿/评审，保留失败/中断，不覆盖历史，也不自动重试。四类小样例已有用户保存的人工通过，见docs/p15b-acceptance-verification.json；P16重启后也核对保留，未重新生成或替用户新增通过结论。

## 当前完成情况

已完成：上传与原文读取 → 保守清洗 → 可调分块与来源行号 → 确认分块 → 文档Embedding与断点缓存 → PostgreSQL + pgvector事务入库 → 新问题Embedding → 多文档语义检索 → 上下文与Prompt → DeepSeek生成 → 引用编号校验与原文定位。

- P10历史知识库快照：找回密码规范6块＋个人资料编辑规范7块，共2份文档、13块、1024维；当前生效范围以页面/API为准。
- 页面操作调用真实后端API。上传预览不调用模型；确认入库才编码文档；之后问答仅编码新问题。
- 同内容与分块配置的重复上传复用新流程已有结果；重复确认入库不新增模型请求、不重复添加数据；失败后可复用成功向量。
- 实际提问“昵称多久可以修改一次？”回答30天仅允许修改1次，引用新文档第22–25行。此次用量：入库7次Embedding＋问题1次Embedding＋1次DeepSeek，无自动重试。
- P11-A历史检查95项通过；当时的新题对照与失败均保留，后续人工目标样例记录见总计划。最新自动检查数量见本页顶部，不将历史快照当作本轮验证。
- DBeaver用于管理本机PostgreSQL，偶发上游失败仍保留脱敏诊断。

过时Chroma准备日志已在F03清理；业务恢复资料保留在.artifacts/recovery/。已支持版本管理、BM25、可选RRF、默认关闭的可选重排及需求评审；P15四类小样例已人工验收，P16当前本机范围验收已完成，真实云重排继续待模型。按单进程本机学习服务运行。

## 打开工作台

```powershell
cd F:\AI\requirement-reviewer-new
npm run dev
```

统一打开 **http://127.0.0.1:5173**（支持热更新），API文档也使用 **http://127.0.0.1:5173/docs**。一个命令检查端口、启动已有数据库并按顺序拉起后端与Vite；API经5173代理到内部8000。8000不再提供前端页面或静态资源，旧首页跳转到5173。刷新/预览/回看不调用模型。

前端依赖首次运行`npm ci --prefix frontend`，Python/.env与数据库仍按现有文档准备；启动不会自动初始化或迁移数据库。**在同一终端按Ctrl+C一起停止本次前后端**，数据库继续运行（需单独停止时用`npm run pg:stop`）。端口被占用会提示，不会结束其他进程；已有旧服务先在原终端停止。带前后端标签的日志同时显示在终端和`.artifacts/logs/dev-*.log`。

单独调试仍可用`npm run dev:backend`（仅启动API，无前端构建依赖）或`npm run dev:frontend`（仅Vite，依赖已有后端）。日常只需`npm run dev`，不需要两个终端。`npm run build:frontend`保留为构建验证，`preview:frontend`可选预览也沿用5173，不能与开发服务同时运行。

## 技术栈

- FastAPI 0.162.0 + Uvicorn 0.54.0：内部API服务，不托管React页面，业务API保持原契约。
- Vite 8.3.6 + React 19.3.1（JavaScript/JSX）+ Tailwind CSS 4.3.5 + Radix UI（Dialog / Select / Accordion）：按工作区拆分前端、统一请求与公共组件、支持桌面/移动布局。具体锁定版本以frontend/package-lock.json为准，不使用TypeScript。
- Motion for React 14.11.1（motion/react）：共享导航/Tab指示器、内容与弹窗进出，支持减少动态效果与键盘即时操作。配置在frontend/src/lib/motion.jsx，组件仍基于Radix，未整体迁移shadcn/ui。
- Python 标准库：UTF-8 MD/TXT 读取、保守清洗、标题分块、字符长度及重叠、来源行号、哈希和命令行。
- HTTPX 0.28.1 + python-dotenv 1.2.4：请求方舟接口，从本机 `.env` 读取配置。
- Embedding：Agent Plan Base URL `https://ark.cn-beijing.volces.com/api/plan/v3`，模型别名 `doubao-embedding-vision`，实际返回 `doubao-embedding-vision-251215`；原生 `/embeddings/multimodal` 接口，纯文本输入，当前 1024 维。
- PostgreSQL 16.15 + pgvector 扩展 0.8.6：持久化文字、JSON 元数据与 vector(1024)，用余弦距离精确检索。
- psycopg[binary] 3.3.8 + pgvector Python 包 0.5.1：Python 数据库连接和向量适配。
- DBeaver：查看表、数据和 SQL 结果。
- 前端依赖和格式配置独立位于frontend；根目录npm命令仅负责启动、转发和Python工具。F03先完成必要回归，再按用户要求删除测试源码与测试入口，历史验证报告保留。
- 生成模型：`deepseek-v4.1-flash`，共用Agent Plan Base URL，经Chat Completions真实验证，返回实际模型`deepseek-v4-1-flash-261017`。

本项目按你的选择使用 pgvector；不维护 Chroma 实现。BM25/RRF、独立 Rerank、查询改写按实际失败案例逐项学习，暂不引入 LangChain/LlamaIndex。

## 常用命令

在项目根目录运行：

```powershell
cd F:\AI\requirement-reviewer-new
npm run rag:preview -- knowledge/找回密码规范.md --show-original
npm run rag:embed
npm run pg:start
npm run rag:store -- query
npm run rag:query -- "密码至少需要几位？"
npm run build:frontend
npm run check:frontend
```

`rag:query` 默认只显示计划；加 `--execute` 尝试一次新问题 Embedding，再查询数据库，失败不重试。详见第四课。

`rag:embed` 默认只显示计划，加 `--execute` 才真实请求模型；已有 `.artifacts/embedding-demo.json` 可直接复用，无需重新编码。

```powershell
npm run pg:status
npm run rag:store -- init
npm run rag:store -- import
npm run rag:store -- query --top-k 3
npm run pg:stop
```

本地数据库已初始化，仅监听 127.0.0.1:5433；数据库名 rag_learning，用户 rag_local，密码在本机 `.env` 的 PGPASSWORD。电脑重启后运行 `pg:start`；停止服务不删除数据。

Python 环境为项目内 `.venv`，依赖见 `requirements.txt`。不用 npm 时可直接执行 `.\.venv\Scripts\python.exe -B -m backend.rag.store_demo query`。文档预览只用标准库，Embedding 和存储需安装对应依赖。

## 目录与学习入口

- `frontend/index.html`、`frontend/src/App.jsx`：React工作台入口与导航；`frontend/src/features/`按问答、评审、规范和实验拆分。
- `frontend/src/lib/`、`components/`、`styles.css`：统一请求与领域接口、状态逻辑、公共组件与Tailwind样式；`frontend/vite.config.js`负责本机开发代理和构建。
- `frontend/dist/`：可选构建/预览产物，不手改、不由FastAPI发布；本机工作台统一由Vite在5173提供。
- `scripts/dev.mjs`：统一启动、就绪检查、日志与本次进程树清理，从frontend本地依赖启动Vite。
- `backend/web.py`：知识库状态、文档读取及检索 API。
- `backend/first_ingestion.py`：首份规范计划/确认、实际模型锁定和缓存恢复；`DocumentRegistry.publish_ingestion`负责完整向量/v1/指针原子发布。
- `backend/rag/loading.py`、`chunking.py`、`preview.py`：文档处理与分块。
- `backend/rag/embeddings.py`、`embedding_demo.py`：向量请求、校验与第二课实验。
- `backend/rag/pg_store.py`、`store_demo.py`：快照校验、事务入库、数据库向量查询。
- `backend/rag/generation.py`：上下文去重与预算、Prompt、生成请求和引用校验。
- `backend/rag/diagnostics.py`：脱敏错误信息、请求摘要和本地JSONL诊断记录。
- `backend/rag/retrieval.py`：新问题编码、配置一致性校验与 Top-K 检索。
- `backend/rag/local_postgres.py`：本项目数据库初始化、启动、停止和状态。
- `sql/pgvector.sql`：表结构；`sql/inspect.sql`：DBeaver 只读观察 SQL。
- `knowledge/`：原始文档；`evals/`：业务评测题；`docs/`：课程及验证记录。测试源码已在F03删除。
- `.artifacts/`：向量快照和 PostgreSQL 数据；`.tools/`：本地数据库运行文件，均已忽略。
- `.env`：本机凭证，已忽略；`.env.example`：无真实凭证的配置示例。
- `.artifacts/recovery/`：有恢复用途的原文和源码备份，当前运行代码不依赖它。

按顺序阅读：[第一课：原始文档与分块](docs/01-原始文档与分块.md) → [第二课：Embedding](docs/02-Embedding与相似度.md) → [第三课：pgvector 与 DBeaver](docs/03-pgvector持久化与DBeaver.md) → [第四课：新问题向量化与检索](docs/04-新问题向量化与检索.md) → [第五课：前端与检索 API](docs/05-前端与检索API.md)。完整路线见[实施计划](docs/实施计划.md)。

诊断日志：`.artifacts/logs/embedding-requests.jsonl`。刷新页面可加载新增错误诊断展示；每次点击仍只尝试一次请求。

## 第七课记录：回答与引用

已新增 POST /api/rag/ask，页面支持“检索并回答/仅检索”。一次真实浏览器问答成功：验证码有效期1分钟，引用定位到原文第13–17行；1次Embedding + 1次生成，没有重试。
54项自动检查通过。引用编号能校验，语义支持仍需核对；生成失败时保留检索片段。
详情见[第七课](docs/07-生成回答与引用.md)，本轮结果在.artifacts/answer-demo.json，验证摘要在docs/answer-verification.json。

## 第八课记录：固定问题质量核对

页面已明确标注“AI生成的回答”和“检索到的原文证据”，并增加5道固定题、免费回看与人工核对记录。查看上一课真实问答无需再次调用模型。
65项自动检查通过。本轮未新增模型调用，正式核对状态由你判断，不自动评分或标成通过。
操作见[第八课](docs/08-固定问题与人工质量核对.md)，题库在evals/rag_cases.json，记录在.artifacts/evaluation/runs/。

## 第九课记录：文档上传与分块预览

新增“文档上传与预览”入口，支持UTF-8 MD/TXT（单文件最多2MiB）。可查看原始文本、清洗结果、分块和原文行号，调整块长度与重叠，刷新后恢复草稿。
74项检查通过；用户已将5道固定题复核为通过。本轮模型调用0次，向量库仍为原有6块。上传文件暂存本机，明确标为未向量化、未入库。
操作见[第九课](docs/09-上传文档与分块预览.md)。新增python-multipart 0.0.33；上传预览代码在backend/uploads.py和frontend/uploads.js。
后续第十课已接通确认入库与新文档问答，版本覆盖与删除仍待后续学习。

## 第十课记录：确认分块与向量化入库

上传预览页面已增加真实“确认入库”接口、请求范围、逐块进度、失败反馈和断点缓存。重复确认不重复编码，同内容与分块配置的重复上传复用已有入库结果。生成模型不参与建库。

《个人资料编辑规范.md》已成功编码7块并写入pgvector，和原找回密码规范6块共同参与检索；当前2份文档、13块、1024维。问答对全部文档共用一次问题Embedding，合并全库Top-K；引用可以打开对应的新旧文档。

86项自动检查通过。真实提问“昵称多久可以修改一次？”返回30天仅允许修改1次，引用个人资料规范第22–25行；本次真实用量为入库7次Embedding＋问题1次Embedding＋1次DeepSeek，无自动重试。重复入库验证新增请求0次，数据库仍13块。

操作、代码和原理见[第十课](docs/10-确认分块与向量化入库.md)，证据见docs/ingestion-verification.json。新代码为backend/ingestion.py、backend/knowledge.py，未新增第三方依赖，数据表仍复用已有结构。

这一步按单进程本机服务实现。覆盖旧文档、版本替换/删除、多worker、队列尚未实现；改变分块参数会形成另一组数据，不会替换旧版本。CLI仍用于指定教学快照，页面使用全库。

## P11-A历史记录：多文档评测与对照

题库已支持逐题绑定来源与哈希，2份规范9题。旧5题和人工记录保留，新增个人资料规范4题。页面按文档分组，可免费回看结果并打开对应原文。

95项离线检查通过。本轮3次Embedding＋3次生成：手机号、头像题正常返回；邮箱题说明资料不足却仍带引用，被当前输出契约拒绝，保留失败且没有重试。昵称题复用P10，不产生新调用。Prompt与检索策略未修改，知识库仍13块。

3条成功的新题结果待用户人工复核；邮箱失败作为P11-B的Prompt对照问题，不能当作通过。见[第十一课](docs/11-多文档评测与Prompt工程.md)、docs/p11a-verification.json和总计划第13节。

## P11-B历史记录：候选Prompt与人工验证

仅澄清“资料不足时不带引用”的条件分支，保留旧版；新结果显示qa-v2-insufficient-branch版本，页面增加“查看P11-A对照”固定旧结果入口。100项离线检查通过，本轮模型请求0次，真实效果未验证。

请按[第十一课末尾的手动步骤](docs/11-多文档评测与Prompt工程.md)完成邮箱题与昵称题；最多共2次Embedding＋2次生成。先查看对照，再生成一次、核对和保存，失败不要反复重试。后续可人工完成的真实验证优先交用户操作。

## P12-A1历史记录：文档目录与版本登记

只增表迁移已执行，登记现有2份文档、2个首版，关联原有13个向量块。重复登记保持UUID，不重新编码，模型请求0次。108项离线检查通过。

查看目录：npm run rag:catalog -- list，或GET /api/rag/documents。DBeaver只读检查见sql/inspect_document_registry.sql；原理和手动步骤见[第十二课](docs/12-文档版本与生命周期.md)。

在线检索尚未切换到数据库目录，retrievalUsesRegistry=false；新上传自动登记、运行入口切换是下一小步P12-A2，版本替换/停用属P12-B。

## P12-A2历史记录：数据库目录已接入运行

默认检索、知识库状态与新文档发布使用数据库目录，retrievalUsesRegistry=true；不再要求旧embedding-demo.json存在。命中带documentId/versionId，向量完整但目录登记失败可缓存续用，目录成功后本地state丢失可从数据库恢复。

115项离线检查和免费数据库/接口验证通过，原2份文档13块、Prompt及人工记录不变，本轮0模型请求。用户可按[第十二课A2](docs/12-文档版本与生命周期.md)免费检查状态、目录与原文；下一阶段P12-B再实现版本更新/停用/恢复。空库首文档引导仍待后续处理。

## 历史开发记录：P12-B1显式版本发布

上传预览区可选择“新建独立文档”或“更新：已有规范·当前vN”。确认绑定目标和基准版本，新版本完整入库后才切换；旧版保留，重复旧提交不会回滚当前版本，旧版评测题需要重新核对依据。

124项离线检查与回滚事务验证通过，本轮模型请求0次，现有规范未更新。真实发布步骤见[第十二课B1](docs/12-文档版本与生命周期.md)，证据docs/p12b1-verification.json。免费先检查目录下拉，准备真实新规范后再发布；停用/恢复UI属下一小步P12-B2。

P15验收收尾：用户已完成手机号换绑缺少条件样例并保存“评审正确”，引用个人资料v1第17–20行双验证码要求，未判为确定冲突。四类证据见docs/p15b-acceptance-verification.json及.artifacts/evaluation/p15b-acceptance/four-case-acceptance.json；结论限当前个人资料v1的四个小例。P16复用这些结果验收，未重复运行已通过样例。

## P16：验收完成与日常核对

```powershell
npm run rag:acceptance
```

命令不会调用模型或修改数据库/原记录，报告另存`.artifacts/acceptance/`，不覆盖已有文件。最终报告`.artifacts/acceptance/p16-final-baseline-v2.json`退出码0、passed_with_notes：8版本共58个数据库向量、原文/缓存、正式引用及四类人工记录完整。两项提示为未登记的旧缓存和历史失败问答，均保留。命令只做数据完整性检查，服务重启/生命周期证据另见验收总摘要。

历史密码v1所引用的`knowledge/找回密码规范.md`已恢复为精确匹配的32行原文；**原47行文本完整保存在[恢复备份](.artifacts/recovery/p16-source-20261109T082001Z-65d9062a/current-47-lines.md)**，同目录有校验与回退清单。当前密码规范仍停用，历史原文能打开，问答不会检索它。要采用47行内容，请从备份上传并选择显式新版本更新；不要直接修改已登记版本的来源文件。

已实际重启8000服务，30项只读接口及已有向量检索前后一致；隔离真实PG临时表验证上传、更新、发布失败与缓存复用、旧版保护、停用/恢复和评审回看，独立Edge刷新恢复通过。数据库、版本指针、向量、已有问答和人工记录保留，新增真实模型0次。

本部分已收尾，可正常使用。真实质量依据仍是已存小样例，独立云重排待模型；空库首文档UI引导、更多文件格式、多实例和生产部署未纳入本次范围。启动、操作、故障定位及证据索引见[第十六课](docs/16-整体验收与交接.md)。
