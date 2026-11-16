"""Freeze the task-nominated rule map from inspected public statute text only."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent
CIVIL = '中华人民共和国民法典'
INSURANCE = '中华人民共和国保险法'
INTERPRETATION = '最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二）'
CONSUMER = '侵害消费者权益行为处罚办法'

RULE_STATUTES = [
    ('R-ABSOLUTE-EXEMPTION',[
        (INSURANCE,'第十七条','保险合同采用保险人提供的格式条款时，核对提示与明确说明事项，适用性须人工确认。'),
        (CIVIL,'第四百九十六条','先核对是否属于格式条款，再核对提示说明事项及完整原文，适用性须人工确认。'),
        (CIVIL,'第五百零六条','结合完整原文核对免责范围是否涉及人身损害及故意、重大过失情形，适用性须人工确认。'),
        (INTERPRETATION,'第九条','保险合同场景下，核对责任免除、免赔额、免赔率及比例赔付条款的范围。'),
        (INTERPRETATION,'第十条','保险合同引用法律或行政法规禁止性规定作为免责事由时，核对提示说明相关条件。'),
        (INTERPRETATION,'第十一条','保险合同场景下，核对提示形式、说明内容及订立时的相关事实。'),
        (INTERPRETATION,'第十三条','保险合同场景下，核对明确说明事项的举证材料及相反证据。'),
        (CONSUMER,'第十二条','经营者向消费者提供商品或服务时，核对格式条款、通知或声明的具体内容及适用范围。'),
        (CONSUMER,'第十五条','消费者交易场景下，结合完整原文核对相关管理规定及适用前提，交人工确认。')]),
    ('R-UNILATERAL-DISCRETION',[
        (CIVIL,'第四百九十六条','先核对是否属于格式条款，再核对与相对方有重大利害关系的内容及提示说明事项。'),
        (CIVIL,'第五百零六条','仅在单方权利条款还涉及免责范围时，结合完整原文核对相关情形，交人工确认。'),
        (CIVIL,'第五百四十三条','核对合同变更是否具有协商一致的事实及约定。'),
        (CIVIL,'第五百六十三条','核对解除合同的具体条件、合同性质及相关通知事实，交人工确认。')]),
    ('R-DAILY-PENALTY',[(CIVIL,'第五百八十五条','结合完整原文核对违约金约定、损失及调整条件；工程日比例阈值不是法律上限。')]),
    ('R-OLD-CONTRACT-LAW',[(CIVIL,'第一千二百六十条','完整原文载有施行日期与旧法废止安排；需结合合同订立、履行时间及适用依据人工核对。')]),
    ('R-TEMPLATE-BLANK',[(CIVIL,'第四百九十六条','仅作为格式条款核对入口；空白项须由当事人核实补全，不将工程提示等同法律结论。')]),
]


def main():
    if (BASE/'map_freeze.json').exists():
        raise ValueError('map already frozen; do not tune it from evaluation answers')
    forbidden = []
    def audit(event,args):
        if event=='open' and isinstance(args[0],(str,bytes,Path)):
            name = str(args[0]).replace('\\','/')
            if any(part in name for part in ('w12_risk_clause_bench','/gold.json','/independent_20261112/','/CCL-DRR/')):
                forbidden.append(name)
                raise RuntimeError('mapping builder must not read evaluation inputs')
    sys.addaudithook(audit)
    text_source = gate.json_file(BASE/'statute_texts.json')
    aliases,_ = gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    laws = ROOT/text_source['source']
    normalized,_,_,corpus = gate.load_corpus(laws,aliases,[])
    texts = {gate.legal_key(row['requested_law_title'],row['requested_article_number'],aliases):row
             for row in text_source['records']}
    entries,sources = [],[]
    for rule_id,statutes in RULE_STATUTES:
        values = []
        for title,number,note in statutes:
            key = gate.legal_key(title,number,aliases)
            row = texts[key]
            if row['article_head'] not in row['text'] or any(word in note for word in ('违法','无效','应承担','风险等级','不予支持')):
                raise ValueError('source quotation or neutral note failed validation')
            present = key in normalized
            values.append({'law_title':row['law_title'],'article_number':row['article_number'],
                'law_ref_raw':'《'+row['law_title']+'》'+row['article_number'],
                'article_head':row['article_head'],'in_corpus':present,'corpus_key':key if present else None,
                'basis_kind':'statute_text','note':note})
            sources.append({'rule_id':rule_id,'corpus_key':key,'record_id':row['record_id'],
                'corpus_path':text_source['source'],'line':row['line'],'body_sha256':row['body_sha256'],
                'head_offset':row['head_offset'],'source':row['source']})
        entries.append({'rule_id':rule_id,'statutes':values})
    output = BASE/'rule_basis_map.json'
    gate.atomic_json(output,{'version':1,'as_of':gate.AS_OF,'entries':entries})
    gate.atomic_json(BASE/'rule_basis_sources.json',{'records':sources,'selection_origin':'W36 §2.2 and public statute text',
        'laws_sha256':gate.digest(laws),'alias_sha256':gate.digest(gate.EVIDENCE/'alias_map.json'),
        'evaluation_input_reads':len(forbidden),'external_requests':0,'provider_response_calls':0})
    result = {'map_sha256':gate.digest(output),'source_reader_sha256':gate.digest(BASE/'collect_statutes.py'),
        'builder_sha256':gate.digest(Path(__file__)),'rule_count':len(entries),'statute_entries':len(sources),
        'unique_legal_keys':len({(key[0],tuple(key[1])) for key in texts}),
        'all_in_corpus':all(item['in_corpus'] for entry in entries for item in entry['statutes']),
        'corpus':corpus,'evaluation_input_reads':len(forbidden),'expected_answers_used_for_selection':False,
        'quote_policy':'article_head is a verbatim public source quote; only explanatory notes are checked for generated conclusions',
        'missing_deprecated_law_entries_retained':False,'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(BASE/'map_freeze.json',result)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
