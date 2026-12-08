# W31 按§7十二项回报（2026-11-12）

本轮新增显式单法优先实验排序，并完成独占真MySQL、真实浏览器上传/审查/下载及断网HTML验收。未push；正式入库/线上排序均未切换。所有结论来自本轮收据。

## 1. 提交和受测HEAD

- 任务一：`586f77d9ea179bcf112f647196628960176c7767`，新增prior_law、字面法名识别、合成安全测试、三组冻结评测/名次表/逐片峰值；刷新正式旧库默认检索收据供CI验证。55文件，131124插入/9删除（大部为原始JSON证据）。
- 任务二：`648ba314c49207e611985445a633f8848eb539ba`，新增受身份保护的HTML下载、报告页双格式入口、独占本机MySQL与真实Chrome重放脚本/截图/完整日志。95文件，34421插入/4删除。
- 最终全量受测HEAD：`648ba314c49207e611985445a633f8848eb539ba`，测试前后HEAD相同、tracked diff为空；随后只归档报告/清单/原始验证证据。归档提交的最终hash见Git日志和交付回复（本文件不伪造自身提交hash）。
- 起点实际为4189ac8（W31指令新增提交），非指令中W30代码HEAD0e742b3。无历史重写，无容器产物，无data/.runtime/docs/plans入Git。

## 2. gold 55对三组全部指标

| 方案 | coverage | hit@1/3/5/10 | recall@1/3/5/10（精确分数） | MRR | prod hit@3 | self | regressions | frozen退出码 | 秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| lexical | 46/55 | 6/8/8/9 | 6/46；8/46；8/46；9/46 | 0.151268115942029 | 8 | 6/6 | hit_at_1, hit_at_3, hit_at_5, hit_at_10, recall_at_3, mrr, production_hit_at_3 | 0 | 11.609 |
| prior | 46/55 | 8/10/10/12 | 8/46；10/46；10/46；12/46 | 0.1983695652173913 | 10 | 6/6 | [] | 0 | 22.406 |
| prior_law | 46/55 | 8/11/11/14 | 8/46；11/46；11/46；14/46 | 0.21141304347826087 | 11 | 6/6 | [] | 0 | 23.962 |

来源：`evidence/W31/ranking/gold_<mode>/checks.json`及同目录retrieval_checks.json；判分46在库、9缺失，top10与生产top3分别实际调用。MRR仍是W28/W30的top10截断MRR。lexical明确未达B采用线，其regressions原样列出；对照CLI的0表示冻结基线及数据采集有效，不代表accepted=true。B和新方案的硬门禁全部通过。

## 3. 独立108对三组全部指标

| 方案 | coverage | hit@1/3/5/10 | recall@1/3/5/10（精确分数） | MRR | prod hit@3 | self | regressions | frozen退出码 | 秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| lexical | 66/108 | 24/26/26/27 | 24/66；26/66；26/66；27/66 | 0.38131313131313127 | 26 | 6/6 | hit_at_1, hit_at_3, hit_at_5, hit_at_10, mrr, production_hit_at_3 | 0 | 14.503 |
| prior | 66/108 | 28/36/38/40 | 28/66；36/66；38/66；40/66 | 0.49179292929292934 | 36 | 6/6 | [] | 0 | 27.842 |
| prior_law | 66/108 | 30/38/39/41 | 30/66；38/66；39/66；41/66 | 0.5200757575757576 | 38 | 6/6 | [] | 0 | 31.445 |

来源：`evidence/W31/ranking/independent_<mode>/checks.json`。在库66、缺失42；六个自检索探针在每组独立执行，没有从gold汇总值抄写。frozen退出码字段关联同mode、同源码的gold冻结门禁，具体路径见frozen_gate_source；独立集另完整校验freeze/manifest/原文偏移，并执行自己的B下限，不冒充另有一份旧独立基线。B和新方案regressions=[]。

## 4. 逐期望对名次、升降与变差项

[完整163对可读表及单列下降表](evidence/W31/ranking/rank_changes.md)；机器数据见comparison.rank_deltas、worsened。

gold：{"持平": 44, "不在库": 9, "升": 2}；下降样本为空。

| ID | 期望 | 前 | 后 | 变化 |
| --- | --- | --- | --- | --- |
| reverse:case:809343b9fcbcc7871df16c90 | 建设工程安全生产管理条例第五十六条 | >10 | 2 | 升 |
| reverse:case:1af98bf7604517354d13e233 | 中华人民共和国土地管理法第十六条 | >10 | 10 | 升 |

independent：{"持平": 59, "不在库": 42, "升": 7}；下降样本为空。

| ID | 期望 | 前 | 后 | 变化 |
| --- | --- | --- | --- | --- |
| heldout:21b6ee77d317f46dee245b3c | 中华人民共和国中国人民银行法第十六条 | 2 | 1 | 升 |
| heldout:2b8685863260b3a1d2dd503b | 民法典第一百八十五条 | 4 | 2 | 升 |
| heldout:7802ec4be2b4bd30dc0b35a3 | 民法典第五百六十一条 | >10 | 5 | 升 |
| heldout:ca68476215e436c676d4d39f | 民法典第一千一百二十五条 | 3 | 2 | 升 |
| heldout:ca7a7a119d2977e8326f66f1 | 中华人民共和国妇女权益保障法第四十八条 | 4 | 3 | 升 |
| heldout:dc7e13236a52078b1d3e5a5f | 民法典第一千零五十三条 | 2 | 1 | 升 |
| heldout:e7e3f65d9f1967d695b7c02a | 劳动合同法第二十四条 | 3 | 2 | 升 |

上表与完整表均是同一top10窗口：>10为截断；双>10的“持平”只指观测档位，不证明全库精确名次一致。旧lexical/B的cases、coverage、recall在改动前后逐字段相等，comparison.before_after_controls_equal四项均true。

## 5. 显式法名规则与新常量

只识别query/正文中实际出现且能对应语料标题的书名号标题，或字面“法名+第X条”邻接（仅排除排版空白，做NFKC）。归一化调用原title_key/family_key；嵌套司法解释标题优先按外层完整名称处理。标准“最高人民法院关于适用…若干问题的解释”可从语料机械派生短名，发生冲突不唯一则退回B。未加载gold、独立答案、评测alias_map，也不做继受法替换；未知或未识别名称不推断成另一部法。

只有一部语料中可确定的法名时启用硬层级：原文cos≥0.999为2、同法为1、其余0；各层沿用B原分值，再按record_id稳定排序。识别为多法或歧义时回退B；条号只确认语法，不加分。逐query抽取结果保存在comparison.name_extraction，生产模块无评测集路径/读取代码。

新模式此前不存在，after=prior_law；新增max_distinct_families=1、same_law_tier=1、other_tier=0、exact_text_tier=2、article_number_bonus=0、score_shard_rows=20000。0.999沿用B已有原文精确命中阈值；不修改B的四种软权重。

模型/来源/许可说明见[model_manifest](evidence/W31/ranking/model_manifest.json)：没有新训练模型、权重、下载或依赖；语料继续保留逐记录来源/许可，未重新授权。RRF未重跑、未采用。

## 6. 缺失42对、未回灌/未删除与抽检范围

独立108对及全部缺失42对保留；load_frozen核验全部ID、期望、query摘要、源快照与字符偏移。当前候选laws SHA256=`648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151`，freeze SHA256=`03e77ecfba48d6123f82fc2d493f8a19d3b9c026c102e3dc0107ecabca101b04`。

保护清单86份（覆盖W30原70份，另含候选快照及冻结独立证据）前后SHA全部相同，详见[最终边界审计](evidence/W31/final_validation/boundaries.json)。正式/候选JSONL和原生文件没有变化，formal_writes=0。证明范围是已列文件与隔离连接链路，未查询主库内容，也不宣称生产环境完整人工验收。

抽检仍是108条机器原文定位与既有20条机器检查；human_reviewed=0、human_agreement=null。来源包括法院公开典型/指导案例裁判段落；引用留在题面，因此这是自监督文书检索，不代表无引文合同的法律正确率。limits见comparison和独立checks。

## 7. 参数前后及parameters段

| 参数 | before | after |
| --- | --- | --- |
| n_features | 2048 | 2048，未动 |
| ngram_range | [2,4] | [2,4]，未动 |
| analyzer/dtype | char/float32 | char/float32，未动 |
| alternate_sign/norm/lowercase | false/l2/true | false/l2/true，未动 |
| SIMILARITY_THRESHOLD | 0.12 | 0.12，未动 |
| MIN_BIGRAM_OVERLAP | 3 | 3，未动 |
| eligible_law/_vectorizer/_bigrams/VECTOR_CONFIG | W30实现 | AST校验未动 |
| B主题权重 | 0.16 | 0.16，未动 |
| B章主题权重 | 0.08 | 0.08，未动 |
| B领域权重 | 0.12 | 0.12，未动 |
| B标题软权重 | 0.18 | 0.18，未动 |
| 原文命中阈值 | 0.999 | 0.999，沿用并保留最高层 |
| 字面/生产top_k | 10/3 | 10/3，未动 |
| batch | 64 | 64，未动 |
| as_of | 2026-11-01 | 2026-11-01，未动 |
| 默认mode | lexical | lexical，未动 |
| 单法硬层级 | 无 | 新增2/1/0；只在prior_law启用 |
| 新模式评分块行数 | 无 | ≤20000；候选全集不变 |

```json
{
  "vector": {
    "kind": "HashingVectorizer",
    "analyzer": "char",
    "ngram_range": [
      2,
      4
    ],
    "n_features": 2048,
    "alternate_sign": false,
    "norm": "l2",
    "lowercase": true,
    "dtype": "float32"
  },
  "similarity_threshold": 0.12,
  "min_bigram_overlap": 3,
  "as_of": "2026-11-01",
  "production_top_k": 3,
  "evaluation_top_k": 10,
  "batch_size": 64,
  "score_shard_rows": 20000,
  "B_weights": {
    "topic": 0.16,
    "heading": 0.08,
    "domain": 0.12,
    "title": 0.18
  },
  "law_priority": {
    "version": "literal-law-tier-v1",
    "max_distinct_families": 1,
    "exact_text_threshold": 0.999,
    "exact_text_tier": 2,
    "same_law_tier": 1,
    "other_tier": 0,
    "within_tier": "unchanged B score, then record_id",
    "article_number_bonus": 0,
    "score_shard_rows": 20000,
    "ambiguous_or_multiple": "fall back to unchanged B"
  },
  "default_mode": "lexical",
  "parameter_changes": [
    {
      "parameter": "explicit_single_law_tier",
      "before": null,
      "after": {
        "version": "literal-law-tier-v1",
        "max_distinct_families": 1,
        "exact_text_threshold": 0.999,
        "exact_text_tier": 2,
        "same_law_tier": 1,
        "other_tier": 0,
        "within_tier": "unchanged B score, then record_id",
        "article_number_bonus": 0,
        "score_shard_rows": 20000,
        "ambiguous_or_multiple": "fall back to unchanged B"
      }
    }
  ]
}
```

新增/修改源码SHA见每组checks.sources和最终297份源码清单；包括测试与验收脚本的整轮源码前后完全相同。

## 8. 真实MySQL启动、初始化与连接实况

使用本机MySQL9.5.0独占进程，库`contract_review`、账号`root@localhost`，最终实测端口14540（服务14541）。每轮创建新物理datadir及回环端口，拒绝3306；具体目录见选用收据steps的identity.datadir。随机密码/JWT仅进程环境和内存，不写仓库。

`mysqld --no-defaults --initialize-insecure`新目录后启动带`--bind-address=127.0.0.1 --port=<新端口> --mysqlx=OFF`的进程；监听PID/父子PID/PID文件/SQL @@datadir、@@port交叉确认后参数化设置该新实例密码。用现有`python -B scripts/prepare_database.py`建库/业务/认证迁移，鲜库v1/v2，两种health均ready。初始化日志先出现1049 Unknown database，然后执行现有CREATE DATABASE并成功；原始stderr保留，不伪装零报错。没有修改产品迁移。

连接与持久化证据：[e2e_20261112T194054-1a2aea08/checks.json](evidence/W31/e2e_20261112T194054-1a2aea08/checks.json)，steps“运行既有数据库初始化与迁移”“核对真实MySQL持久化与跨身份拒绝”，以及mysql.txt/service.txt/server_configuration.json。SQL读回本次review_id、原文件名、输入SHA与HTTP结果一致，owner_kind=user、users=1；其他浏览器身份HTML下载404。主3306仅观测OS监听，无SQL连接。所有本轮服务和MySQL均已停止，旧实例监听前后相同。

## 9. UI截图序列、期望/实际与计时

| 截图 | 期望 | 实际 |
| --- | --- | --- |
| [00-metrics](evidence/W31/e2e_20261112T194054-1a2aea08/00-metrics.png) | 显示三组覆盖/hit@3/MRR和评分回归数，并列来源 | 已从7个JSON读取，页面附逐文件SHA256 |
| [01-account-registered](evidence/W31/e2e_20261112T194054-1a2aea08/01-account-registered.png) | 真实注册返回用户身份，资料库初始为空 | GET /api/auth/me kind=user |
| [01-upload-ready](evidence/W31/e2e_20261112T194054-1a2aea08/01-upload-ready.png) | 真实MySQL和候选快照就绪，默认仅离线规则 | 截图显示仅离线规则；review.json mode=rule_based、attempted_calls=0 |
| [02-file-selected](evidence/W31/e2e_20261112T194054-1a2aea08/02-file-selected.png) | 公开道路货物运输模板成功上传，未改原文 | t20191129_722937.txt SHA256=7b82532ca9ba7a16f4473a0f2dbfc64efc1cf8e804120a9a199186c7d106c77e |
| [03-review-returned](evidence/W31/e2e_20261112T194054-1a2aea08/03-review-returned.png) | 实际规则链路返回本次报告入口 | 本次审查已返回 · 请人工复核<br><br>查看本次合规报告<br>阅读本次原文<br>查看协作结果<br><br>审查标识：635ec345-f951-4b8b-ad68-d7042ae68138 |
| [04-report](evidence/W31/e2e_20261112T194054-1a2aea08/04-report.png) | 本次合规报告显示真实规则信号、未判定和人工复核提示 | 7条款/7findings；风险指数50；高0中2低0未判定5；服务内部6.328秒 |
| [05-export-ready](evidence/W31/e2e_20261112T194054-1a2aea08/05-export-ready.png) | 确认后提供受身份保护的Markdown和HTML下载 | 下载真实 Markdown 报告<br>下载离线 HTML 报告 |
| [06-offline-report](evidence/W31/e2e_20261112T194054-1a2aea08/06-offline-report.png) | 断网阅读真实下载文件，候选与时效提示保留 | navigator.onLine=false；external_requests=0 |
| [07-offline-trace](evidence/W31/e2e_20261112T194054-1a2aea08/07-offline-trace.png) | 每个候选附独立溯源面板 | trace_panels=21，候选=21 |

最终真实点击到报告=8.639734秒；点击到返回卡=7.009787秒。UI计时含返回卡截图与点击报告入口；不等于服务内部耗时。脚本内部64.006秒、外层完整命令64.926秒，分开报告。

这是注册/上传/报告/下载链路的验收，不宣称已逐页验收工作台所有既有页面。

## 10. 可重放产物、抓屏方法和数字出处

选择截图序列+完整日志；用既有Python Playwright1.58.0的page.screenshot和现有Chrome157.0.8103.52，无需Pillow新增代码、ffmpeg或联网安装，不生成mp4。已视觉复核报告下载和溯源视口截图。完整HTML保留全部条款；截图不改业务内容。

产物根：`docs/reports/evidence/W31/e2e_20261112T194054-1a2aea08`。包括9张PNG、evidence.html、report.html、review.json、requests.txt、service.txt、mysql.txt、checks.json、server_memory/configuration.json和来源归属。完整CLI输出E2E_1.txt至E2E_7.txt，所有尝试状态见e2e_index.json。

00-metrics直接读取六份`ranking/{gold,independent}_{lexical,prior,prior_law}/checks.json`的coverage、hit_at_3、mrr，以及scoring_validation/checks.json的pytest.summary；标明评分改动后1178/268，并不是最终整轮结果。每个文件路径和SHA写入evidence.html和checks.displayed_metric_sources，不手填显示数。真实产品页的风险/条款/耗时来自实际HTTP审查快照。

依赖实际版本：`{"PyMySQL": "1.2.3", "playwright": "1.58.0", "gradio": "6.19.0", "fastapi": "0.136.0", "uvicorn": "0.45.0", "chromadb": "1.5.9"}`。PyMySQL/Playwright等为本机已有；本轮未安装或新增requirements，无模型/浏览器二进制入Git。

## 11. 一条完整命令、证据目录和离线结果

```powershell
cd "D:\ZM\基于多Agent协作的合同合规审查系统"
cmd /d /c scripts\accept_w31.cmd
```

当前已在仓库根时只需第二行。脚本自建时间戳+随机标签，不覆盖旧产物；初始化新的独占MySQL并在最后关闭本轮进程。依赖、准备和启动全流程见[重放README](W31_e2e_README.md)。

选用目录：`docs/reports/evidence/W31/e2e_20261112T194054-1a2aea08`；实际执行外层为`cmd.exe /d /c scripts\accept_w31.cmd`，由现有venv Python -B驱动。

```json
{
  "browser": "157.0.8103.52",
  "navigator_online": false,
  "external_requests": 0,
  "resource_entries": 0,
  "active_resource_markup": 0,
  "trace_panels": 21
}
```

真实下载HTML中的trace_panels=21，HTTP结果中的候选出现数=21；候选与时效免责声明都由W30原验证函数断言。完整report.html外部请求0、navigator_online=false，非截图静态数值替代。

## 12. 未达项、内存与下一步

**新方案门禁未达：无。** 最终pytest：1180 passed, 268 subtests passed in 267.20s (0:04:27)，failed/errors/skipped/xfail/xpass均0；number gate={"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2}。之前回归分别1168 passed, 268 subtests passed in 301.06s (0:05:01)、1178 passed, 268 subtests passed in 251.99s (0:04:11)。代码HEAD及297份源码前后相同，86份保护文件摘要相同。lexical仅作对照，低于B采用线的7/6项原样披露；没有降低门禁。

**目标未达：** gold11/46<12/46、MRR0.21141304347826087<0.25；独立38/66<40/66、MRR0.5200757575757576<0.55。独立目标在动手前的W31_plan/start.json已确定，未事后调整。

失败分类必须区分口径：历史W29收据37个miss为10同法/27跨法，W30全库扫描是7/30。本轮comparison.production_failure_classes采用“在库且生产top3未命中”的新可比口径：gold B22同法/14跨法→新23/12（总miss36→35，跨法占比14/36→12/35）；独立27/3→26/2（总30→28）。同法异条与多法回退仍是主要残留；不能把这些数与历史top10 miss37直接拼成提升率。

**内存实测，单位B：** Windows GetProcessMemoryInfo单进程生命周期OS峰值；工作集和提交分列，不相加冒充整机峰值。

| 进程/阶段 | 范围 | 峰值工作集 | 峰值提交 |
| --- | --- | --- | --- |
| gold/lexical | 生命周期 | 455172096 | 1258979328 |
| gold/prior | 生命周期 | 505221120 | 1262366720 |
| gold/prior_law | 生命周期 | 566521856 | 1322192896 |
| independent/lexical | 生命周期 | 452141056 | 1256349696 |
| independent/prior | 生命周期 | 504725504 | 1260589056 |
| independent/prior_law | 生命周期 | 563818496 | 1319002112 |
| pilot 5946行 | 各自独立进程/实际缓存片 | 199958528 | 923033600 |
| shard-1 20000行 | 各自独立进程/实际缓存片 | 229371904 | 924909568 |
| shard-2 3784行 | 各自独立进程/实际缓存片 | 197062656 | 925245440 |
| 真实uvicorn/Gradio服务 | 生命周期 | 733282304 | 737619968 |
| 浏览器走查Python驱动 | 生命周期 | 69591040 | 54919168 |

先1/4=5946行实际缓存构建（23784/4），再20000+3784两片，batch≤64。各片独立进程峰值见memory_profiles；这是实际主题CSR缓存测量，没有重建旧原生/语义索引。新模式完整候选评分也按≤20000行块执行。所有已测工作进程工作集低于十进制1.3GB；新模式gold/独立的提交峰值超过1.3GB，未隐去，也未改用GiB美化。未提供mysqld或Chrome多子进程的整机合计峰值，不把Python峰值冒称整机RAM。

原始尝试1–5的失败也保留：鲜库v3断言、Windows启动器PID、隐藏表单等待、入口导入重置隔离缓存、同步Playwright嵌套。均修验收脚本，未放宽业务安全边界；第6次已通过后，视觉复核发现超长PNG拼接问题，第7次仅改视口抓屏并完整重放，选其为最终证据。

下一步建议：先对独立集做真实人工法律核验；再另行冻结同法异条/多法场景的内容辨别研究方案和新持出集，保持本轮108对不参与调参。正式库转正仍待主人确认；本轮不启动转正或新阶段。Git未push。
