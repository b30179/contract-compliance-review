"""24 controlled edits of one public template. Operation-log oracle, NOT human gold."""
import argparse,csv,hashlib,io,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt'
def digest(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()
def nth(text,token,n=0):
    start=-1
    for _ in range(n+1):start=text.index(token,start+1)
    return start

def make_case(base,case_id,category,edits,note=''):
    edits=sorted(edits,key=lambda x:(x['start'],x['end']));cursor=0;parts=[];delta=0;oracle=[]
    for n,e in enumerate(edits):
        a,b=e['start'],e['end'];replacement=e['replacement'];kind=e['change']
        if not (cursor<=a<=b<=len(base)):raise ValueError('Nonoverlapping original offsets required')
        parts.extend([base[cursor:a],replacement]);right_a=a+delta;right_b=right_a+len(replacement)
        # Positions are derived from the edit log before the product comparator runs.
        if kind=='added':
            assert a==b and (a==0 or base[a-1]=='\n') and replacement.endswith('\n')
            l0=l1=base.count('\n',0,a);r0=l0+sum(x.count('\n')-base[y['start']:y['end']].count('\n') for y,x in [(z,z['replacement']) for z in edits[:n]])
            r1=r0+len(replacement.splitlines())
        elif kind=='removed':
            assert replacement=='' and (a==0 or base[a-1]=='\n') and (b==len(base) or base[b-1]=='\n')
            l0=base.count('\n',0,a);l1=l0+len(base[a:b].splitlines());r0=l0+sum(z['replacement'].count('\n')-base[z['start']:z['end']].count('\n') for z in edits[:n]);r1=r0
        else:
            begin=base.rfind('\n',0,a)+1
            last=max(a,b-1);end=base.find('\n',last)
            end=len(base) if end<0 else end+1
            l0=base.count('\n',0,begin);l1=l0+len(base[begin:end].splitlines())
            prior_lines=sum(z['replacement'].count('\n')-base[z['start']:z['end']].count('\n') for z in edits[:n] if z['end']<=begin)
            r0=l0+prior_lines
            new_region=base[begin:a]+replacement+base[b:end]
            r1=r0+len(new_region.splitlines())
        oracle.append({'edit_id':case_id+f'-{n+1}','category':category,'change':kind,'left_char_start':a,'left_char_end':b,'right_char_start':right_a,'right_char_end':right_b,'left_start':l0,'left_end':l1,'right_start':r0,'right_end':r1,'before':base[a:b],'after':replacement})
        cursor=b;delta+=len(replacement)-(b-a)
    parts.append(base[cursor:]);after=''.join(parts)
    return {'id':case_id,'category':category,'left_text':base,'right_text':after,'left_text_sha256':digest(base),'right_text_sha256':digest(after),'oracle':oracle,'note':note,'annotation_method':'controlled_edit_operation_log; not generated from difflib','human_review_status':'pending','reviewer_role':None,'synthetic_revision':True,'real_transaction_revision':False}

def generate(base):
    cases=[]
    def add(category,edits,note=''):
        ident=f'{category}-{1+sum(c["category"]==category for c in cases):02d}';cases.append(make_case(base,ident,category,edits,note))
    def change_token(token,replacement,n=0):
        a=nth(base,token,n);return {'start':a,'end':a+len(token),'replacement':replacement,'change':'modified'}
    def fill_after(anchor,value,n=0):
        a=nth(base,anchor,n)+len(anchor);return {'start':a,'end':a,'replacement':value,'change':'modified'}
    def insert_line(anchor,value,n=0):
        a=nth(base,anchor,n);assert a==0 or base[a-1]=='\n';return {'start':a,'end':a,'replacement':value,'change':'added'}
    def remove_line(token,n=0):
        a=nth(base,token,n);a=base.rfind('\n',0,a)+1;b=base.find('\n',nth(base,token,n));b=len(base) if b<0 else b+1
        return {'start':a,'end':b,'replacement':'','change':'removed'}
    for anchor,value in [('合计含税总价人民币大写：','人民币伍万元整'),('小写：','50000.00'),('日内甲方向乙方支付\n','10000.00'),('乙方提供的发票税率为\n','13')]:add('amount',[fill_after(anchor,value)],'填入的是受控实验金额/税率，不是真实业务事实')
    a=nth(base,'自\n年\n月\n日至\n年\n月\n日')
    add('date',[{'start':a+2,'end':a+2,'replacement':'2027','change':'modified'}],'实验供货起年')
    a2=base.index('年',a+3)
    add('date',[{'start':a2,'end':a2,'replacement':'2028','change':'modified'}],'实验供货止年')
    add('date',[fill_after('签订时间：','2027年1月2日')],'实验日期，非签署事实')
    add('date',[fill_after('4.1对账周期：双方约定每月\n','15')],'实验月度对账日')
    add('liability',[change_token('违约方应承担违约责任并赔偿守约方的全部损失','违约方应承担违约责任并赔偿守约方的实际直接损失')])
    add('liability',[change_token('甲方有权解除合同','甲方无权单方解除合同')])
    add('liability',[change_token('每发生一次','每累计三次')])
    add('liability',[change_token('违约金不足以弥补甲方损失的，还应赔偿甲方损失。','违约金为全部赔偿上限。')])
    add('formatting',[change_token('5.1.4 甲方','5.1.4    甲方')])
    add('formatting',[change_token('甲乙双方在自愿、平等','甲乙双方在自愿、\n平等')],'内容不变的行分割')
    add('formatting',[change_token('第一条\n','第一条\r\n')],'换行编码变化；按字节比较是修改，未称语义变化')
    add('formatting',[insert_line('第六条\n','\n')],'新增空白行，无新增业务约定')
    add('clause_add',[insert_line('第八条\n','第七条之一\n实验追加条款：本段仅用于版本定位评测。\n')])
    add('clause_add',[insert_line('2.1乙方在\n','实验补充：双方另行核验材料检测报告。\n')])
    first=insert_line('第八条\n','实验追加甲：此为受控编辑。\n');second=insert_line('第八条\n','实验追加乙：不构成真实修订。\n');add('clause_add',[first,second],'相邻原子编辑可能被UI合并成一个连续块')
    add('clause_add',[insert_line('签订时间：\n','签订时间：\n',1)],'重复标签的插入位置存在文本对齐歧义')
    add('clause_remove',[remove_line('6.3.4不得将') if '6.3.4不得将' in base else remove_line('6.3.4不得以')])
    a=nth(base,'第九条\n');b=nth(base,'第十条\n');add('clause_remove',[{'start':a,'end':b,'replacement':'','change':'removed'}])
    add('clause_remove',[remove_line('6.3.2不得将'),remove_line('6.3.3不得将')],'相邻原子删除与连续块粒度不同')
    add('clause_remove',[remove_line('签订时间：',1)],'相同签署标签的删除位置可能不能由文本唯一识别')
    assert len(cases)==24
    return cases

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=ROOT/'data/eval/w11_version_pairs.json');a=p.parse_args()
    if a.out.exists() or a.out.with_name('w11_version_human_review.csv').exists():p.error('New dataset and human-review template paths required')
    raw=SOURCE.read_bytes();base=SOURCE.read_text('utf-8');cases=generate(base)
    data={'schema_version':1,'source_path':SOURCE.relative_to(ROOT).as_posix(),'source_file_sha256':hashlib.sha256(raw).hexdigest(),'source_text_normalization':'Python UTF-8 text read, CRLF converted to LF; no reflow or clause extraction','source_attribution':'北京市住房城乡建设委、北京市市场监管局公开模板；来源许可见data/raw/_sources.md','annotation_role':'Codex-controlled edit design + deterministic offset ledger','human_reviewed_pairs':0,'not_a_human_gold_standard':True,'case_count':len(cases),'categories':sorted({c['category'] for c in cases}),'cases':cases}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    stream=io.StringIO(newline='');writer=csv.writer(stream,lineterminator='\n');writer.writerow(['case_id','edit_id','category','left_start','left_end','right_start','right_end','reviewer_role','decision','notes'])
    for c in cases:
        for e in c['oracle']:writer.writerow([c['id'],e['edit_id'],e['category'],e['left_start'],e['left_end'],e['right_start'],e['right_end'],'','',''])
    review=a.out.with_name('w11_version_human_review.csv');review.write_bytes(stream.getvalue().encode('utf-8'))
    print(json.dumps({'dataset':str(a.out),'pairs':len(cases),'atomic_edits':sum(len(c['oracle']) for c in cases),'human_reviewed_pairs':0,'source_file_sha256':data['source_file_sha256']},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
