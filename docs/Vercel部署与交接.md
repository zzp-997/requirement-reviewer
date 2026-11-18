# Vercel部署与交接

更新：2026-11-13，plan-v1.54 / D01.2。当前为受Vercel账户保护的云端试用版，模型Secret已配置，选定的本机规范/旧版/向量已迁移；问答、评审和人工历史未迁移。[固定工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app)指向不含迁移包的READY部署。最新见[迁移报告](knowledge-transfer-verification.json)和[迁移/恢复说明](规范与向量云端迁移.md)；此前[凭证部署](vercel-credentials-verification.json)及[首次空库部署](vercel-preview-verification.json)为历史记录。

## 资源与访问

- 团队：`zzp-997s-projects`；新建项目：`requirement-reviewer`，未修改已有其他站点。
- [项目控制台](https://vercel.com/zzp-997s-projects/requirement-reviewer)。Neon资源`neon-champagne-village`已由用户创建并关联Preview/Production，区域iad1。
- Vercel前后端共同部署：Vite静态前端、FastAPI后端；同源`/api/rag/*`、`/docs`和`/openapi.json`路由到后端。服务使用[Vercel Services](https://vercel.com/docs/services)（Beta），配置见[vercel.json](../vercel.json)。
- 当前使用staging目标创建试用部署，访问仍需本团队Vercel登录；没有关闭Deployment Protection，也不在文档保存临时分享或绕过链接。
- 此次从本机代码直接部署，无需先上传GitHub。仓库尚未初始化Git、没有Git自动部署；后续可接私有仓库，GitHub Actions不是Vercel部署的必要条件。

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

在 `master` 分支的项目根目录运行一条命令，即可提交本地代码，依次推送 Gitee 和 GitHub，并更新[受保护的 Vercel 工作台](https://requirement-reviewer-zzp-997s-projects.vercel.app)。

```powershell
npm run release -- "feat: 更新知衡界面"
```

已有暂存内容时只提交暂存区。暂存区为空时自动收集应用源码、项目配置和文档。提交说明可省略。脚本从推送的提交导出部署源码，由 Vercel CLI 分文件上传并构建受保护的 Preview 部署，构建就绪后切换并核对原有固定域名。中途失败可用同一命令重试，工作区无新改动时复用原提交。首次在新机器上使用，先执行 `npx --yes vercel@66.0.0 login` 并完成官方登录。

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
