"""Conservative recovery of real OCR boxes missing from parsing blocks."""
from __future__ import annotations
import math,re


def normalized(text):return re.sub(r'\s+','',text)


def bounds(value):
    if hasattr(value,'tolist'):value=value.tolist()
    if not isinstance(value,(list,tuple)):return None
    try:
        if len(value)==4 and all(isinstance(v,(int,float)) for v in value):box=list(map(float,value))
        else:
            points=[(float(p[0]),float(p[1])) for p in value]
            box=[min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)]
        if not all(math.isfinite(v) for v in box) or box[0]>=box[2] or box[1]>=box[3]:return None
        return box
    except (TypeError,ValueError,IndexError):return None


def intersection(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def contains_center(container,box):
    x,y=(box[0]+box[2])/2,(box[1]+box[3])/2
    return container[0]-2<=x<=container[2]+2 and container[1]-2<=y<=container[3]+2


def overlap4(a,b):
    return bool({a[i:i+4] for i in range(len(a)-3)} & {b[i:i+4] for i in range(len(b)-3)})


def backfill_parts(blocks,parts,overall):
    audit={'status':'unavailable','accepted':[],'decisions':[],'unresolved_count':0}
    def unavailable(reason):
        audit['reason']=reason
        return [p for p in parts if p.strip()],audit,['全页OCR查漏未执行（'+reason+'），现有布局文字不能保证完整，须人工补核。']
    if not isinstance(overall,dict):return unavailable('overall_ocr_res缺失')
    texts=overall.get('rec_texts');scores=overall.get('rec_scores')
    polygons=overall.get('rec_polys');rectangles=overall.get('rec_boxes')
    if texts is None or scores is None:return unavailable('全页OCR文字或置信度缺失')
    if polygons is None:polygons=rectangles
    if polygons is None or len(texts)!=len(scores) or len(texts)!=len(polygons):return unavailable('全页OCR数组长度或坐标不完整')
    boxes=[bounds(getattr(block,'bbox',None)) for block in blocks]
    if not blocks or any(box is None for box in boxes):return unavailable('布局块或其几何位置不完整')
    if not len(texts):return unavailable('全页OCR未返回候选文字')
    existing=normalized('\n'.join(parts));accepted=[]
    for index,raw in enumerate(texts):
        if not isinstance(raw,str):return unavailable('全页OCR文字类型无效')
        text=normalized(raw);box=bounds(polygons[index])
        try:score=float(scores[index])
        except (ValueError,TypeError):score=float('nan')
        reason=None
        if not text:reason='empty'
        elif not any(char.isalnum() for char in text):reason='punctuation_only_noise'
        elif box is None or not math.isfinite(score) or not 0<=score<=1:reason='invalid_geometry_or_score'
        elif any(block.label=='table' and (contains_center(b,box) or intersection(b,box)>0) for block,b in zip(blocks,boxes)):reason='inside_table'
        elif any(contains_center(b,box) for b in boxes):reason='covered_geometry'
        elif score<.8:reason='low_confidence'
        else:
            nearby=''.join(normalized(parts[i]) for i,b in enumerate(boxes) if intersection(b,box)>0)
            if overlap4(text,nearby):reason='covered_characters_same_region'
            elif len(text)>=4 and text in existing:reason='already_present_exact_fragment'
            elif any(contains_center(a['bbox'],box) or (intersection(a['bbox'],box)>0 and overlap4(text,normalized(a['text']))) or text==normalized(a['text']) for a in accepted):reason='duplicate_candidate'
        if reason:
            audit['decisions'].append({'index':index,'reason':reason})
            if reason in ('invalid_geometry_or_score','low_confidence'):audit['unresolved_count']+=1
            continue
        y0,y1=box[1],box[3]
        positions=[i for i in range(len(blocks)+1) if (i==0 or boxes[i-1][3]<=y0+2) and (i==len(blocks) or boxes[i][1]>=y1-2)]
        if positions:position=positions[0];placement='between_adjacent_blocks'
        else:
            following=[(i,b[1]) for i,b in enumerate(boxes) if b[1]>=y1-2]
            position=min(following,key=lambda v:v[1])[0] if following else len(blocks);placement='nearest_following_block_original_order_retained'
        accepted.append({'index':index,'text':raw,'bbox':box,'score':score,'insert_before_block':position,'placement':placement})
        audit['decisions'].append({'index':index,'reason':'accepted'})
    merged=[]
    for position in range(len(parts)+1):
        merged.extend(item['text'] for item in sorted(accepted,key=lambda v:(v['bbox'][1],v['bbox'][0],v['index'])) if item['insert_before_block']==position)
        if position<len(parts) and parts[position].strip():merged.append(parts[position])
    audit.update(status='partial' if audit['unresolved_count'] else 'complete',accepted=accepted,candidate_count=len(texts))
    warnings=[]
    if audit['unresolved_count']:warnings.append('全页OCR仍有'+str(audit['unresolved_count'])+'个不确定文字框未回填，须人工核对。')
    return merged,audit,warnings
