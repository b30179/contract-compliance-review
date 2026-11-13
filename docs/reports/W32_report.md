# W32 按§7十二项回报（2026-11-13）

2026-11-14收尾：最新审计的`current_baseline_passed=true`、`historical_zero_reproduced=true`，退出码0；方向效果仍pending。两个键独立判定，旧收据与归档栏均保留。

方向接口、产品落点与离线验证已交付。2026-11-13补充指令已授权改正基线参照版本：**现行基线与接口严格审计均通过，退出码0**；历史零线及首轮退出码1的证据仍保留。真实方向缓存与双人标注均缺失，按主人明确回复保留pending；未调用provider，未push。

## 1. HEAD、提交、diff与任务书摘要

- 接口提交 `4330814e943a546ea3ca94d809d3b97947a28a62`：11文件，747插入/1删除；独立模块/缓存/API/UI、针对性测试及使用说明。
- 评测提交 `41ecdedf79c81ff6ecce5d5906ce228fb5e24c46`：72文件，36858插入；四组素材、真实候选、回放、故障、严格基线差异、浏览器/内存证据。
- 最终受测HEAD `41ecdedf79c81ff6ecce5d5906ce228fb5e24c46`；测试前后HEAD/源码相同。随后只提交本报告及最终审计清单，最终归档HEAD见交付回复和Git日志，避免伪造报告自身提交hash。
- 实际起点为1f71c906（W32指令新增提交），代码基线为9ec5f84；不是任务书中的648ba314。
- 基线补充起点 `92e059b6e07a477f8f241eaae53cd255db14f82a`；11-13补充当时只调整审计参照版本、说明与证据，未另作提交；11-14收尾将这批改动一并提交。原W32三笔提交记录保留。
[docs/plans/毕设-W32-Codex-开工指令-2026-11-13.md](../plans/毕设-W32-Codex-开工指令-2026-11-13.md) — SHA256 `418c3c19569cc7f7a97829dcb5493f4aa136006ee23d712b742ccd95f0059348`

[docs/reports/evidence/W32/final_validation/checks.json](evidence/W32/final_validation/checks.json) — SHA256 `8c9c13fa0dc4bf5ff2a033773426064f750ec7c41f04cece1bcbb718bb89e67d`

## 2. 方向接口交付文件与作用

| 路径 | SHA256 | 作用 |
| --- | --- | --- |
| README.md | `42ac152127cd93b31b493ea0f3fdf85991c731f13cc073d686c9fc79f4182128` | 说明产品入口与真实方向效果仍待核验。 |
| docs/reports/W32_direction_README.md | `60d96f849c1118b2f5b7ee11f49eea63d01ee98ef36af56bdaadcb64f61c6afd` | 复跑、缓存导入、坐标系、人工双人流程与边界说明。 |
| docs/reports/W32_plan.md | `c49a6da71ebad765297c3f2d0a7d0384bbf12b2bf44c0d6048382e820688ff26` | 记录开工约束、主人澄清与缺失事实的pending处理。 |
| scripts/w32_audit_direction.py | `5de976398ae52f7c98bf7c540267378cf662b7927cf32b67bf9e5423df1f6e8b` | 独立核验现行基线、归档零线复现及整份原件相等，继续审计schema、原文、人工空列和保护字节。 |
| scripts/w32_direction_bench.py | `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248` | 现有候选物化、两遍缓存回放、故障注入、CSV和逐片测量。 |
| scripts/w32_direction_cache.py | `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463` | 只导入已录制且与模板/候选绑定的响应，不发provider请求。 |
| scripts/w32_prepare_direction.py | `520f5b667cd4003181f89a850e828b06b424dcc2577c5a07364a44af3681b69e` | 复用既有v5抽取，定位A/B/C/D原文，保留历史差异与空人工基准。 |
| scripts/w32_product_probe.py | `c840356284fe7a8e1d75bf4815d34e3cbcd20f74e55666dcf13c5d6afed68800` | 真实Chrome/uvicorn、独立SQLite夹具、原保存结果不变与断网验证。 |
| scripts/w32_retrieval_gate.py | `fa426609fb8213e8a9c36ddf8d42e097b17486194f1306adacdaef176f9778e0` | 以W31 prior_law精确下限复验55/108对，不改检索实现。 |
| src/api/workspace.py | `122509f8f27d100691ea53a0874cc9dc87dd0174cc50379412318dd9ea360c58` | 新增方向JSON与独立HTML下载，沿用所有权、CSP及no-store。 |
| src/services/direction.py | `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3` | 独立三字段接口、固定模板、完整schema、候选绑定、整条回退、只读缓存。 |
| src/services/workspace.py | `dbc5188a956880ce8f60d922c78b4d26c3ce331b293bec567839a88dc8ea3209` | 复用当前身份与已保存候选，提供独立方向用例，不重跑审查。 |
| src/ui/direction.py | `a20e8ff8b3bd283e584d80bd2a9ac8f2d151582f612e26c7d0e40a9f7cfd5e58` | 转义候选原文，渲染独立方向面板及断网HTML。 |
| src/ui/workspace.py | `ce276d007923fe75ef83041ab55af492e816a388be426c8c05fa8550c03c8d88` | 增加方向页签、读取/下载入口，并在审查ID变化时清空旧方向。 |
| tests/test_w32_direction.py | `0c23fa239750b4a441a3bc03ff39baa0d896c88b5a49adb3658d1dfa9ee2abe4` | 协议、枚举、额外字段、原文、真实模型名缺失、缓存隔离与字节绑定测试。 |
| tests/test_w32_direction_api.py | `f83987eb2a29897ea035274d21ec9b7b754b860b42b3c81f0551b273837d6479` | 当前身份隔离、旧结果不变、HTML转义与不确定展示测试。 |

[docs/reports/evidence/W32/final_validation/code_files.json](evidence/W32/final_validation/code_files.json) — SHA256 `c4cc85ddb7654f688f48df5a9d9e494aa31294a09dba0e24c3609a55621d0c59`

## 3. 数据结构、完整JSON schema与枚举

下面是本轮已检索候选上的实际回退记录，未虚构模型角色：
```json
{
  "article_number": "第十三条",
  "basis": "china-law:1954 @ clause[0,72); evidenceunavailable",
  "clause_index": 0,
  "clause_sha256": "2c36e99eca70a3c4762c2650d9280c4819cc0d55bf645ddc54147c8ead03377c",
  "condition": "不确定",
  "direction": "不确定",
  "evidence": "",
  "law_title": "中华人民共和国保险法",
  "obligor": "不确定",
  "record_id": "china-law:1954",
  "version": 1
}
```

完整schema原件如下（非节选）：
```json
{"$schema":"https://json-schema.org/draft/2020-12/schema","additionalProperties":false,"properties":{"article_number":{"minLength":1,"type":"string"},"basis":{"minLength":1,"type":"string"},"clause_index":{"minimum":0,"type":"integer"},"clause_sha256":{"pattern":"^[a-f0-9]{64}$","type":"string"},"condition":{"enum":["成立","不成立","不确定"],"type":"string"},"direction":{"enum":["限制","免除","加重","中性","不确定"],"type":"string"},"evidence":{"type":"string"},"law_title":{"minLength":1,"type":"string"},"obligor":{"enum":["保险公司","保险人","承保人","投保人","被保险人","保险金受益人","消费者","经营者","甲方","乙方","双方","其他","不确定"],"type":"string"},"record_id":{"minLength":1,"type":"string"},"version":{"const":1,"type":"integer"}},"required":["version","clause_index","clause_sha256","record_id","law_title","article_number","obligor","direction","condition","evidence","basis"],"title":"Direction annotation version 1","type":"object"}
```

| 字段 | 完整枚举 |
| --- | --- |
| obligor | 保险公司、保险人、承保人、投保人、被保险人、保险金受益人、消费者、经营者、甲方、乙方、双方、其他、不确定 |
| direction | 限制、免除、加重、中性、不确定 |
| condition | 成立、不成立、不确定 |

模型原始输出只有record_id、三个字段、evidence；其余身份、摘要和basis由服务器重建。方向严格相对obligor。回退允许evidence为空，且三个字段必须全不确定；肯定字段没有精确原文则拒收。无候选条款列为未覆盖，不补成中性。
[docs/reports/evidence/W32/cache_replay/direction_item.schema.json](evidence/W32/cache_replay/direction_item.schema.json) — SHA256 `16cd5c07bab3d323ccebb49a8e9c3be6aca819fbb8ca65410ee1718c7677118d`

[src/services/direction.py](../../src/services/direction.py) — SHA256 `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3`

## 4. 固定prompt、实际模型与请求摘要

[docs/reports/evidence/W32/cache_replay/system_prompt.txt](evidence/W32/cache_replay/system_prompt.txt) — SHA256 `bf4e97eea1d832daaaec8de86ce476782857f63dffad5b53f10e704139ce323c`

prompt_version=`W32-direction-1`；prompt_sha256/system_sha256=`bf4e97eea1d832daaaec8de86ce476782857f63dffad5b53f10e704139ce323c`。模板是固定常量，只有不可信JSON资料变化。实际模型=`null / pending`，因为没有真实方向录制响应。配置别名deepseek-flash不是实际返回模型名，model_alias_is_mutable=true。

首个准备请求体的request_body_sha256=`a948fe79ef1ef4dbd40c5dc7f64fdf5c7f6609bf839a2b3b6146c6aa7ad7419e`；它**未发送到provider**。全部561个准备请求的候选绑定与摘要见下面清单。合成协议测试模型名称明确标为synthetic-protocol-fixture，不充当真实模型。
[docs/reports/evidence/W32/final_validation/prepared_request_hashes.json](evidence/W32/final_validation/prepared_request_hashes.json) — SHA256 `6c2ee8fd768fd6302835f9f903fd1297552ae46d2c75e9102ba7169a742c3fd2`

[docs/reports/evidence/W32/cache_replay/checks.json](evidence/W32/cache_replay/checks.json) — SHA256 `c5efed6cc79b98ccb5304e109cabca00ccd2ae6a9e3a6be66ad14639710d86c5`

## 5. 两遍逐字节重放及缓存键

[docs/reports/evidence/W32/cache_replay/directions_pass1.json](evidence/W32/cache_replay/directions_pass1.json) — SHA256 `49be62b4b98b738eb1950fc9082354357f8e2bbef268d856b0a0a7fe31accd3f`

[docs/reports/evidence/W32/cache_replay/directions_pass2.json](evidence/W32/cache_replay/directions_pass2.json) — SHA256 `49be62b4b98b738eb1950fc9082354357f8e2bbef268d856b0a0a7fe31accd3f`

二者逐字节相同；SHA256均为`49be62b4b98b738eb1950fc9082354357f8e2bbef268d856b0a0a7fe31accd3f`。真实缓存记录数0，本项证明同一空缓存的回退可复现，不冒称真实模型输出已复现。真实缓存复用/语义效果仍pending。

键定义：SHA256(规范UTF8 JSON `[prompt_sha256, clause_sha256, record_id, actual_model, temperature]` + LF)。实际模型未取得时不猜缓存键；再校验完整request_body摘要，防止候选正文、快照或日期变化；每次重建当前clause_index和basis，防串档。

另有非空合成缓存的独立协议证明，普通产品拒绝该来源，不作为模型语义证据：
[docs/reports/evidence/W32/faults/protocol_cache_pass1.json](evidence/W32/faults/protocol_cache_pass1.json) — SHA256 `ce54bcffa70d0576f3734f196950642d25d0134c1294d6d821c5234440db128e`

[docs/reports/evidence/W32/faults/protocol_cache_pass2.json](evidence/W32/faults/protocol_cache_pass2.json) — SHA256 `ce54bcffa70d0576f3734f196950642d25d0134c1294d6d821c5234440db128e`

[docs/reports/evidence/W32/faults/protocol_cache_checks.json](evidence/W32/faults/protocol_cache_checks.json) — SHA256 `c60940f8368d9d735c6b50e9f95ed4cacbbd198b5684d3e5fec1d37a20608b1a`

## 6. 四种故障注入与回退计数

| 故障 | reason | fallback_count | failed_calls | 三字段 |
| --- | --- | --- | --- | --- |
| non_json | invalid_json | 1 | 1 | 不确定/不确定/不确定 |
| refusal | refused | 1 | 1 | 不确定/不确定/不确定 |
| schema_error | unexpected_or_missing_keys | 1 | 1 | 不确定/不确定/不确定 |
| timeout | timeout | 1 | 1 | 不确定/不确定/不确定 |

合计fallback_count=4、failed_calls=4；4种全部回退。MockTransport只是进程内协议测试，provider_response_calls=0、external_requests=0。拒答/schema/非JSON不洗白继续使用。批量回放中的561次failed_calls是缺少可用缓存的候选对数，不是561次HTTP调用。
[docs/reports/evidence/W32/faults/faults.json](evidence/W32/faults/faults.json) — SHA256 `17be0f14e2c09a0269ac7a79e082766132b1b264594f4cc395ef648df082df11`

[docs/reports/evidence/W32/baseline_correction_20261113/strict_audit/checks.json](evidence/W32/baseline_correction_20261113/strict_audit/checks.json) — SHA256 `5790a4c7e0dde421d0f977ac5247497beb6812299e8bc6f306bca34ebe44ddd2`

## 7. A组：块级与章节级分开报

| 单位 | 单元数 | 有候选单元 | 候选对数 | obligor/direction/condition可判定率 | 不确定比例 | 准确率/混淆 |
| --- | --- | --- | --- | --- | --- | --- |
| 免责块 | 34 | 33 | 96 | 均0% | 均100% | pending / null |
| 对照章节 | 112 | 110 | 327 | 均0% | 均100% | pending / null |

无候选单元：["A-junlong-001-08", "A-cpic-007-00", "A-cpic-009-00"]。它们未输出方向，不计作中性。计入4份39页，完整输入5份54页，sunshine未参与v5章节分母。每块/章节的原文、章节标题、声明坐标系与偏移在samples中；人工基准null。

当前v5原规则章节命中2/5、对照命中2/112；历史W12归档是0/5、0/112。本轮规则源未改，前后输出相同；首轮按历史零线记录未达；本次补充已改为现行等值基线验收，两栏数字均保留。草案v4仍3/5、12/112，所有12个对照命中都完整保留。
[docs/reports/evidence/W32/direction_20261113_r3/samples.json](evidence/W32/direction_20261113_r3/samples.json) — SHA256 `bfa72e997c13d68f8a98c036e3601706b03eea388b42e63ffe3a82fe75cfcc08`

[docs/reports/evidence/W32/direction_20261113_r3/manifest.json](evidence/W32/direction_20261113_r3/manifest.json) — SHA256 `0c6e6aa601bb46ff49c1d05936b41ae799c614db3d371905846e681da90822fb`

[docs/reports/evidence/W32/direction_20261113_r3/v5_before_after_baseline.json](evidence/W32/direction_20261113_r3/v5_before_after_baseline.json) — SHA256 `e61b632f803464cf87ea260b4fd104168d82db53fe773e50f8013e6b346fd3c0`

[docs/reports/evidence/W32/direction_20261113_r3/all_12_control_hits.json](evidence/W32/direction_20261113_r3/all_12_control_hits.json) — SHA256 `83ba5577ac48e3107f33de148a69bfc1831930f5a904d5788e97e4bbc222547e`

[docs/reports/evidence/W32/cache_replay/directions_pass1.json](evidence/W32/cache_replay/directions_pass1.json) — SHA256 `49be62b4b98b738eb1950fc9082354357f8e2bbef268d856b0a0a7fe31accd3f`

## 8. B组13条、C组3钉子的逐对结果

B保留原13条及clause_quote/risk_types/verdict/basis，RS-08继续不计。39候选对的三字段均不确定，准确率pending。C三条9候选对也全不确定；不能声称已经给出正确方向。每个候选ID、字段、证据、basis和原文来源均在逐对文件，不只有汇总。
[docs/reports/evidence/W32/final_validation/B_C_pair_results.md](evidence/W32/final_validation/B_C_pair_results.md) — SHA256 `f5e1b5c3bc1d66d5b8f80aa7797cf9d74cc8140b64a2bea6c7eebf770cf095ab`

[docs/reports/evidence/W32/final_validation/B_C_pair_results.json](evidence/W32/final_validation/B_C_pair_results.json) — SHA256 `35e2a75c6785a3824763525196a0dd42477e24633e73ece0ecfbbdf0da7e103d`

| C ID | 三字段（全部3候选一致） | 现行规则命中 | 原文依据 |
| --- | --- | --- | --- |
| C-01 | 不确定 / 不确定 / 不确定 | [] | 在本合同效力中止期间，我们不承担保险责任。 |
| C-02 | 不确定 / 不确定 / 不确定 | [] | 对保险条款中免除我们责任的条款，我们在订立合同时应当在投保单、保险单或者其他保险凭证上作出足以引起您注意的提示，并对该条款的内容以书面或者口头形式向您作出明确说明，未作提示或者明确说明的，该条款不成为合同的内容。 |
| C-03 | 不确定 / 不确定 / 不确定 | [] | 发生如下情况履约保证金将被不予退还：由于卖方原因，未全部或部分履行完合同义务的 |

C-01/02是原PDF声明文本坐标系的精确片段；C-03精确锚定W12报告引文，原始扫描坐标仍pending。三句现行规则0命中由当前evaluate_rules实跑证明。另一方面完整v2当前为A4/8、B1/5，recall_all=0.3846；不能把W12的历史0/13写成当前结果。
[docs/reports/evidence/W32/direction_20261113_r3/v2_before_after_baseline.json](evidence/W32/direction_20261113_r3/v2_before_after_baseline.json) — SHA256 `33638aef3ed309bdffea2a5c6de4fa11ecedea9baf146bed5d1fbc6f77e63290`

[docs/reports/evidence/W32/baseline_correction_20261113/strict_audit/checks.json](evidence/W32/baseline_correction_20261113/strict_audit/checks.json) — SHA256 `5790a4c7e0dde421d0f977ac5247497beb6812299e8bc6f306bca34ebe44ddd2`

## 9. D组、人工流程与空白抽检表

D=30条，来源分布{"v2": 10, "v3_exemption": 10, "v3_control": 10}；方向可判定率0%，准确率pending。来自既有公开文本的确定性选择，和A/B有来源重合，不称独立测试集；没有模型生成样本、没有新增问题条款标签。

抽检20行；下列三个CSV的human_*、agree_*、adjudicated_*全部留空。人工姓名/角色、独立意见、原文证据、分歧和仲裁理由均待真实人员填写，机器不代填。先双人独立锁定，再比对；有冲突由指定仲裁者填写最终值及理由。没有这些记录前，不计算准确率或人工一致率。
[docs/reports/evidence/W32/cache_replay/direction_spotcheck.csv](evidence/W32/cache_replay/direction_spotcheck.csv) — SHA256 `075223d93cf682354fc325fbff8421ae498789f2045e92181de1e224b4143679`

[docs/reports/evidence/W32/cache_replay/direction_rater1.csv](evidence/W32/cache_replay/direction_rater1.csv) — SHA256 `075223d93cf682354fc325fbff8421ae498789f2045e92181de1e224b4143679`

[docs/reports/evidence/W32/cache_replay/direction_rater2.csv](evidence/W32/cache_replay/direction_rater2.csv) — SHA256 `075223d93cf682354fc325fbff8421ae498789f2045e92181de1e224b4143679`

[docs/reports/W32_direction_README.md](W32_direction_README.md) — SHA256 `60d96f849c1118b2f5b7ee11f49eea63d01ee98ef36af56bdaadcb64f61c6afd`

## 10. 检索与回归门禁

| 组 | mode | coverage | hit@1/3/5/10 | recall@1/3/5/10（精确分数） | MRR | prod hit@3 | self | regressions | frozen退出码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gold | prior_law | 46/55 | 8/11/11/14 | 8/46；11/46；11/46；14/46 | 0.21141304347826087 | 11 | 6/6 | [] | 0 |

[docs/reports/evidence/W32/retrieval_gates/gold/checks.json](evidence/W32/retrieval_gates/gold/checks.json) — SHA256 `ba8901260e54a12717cc1e1eca88ba4e57ebefe1d419ceaa6586b7883e93d76b`

| 组 | mode | coverage | hit@1/3/5/10 | recall@1/3/5/10（精确分数） | MRR | prod hit@3 | self | regressions | frozen退出码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| independent | prior_law | 66/108 | 30/38/39/41 | 30/66；38/66；39/66；41/66 | 0.5200757575757576 | 38 | 6/6 | [] | 0 |

[docs/reports/evidence/W32/retrieval_gates/independent/checks.json](evidence/W32/retrieval_gates/independent/checks.json) — SHA256 `ce0879ffcfcca02afab1f028f506ab90c8c7604304dedfafde56b4c186501f35`

独立集frozen退出码关联同模式/同源码gold收据；独立108对另外核验冻结身份和自己的精确下限。55/108期望、缺失9/42均保留；未改阈值、top_k、as_of或默认lexical。

W32首轮最终回归（受测41ecded）：**1210 passed, 268 subtests passed in 428.01s (0:07:08)**，failed/errors/skipped/xfail/xpass均0。number_gate={"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2}。开工前为1180/268；本轮新增30项测试。
[docs/reports/evidence/W32/final_validation/checks.json](evidence/W32/final_validation/checks.json) — SHA256 `8c9c13fa0dc4bf5ff2a033773426064f750ec7c41f04cece1bcbb718bb89e67d`

[docs/reports/evidence/W32/final_validation/pytest.txt](evidence/W32/final_validation/pytest.txt) — SHA256 `04bd7924d52719b5f7c6158e3580f9f66bfd2b74a21c28bb9da210d2201f6409`

[docs/reports/evidence/W32/final_validation/numbers.json](evidence/W32/final_validation/numbers.json) — SHA256 `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912`

307份受测源码前后完全相同，240份保护文件和外部PDF/脚本原件前后相同；RULES、RISK_SCALE、evaluate_rules、TRIGGERS、extract_obligation_candidates段落摘要及192单元定位输出逐字段相等。旧账本原文件和目录文件集合均不变，没有创建第5槽或重置额度。
[docs/reports/evidence/W32/baseline_correction_20261113/strict_audit/checks.json](evidence/W32/baseline_correction_20261113/strict_audit/checks.json) — SHA256 `5790a4c7e0dde421d0f977ac5247497beb6812299e8bc6f306bca34ebe44ddd2`

[docs/reports/evidence/W32/final_validation/boundaries.json](evidence/W32/final_validation/boundaries.json) — SHA256 `063dc2f54e5239e1937fe4d939ec0c03988c7ab14236fd1388d5e0ee18cb7e7a`

## 11. 内存、方法与离线计数

| 阶段 | 峰值工作集B | 峰值提交B | 证据与SHA256 |
| --- | --- | --- | --- |
| 1/4候选试跑48单元 | 548126720 | 1303941120 | [docs/reports/evidence/W32/retrieval_pilot/checks.json](evidence/W32/retrieval_pilot/checks.json) — SHA256 `c4c155d536d21ac1174fd9a899f0d0abd986fc1fdf365e5578abc775c02d36b9` |
| 全量候选192单元 | 550965248 | 1307447296 | [docs/reports/evidence/W32/retrieved_pairs/checks.json](evidence/W32/retrieved_pairs/checks.json) — SHA256 `29a50aa464931193a13cf9ad682e9de08e7434be56196a4fc24c3d81f61e07c7` |
| 方向两遍回放 | 199385088 | 936812544 | [docs/reports/evidence/W32/cache_replay/checks.json](evidence/W32/cache_replay/checks.json) — SHA256 `c5efed6cc79b98ccb5304e109cabca00ccd2ae6a9e3a6be66ad14639710d86c5` |
| 故障协议 | 194170880 | 932118528 | [docs/reports/evidence/W32/faults/faults.json](evidence/W32/faults/faults.json) — SHA256 `17be0f14e2c09a0269ac7a79e082766132b1b264594f4cc395ef648df082df11` |
| gold检索 | 565039104 | 1321578496 | [docs/reports/evidence/W32/retrieval_gates/gold/checks.json](evidence/W32/retrieval_gates/gold/checks.json) — SHA256 `ba8901260e54a12717cc1e1eca88ba4e57ebefe1d419ceaa6586b7883e93d76b` |
| 独立集检索 | 565039104 | 1321578496 | [docs/reports/evidence/W32/retrieval_gates/independent/checks.json](evidence/W32/retrieval_gates/independent/checks.json) — SHA256 `ce0879ffcfcca02afab1f028f506ab90c8c7604304dedfafde56b4c186501f35` |
| 方向片1（64单元、请求batch1） | 194834432 | 932691968 | [docs/reports/evidence/W32/memory_slice_1/checks.json](evidence/W32/memory_slice_1/checks.json) — SHA256 `202dabd1f35310f85adff5eba957ab036af4bda5cce84bc696a69771b68b688a` |
| 方向片2（64单元、请求batch1） | 194420736 | 932159488 | [docs/reports/evidence/W32/memory_slice_2/checks.json](evidence/W32/memory_slice_2/checks.json) — SHA256 `723dcd119ce2dab5f150dece7e515fae90f0d1dc83047240f7bcb91da8357744` |
| 方向片3（64单元、请求batch1） | 194678784 | 932401152 | [docs/reports/evidence/W32/memory_slice_3/checks.json](evidence/W32/memory_slice_3/checks.json) — SHA256 `aa30db43bdee457f43346a40264e32c7dea6f575919dc0494284831308c8524b` |
| 真实产品服务 | 722505728 | 728121344 | [docs/reports/evidence/W32/product_20261113T122917-b2e9afac/server_memory.json](evidence/W32/product_20261113T122917-b2e9afac/server_memory.json) — SHA256 `b7962478fa8ef6936a715645410f997c8ba733d3ddbd01a13872443e575b488a` |
| 产品探针Python驱动 | 60624896 | 49848320 | [docs/reports/evidence/W32/product_20261113T122917-b2e9afac/checks.json](evidence/W32/product_20261113T122917-b2e9afac/checks.json) — SHA256 `e10ee7a54e8687b6175dc14ea96fcdfc266edff169eaaaa4df06161006ad7d10` |

方法均为Windows GetProcessMemoryInfo / process lifetime OS peak。三片方向工作进程分别独立启动测量，并非从同一生命周期估算片峰值；每次请求1个候选对，未批量发provider消息。没有重建原生/语义索引，沿用的prior_law评分块≤20000、向量batch64不变。只声明已测工作进程工作集低于十进制1.3GB，不冒称整机/Chrome全子进程合计。候选试跑、全量候选和检索门禁进程的提交峰值超过1.3GB，原样披露，不改用GiB美化。

评测external_requests=0、blocked_external_attempts=0；provider_response_calls=0。产品浏览器亦0外部请求，navigator_online=false，资源/主动标记0，方向面板21=21候选；旧审查完整JSON在方向读取前后SHA一致，另一身份404。方向面板使用保存的rule_result原始候选；原报告保留既有业务过滤，因此两处候选数不要求相同。产品探针是新显式SQLite夹具，不冒称再次MySQL验收。
[docs/reports/evidence/W32/product_20261113T122917-b2e9afac/checks.json](evidence/W32/product_20261113T122917-b2e9afac/checks.json) — SHA256 `e10ee7a54e8687b6175dc14ea96fcdfc266edff169eaaaa4df06161006ad7d10`

[docs/reports/evidence/W32/product_20261113T122917-b2e9afac/saved_review_invariance.json](evidence/W32/product_20261113T122917-b2e9afac/saved_review_invariance.json) — SHA256 `5f60ca7fecfe7841229c70ac14bf5293d8629ecb0a3ad4b9d355eb318b65d89a`

[docs/reports/evidence/W32/product_20261113T122917-b2e9afac/01-direction.png](evidence/W32/product_20261113T122917-b2e9afac/01-direction.png) — SHA256 `6de8561f888cb1aa97165bf9c0b8f2c3495270b91089bf11c678c711cfdbf9fa`

[docs/reports/evidence/W32/product_20261113T122917-b2e9afac/02-offline-direction.png](evidence/W32/product_20261113T122917-b2e9afac/02-offline-direction.png) — SHA256 `6728a41f98ccdd5a69465c7a751b9982c7558903b561cf5e07bae5d0fdbf94a8`

## 12. 未达、pending、任务书新增差异与下一步

**首轮门禁记录（保留历史）**：原任务书把11月6日归档v2 0/13及v3 0/5、0/112用作现行零线，首轮严格审计因此如实退出1。补充指令现已确认参照版本错误，授权以现行A4/8、B1/5和v3 2/5、对照2/112精确验收；更正后退出0。本轮未改任何规则、检索或排序实现，也没有隐藏2/112的现行对照误报。

**待验/目标未完成**：实际模型名、真实方向录制缓存、人工三字段基准、双人抽检与仲裁均pending（主人确认暂无）；不能证明C组三句的模型方向已判对，也不能计算方向准确率。当前561/561最终输出符合schema且无新增定性字段，只证明接口/绑定/回退，不证明模型有效性。没有自设事后准确率目标。

§0.3新增不一致：实际HEAD还多了W32指令提交1f71c906；v2/v5“现行零命中”把W12历史和W21/W24现行版本混用；题面对“我们不承担保险责任”的受益方向解释不能替代人工标注，direction严格相对obligor；C-03只有W12报告引文坐标已核，原扫描坐标待核。其余54/39页、34块/112章节、12个草案v4对照命中等分母已复核并分开报告。

基线版本关系已由本次补充指令确认。后续仍需提供新prompt的真实录制响应，或另行单独授权并使用独立账本录制，完成真实双人标注后评价方向。当前接口支持只读缓存导入，但不自动发调用。旧规则/检索/业务报告与预算保持，本轮不启动下一阶段、不push。
[docs/reports/evidence/W32/baseline_correction_20261113/strict_audit/checks.json](evidence/W32/baseline_correction_20261113/strict_audit/checks.json) — SHA256 `5790a4c7e0dde421d0f977ac5247497beb6812299e8bc6f306bca34ebe44ddd2`

[docs/reports/evidence/W32/executions.json](evidence/W32/executions.json) — SHA256 `f8b99dcb2de29d17db627fc0e6dcbdaeccc0657a6fa396375e14b6cef7212440`

[docs/reports/evidence/W32/start.json](evidence/W32/start.json) — SHA256 `44ca15a577a5be4e74d72000034487fca3aa8e9fa1882daaaece29aef7963ce8`


### §0.3 差异表追加：基线参照版本更正

| 原任务书 §0 / §4.4 | 新增确认的不一致 | 本次处理 |
| --- | --- | --- |
| 将v2 0/8＋0/5、v3 0/5、对照0/112作为“现行”基线 | 这些数来自2026-11-06的82ddbcd归档；规则已于11-09的W20/W21及11-10的W24合法改宽。现行v2为4/8＋1/5、recall 0.3846；v3为2/5，对照误报2/112 | 按主人本次补充授权，两栏并列保留；审计精确核对现行计数及分母，不改规则、不改样本、不降低检索或回归门槛 |
| 严格审计的基线判据 | 从“等于2026-11-06归档零线”改为“等于owner-approved现行口径” | 历史归档数字保留在baseline_comparison.archived_20261106；11-14将current_baseline_passed与historical_zero_reproduced拆开独立核验，方向效果仍pending |

| 指标 | 11-06归档（82ddbcd） | 现行（W21＋W24） |
| --- | --- | --- |
| v2 A / B / recall_all | 0/8；0/5；0.0 | 4/8；1/5；0.3846 |
| v3 / v5免责章节命中 | 0/5 | 2/5 |
| v3 / v5对照章节误报 | 0/112 | 2/112 |

11-13补充阶段曾沿用`historical_zero_lines_passed`表示现行基线，存在键名与语义不一致；该旧收据按日期保留。11-14收尾已取消这个复用键，改为`current_baseline_passed`与`historical_zero_reproduced`两个独立结果，后者同时要求归档零线计数正确且完整JSON与W12原件逐项相同。`baseline_comparison`持续保留归档和现行两栏。此前10个计数/分母反例及本次19项拆键检查均留证，不把基线通过当作方向效果验证。

首轮`final_validation/`与`delivery_manifest.json`继续记录41ecded及原交付版本；当前补充证据单列在`baseline_correction_20261113/`。首轮完整报告也已复制保留，防止混淆版本。

[docs/reports/evidence/W32/baseline_correction_20261113.md](evidence/W32/baseline_correction_20261113.md) — SHA256 `8fd1c28e4c3a320677af93091d79baf15bf270dbceab34fc2718ba821c7144be`

[docs/reports/evidence/W32/baseline_correction_20261113/recompute.json](evidence/W32/baseline_correction_20261113/recompute.json) — SHA256 `42ca0126ff7f7ddb9cb6e17d95d19f59609eb244a77c9c41cb212ce496ef5ba1`

[docs/reports/evidence/W32/baseline_correction_20261113/gate_contract_checks.json](evidence/W32/baseline_correction_20261113/gate_contract_checks.json) — SHA256 `4a076d04ad8c2ef7ca8266cf63cce4d189ce5dae4d3b28edbdecc655a632ad4f`

[docs/reports/evidence/W32/baseline_correction_20261113/Strict_audit.txt](evidence/W32/baseline_correction_20261113/Strict_audit.txt) — SHA256 `1495582c71f4e4d9e0d94f16fb09be3e2e1308591b3b25a56d2a0f723ce4a629`

[docs/reports/evidence/W32/baseline_correction_20261113/strict_audit/checks.json](evidence/W32/baseline_correction_20261113/strict_audit/checks.json) — SHA256 `5790a4c7e0dde421d0f977ac5247497beb6812299e8bc6f306bca34ebe44ddd2`

[docs/reports/evidence/W32/baseline_correction_20261113/Strict_audit_before.txt](evidence/W32/baseline_correction_20261113/Strict_audit_before.txt) — SHA256 `c31843188edccb3042bf87a3ef4126a6e3571b2df2cd517fe7d17a6943358080`

[docs/reports/evidence/W32/interface_audit_final/checks.json](evidence/W32/interface_audit_final/checks.json) — SHA256 `8022c54fa80cb18e2dab8c0e631a0896f114127ac66c10dadcf73ee7113b4609`

[docs/reports/evidence/W32/baseline_correction_20261113/W32_report_before.md](evidence/W32/baseline_correction_20261113/W32_report_before.md) — SHA256 `c4d4fd68a766b7b8c35ce6102f9bcc19b4e8603ba2831695ff42b01e1f8f55d0`

### 补充口径后的四行复跑结果

| 项目 | 本次实跑 |
| --- | --- |
| pytest | 1210 passed, 268 subtests passed in 318.55s (0:05:18)；failed/errors/skipped/xfail/xpass均0 |
| number_gate | total 43 / matches 41 / mismatches 0 / withdrawn 2 |
| gold（prior_law） | coverage 46/55；hit@1/3/5/10 8/11/11/14；recall 8/46；11/46；11/46；14/46；MRR 0.21141304347826087；production hit@3 11；self 6/6；regressions []；frozen exit 0 |
| independent（prior_law） | coverage 66/108；hit@1/3/5/10 30/38/39/41；recall 30/66；38/66；39/66；41/66；MRR 0.5200757575757576；production hit@3 38；self 6/6；regressions []；frozen exit 0 |

240份保护文件逐字节相同，保护索引、旧账本及W31证据目录的文件集合也完全相同；307份应用/脚本/测试源码中仅审计脚本按本补充要求修改，各次验证期间所有源码不变。除明确要求更新并已另存旧原文的Strict_audit.txt外，既有W32证据逐字节保留。四项验证的外部连接、DNS拒绝记录均0，provider调用0；实际模型、人工准确率与方向效果仍pending。截至11-13复跑时没有新增依赖、修改正式库或启动下一阶段，当时未提交、未push；本次收尾按11-14指令提交。

[docs/reports/evidence/W32/baseline_correction_20261113/validation_checks.json](evidence/W32/baseline_correction_20261113/validation_checks.json) — SHA256 `d0e981245b514ec3e9a0b2a6f36fba52ca9e6d6b7af0af2bcd4906d960fe9bec`

[docs/reports/evidence/W32/baseline_correction_20261113/boundaries.json](evidence/W32/baseline_correction_20261113/boundaries.json) — SHA256 `a93bb6b8d6a768c7f0f07c033ef43efc52ff638fd49055540ec56ee2d70702da`

[docs/reports/evidence/W32/baseline_correction_20261113/Full_pytest.txt](evidence/W32/baseline_correction_20261113/Full_pytest.txt) — SHA256 `ccf07bb22f2bb9c2516aa86daee7d89e6e1e1381ee5a120cf90c01c233826b84`

[docs/reports/evidence/W32/baseline_correction_20261113/Numbers.txt](evidence/W32/baseline_correction_20261113/Numbers.txt) — SHA256 `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912`

[docs/reports/evidence/W32/baseline_correction_20261113/retrieval_gates/gold/checks.json](evidence/W32/baseline_correction_20261113/retrieval_gates/gold/checks.json) — SHA256 `f30b3f8f43ace3ea2c89530307a7e301f495a7ab7a799fd4b64fff2500551d12`

[docs/reports/evidence/W32/baseline_correction_20261113/retrieval_gates/independent/checks.json](evidence/W32/baseline_correction_20261113/retrieval_gates/independent/checks.json) — SHA256 `57d7b65ed6c5f297e01fa0176ab49ba3678da6d55e53d65e485a79bf4574df7c`


### 2026-11-14 收尾：拆键、独立复现及提交

新增目录`baseline_correction_20261113/closure_20261114/strict_audit/`，不是覆盖旧审计。现行口径精确核对4/8、1/5、0.3846及2/5、34块、2/112；历史口径独立核对0/8、0/5、0.0及0/5、34块、0/112，并比较两份完整JSON。19项检查包括“仅现行漂移”和“仅归档元数据/文档改变”，确认两个键不会互相代替。

240份保护文件的逐件前后摘要完整存放在同目录`protected_files.json`，`checks.json`给出该证明文件的路径与SHA256；只是避免在主收据重复展开清单，核验范围和数字未变。561项schema仍全部核验；actual_model=null、human_reviewed=0、model_direction_correctness=pending，模型效果未验证。旧账本、正式库、样本、标注及排序保持不变，无外联或真实模型调用。

本次与11-13未提交成果一并提交，提交号以交付回复及Git日志为准，避免报告自引用自己的提交号；提交后停手，不push、不开始W33。

[docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/strict_audit/checks.json](evidence/W32/baseline_correction_20261113/closure_20261114/strict_audit/checks.json) — SHA256 `896fd0588c826e5a0e58577a4087c404f18923a0ee95d37e0ee054d158c78c17`

[docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/strict_audit/protected_files.json](evidence/W32/baseline_correction_20261113/closure_20261114/strict_audit/protected_files.json) — SHA256 `3e1378cc507ea1c6f4dbae71959efd56ba86226bd05dc3a7df9dc1ef045ef931`

[docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/Strict_audit_before.txt](evidence/W32/baseline_correction_20261113/closure_20261114/Strict_audit_before.txt) — SHA256 `1495582c71f4e4d9e0d94f16fb09be3e2e1308591b3b25a56d2a0f723ce4a629`

[docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/Strict_audit_after.txt](evidence/W32/baseline_correction_20261113/closure_20261114/Strict_audit_after.txt) — SHA256 `90404218fe6c5682b45773b54da5ad5b5baeaf7287181217b88ff7d55b247dbc`

[docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/key_split_cases.json](evidence/W32/baseline_correction_20261113/closure_20261114/key_split_cases.json) — SHA256 `98a335ffbaaa08e678820c7fe5ce87d647c4d2b4288ee280d9da9b4ab4a9bcb7`

[docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/audit_command.json](evidence/W32/baseline_correction_20261113/closure_20261114/audit_command.json) — SHA256 `c8dd06add814c8e71a84847c9e6977ff51bd81ebf602af67f08bd8284149c271`
