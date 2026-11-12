# 第二课：Agent Plan Embedding与语义相似度

本课完成真实向量实验；此时输出的是本地向量快照。后续第三课已复用快照写入 PostgreSQL + pgvector，生成模型尚未调用。

## 本项目的两种模型

两者使用同一个Agent Plan Base URL：https://ark.cn-beijing.volces.com/api/plan/v3。

- 向量模型：doubao-embedding-vision，用来把文档块和问题转成向量；官方说明该Plan模型名对应251215版本。
- 生成模型：deepseek-v4.1-flash，后续用来根据检索资料生成回答；本课只记录其配置，未调用。

来源：[Agent Plan接入向量化模型](https://docs.volcengine.com/docs/ark/agent-plan-personal-vectorized-models?lang=zh)、
[Agent Plan接入配置](https://docs.volcengine.com/docs/ark/agent-plan-personal-zcode?lang=zh)。

## 本课向量请求

使用已实际验证的原生多模态向量路径：Base URL + /embeddings/multimodal。
请求中的model填Plan模型名doubao-embedding-vision，input每次只传一个type=text的内容项，返回data.embedding。
这里type=text表示“给向量模型输入文字”，不是选择DeepSeek或让聊天模型生成向量。
本课没有改用OpenAI data[0]格式；Plan客户端也存在OpenAI兼容接入方式，不能把两种请求/响应格式混在一起。

密钥从项目根目录.env读取。真实凭证只保留在本机.env，.env.example的ARK_API_KEY为空，两者用途不同。
本课显式设置1024维、30秒请求超时，文档和问题使用同一个模型及文本语义检索指令。
输入带父标题，便于短章节保留主题。接口支持自定义instructions，本实验指令是自定义配置，并非官方固定模板。

## 已运行的实验

原始文档：knowledge/找回密码规范.md，共6个文本块。
问题：“验证码多久失效？”
逐块编码，再编码问题，共7次请求，不自动重试。
向量、来源、实际模型与排名保存在.artifacts/embedding-demo.json，不包含密钥。

## 如何观察结果

先打开.artifacts/embedding-demo.json：

- requestedModel是请求的Plan模型别名；actualModel是服务实际返回的模型标识。
- dimensions是向量维度；query.vector和各块vector都是1024个数。
- ranking是按余弦相似度从高到低排列的证据块。
- chunks保留原文块、标题路径、行号及实际送入Embedding的文本。
- fileHash记录原始文件版本，改动原文后不能把旧向量当作新原文的向量。

本轮“验证码规则”排名第一，但单条问题的命中不能代表整套RAG质量已经通过。
相似度不是答案正确率；Embedding没有生成自然语言答案，后续由DeepSeek完成生成。

## 命令与调用边界

```powershell
cd F:\AI\requirement-reviewer-new
npm run rag:embed
```

不加--execute只查看计划，不调用模型。已经保存了本轮向量，下一步可以复用它们写入 PostgreSQL + pgvector。
确需重做实验时，加--execute，并用--output指定新结果文件；既有结果不会被覆盖：

```powershell
npm run rag:embed -- --execute --output .artifacts/another-experiment.json
```

这会重新发送全部6块和问题，使用套餐额度；不要为了查看已有结果重复执行。
默认最多7次请求，超过上限则在发送前停止；失败也不自动重试。
在其他环境安装依赖：.venv/Scripts/python.exe -m pip install -r requirements.txt。

## 2026-11-05验证与纠正

前一次实现错误地用了普通方舟/api/v3地址及日期模型ID，首次请求返回401。
那次401不足以证明密钥无效，要求用户先换密钥的判断过早。
按用户纠正和官方Plan文档，改成/api/plan/v3与Plan模型名后，同一把密钥7次请求全部成功。
之前失败的记录保留在embedding-live.log；本轮成功记录见embedding-plan-live.log。
20项自动检查通过，另检查示例配置不含真实凭证、套餐地址不会混用，原始文档哈希保持一致。

当前已完成：文档块/问题编码和内存中相似度比较。
下一步：先理解1024维向量和排序结果，再把已有向量、文本及来源写入本机 PostgreSQL + pgvector。
