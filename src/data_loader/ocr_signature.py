"""Count signature fields only in published, actually-applied party regions."""
import re

SIGNATURE_FIELDS=('营业执照号码','开户银行','账号','税号','邮政编码')

def signature_region_counts(value,fields=SIGNATURE_FIELDS):
    regions=[];violations=[];seen=set()
    counts={field:0 for field in fields}
    for page in value.get('layout_audit') or []:
        for table in page.get('table_order') or []:
            if table.get('applied') is not True or table.get('mode')!='geometry':
                continue
            for item in table.get('party_regions') or []:
                identity=(page.get('page'),table.get('table_index'),item.get('party_index'))
                text=re.sub(r'\s+','',item.get('text',''))
                current={field:text.count(field) for field in fields}
                if identity in seen:
                    violations.append({'stage':'signature_count','region_id':list(identity),'reason':'duplicate_region_record'})
                seen.add(identity)
                record={'stage':'signature_count','region_id':list(identity),'party':item.get('party'),
                    'bbox':item.get('bbox'),'source':item.get('basis'),'counts':current}
                regions.append(record)
                for field,number in current.items():
                    counts[field]+=number
                    if number!=1:
                        violations.append({'stage':'signature_count','region_id':list(identity),
                            'field':field,'count':number,'expected':1,'reason':'missing' if number==0 else 'extra'})
    if not regions:
        violations.append({'stage':'signature_count','reason':'no_applied_signature_regions',
                           'message':'No page-text counting fallback is used.'})
    valid=len(regions)==2 and len(seen)==2 and not violations and all(n==2 for n in counts.values())
    return {'sig_field_duplicates':counts,'signature_count_basis':'within_detected_signature_party_regions',
        'signature_regions':regions,'signature_region_violations':violations,
        'signature_regions_valid':valid}
