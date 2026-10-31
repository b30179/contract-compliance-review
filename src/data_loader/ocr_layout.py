"""Conservative recovery of real OCR boxes missing from parsing blocks."""
from __future__ import annotations
import difflib,math,re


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


def _norm(text):return re.sub(r'\s+','',text or '')


def _center(box):return ((box[0]+box[2])/2,(box[1]+box[3])/2)


def _horizontal_overlap(a,b):
    return max(0.0,min(a[2],b[2])-max(a[0],b[0]))


def page_extent(boxes):
    """用内容范围近似页面尺寸，让区域判定与分辨率无关。"""
    usable=[b for b in boxes if b]
    if not usable:return (1.0,1.0)
    width=max(b[2] for b in usable)-min(b[0] for b in usable)
    height=max(b[3] for b in usable)-min(b[1] for b in usable)
    return (max(width,1.0),max(height,1.0))


def same_region(a,b,extent):
    """两个文字框是否落在页面的同一片区域。

    噪声会把版面切碎，同一段文字的检测框会漂到附近；真正该保留的重复（同一页里
    出卖人、买受人各写一次）则落在不同区域。判定用相对容差，不写死像素：
    纵向取「页面高度的 2%」与「文字块自身高度的 1.5 倍」里更宽的一个，
    横向取「页面宽度的 15%」与「文字块自身宽度的 0.6 倍」里更宽的一个。
    """
    width,height=extent
    ax,ay=_center(a);bx,by=_center(b)
    height_span=max(a[3]-a[1],b[3]-b[1],1.0)
    width_span=max(a[2]-a[0],b[2]-b[0],1.0)
    if abs(ay-by)>max(0.02*height,1.5*height_span):return False
    if abs(ax-bx)<=max(0.15*width,0.6*width_span):return True
    narrow=min(a[2]-a[0],b[2]-b[0])
    if narrow<=0:return False
    return _horizontal_overlap(a,b)>=0.3*narrow


def text_contained(first,second):
    """一段文字是否已经被另一段文字覆盖（归一后互为子串）。"""
    head=_norm(first);tail=_norm(second)
    if len(head)<4 or len(tail)<4:return False
    return head in tail or tail in head


def text_similarity(first,second):
    """宽松相似度，用于给回填内容找锚点。"""
    head=_norm(first);tail=_norm(second)
    if min(len(head),len(tail))<4:return 0.0
    return difflib.SequenceMatcher(None,head,tail).ratio()


def region_key(box,extent):
    """抗漂移的区域标识：同一个区域里的框会落在同一格子里。"""
    width,height=extent
    x,y=_center(box)
    return (int(y//max(0.02*height,1.0)),int(x//max(0.15*width,1.0)))


def _duplicate_text(parts,boxes,box,text,accepted,extent):
    """同一段文字在同一区域内被重复注入才算重复；不同区域的合法重复必须保留。"""
    for index,part in enumerate(parts):
        if index>=len(boxes) or boxes[index] is None:continue
        if text_contained(text,part) and same_region(box,boxes[index],extent):return True
    for item in accepted:
        if text_contained(text,item['text']) and same_region(box,item['bbox'],extent):return True
    return False


def _text_anchor(parts,boxes,text):
    """给回填内容找语义锚点：与某块文字相近就插到那块后面，比纯几何抗倾斜与缩放。

    只认"同一类内容"：长度差太多的两块（短块是长块的片段）不算锚点，
    否则「买受人：」这种表头字段会把「买受人违约责任：」从签署区拽到页面顶部。
    """
    best=None
    head=_norm(text)
    for index,part in enumerate(parts):
        if index>=len(boxes) or boxes[index] is None:continue
        if text_contained(text,part):continue
        ratio=text_similarity(text,part)
        if ratio<0.5:continue
        tail=_norm(part)
        if min(len(head),len(tail))/max(len(head),len(tail),1)<0.6:continue
        if best is None or ratio>best[0]:best=(ratio,index)
    if best is None:return None
    return best[1]+1


def _consistency(merged,parts,boxes,accepted,decisions,extent):
    """全文一致性检查：标题既不能缺，也不能在同一区域里出现两次。"""
    body=_norm(''.join(merged))
    found=[]
    for decision in decisions:
        text=_norm(decision.get('text',''))
        if decision.get('reason')!='covered_geometry' or len(text)<4:continue
        if text not in body:found.append({'type':'missing_heading','index':decision['index'],'text':decision.get('text','')})
    for item in accepted:
        text=_norm(item['text'])
        if len(text)<4 or body.count(text)<2:continue
        duplicated=False
        for index in range(min(len(parts),len(boxes))):
            if boxes[index] is None:continue
            if text_contained(item['text'],parts[index]) and same_region(item['bbox'],boxes[index],extent):duplicated=True;break
        if duplicated:found.append({'type':'duplicate_heading','index':item['index'],'text':item['text']})
    return found


def backfill_parts(blocks,parts,overall):
    audit={'status':'unavailable','accepted':[],'decisions':[],'unresolved_count':0,'consistency':[]}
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
    candidate_boxes=[bounds(polygons[index]) for index in range(len(texts))]
    extent=page_extent([b for b in boxes+candidate_boxes if b])
    accepted=[]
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
            elif _duplicate_text(parts,boxes,box,text,accepted,extent):reason='duplicate_text_same_region'
            elif any(contains_center(a['bbox'],box) or (intersection(a['bbox'],box)>0 and overlap4(text,normalized(a['text']))) for a in accepted):reason='duplicate_candidate'
        if reason:
            audit['decisions'].append({'index':index,'reason':reason,'text':raw if isinstance(raw,str) else ''})
            if reason in ('invalid_geometry_or_score','low_confidence'):audit['unresolved_count']+=1
            continue
        y0,y1=box[1],box[3]
        positions=[i for i in range(len(blocks)+1) if (i==0 or boxes[i-1][3]<=y0+2) and (i==len(blocks) or boxes[i][1]>=y1-2)]
        if positions:position=positions[0];placement='between_adjacent_blocks'
        else:
            following=[(i,b[1]) for i,b in enumerate(boxes) if b[1]>=y1-2]
            position=min(following,key=lambda v:v[1])[0] if following else len(blocks);placement='nearest_following_block_original_order_retained'
        anchor=_text_anchor(parts,boxes,text)
        if anchor is not None and anchor!=position and abs(anchor-position)<=2:
            position=anchor;placement='text_anchor_after_similar_block'
        accepted.append({'index':index,'text':raw,'bbox':box,'score':score,'insert_before_block':position,'placement':placement,
                         'source':'overall_ocr_det','region_key':list(region_key(box,extent)),'block_ordinal':max(position-1,0)})
        audit['decisions'].append({'index':index,'reason':'accepted','text':raw})
    merged=[]
    for position in range(len(parts)+1):
        merged.extend(item['text'] for item in sorted(accepted,key=lambda v:(v['bbox'][1],v['bbox'][0],v['index'])) if item['insert_before_block']==position)
        if position<len(parts) and parts[position].strip():merged.append(parts[position])
    audit.update(status='partial' if audit['unresolved_count'] else 'complete',accepted=accepted,candidate_count=len(texts))
    warnings=[]
    if audit['unresolved_count']:warnings.append('全页OCR仍有'+str(audit['unresolved_count'])+'个不确定文字框未回填，须人工核对。')
    consistency=_consistency(merged,parts,boxes,accepted,audit['decisions'],extent)
    if consistency:
        audit['consistency']=consistency
        warnings.append('全文一致性检查发现'+str(len(consistency))+'处标题不一致（缺失或同一区域重复），须人工核对。')
    return merged,audit,warnings
