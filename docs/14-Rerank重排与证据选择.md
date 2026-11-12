# 第十四课：独立云重排最小接入

## 最新接入（2026-11-12，plan-v1.48）

用户要求接入硅基流动并启用。本机已切换`RERANK_PROVIDER=siliconflow`与`BAAI/bge-reranker-v2-m3`，专用密钥仅保存在服务端.env。26项离线检查通过，一次真实重排请求成功（0新增Embedding、0生成、不重试）；服务已重启。知识问答的“检索设置”中选择“语义与关键词混合”并勾选“使用独立重排”即可使用，页面默认不勾选。见[完整接入与使用说明](硅基流动重排接入.md)。

本轮增加按供应方分离的请求/响应解析和凭证；硅基流动不要求回显实际模型或total_tokens，缺少时记null并保存meta用量。完整融合池重排后再取Top-K、原文索引映射、确认哈希和一次请求保护保留。Jina适配仍可选；以下P14-A/B为历史记录，其中“保持关闭/尚未云验证”不代表当前硅基流动状态，也不将旧测试数量算入本轮。

## 当前状态（P14-A，2026-11-08）

本节记录A小步；用户随后明确要求重排功能也要做、但模型未配置先关闭，已完成P14-B可选接入。最新说明见文末，云端真实调用仍未验证。

用户选择优先云API，减少本机运行负担。本步以Jina的jina-reranker-v3.5为适配目标，使用已有HTTPX，不安装本地模型或新增Python依赖。独立适配器及命令已完成隔离测试；没有专用Key，真实云调用、账号模型权限、费用和质量尚未验证。现有方舟Embedding/生成与问答默认策略保持不变；P14-B页面/问答接入未实现。

## 官方契约与选型依据

已读取[Jina官方OpenAPI](https://api.jina.ai/openapi.json)的RerankerV3Request、RerankingResponse、RerankingResult：目标请求为POST https://api.jina.ai/v1/rerank，Bearer认证，请求必填model/query/documents；本适配传文本数组，返回结果用index映射输入候选、relevance_score表示相关性。model枚举包含jina-reranker-v3.5。

[官方产品说明](https://jina.ai/reranker/)将v3.5列为多语言listwise重排模型，公开说明组合上下文上限131072 tokens且会自动截断；OpenAPI对单文档max_doc_length给出1–8192范围。本适配显式传8192，不将本机字节限制当作精确token计数或无截断保证。中文真实质量必须实测，不能用“多语言”代替当前业务验收。

按官方页说明，云API采用token计费，与现有方舟Key/套餐分开。账号具体单价、余额、赠送额度尚未核对，文档页面未提供可由本轮确认的精确金额，因此不编造人民币费用或宣称免费。真实执行前需在Jina官方控制台核对当前Key价格与额度。本次不购买或充值，不自动创建账号。

现有Agent Plan公开页未给出本轮能够确认的独立Rerank接口契约，不能把这个事实写成“全部Agent Plan不支持Rerank”。本次ArkCLI认证检查在准备专用状态目录时遇到访问拒绝，未登录或迁移；使用公开官方网页核实资料。Jina公开schema本机直连拉取曾超时，网页正文可读不等于本机API可达，需后续验证。

## 已实现的接口边界

- backend/rag/reranking.py：配置、范围摘要、一次批量调用、响应校验及原块映射。
- backend/rag/rerank_demo.py：从已有检索导出提取候选引用，回数据库重新读取当前正文；混合导出取完整融合池，不只重排已展示的Top-K。历史/停用/篡改候选拒绝，执行前后核对生效范围。
- npm run rag:rerank：默认只预览。独立命令不执行Embedding、不生成回答、不写数据库、不接管上方知识问答。

当前本机安全规模为1–40块、问题最多2000字符、单块最多6000 UTF-8字节、整批含问题最多64000字节。属于本项目小步限制，不是供应商token上限。超限直接拒绝，不静默修改原文或截断。

真实请求传top_n=完整候选数，一次返回完整排序；完整校验后才本地截取用户Top-N（默认3）。严格检查数量、index的整数/唯一/范围、有限且降序的分数、模型和total_tokens；不信任服务返回的document去覆盖原块。结果保留原身份、版本、行号，并增加rerankScore、rerankRank和输入索引。失败报错且记录尝试次数，不重试、不回退，不把余弦排序冒充重排。

## 配置与免费预览

本机.env已追加缺失的以下配置；专用Key留空，默认关闭，原有配置未覆盖。密钥只填本机文件，不发到聊天或前端。

```dotenv
RERANK_ENABLED=false
RERANK_API_KEY=
RERANK_ENDPOINT=https://api.jina.ai/v1/rerank
RERANK_MODEL=jina-reranker-v3.5
RERANK_TIMEOUT_SECONDS=30
```

预览命令：

```powershell
npm run rag:rerank -- --input ".artifacts/evaluation/p13b-comparison/hybrid-paraphrase.json" --top-n 3
```

本轮实际预览7候选、Top-N=3、1382字节，rerankRequests=0，Key未配置且关闭。命令显示当前planHash、字节数、启用状态与预算，不输出Key。默认预览只访问本机数据库，不请求Jina。

## 后续单次真实验证

先在Jina官方控制台配置自己的API Key并确认账户价格/额度，再仅在本机.env填写RERANK_API_KEY，将RERANK_ENABLED设为true；保留现有ARK_*与LLM_*。本项目不自动复用方舟Key。核对本机到该官方地址可达。

重新执行免费预览，复制本次planHash。确认问题与候选后，才执行下列模板；摘要必须替换为刚得到的真实值，输出文件必须尚不存在：

```powershell
npm run rag:rerank -- --input ".artifacts/evaluation/p13b-comparison/hybrid-paraphrase.json" --top-n 3 --execute --confirmed-hash "替换为刚预览的planHash" --max-requests 1 --output ".artifacts/evaluation/p13b-comparison/rerank-result.json"
```

预算为最多1次Jina批量Rerank、0次Embedding、0次生成；实际金额以账号计费为准。服务错误、超时或响应丢失不自动重试。输出token用量只有成功响应才有，失败不能推断未计费。若重排期间版本变化，结果不采用，仍如实报告已尝试1次。不要为演示伪造或改写真实规范。

## 本轮验证与下一步

159项Python检查、13项前端回归检查通过，HTTP使用隔离MockTransport。覆盖排序确实改变、原ID/行号保留、重复/越界/布尔索引拒绝、NaN/无序分数拒绝、缺Key/关闭/摘要过期阻断、超时及HTTP错误的单次计数、导出版本漂移和输出文件保护。真实数据库候选预览通过，无云推理调用、无数据库写入。证据：docs/p14a-verification.json。

隔离响应不证明Jina实际可用或质量改善；没有执行真实重排、没有浏览器重排入口，不能把P14整体标完成。下一小步先解决专用Key与连通性并验证一次真实重排，核对排序、来源和用量；再进入P14-B，把重排接到完整融合候选之后、最终上下文之前，并提供独立开关与对照。

## P14-B：可选重排接入，模型未配置保持关闭（2026-11-08）

用户明确要求保留重排功能、先关闭。已在现有混合检索的完整融合池之后、最终Top-K与上下文之前接入独立适配器；原纯向量与关闭重排的混合行为保留。Top-K仍表示最终片段数，启用重排时不先把候选池裁成Top-K。

问答、检索和固定题请求新增use_rerank（严格布尔，默认false）及max_rerank_requests（0或1，默认0）。启用须同时选择hybrid并明确预算1；后端先检查模型/专用Key/服务端enabled，缺配置时在问题Embedding之前拒绝。关闭时不加载供应商配置，因此无效或缺失的重排配置不阻断现有问答。

页面新增未勾选的“独立重排”开关和“刷新重排配置”。GET /api/rag/rerank/status只读取配置，返回configurationReady而非云端连通性或权限保证，不回显Key；未配置、未启用或状态读取失败时保持关闭且不可勾选。即使未来配置就绪，页面也不会自动勾选；切回纯向量会取消重排。

明确启用后，一次问答最多1次问题Embedding＋1次批量重排＋1次生成（仅检索不生成），重排输入最多为两路候选去重后的40块。页面提交前说明额外请求与供应商独立计费，后端据本次真实融合池计算适配器范围摘要；CLI仍要求用户预览并提供摘要。重排失败、响应非法或范围变化时终止，不回退生成，所有错误如实记录实际尝试次数。生成失败时保留已成功重排的证据及用量。

返回rerankDetails、rerankRequests、executionConfig.rerank，保存模型、顺序、分数、用量与耗时；页面显示RRF与重排前后顺序，引用保留原版本/来源/行号。固定题新运行按既有机制保存配置，旧结果缺新字段仍可回看。没有候选时跳过云重排，不伪造完成状态。

### 验证与免费检查

167项Python检查、15项前端检查及JS语法检查通过。初次完整回归中历史基线用例出现时序不稳定；仅把该测试的“新记录”时间显式设为晚于旧记录，业务和历史记录未修改，再复验全部通过。去除了测试模块直接导入TestCase造成的重复发现，数量按独立测试统计。

本机仍为RERANK_ENABLED=false；用历史缓存问题向量和真实PG只读确认关闭模式正常，误开启未配置服务在Embedding前拒绝，原数据库指纹不变。0真实模型请求。证据：docs/p14b-verification.json，脚本：.artifacts/maintenance/verify_p14b.py。云重排/模型效果及浏览器人工验收尚未完成，不标为改善。

免费检查：Ctrl+F5，确认“独立重排”未勾选、不可开启，并显示关闭原因；点击“刷新重排配置”不调用模型；切换纯向量/混合不会自动启用重排。无需重新提问或为了测试配置模型。本轮未修改本机.env的关闭状态。

真实模型缺失时保留这项验收待办即可。下一小步可进入P15-A需求输入与证据检索，继续复用关闭重排的现有链路；将来具备已核实模型后再做受控单次真实重排验证，不要求当前改用或购买Jina。
