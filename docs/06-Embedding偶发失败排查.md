# Embedding 偶发失败排查记录

日期：2026-11-05。

## 本轮证据

用户观察到同一功能偶尔失败。此前项目记录过多次HTTP 500，但当时没有保留上游错误码与请求ID，因此无法追溯这些历史失败的具体原因。

本轮核对请求代码与方舟Agent Plan文档，继续使用原来的 `/api/plan/v3` 地址、`doubao-embedding-vision` 别名、1024维及相同检索指令；没有更换密钥、模型或向量库，也没有增加重试。

补齐诊断后，仅用“验证码多久失效？”真实执行1次：本机API与上游均返回HTTP 200，问题向量化约267毫秒，实际模型为doubao-embedding-vision-251215，返回用量31 Token。数据库返回3个片段，首条为“3. 验证码规则”，相似度约0.6189。

这证明本轮这次真实调用和检索成功，不代表偶发错误已经修复，不能从这一次成功估算稳定性或失败率。

## 已补的诊断

`backend/rag/diagnostics.py` 提供白名单字段提取与日志写入，`ArkEmbedder` 为成功、HTTP失败、网络错误、超时和非法向量响应记录结果。

- startedAt：请求开始时间，ISO 8601格式，明确带UTC偏移。
- elapsedMs：这次问题向量化实际耗时。
- httpStatus、providerCode：上游HTTP状态及返回的错误码；没有返回则为空。
- requestId、logId：上游明确返回的标识；没有返回则为空，不伪造。
- requestFingerprint：地址和完整请求参数的SHA-256摘要。后续可据此判断成功、失败是否用了相同输入参数；摘要不包含密钥。
- model、actualModel、dimensions：模型别名、实际版本和维度。
- outcome、automaticRetries：结果类型与自动重试次数，当前始终不重试。

真实Web检索与新问题CLI将这些记录追加到 `.artifacts/logs/embedding-requests.jsonl`。该目录已被gitignore忽略。日志不记录问题原文、文档、向量、请求头、密钥或上游原始错误正文。
错误响应会将脱敏诊断返回页面，刷新页面后再次失败时能看到错误码、请求ID与耗时；成功结果中的embedding.diagnostic也可通过JSON导出查看。
日志不能写入时会输出通用提示，不把已成功的模型请求改成失败。离线测试使用临时文件或模拟记录器，不混入真实调用日志。

## 判断与未知

同一接入配置历史上既有成功也有失败，本轮也成功，符合间歇性失败的表现。具体是网关、下游模型还是其他服务环节，需要后续失败的错误码和请求ID进一步核对。
官方错误码表中，500可能对应InternalServiceError、ModelLoading等不同错误；不能仅凭500确定某一个原因。

本轮尝试读取CLI诊断上下文时，`arkcli auth status` 返回CLI登录凭证错误CredentialInvalid，无法取得模型侧聚合统计。这是CLI身份检查的结果，不是项目API Key的验证结果。没有为此更换项目密钥、登录新账号或切换配置。

## 验证与接下来

42项自动检查通过，覆盖错误信息脱敏、ID提取、请求摘要、日志追加、日志写入失败、成功/失败混合模式、API诊断透传和不自动重试。

保持正常使用即可；出现下一次500时保留页面的请求ID和错误码，或查看本地JSONL记录。不要为采样而连续调用模型。本轮没有启用自动重试，也没有声称已根治平台偶发问题。

证据摘要见 `docs/embedding-diagnostic-verification.json`。原始文档及旧向量快照保持不变。

参考：[Agent Plan向量模型配置](https://docs.volcengine.com/docs/ark/agent-plan-personal-vectorized-models?lang=zh)、[方舟错误码](https://docs.volcengine.com/docs/ark/error-codes?lang=zh)。
