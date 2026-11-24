# 知衡 · 知识问答与需求审阅

知衡用团队已发布的业务规范回答问题、审阅需求。问答和评审结果保留引用，可以打开对应版本的规范原文，核对具体行号。前端使用 React 和 Vite，后端使用 Python 和 FastAPI，规范及其向量存储在 PostgreSQL + pgvector 中。

## 本地启动

在已配置好的开发机上，运行以下命令。

```powershell
cd F:\AI\requirement-reviewer-new
npm run dev
```

启动后打开[本地工作台](http://127.0.0.1:5173) 或 [API 文档](http://127.0.0.1:5173/docs)。开发服务会启动已有的本机数据库，并将 API 请求转发到 8000 端口。在同一终端按 `Ctrl+C` 停止前后端，数据库会继续运行。

<details>
<summary>首次在 Windows 上配置</summary>

1. 准备 Node.js 22.18 或更高版本、Python 3.12，在项目根目录安装依赖。

   ```powershell
   npm ci --prefix frontend
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. 参照 [.env.example](.env.example) 配置本机 `.env`，填写服务端模型凭据。使用独立重排时，再配置对应的重排服务。
3. 按[本机 PostgreSQL 与 pgvector 安装步骤](docs/03-pgvector持久化与DBeaver.md#其他机器重新安装)准备数据库，再运行 `npm run dev`。首次打开空库时，根据页面提示初始化存储并发布第一份规范。详见[首次使用与建库](docs/17-首次使用与首份规范建库.md)。

</details>

## 发布到 Vercel

`dev` 为开发与测试分支，`master` 为生产分支；发布脚本会拦截分支与环境不匹配的操作。两条命令都会提交本地改动，依次将当前分支推送 Gitee 和 GitHub，再部署该提交。Git 自动部署保持关闭，由命令明确选择环境。

| 环境 | 一键发布 | 访问地址 |
| --- | --- | --- |
| 测试（Preview，`dev`） | `npm run release:preview` | [测试工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app) |
| 生产（Production，`master`） | `npm run release:prod` | [生产工作台](https://requirement-reviewer-lilac.vercel.app) |

功能分支先合入 `dev`，运行 `npm run release:preview -- "调整问答页布局"`；测试完成后，经用户授权将 `dev` 合入 `master`，运行 `npm run release:prod`。已有暂存内容时只提交暂存区，否则脚本自动收集应用代码、文档和项目配置。旧命令 `npm run release` 对应 `dev` 测试环境。`gpt-style` 保留此次合并前的旧 `master`，作为样式版本快照。[首次登录与发布说明](docs/Vercel部署与交接.md#一键提交与发布)

当前样式功能分支为 `agy-style`（原 `style`），本地和 Gitee/GitHub 已同步改名；历史部署中的旧分支名称保留。

## 使用工作台

- **规范管理**　上传 Markdown 或 TXT，预览分块并发布。更新已有规范时保留历史版本和原文。
- **知识问答**　输入业务问题，从生效规范中检索依据，点击回答中的引用即可查看原文。
- **需求评审**　粘贴待审需求，检查需求单元、查找规范证据并生成评审。结果自动保存，可补充人工核对意见。
- **效果评估**　查看固定题和已有评估记录，或用 BM25 检查关键词匹配结果。

## 开发与学习

| 任务 | 命令或文档 |
| --- | --- |
| 检查前端格式、构建前端 | `npm run check:frontend`、`npm run build:frontend` |
| 查看数据库状态、停止本机数据库 | `npm run pg:status`、`npm run pg:stop` |
| 排查端口占用、启动失败或日志 | [统一启动与停止](docs/统一启动与停止.md) |
| 了解架构、存储和检索流程 | [项目技术方案](docs/项目技术方案.md) |
| 按课程学习 RAG，查阅阶段进度和验证记录 | [原始文档与分块](docs/01-原始文档与分块.md) · [项目实施计划](docs/实施计划.md) |
| 维护项目或交接 | [协作约定](AGENTS.md) · [本机版交付与验收](docs/本机版交付与验收.md) · [云端数据迁移](docs/规范与向量云端迁移.md) |
