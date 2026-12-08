# 系统部署说明

本说明对应仓库《基于多 Agent 协作的合同合规审查系统》的一次性本机部署：Windows 11 + Python 3.11.9 + MySQL 8.0 以上（验收环境为 MySQL 9.5.0）。任务书明确不采用容器化，因此交付物不含 Dockerfile 与编排文件；本说明中的命令均为本机口径。

文中凡未在本轮实际执行过的步骤，均标注「未验收」，不写成结论。

---

## 1. 前置条件

| 项目 | 要求 | 本轮实际环境 |
|---|---|---|
| 操作系统 | Windows 10/11（脚本为 cmd 与 PowerShell 口径） | Windows 11 |
| Python | 3.11.9（`requirements.txt` 按该版本固定） | 3.11.9 |
| MySQL | 8.0 以上 | 9.5.0 |
| 内存 | 建议 16 GB（索引构建期工作集上限 1.3 GB，见 `src/rag/index.py` 的分片与批量约束） | 15.9 GB |
| 磁盘 | 建议预留 10 GB（依赖 + 语料 + 索引快照） | D 盘余 407 GB |
| 浏览器 | Chrome（真机验收用 Playwright 驱动系统 Chrome） | 157.0.8103.79 |
| 界面框架 | Gradio 6.19.0（`requirements.txt` 锁定；学院《题目》原文写 Gradio 4，实际运行环境为 6.19.0，交付前需与指导老师核对） | 6.19.0 |

## 2. 获取代码

```powershell
Set-Location -LiteralPath 'D:\ZM\基于多Agent协作的合同合规审查系统'
git log -1 --format='%H %cd'
```

论文中的数字必须写清所用 commit：检索指标、回归数量、语料规模都会随提交变化。

## 3. 依赖与虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

需要扫描件结构化 OCR 时追加：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
```

也可以用仓库自带的引导脚本，它会创建并复用 `.runtime/venv`：

```powershell
.\.venv\Scripts\python.exe -B scripts\bootstrap.py            # 基础依赖
.\.venv\Scripts\python.exe -B scripts\bootstrap.py --with-ocr  # 含可选 OCR SDK
```

OCR 模型需要另外预置，见 `docs/ocr_runtime.md`；组件缺失时按 8.3 降级处理，不会静默出错误结果。

## 4. 配置

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath env.example -Destination .env }
```

`.env` 只在本机填写，仓库已用 `.gitignore` 忽略它，不要把真实密码或密钥提交进仓库。

### 4.1 必填项

| 键 | 说明 |
|---|---|
| `CONTRACT_REVIEW_HOST` / `CONTRACT_REVIEW_PORT` | 监听地址与端口，默认 `127.0.0.1:17860` |
| `CONTRACT_REVIEW_DB_HOST` / `_PORT` / `_USER` / `_NAME` / `_PASSWORD` | 数据库五项；密码必须显式设置，空密码也要写 `CONTRACT_REVIEW_DB_PASSWORD=` |
| `CONTRACT_REVIEW_JWT_SECRET` | 注册/登录/个人库/履约提醒/统计的硬门槛，≥32 字节；更换后既有登录态全部失效 |

数据库连接有三道限制：主机只允许本机回环地址（`127.0.0.1`/`localhost`）与单标签容器服务名；驱动只允许 `mysql+pymysql`；库名只允许 `contract_review`。这三条写在代码里，是防止把凭据发到外部主机。

### 4.2 可选项

| 组 | 键 | 默认 | 说明 |
|---|---|---|---|
| OCR | `CONTRACT_REVIEW_OCR_ENABLED` | 0 | 置 1 才启动 OCR 进程；只处理没有文字层的扫描件 |
| OCR | `CONTRACT_REVIEW_OCR_MODEL_ROOT` / `_EXTRA_LIBS` / `_CPU_THREADS` / `_PAGE_TIMEOUT` / `_STARTUP_TIMEOUT` | 见 `env.example` | 模型根目录、额外组件、线程数与超时预算 |
| 邮件 | `CONTRACT_REVIEW_SMTP_ENABLED` 与 `_APPROVED` | 0 | 两个开关必须同时为 1 才会真的发信，默认不外呼 |
| 邮件 | `_HOST` / `_PORT` / `_FROM` / `_USERNAME` / `_PASSWORD` / `_SECURITY` / `_TIMEOUT_SECONDS` | 空 | 未配置时状态显示「未配置」，不发信 |
| 通用建议 | `CONTRACT_REVIEW_LLM_PROVIDER` / `_ENABLED` / `_APPROVED` / `_API_KEY` | 关闭 | 不配置时走真实离线规则，不发任何模型请求 |
| 场景 | `CONTRACT_REVIEW_SCENARIO_LABELS` | 销售,采购,服务,雇佣,合作,租赁,建设工程,承揽,技术开发,委托代理,运输物流,物业服务,借款融资 | 只决定按哪套政策审，不改来源类别、风险分与法条清单 |
| 编排 | `CONTRACT_REVIEW_AGENT_ORCHESTRATION` | sequential | 改 parallel 时抽取与场景识别并发 |

### 4.3 全部留空的后果

不配置任何项也能启动，此时只有「匿名审查」可用，注册/登录/个人库/履约提醒/统计会返回 `503 authentication_unconfigured` 或 `database_unconfigured`，并在界面明确提示，不会伪装成成功。

## 5. 数据库初始化

### 5.1 默认方式：程序建表

应用启动时按 ORM 建表，并把已应用的版本写入 `schema_migrations`（字段 `version`、`checksum`、`applied_at_utc`）。已存在的表不会被 `create_all` 改写，因此升级前必须先备份。

审查工作流迁移版本 4 由 `start.bat` 调用建库脚本时应用。它新增 `review_comparisons` 和 `finding_reviews`，沿用原有业务和认证迁移记录。版本比较页可回看已保存的左右版本结果，报告的「条款人工复核」页保存登录用户对本次条款的意见。

### 5.2 手工方式：使用建表脚本

```powershell
mysql -u root -p -e "CREATE DATABASE contract_review CHARACTER SET utf8mb4"
cmd /d /c "mysql -u root -p contract_review < docs\sql\schema.sql"
```

`docs/sql/schema.sql` 由 `scripts/export_schema_sql.py` 从业务、认证和审查工作流 ORM 模型生成。

```powershell
.\.venv\Scripts\python.exe -B scripts\export_schema_sql.py --out docs\sql\schema.sql
```

该脚本在本轮已实测：在隔离的 MySQL 9.5.0 实例（全新数据目录，端口 14321）上执行通过，11 张表全部建成，列名与可空性、索引、外键、唯一约束逐项与 ORM 元数据一致，并有插入冒烟验证；验证用的临时库已删除，验证用实例已停止。

**手工导入的适用边界（2026-11-19 W50 真机验收补充）**：本文件只建表，不写 `schema_migrations` 的版本与校验值——那三列由程序在 `src/persistence/database.py` 写入。手工导入之后程序仍会判定「尚未初始化」并再次要求初始化，所以**推荐仍走 5.1 的程序建表**；本文件的定位是评审与审计对照、灾备留存，以及没有 Python 环境时的建表参考。该条对应 W50 差距清单里的建议修条目「新增的手工建表 SQL 缺迁移标记」。

### 5.3 备份与回滚

```powershell
mysqldump -u root -p --single-transaction contract_review > backup_YYYYMMDD.sql
```

回滚路径见 `scripts/w48_promotion_clone_rollback.py`：在仓库外的克隆库上真跑「切换 → 校验 → 回滚」，回滚结论由哈希比对算出（不是写死的 true）。正式库切换需 owner 点头后执行，未执行前正式库保持不变。

## 6. 语料与索引

### 6.1 语料

`data/raw` 与 `data/processed` 不随 Git 完整交付，需要自行准备或用仓库脚本生成：

- `scripts/w12_contract_collector.py`：受控公开材料采集
- `scripts/preprocess_data.py`：规范化
- `scripts/w29_narrow_ingest.py`：候选筛选与入库

来源与许可见 `data/raw/_sources.md`。默认库与 r5 窄库是同一项目语料在不同阶段的快照，不是两套独立语料；论文引用必须写明物理文件、准入集合、审查日期与排序模式。

### 6.2 索引

- 总量上限：`build_index(max_documents=25_000)`（`src/rag/index.py`），合格记录超过上限会直接拒绝构建并报出条数，不会静默截断。
- 首次构建为分钟量级，期间健康检查显示未就绪；完成后写入快照目录 `data/indexes/snapshot-<指纹前 24 位>/`。
- 快照格式升级后的第一次启动会触发一次全量重建，此后每日启动走秒级复用。
- 记忆占用：索引按分片（每片 ≤20,000 行）与批量（≤64）写入，构建期工作集上限 1.3 GB。

### 6.3 审查日期

规则评估与索引构建默认取当天日期。论文复现必须固定同一审查日期（as_of），否则同一份语料在不同日期会得到不同数字。

## 7. 启动

```powershell
cmd /d /c .\start.bat          # 或双击根目录「一键启动.cmd」
```

`start.bat` 自动读取 `.env`，并把临时目录、缓存目录等全部指向 `.runtime/`。启动后：

| 入口 | 地址 |
|---|---|
| 工作台 | `http://127.0.0.1:17860/ui/` |
| 登录/注册与账户维护 | `http://127.0.0.1:17860/account` |
| 个人库 | `http://127.0.0.1:17860/ui/08-auth-library/` |
| 健康检查 | `http://127.0.0.1:17860/api/health` |

## 8. 自检与故障处置

### 8.1 开发回归与 GitHub 自动检查

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
.\.venv\Scripts\python.exe -B scripts\w22_rule_gate.py
.\.venv\Scripts\python.exe -B scripts\w13_verify_numbers.py --format json
```

上面是具备本机资源时的完整组合回归。历史交付实测见 [W103 报告](reports/W103_report.md)。

在 Git 干净检出的目录里安装原有测试依赖后，可执行 `python -B scripts/ci_local.py` 复跑 GitHub 的无模型检查。输出 `checks.json` 分列实际通过的测试、缺资源的跳过项、引用错误及说明书表格检查结果。GitHub 另行校验规则与检索收据，具体命令见 [CI 工作流](../.github/workflows/ci.yml)。

必须使用仓库 `.venv` 的解释器：用系统 Python 跑会因为缺少 `grandalf` 而产生与本系统无关的失败（`langchain_core` 的图形绘制依赖）。

### 8.2 常见故障

| 现象 | 原因 | 处置 |
|---|---|---|
| 启动即 503 `database_unconfigured` | `.env` 缺数据库项或密码未显式设置 | 按 4.1 补齐五项 |
| 注册/登录 503 `authentication_unconfigured` | `CONTRACT_REVIEW_JWT_SECRET` 缺失或不足 32 字节 | 生成一次并持久保存 |
| 首次启动长时间未就绪 | 正在构建索引 | 看日志等待，不要重复启动；完成后再操作 |
| 索引构建被拒「超过总量上限」 | 语料合格条数超过 25,000 | 核对语料口径与审查日期，不要直接改上限 |
| OCR 页面提示结构未还原 | 组件缺失或启动预算触顶 | 按 `docs/ocr_runtime.md` 预置模型与组件；结论只能写「取文成功」 |
| 方向判断面板全为「不确定」 | 未设 `CONTRACT_REVIEW_DIRECTION_MODEL` 与 `..._MODEL_ALIAS` | 两者都要设，缓存键里含模型名 |
| 邮件不发送 | 双开关未同时打开 | `SMTP_ENABLED=1` 且 `SMTP_APPROVED=1`；未配置时不外呼 |
| 端口被占用 | 17860 已被占用 | 修改 `CONTRACT_REVIEW_PORT` |
| 换台机器数字对不上 | commit、语料快照或审查日期不同 | 固定 commit + as_of + 索引快照指纹后复跑 |

### 8.3 验收用的隔离实例

真机验收不写正式库：以独立数据目录初始化一个 MySQL 实例（`mysqld --initialize-insecure --datadir=... --port=14321`），分配独立库名与端口（如 14256/14257），跑完后核对正式库 3306 全程未被连接、正式库文件哈希前后一致、临时目录已删除。参考实现 `scripts/w49_e2e_recheck.py`。

## 9. 卸载与数据清理

1. 停止服务（结束 `start.bat` 与其子进程）。
2. 备份：`mysqldump -u root -p contract_review > backup.sql`。
3. 删除数据库与索引快照目录（`data/indexes/snapshot-*`）。
4. 保留或删除 `.runtime/venv`、`.runtime/` 缓存目录，视是否复用环境而定。

## 10. 版本对照

| 项目 | 取值 | 出处 |
|---|---|---|
| 建表脚本 | `docs/sql/schema.sql`（13 张表） | `scripts/export_schema_sql.py` |
| 索引总量上限 | 25,000 条 | `src/rag/index.py` |
| 默认端口 | 17860 | `env.example` |
| 回归基线 | 1535 passed / 302 subtests / 0 failed | `docs/reports/W53_report.md` L66 |
| 数字守门 | 43 项，matches 41 / mismatches 0 / withdrawn 2 | `scripts/w13_verify_numbers.py` |
| 真机验收 | 独占 MySQL + 真实 Chrome，外部请求 0 | 同上，`docs/reports/evidence/W49/e2e_recheck/` |

---

## 11. 已知限制（2026-11-19 W50 真机验收结论）

以下三条来自 W50 真机验收的差距清单（`docs/reports/evidence/W50/gaps.md`），本轮未修，写在这里免得被当成已完成：

- **合同正文明文入库**：当前数据库中合同正文与附件路径可直接读取，没有加密、没有字段级访问控制，也没有保留期限与归档策略。正式部署前需要补齐加密、访问范围与保留期限。
- **只有正向迁移**：迁移记录可重复执行，但程序没有提供向下迁移路径，升级后回退依赖备份（见 5.3）。
- **提醒窗口只实测了 30 天**：本轮仅跑通 30 天窗口的站内提醒，60／90 天跨窗、跨重启补检与邮件投递均未验收；服务停机期间不执行调度。

学院《题目》列出的「完整源码、数据库脚本、系统部署说明、演示视频」四项交付物中，数据库脚本与本说明为本轮新增，完整清单见说明书的 1.4 节。
