# W2 中文完整商务合同采集复核

来源为北京市市场监督管理局公开合同示范文本目录：<https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/>。以目录实际链接进入农资农业、生产经营、建筑工程、京津冀及食品安全分类，读取网站脚本明确给出的 `index_1.html` / `index_2.html` 分页，不使用被限制的首都之窗列表接口。

实际目录 `data/raw/chinese_contracts/beijing-market-contracts/`：295 个文件，99 份原始详情 HTML、58 份原始 DOC/DOCX 附件、59 份单条来源记录及 59 份正文 TXT。最终归一化 **57 份完整商务模板**：采购14、销售7、劳务9、租赁3、其他24。只从无正文图片的 `.view` 原文提取文本，正文标签、边界空白之外不改写；不将下载的 DOC 附件冒称已解析的正文。完整机器逐字及 SHA256 核验见 `chinese_acquisition_audit.json`。

原始59份中，人工全文发现京津冀电子产品维修合同明确适用生活消费电子产品，排除1份；“房屋建筑安全评估”与“鉴定”页正文是同一 BF-2011-0210，保守只计题名与正文相符的鉴定1份。两个原始记录均保留，未删除。其余失败、正文图像、仅附件链接等42个详情页在来源 `_missing.md` 中逐页记录。先前因门禁缺少买方/卖方、保管人/寄存人等真实称谓而误拒的记录，经读取原文修正称谓识别后重验，不放松全文、条款、签署和无图门禁。

许可声明：<https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html>。本地研究限定在资料性公共免费信息、合理善意的非商业用途，保留“来源：北京市市场监督管理局网站”与原制定机关；不曲解原意、不商业化、不构建网站全部或局部镜像。`BeijingSAMR-NC-Attribution` 是条件标签，不是 MIT / CC0 / 标准开放数据许可，不能据此宣称一般商业再分发权。原声明 HTML 已保存，单份记录含许可 URL、用途说明、原 URL 及实际下载 UTC。公开模板不代表已签署真实交易，模板空白不填造。

robots.txt 实际是 HTTP404 HTML，保留原响应并在 `evidence/robots-status.json` 明确说明“没有已发布的 robots 规则”，未将 HTML 冒称规则文件。请求日志171次：168次200、1次robots404、2次连接重置。两个连接错误各只重试1次后成功；未出现权限绕过或三次连续失败。相邻记录时间间隔最短2.085162秒。每次URL/UTC/HTTP状态或错误/SHA256/本地路径均在 `logs/requests.jsonl`。

## 五类人工全文抽样

|类型|实际样本|正文字符数|核验结果|
|---|---|---:|---|
|采购|北京市蜂产品收购合同，t20191129_742764|1671|有收购方/供货方、货物质量和交货、结算、违约、争议解决及双方签章；农业生产收购业务，11条及原表格文字均保留。|
|销售|北京市食品买卖合同，t20191129_724119|825|有出卖人/买受人，经营证照、货物、食品验收、结算、召回、争议及12条后的双方签章，属于食品经营供应链交易。|
|劳务|北京市餐厨废弃油脂收集运输服务合同，t20191129_724196|3287|适用餐饮企业/单位与有资质收运企业，服务、双方义务、违约、变更解除、期间、争议及12条后签章齐全。不是个人生活消费合同。|
|租赁|北京市租赁合同，t20191129_748485|852|通用经营租赁模板，标的、租期、租金、交付、维修、转租、返还、违约与争议及13条后双方盖章区域齐全。|
|其他|北京市保管合同，t20191129_747448|1591|保管人/寄存人、标的、费用、期限、保管责任、争议及16条后签署齐全。官方HTML重复展示部分表单条款，保持来源原貌且只计一份；这是来源质量限制。|

每份模板仍可能引用旧法或旧标准，属于数据原貌，不构成现行有效性结论。无图、长度、条款及签署等门禁只证明来源全文可读取，不等于法律适用正确。分类为来源题名和业务上下文人工归类；采购包含明确收购、定购及商超进货，销售只采用买卖/供货业务，未为了类别数量改变合同原文。

## 真实执行命令及产物

```powershell
.\.venv\Scripts\python.exe -B .runtime\w2_market_collect.py
.\.venv\Scripts\python.exe -B scripts\acquire_chinese_contracts.py --dataset beijing-market-contracts --candidates .runtime\w2-government-source-discovery\market_repair_candidates.json
.\.venv\Scripts\python.exe -B scripts\acquire_chinese_contracts.py --dataset beijing-market-contracts --candidates .runtime\w2-government-source-discovery\market_food_candidates.json
.\.venv\Scripts\python.exe -B scripts\acquire_chinese_contracts.py --dataset beijing-market-contracts --finalize
```

最终命令 stdout（退出码0）：

```json
{"count":57,"types":{"劳务":9,"其他":24,"销售":7,"采购":14,"租赁":3},"records_path":"D:\\ZM\\基于多Agent协作的合同合规审查系统\\data\\raw\\chinese_contracts\\beijing-market-contracts\\normalized_contracts.jsonl"}
```

完整请求、接受、拒收记录保留于来源日志；真实 `Get-ChildItem -Recurse -File` 输出保留在 `chinese_download_dir.txt`（退出码0）。两个连接重置的完整异常已保存在 audit JSON 与原请求日志，并非省略失败后声称全部一次成功。已有 raw 未覆盖、未删除；新增 raw 用独占创建，日志只追加。主来源台账与多源预处理由主代理统一完成。
