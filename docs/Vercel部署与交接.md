# Vercel部署与交接

最新发布（2026-11-24，plan-v1.70 / M02.2）：README 标准化及流程图已提交，当前 dev 测试和 master 生产均发布提交 `675b425`，两个固定地址 READY、共 18 项认证 GET 检查通过，保留登录保护。测试环境已从历史 style Preview 更新为 dev；验收回执见[双环境发布记录](dual-environment-release-20261124.json)。下文 F08.3 等部署 ID 与提交属于历史过程。

分支名称更新（2026-11-24）：`style` 已在本地和双远程更名为 `agy-style`，功能分支的发布配置同步使用新名；下文既有提交和部署记录中的 `style` 为历史名称，保留原值。后续 `dev` 发测试、`master` 发生产。

更新：2026-11-24，plan-v1.66 / F08.3。`style` 已合入 `master`，提交 `5a756e4` 已发布至[生产工作台](https://requirement-reviewer-lilac.vercel.app)，READY、target=production，正式域名、分支和提交已核验，9 项认证 GET 检查通过，保留 Vercel 登录保护。见[生产回执](production-release-20261124.json)。[固定测试工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app)继续保留此前的 style Preview，历史见[测试回执](style-preview-release-20261124.json)。后续仅 dev 发测试、master 发生产；gpt-style 保留此次合并前旧 master。模型Secret已配置，选定的本机规范/旧版/向量已迁移；问答、评审和人工历史未迁移。数据迁移历史见[迁移报告](knowledge-transfer-verification.json)和[迁移/恢复说明](规范与向量云端迁移.md)。

## 资源与访问

- 团队：`zzp-997s-projects`；新建项目：`requirement-reviewer`，未修改已有其他站点。
- [项目控制台](https://vercel.com/zzp-997s-projects/requirement-reviewer)。Neon资源`neon-champagne-village`已由用户创建并关联Preview/Production，区域iad1。
- Vercel前后端共同部署：Vite静态前端、FastAPI后端；同源`/api/rag/*`、`/docs`和`/openapi.json`路由到后端。服务使用[Vercel Services](https://vercel.com/docs/services)（Beta），配置见[vercel.json](../vercel.json)。
- 当前已有 Production 正式部署及 Preview 测试部署，访问仍需本团队 Vercel 登录；没有关闭 Deployment Protection，也不在文档保存临时分享或绕过链接。
- 首次部署从本机提交源码。目前项目已连接 GitHub，日常发布见下方一键命令。

## 存储与运行

云端`RAG_STORAGE=postgres`，`DATABASE_URL`使用Neon注入的Secret；连接默认TLS require，兼容其事务连接池，不在startup options中发送本机超时参数，改为事务内SET LOCAL，并关闭客户端自动prepare。

向量与版本沿用原`rag_learning`表。新增私有`application_files`表，存储原文、上传元数据、向量缓存、执行进度、评审/人工记录、评测及诊断信息；小规模MD/TXT文件和JSON使用bytea保存，单条上限16MiB。当前上传上限仍2MiB，无需新增Blob服务。原文使用稳定`ragfile://`逻辑来源，数据库逐次写入提交，不依赖函数临时磁盘。

`ApplicationLock`结合本进程锁与PostgreSQL事务advisory lock，在多个云实例间互斥；新实例可读取已有处理进度，失败不自动重新执行模型。初始化在部署构建中显式运行`python -m backend.cloud_setup`，执行可重复的增量DDL，不在页面刷新或应用导入时建表/迁移。健康检查为`GET /api/rag/health`，不调用模型。

默认本机仍使用local文件存储、原PGHOST/PGPORT配置，`npm run dev`与5173/内部8000入口保留。未自动修改本机`.env`或切换本机到云库。

## 当前能用与待配置

页面、云端API和数据库健康检查已验证。按用户选定范围，线上已有6份生效规范、9版本、65总块（生效44块）和9份原文；版本/生效指针/状态、向量与来源摘要一致。本机资料保持原状。上传草稿、问答/评审及人工历史不在本次范围，云端草稿和评审列表仍为0；规范从“规范管理”查看。旧Windows来源通过服务端RAG_LEGACY_ROOT和application_files.original_source解析，不修改manifest或数据集ID，不重新Embedding。详见[迁移说明](规范与向量云端迁移.md)。

用户此前选择先预览，随后已在[Environment Variables](https://vercel.com/zzp-997s-projects/requirement-reviewer/settings/environment-variables)添加`ARK_API_KEY`与`SILICONFLOW_API_KEY`。本轮仅确认变量存在、Secret类型及Preview/Production范围，未读取密钥值；使用相同源码重新部署，固定地址现已加载新环境。重排状态为configurationReady=true、keyConfigured=true，默认仍不勾选；非敏感模型配置保持原方舟Agent Plan与硅基流动bge。以上只证明配置存在，未执行真实请求验证权限、额度或效果。

自动审批此前拒绝了将本机API Key通过工具输出后转存的方案，原因是可能暴露密钥；后续采用控制台直接填写，不绕过审核，不把Secret改成可读Config，不下载Secret明文。

云端界面通过公开、非敏感的`VITE_WORKSPACE_MODE=cloud`显示“云端空间”和云端存储说明。它不包含凭证，Vite客户端不持有数据库或模型密钥。

## 一键提交与发布

在项目根目录运行；测试发布仅允许 `dev`，正式发布仅允许 `master`。提交说明可省略。按 2026-11-24 最新约定，功能分支先合入 `dev` 测试，再经用户授权合入 `master` 生产；此前允许 `style` 直接测试是本轮早期历史流程。`gpt-style` 保留此次合并前的旧 `master` 快照。

| 环境 | 一键提交、推送和部署 | 访问地址 |
| --- | --- | --- |
| Preview（测试，`dev`） | `npm run release:preview -- "更新知衡界面"` | [测试工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app) |
| Production（生产，`master`） | `npm run release:prod -- "发布正式版"` | [生产工作台](https://requirement-reviewer-lilac.vercel.app) |

旧命令 `npm run release` 仅在 `dev` 发布到 Preview。测试完成后，经用户授权将 `dev` 合入 `master`，再运行 `npm run release:prod` 使用 Production 环境配置构建。

两个命令都先提交并将对应分支推送至 Gitee 和 GitHub。已有暂存内容时只提交暂存区，否则自动收集应用源码、项目配置和文档。测试发布在 READY 后绑定测试地址；正式发布由 Vercel 分配生产域名，并在项目概述的「生产部署」中展示。脚本核验对应域名上的部署 ID、环境和提交号，并将来源分支记录为 releaseBranch 元数据。GitHub 已连接项目，发布配置关闭 `master`、`dev`、`agy-style` 与 `gpt-style` 的 Git 自动部署，由命令明确选择环境。首次使用先执行 `npx --yes vercel@66.0.0 login`。

## 单独准备部署源码

```powershell
npm ci --prefix frontend
npm run build:frontend
npm run check:frontend
npm run deploy:prepare
```

最后一条生成`.artifacts/deployment/source-files.json`及含SHA-256的manifest，供已授权Vercel API部署使用；源码白名单仅包含后端、SQL、前端源码/静态装饰和构建依赖定义。排除`.env`、`.tools`、`.venv`、业务`.artifacts`、knowledge、evals和node_modules，拒绝源码符号链接；`.vercelignore`提供CLI同类排除。打包命令本身不联网部署、不迁移数据、不执行模型。

API部署需明确team/project和staging目标；读取构建状态到READY后检查页面与API，再交给用户。首次无配置的提交曾被平台按production默认处理但构建失败，没有可用发布；后续已明确staging，历史失败保留。固定试用链接指向最后验证的部署，不将失败构建写成成功。

Neon配置和Preview/Production当前关联同一资源；未建立独立正式/预览数据库分支。当前试用版没有应用内多用户权限体系，访问依赖Vercel账户保护，不能据此宣称公开生产产品已完备。

## 验证与后续

- 本轮10项PostgreSQL隔离检查通过：增量表、持久文件/排他创建/目录/路径安全、跨实例锁、原文哈希、首份事务发布与缓存复用、评审与人工历史跨实例回看、空评测目录与记录保存、云入口/同源检查、本机默认与原有数据保护。测试模型使用MockTransport，真实调用0，临时独立schema删除。
- 云端实际GET检查页面、JS/CSS、健康、setup、上传列表、评审列表、重排配置；云库健康、列表为空，重排缺专用Key。没有在线执行模型、上传用户文件或伪造人工验收。
- 前端云模式构建、格式检查和后端编译通过，既有单JS包超过500kB提示保留。无截图/录屏，视觉仍由用户人工验收。隔离脚本按既定要求删除，报告保留在[隔离报告](cloud-deployment-verification.json)及[线上报告](vercel-preview-verification.json)。

以上10项及首次空库GET为D01历史记录；D01.2另完成15项隔离迁移检查、实际云导入摘要校验、9份历史/当前原文GET、纯源码部署后的旧版原文及固定地址检查，本机原库/.env保护通过。见[迁移报告](knowledge-transfer-verification.json)。

下一步用户打开固定工作台，从“规范管理”查看已有版本与原文，再按实际需求提问/评审。云模型权限、额度及效果仍未实测，不默认迁移剩余历史或发布公开无登录版本。日常维护走页面，不重复运行首次迁移构建。
