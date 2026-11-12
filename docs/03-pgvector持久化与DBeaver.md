# 第三课：PostgreSQL + pgvector 持久化

本课把第二课已经生成的向量、原文块和来源元数据存到数据库，再由数据库做相似度检索。学习项目按你的选择改用 pgvector，后续不维护 Chroma 实现。

## 三个工具各做什么

- PostgreSQL 是数据库服务，负责保存数据。
- pgvector 是装在 PostgreSQL 中的扩展，提供 vector 类型及向量距离计算。
- DBeaver 是管理客户端，连接数据库后可以看表、查看文档和元数据、执行 SQL。

Python 通过 psycopg 连接 PostgreSQL，通过 pgvector Python 适配器传递向量。DBeaver 不参与 RAG 请求链路，关闭 DBeaver 不影响 Python 检索。

## 当前安装与数据位置

2026-11-05 已在本机准备 PostgreSQL 16.15、pgvector 扩展 0.8.6；Python 依赖为 psycopg[binary] 3.3.8、pgvector 0.5.1。扩展与 Python 包版本号是两套版本，不要求相同。

- 程序：`.tools/postgres/Library/bin/`，通过项目内 micromamba 和 conda-forge 安装。
- 数据：`.artifacts/postgres/data/`。
- 服务日志：`.artifacts/postgres/server.log`。
- 连接配置：根目录 `.env` 中的 PGHOST、PGPORT、PGDATABASE、PGUSER、PGPASSWORD。
- 连接地址：127.0.0.1，端口 5433，数据库 rag_learning，用户名 rag_local。

数据库仅监听本机地址；没有安装 Windows 服务，也没有改全局 PATH。当前角色用于本机学习和扩展初始化。密码由程序随机生成，仅保存到本机 `.env`，不要贴到聊天或提交到仓库。`.tools/`、`.artifacts/`、`.env` 已忽略；数据库目录需要保留，停止服务不会删除它。

## 现在亲手运行

在 `F:\AI\requirement-reviewer-new` 打开终端：

```powershell
npm run pg:status
npm run pg:start
npm run rag:store -- query
```

当前查询的是第二课已保存的问题“验证码多久失效？”，使用快照里的问题向量。首条应为“3. 验证码规则”，相似度约 0.6189，内容包含验证码有效期 1 分钟。

此命令新增模型请求为 0。它还不支持输入任意新问题；新问题必须用与文档一致的 Embedding 配置重新编码，放到下一课完成。

查看导入过程可以重复执行：

```powershell
npm run rag:store -- init
npm run rag:store -- import
npm run rag:store -- query --top-k 3
```

`init` 创建扩展、schema 和表；`import` 复用 `.artifacts/embedding-demo.json`，不请求模型。同一快照重复导入仍为 6 条，数据集和 Chunk ID 构成主键。

验证持久化时先关闭 DBeaver 中的数据库连接，再执行：

```powershell
npm run pg:stop
npm run pg:start
npm run rag:store -- query
```

这会停止本项目实例上的现有连接，数据仍保存在磁盘。电脑重启后需要手动 `pg:start`，不用重新建库或重新调用 Embedding。

## 用 DBeaver 查看

已新增独立连接“RAG 学习库 (pgvector)”，保留原有连接。连接配置不存密码；首次连接时从本机 `.env` 的 PGPASSWORD 取值填写，不包含外层引号。用户名为 rag_local。如提示下载 PostgreSQL JDBC 驱动，按 DBeaver 提示完成即可。

连接后展开：`rag_learning → Schemas → rag_learning → Tables`。其中前一个 rag_learning 是数据库名，后一个是 schema 名。

- `document_chunks`：每行一个块，document 是文字，metadata 是 JSON，embedding 是 1024 维向量。
- `embedding_sets`：记录来源文件哈希、实际模型、维度及检索指令，防止混用不同配置。

在这个连接下打开 `sql/inspect.sql`，逐条执行，只读核对扩展、6 条记录、1024 维、原文行号和模型。初始化表结构另见 `sql/pgvector.sql`。DBeaver 连接配置参考[官方说明](https://dbeaver.com/docs/dbeaver/Admin-Manage-Connections/)。

## 从代码理解这一步

先看 `sql/pgvector.sql` 的 vector(1024)，再看 `backend/rag/pg_store.py`：

1. `load_snapshot` 校验原文哈希、块文本哈希、模型信息和向量；原文修改后会拒绝拿旧向量入库。
2. `import_snapshot` 在一个事务中保存数据集信息及文档块，失败则回滚。同一快照可重复执行。
3. `query` 使用数据库中的 `embedding <=> 查询向量` 计算余弦距离，越小越相似，按距离排序取 Top-K。

显示的相似度为 `1 - 余弦距离`，不是答案正确率。pgvector 使用浮点存储，与第二课内存计算可能有微小数值差异。

当前只有 6 条数据，直接精确扫描便于理解，不需要 HNSW/IVFFlat 索引。当前仅验证已保存的问题，不包含 Rerank、混合检索或 LLM 生成。完整的增量删除/替换流程尚未实现；模型或原文变化会得到不同数据集，而查询只在匹配的数据集内进行。

## 本轮验证

- 初始化扩展并写入 6 个块，维度全部为 1024。
- 重复导入仍为 6 条；停止并重启服务后，另一个 Python 进程仍能查到相同首条结果。
- 本轮没有新增 Embedding 或生成请求，原始文档和向量快照未修改。
- 25 项自动检查通过，包括旧快照、非法向量、重复 ID、数据集隔离和凭证脱敏。

验证摘要保存在 `docs/pgvector-verification.json`。这一课先观察“文字 + metadata + 向量”确实一起入库，然后再进入“新问题向量化 → 数据库检索”。

## 其他机器重新安装

本次本机环境已装好，不用重复安装。新机器先按[官方文档](https://mamba.readthedocs.io/en/stable/installation/micromamba-installation.html)准备 `.tools/micromamba.exe`，再在项目根目录执行：

```powershell
.\.tools\micromamba.exe create --no-rc --root-prefix .tools/mamba-cache --prefix .tools/postgres --channel conda-forge --override-channels --yes postgresql=16 pgvector=0.8.6
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm run pg:setup
npm run rag:store -- init
```

`pg:setup` 需要已安装的运行文件，负责首次初始化、生成本机密码、启动服务和创建数据库，不下载 PostgreSQL。重复运行不会覆盖已有数据。已有向量快照才可执行 import；缺少快照时需先按第二课显式执行 Embedding 实验。

技术依据：[pgvector 官方项目](https://github.com/pgvector/pgvector)、[Python 适配器](https://github.com/pgvector/pgvector-python)。

## 后续第四课

已增加新问题入口 rag:query，见[第四课](04-新问题向量化与检索.md)。第三课的 store query 仍可用已有问题向量检查数据库，无需重新请求模型。
