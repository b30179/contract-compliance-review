# W2 中文完整合同候选来源与许可核验

复核日期：2026-10-21（Asia/Shanghai）。本文件是发现阶段证据快照，机器可读结果见 [dataset_candidates.json](dataset_candidates.json)。这里只写研究证据；未写原始合同、未改代码/测试、未调用LLM、未使用用户密钥。公开原文抽查在内存/网页中进行，不能将本报告当作已采集清单。

## 首都之窗许可：已更正旧判读

独立读取[官网声明](https://www.beijing.gov.cn/shouye/zdxx/202512/t20251226_4365275.html)，页面当前标示 **2026-10-15 11:12**。第二部分针对资料性公共免费信息用途的合理、善意转载/引用给出条件：署名网站、保持原意；对转载的第三方信息，保留官网已标明的具体来源。本节没有要求此类使用另行申请授权。第一部分对商业/营利用途另要求事前书面同意，第二部分还禁止镜像、误导和篡改。

据此，本次**非商业毕业项目**可按条件开展资料性使用：逐份记录官方详情URL、原标来源、声明URL和抓取日期，保留原始文件不改写；不作整站镜像、商业使用或官方背书。该判断不是CC0、MIT等标准开放许可，也不证明模板引用的法律在审查当日仍然有效。

**纠正对象：** [.runtime/w2-government-source-discovery/discovery.md](../../../../.runtime/w2-government-source-discovery/discovery.md) 原先记载北京第三方内容需另行授权，因此不入库。这是旧判读；以本次对当前声明第二部分的复核为准。旧发现可作为研究历史保留，不得据其否定当前附条件许可。

[官方合同栏目](https://www.beijing.gov.cn/fwcj/htsfwb/index.html)明确为北京市市场监督管理局合作共建，本次直接读取显示 **158** 项。搜索缓存曾出现163，不能将缓存或栏目总数当作合格正文数。生活消费、指南、附件、重复版本和未确认完整正文均应逐项排除。

栏目已有企业经营、商品销售、场地/设备租赁、运输、建筑等范围；销售、租赁、保管/委托、货运静态详情线索已交政府采集代理。**本审计尚不独立宣称五类齐全或≥50份达标**，采购、商务劳务及各类别总量由逐份全文审核确认；政府代理负责统一节流采集，本代理不抢采raw。

## 市场监管局主站：独立正向许可与静态目录

追加复核：2026-10-21。[该局自己的法律声明](https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html)（页面日期2020-03-24）由主页[footer.js](https://scjgj.beijing.gov.cn/images/footer.js)的“法律声明”链接发现，没有自动沿用首都之窗条款。二（二）规定网站内容著作权通常为该局，明示他人的除外；二（三）对该局著作权内容一般允许新闻性/资料性公共免费信息目的的善意合理署名转载、引用。应署名该局网站、保持原意；已标他人著作权的保留原信息，该局要求停止转载时应配合删除/断链。商业需书面许可，四禁止全部/局部镜像，外部链接仍按外站条件判断。

这为本项目非商业毕业研究提供独立正向依据：逐份保留官方来源、制定机关、声明、日期和原件，检查专门限制，不复制部署政府网站。不是CC0/MIT，也不把模板的旧法引用当当日有效法条。

[静态合同目录](https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/)可读普通分页，分农资农业、生产经营、建筑工程、食品安全、京津冀等。已直接打开确认：[墙体材料采购](https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/scjyl/202606/t20260626_4731972.html)是正式发布并提供附件（本审计未读附件全文）；[直播带货平台服务](https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/scjyl/202506/t20250630_4134099.html)是平台经营者与直播间运营者的商业服务；[商业办公租赁](https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/scjyl/202206/t20220614_2739954.html)明确商业/办公用途及官方联合制定。买卖、保管/委托等另见目录。

因此静态目录有五类方向且可作为优先官方主源，实际合格数量仍由政府代理逐份全文、去重与分类核验；不拿目录数量冒充正文数量。本代理不下载附件、不写raw。

## GitHub / 开放学术来源

| 来源与许可 | 实际规模和全文证据 | 本轮结论 |
|---|---|---|
| [hjfl888/legal-docs-cn](https://github.com/hjfl888/legal-docs-cn)，[MIT](https://github.com/hjfl888/legal-docs-cn/blob/master/LICENSE) | 共66个仓库文件；商事目录11个文件中7个具名合同候选，其余含通知、律师函等。[买卖](https://raw.githubusercontent.com/hjfl888/legal-docs-cn/master/chapters/templates/contract-commercial/sales-contract.md)1725字符、[法律咨询服务](https://raw.githubusercontent.com/hjfl888/legal-docs-cn/master/chapters/templates/contract-commercial/legal-consulting-service-contract.md)2067字符已全文抽查，均有条款和签章；销售、服务、其他，无明确采购/租赁覆盖。 | 可作少量模板补充。README明确模板库允许使用修改商用，根MIT覆盖文档；保留版权。60+法律文书不是60份合同。 |
| [Likenttt/contract-templates](https://github.com/Likenttt/contract-templates)，[MIT](https://github.com/Likenttt/contract-templates/blob/main/LICENSE) | 仅README、LICENSE和一份委托持股协议.doc；18432字节OLE文档，内存中读到八部分及签章；仅其他类。 | 文档型仓库通常根许可覆盖其模板，无须每文件另写许可。可作1份补充，仍需规范解析旧Word格式。 |
| [Jatt9520/legal-contract-drafter](https://github.com/Jatt9520/legal-contract-drafter)，[MIT](https://github.com/Jatt9520/legal-contract-drafter/blob/master/LICENSE) | 15个具名HTML/Jinja模板；通用_generic骨架不计。[买卖](https://raw.githubusercontent.com/Jatt9520/legal-contract-drafter/master/contract_templates/sale.html)4093字符与[租赁](https://raw.githubusercontent.com/Jatt9520/legal-contract-drafter/master/contract_templates/rental.html)3986字符已读完整条款和签章。 | 根MIT按通常范围覆盖提交的静态模板材料，未见目录排除；修正初报过于保守的许可判断。只考虑静态模板，不调用AI功能、不填造主体扩增。静态模板创作过程未披露；有AI模式本身不证明其静态模板为LLM合成。 |
| [环境部公共工程及采购契约](https://data.gov.tw/dataset/35381)，[OGDL-Taiwan-1.0](https://data.gov.tw/license) | 官方数据目录列劳务、财物、资讯与工程服务采购；CSV/JSON/XML为文件目录元数据，不能算已核验合同全文，独立条数未确认。 | 数据许可明确，但属台湾法域，不补大陆主任务。下载接口带API key，已停止跟进，不保留其带key URL。 |
| [成功大学校外赁居资料](https://data.ncku.edu.tw/dataset/4d4f571d026a9cba28bf3d257e6a5dd7)，[OGDL-Taiwan-1.0](https://data.gov.tw/license) | 三项资源只有[106-3.pdf](https://data.ncku.edu.tw/storage/f/2018-01-15T02%3A11%3A24.062Z/106-3.pdf)是一份完整租赁范本；10页、22条、签章与现况附件已读。其他资源是规范和查询表。 | 许可及全文清楚，但台湾法域、2016年修订；只可隔离对照，不能把3项资源当3份合同。 |

以上合同均是空白模板，应标记 `template`，没有已签署真实交易事实。服务合同与劳动雇佣合同应分别判类，不能只因labor文件名就记成商务劳务。

## 明确排除及未选用

- [ZhiFa-Bench](https://huggingface.co/datasets/baibaidelaobai/ZhiFa-Bench)：120份样本虽有CC-BY-NC-4.0许可，但README明确LLM生成、随机填当事人与风险注入，排除合成数据。
- [tw-contract-review-chat](https://huggingface.co/datasets/lianghsun/tw-contract-review-chat/blob/main/README.md)：528条是模型生成问答，不是完整合同。
- [law-bench](https://github.com/FindDataTechnology/law-bench)：种子条款和槽位/LLM生成路线；不能用拼装合同充数。
- 现有CCL-DRR：本项目已确认其为上游生成条款，既非原完整合同，也不拼接冒充原件。
- [CAIL](https://github.com/thunlp/CAIL)：司法/裁判材料不属于完整商务合同。
- [DataInfra模板填充Skill](https://github.com/ttttccxxui/DataInfra-Agentic-Contract-Filler-Skill)：包含4份官方数据合同DOCX，代码仓库的MIT不能替代第三方上游原文条件；如选用，应回国家数据局原发布页核验。
- [住宅租赁Typst模板](https://github.com/xialugui/community-urban-housing-lease-contract)：只有一份基于官方范本的模板，保留上游条件，暂不作为主源。
- [help-pros/template](https://github.com/help-pros/template)：检查时未发现许可证，不因公开可读就视为允许再分发。
- [AidData China contracts](https://china-contracts.aiddata.org/)：海外贷款方向不等于中文五类商务合同，中文覆盖和许可未经本轮确认，不计入数量。

## 执行边界与交接

GitHub未认证API出现一次限流403后停止该接口，未进行同操作连失败三次的重试。公开库研究未发现单独满足≥50份及五类齐全的已核实主库，不降低合成/片段/法域标准凑数。优先交由政府代理逐份核验首都之窗商务模板，版权条件、分类、去重和正文数量以最终采集台账为准。

本次仅写本md、同名json和项目.runtime内的少量URL研究线索及旧判读更正。原始数据、密钥、系统环境均未修改。
