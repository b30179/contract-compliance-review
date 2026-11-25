"""Explicitly selected experimental ranking. Does not alter eligibility or lexical gates."""
from __future__ import annotations
import json
import re
from pathlib import Path
import tempfile
import numpy as np
from scipy.sparse import csr_matrix
from src.rag.citation import family_key
from src.rag.article_priority import article_key,literal_article_references,ARTICLE_PRIORITY_PARAMETERS
from src.rag.domain_tier import domain_order,domain_trace

# 软先验（主题与领域加分）相对词法相似度的比例上限，防止低词法相似候选仅靠宽泛先验反超强词法命中。
PRIOR_LEXICAL_RATIO_CAP = 0.35

# Fixed generic vocabulary, declared before running either evaluation set.
TOPICS = (
    ("免责", "责任免除", "免除责任", "除外责任", "不承担责任"),
    ("告知", "提示", "明确说明", "如实", "询问"),
    ("理赔", "保险金", "赔付", "保险事故"),
    ("承诺", "要约", "签字", "盖章", "成立", "订立"),
    ("书面", "口头", "格式条款", "电子"),
    ("无效", "效力", "撤销", "欺诈", "胁迫", "显失公平"),
    ("违约", "逾期", "迟延", "违约金", "不履行"),
    ("支付", "价款", "费用", "结算", "报酬", "利息"),
    ("解除", "终止", "退还", "通知"),
    ("交付", "交货", "验收", "质量", "瑕疵"),
    ("租赁", "出租", "承租", "租金", "维修"),
    ("劳动", "工资", "加班", "辞退", "试用期", "社会保险"),
    ("人身", "伤残", "死亡", "医疗", "抚养", "交通事故"),
    ("仲裁", "管辖", "诉讼", "法院", "争议"),
    ("保密", "商业秘密", "个人信息", "著作权", "专利", "商标"),
    ("行政", "处罚", "许可", "复议", "执法"),
)
DOMAINS = ("保险", "民法", "海商", "劳动", "道路交通", "行政诉讼", "行政处罚", "行政复议",
           "刑法", "刑事诉讼", "担保", "公司", "专利", "著作权", "商标", "消费者", "税收", "招标", "采购")


def topics(text):
    return {i for i, words in enumerate(TOPICS) if any(word in text for word in words)}


def topic_similarity(left, right):
    return len(left & right) / len(left | right) if left and right else 0.0


def candidate(row, similarity, query_terms, retriever, ranking):
    from src.rag.index import _bigrams
    overlap=sorted(query_terms & _bigrams(row['text']))
    ref=row['law_ref'][0]
    return {'record_id':row['record_id'],'law_title':ref['law_title'],'article_number':ref['article_number'],
        'text':row['text'],'similarity':round(max(0.0,min(1.0,float(similarity))),6),'bigram_overlap_count':len(overlap),
        'matched_bigrams':overlap,'candidate_only':True,'as_of':retriever.manifest['as_of'],
        'source_fingerprint':retriever.manifest['fingerprint'],
        **{k:row.get(k,{}) for k in ('source','raw_fields','law_metadata')},'law_ref':row['law_ref'],'ranking':ranking}


class PriorRanking:
    """Full-corpus lexical recall plus real chapter/topic/title profiles, no gold access."""
    def __init__(self, retriever, laws, *, law_priority=False):
        from src.rag.index import eligible_law, ROOT
        scratch=(ROOT/'.runtime/w30').resolve();scratch.mkdir(parents=True,exist_ok=True)
        self._scratch=scratch;self._temporary=tempfile.TemporaryDirectory(prefix='prior-',dir=scratch)
        self.matrix=None;self._maps=[]
        self.article_keys=[] if law_priority else None
        count=retriever.manifest['indexed_count']
        self.profiles=np.zeros((count,4),dtype=np.uint32)
        ids=[];titles={};indptr=np.zeros(count+1,dtype=np.int32);batch=[];processed=nnz=0
        directory=Path(self._temporary.name)
        try:
            with (directory/'data').open('xb') as data,(directory/'indices').open('xb') as indices:
                def flush():
                    nonlocal processed,nnz
                    values=retriever.vectorizer.transform(batch)
                    values.data.astype(np.float32,copy=False).tofile(data)
                    values.indices.astype(np.int32,copy=False).tofile(indices)
                    indptr[processed+1:processed+len(batch)+1]=values.indptr[1:]+nnz
                    processed+=len(batch);nnz+=values.nnz;batch.clear()
                with open(laws,encoding='utf-8') as stream:
                    for line in stream:
                        row=json.loads(line)
                        if not eligible_law(row,retriever.manifest['as_of'])[0]:continue
                        if len(ids)>=count:raise ValueError('主题画像条数超出已验证快照')
                        title=family_key(row['law_ref'][0]['law_title']);raw=row.get('raw_fields',{})
                        heading=' '.join(str(raw.get(k) or '') for k in ('chapter','section'))
                        code=titles.setdefault(title,len(titles))
                        self.profiles[len(ids)]=[code,sum(1<<i for i,x in enumerate(DOMAINS) if x in title),
                            sum(1<<i for i in topics(heading+' '+row['text'][:160])),sum(1<<i for i in topics(heading))]
                        ids.append(row['record_id']);batch.append(row['text'])
                        if self.article_keys is not None:self.article_keys.append(article_key(row['law_ref'][0]['article_number']))
                        if len(batch)>=64:flush()
                if batch:flush()
            if len(ids)!=count:raise ValueError('主题画像与当前合格语料条数不一致')
            self.ids=np.asarray(ids,dtype=object);self.titles=titles
            self.law_names=None
            if law_priority:
                from src.rag.law_names import LiteralLawNames
                self.law_names=LiteralLawNames(titles)
            if count and nnz:
                values=np.memmap(directory/'data',mode='r',dtype=np.float32,shape=(nnz,))
                indices=np.memmap(directory/'indices',mode='r',dtype=np.int32,shape=(nnz,))
                self._maps=[values,indices]
                self.matrix=csr_matrix((values,indices,indptr),shape=(count,2048),copy=False)
                if not np.shares_memory(self.matrix.data,values):raise ValueError('磁盘映射被意外复制')
        except Exception:
            self.close();raise

    def search(self,retriever,text,k):
        from src.rag.index import _bigrams,MIN_BIGRAM_OVERLAP,SIMILARITY_THRESHOLD
        terms=_bigrams(text)
        if self.matrix is None or len(terms)<MIN_BIGRAM_OVERLAP:return []
        query_vector=retriever.vectorizer.transform([text]).T
        if self.law_names is None:
            lexical=(self.matrix@query_vector).toarray().ravel()
        else:
            from src.rag.law_names import LAW_PRIORITY_PARAMETERS as limits
            # B arithmetic is unchanged; bound each new-mode score slice to 20k rows.
            shard=limits['score_shard_rows']
            lexical=np.concatenate([(self.matrix[start:start+shard]@query_vector).toarray().ravel()
                                    for start in range(0,len(self.ids),shard)])
        query_topics=sum(1<<i for i in topics(text))
        query_domains=sum(1<<i for i,x in enumerate(DOMAINS) if x in text)
        titles={self.titles.get(family_key(m)) for m in re.findall(r'《([^《》]{2,80})》',text)}
        def overlap(a,b):return (a&b).bit_count()/(a|b).bit_count() if a and b else 0.0
        soft_boosts=np.array([0.16*overlap(query_topics,int(p[2]))+
                              0.08*overlap(query_topics,int(p[3]))+
                              (0.12 if query_domains & int(p[1]) else 0.0) for p in self.profiles],
                             dtype=np.float32)
        title_boosts=np.array([0.18 if int(p[0]) in titles else 0.0 for p in self.profiles],
                              dtype=np.float32)
        raw_boosts=soft_boosts+title_boosts
        boosts=np.minimum(soft_boosts,PRIOR_LEXICAL_RATIO_CAP*lexical)+title_boosts
        score=lexical+boosts
        # Exact source-text lookups retain their natural first position.
        score[lexical>=0.999]=2.0+lexical[lexical>=0.999]
        output=[]
        law_audit=self.law_names.extract(text) if self.law_names is not None else None
        if law_audit and law_audit['selected_family'] is not None:
            from src.rag.law_names import LAW_PRIORITY_PARAMETERS as limits
            tier=np.where(self.profiles[:,0]==self.titles[law_audit['selected_family']],
                          limits['same_law_tier'],limits['other_tier'])
            tier[lexical>=limits['exact_text_threshold']]=limits['exact_text_tier']
            ordered=np.lexsort((self.ids,-score,-tier))
        else:
            tier=None
            ordered=np.lexsort((self.ids,-score))
        article_references=literal_article_references(text,self.law_names) if self.law_names is not None else []
        article_tier=None
        if article_references:
            references={(self.titles[row['family']],tuple(row['article_key'])) for row in article_references}
            article_tier=np.fromiter((1 if (int(profile[0]),key) in references else 0
                for profile,key in zip(self.profiles,self.article_keys)),dtype=np.int8,count=len(self.ids))
            article_tier[lexical>=0.999]=2
            original_tier=tier if tier is not None else np.zeros(len(self.ids),dtype=np.int8)
            ordered=np.lexsort((self.ids,-score,-original_tier,-article_tier))
        ordered,domain_audit=domain_order(ordered,self.ids,text,law_audit,article_references,lexical)
        order=[i for i in ordered if lexical[i]>=SIMILARITY_THRESHOLD]
        for start in range(0,len(order),32):
            positions=order[start:start+32]
            fetched=retriever.collection.get(ids=[self.ids[i] for i in positions],include=['documents','metadatas'])
            rows={ident:{'record_id':ident,'text':text,**json.loads(meta['provenance_json'])}
                  for ident,text,meta in zip(fetched['ids'],fetched['documents'],fetched['metadatas'])}
            if set(rows)!={self.ids[i] for i in positions}:raise ValueError('主题候选在索引内缺失')
            for pos in positions:
                row=rows[self.ids[pos]]
                if len(terms & _bigrams(row['text']))<MIN_BIGRAM_OVERLAP:continue
                output.append(candidate(row,lexical[pos],terms,retriever,
                    {'backend':'topic-prior-v1','score':round(float(score[pos]),8),
                     'prior_bonus':round(float(boosts[pos]),8),
                     'prior_bonus_raw':round(float(raw_boosts[pos]),8),
                     'prior_lexical_cap_ratio':PRIOR_LEXICAL_RATIO_CAP,
                     'recall_scope':'all_eligible_records',
                     **({'backend':'topic-prior-law-article-v1','law_name':law_audit,
                         'law_tier':int(tier[pos]) if tier is not None else None,
                         'literal_articles':article_references,
                         'article_tier':int(article_tier[pos]) if article_tier is not None else None,
                         'article_priority_version':ARTICLE_PRIORITY_PARAMETERS['version']}
                        if law_audit is not None else {})}))
                output[-1]['ranking'].update(domain_trace(pos,domain_audit))
                if len(output)>=k:return output
        return output

    def close(self):
        self.matrix=None
        for array in self._maps:array._mmap.close()
        self._maps=[]
        directory=Path(self._temporary.name).resolve()
        if directory.parent!=self._scratch or not directory.name.startswith('prior-'):
            raise ValueError('拒绝清理边界外的临时画像')
        self._temporary.cleanup()

    def metrics(self):
        return {'backend':'topic-prior-law-article-v1' if self.law_names is not None else 'topic-prior-v1',
                'rows':len(self.ids),'storage':'read-only file-backed CSR + packed profiles',
                **({'score_shard_rows':20000} if self.law_names is not None else {})}


class FusionRanking:
    def __init__(self,retriever,semantic_dir,model_dir):
        from src.rag.semantic import WorkerEncoder,SemanticIndex
        encoder=WorkerEncoder(model_dir)
        try:
            self.semantic=SemanticIndex(semantic_dir,encoder,retriever.manifest['source_sha256'])
            if len(self.semantic.ids)!=retriever.manifest['indexed_count']:
                raise ValueError('语义与字面索引候选集合规模不同')
            if set(self.semantic.ids)!=set(retriever.manifest['record_hashes']):
                raise ValueError('语义与字面索引候选记录身份不同')
        except Exception:
            encoder.close();raise

    def search(self,retriever,text,k):
        from src.rag.index import _bigrams,MIN_BIGRAM_OVERLAP,SIMILARITY_THRESHOLD
        from src.rag.semantic import rrf
        terms=_bigrams(text)
        if len(terms)<MIN_BIGRAM_OVERLAP:return []
        lexical=retriever._lexical_search(text,50)
        semantic=self.semantic.search(text,50)
        fetched=retriever.collection.get(ids=[r[0] for r in semantic],include=['documents','metadatas'])
        records={}
        for ident,document,metadata in zip(fetched['ids'],fetched['documents'],fetched['metadatas']):
            records[ident]={'record_id':ident,'text':document,**json.loads(metadata['provenance_json'])}
        if set(records)!={r[0] for r in semantic}:raise ValueError('语义候选在当前索引内缺失')
        sem_scores=dict(semantic);char_sim={}
        for ident in records:
            char_sim[ident]=float((retriever.vectorizer.transform([records[ident]['text']])@
                retriever.vectorizer.transform([text]).T).toarray()[0,0])
        accepted=[ident for ident,_ in semantic if char_sim[ident]>=SIMILARITY_THRESHOLD
                  and len(terms&_bigrams(records[ident]['text']))>=MIN_BIGRAM_OVERLAP]
        order,scores=rrf([r['record_id'] for r in lexical],accepted)
        by_id={r['record_id']:r for r in lexical}
        exact=[r['record_id'] for r in lexical if r['similarity']>=0.999]
        order=exact+[ident for ident in order if ident not in exact]
        output=[]
        for ident in order[:k]:
            trace={'backend':'bge-int8-rrf-v1','rrf_score':scores[ident],
                   'semantic_similarity':sem_scores.get(ident),'rrf_constant':60,'branch_top_k':50}
            row={**by_id[ident],'ranking':trace} if ident in by_id else candidate(records[ident],char_sim[ident],terms,retriever,trace)
            output.append(row)
        return output

    def close(self):
        self.semantic.encoder.close()
        for array in self.semantic.shards:array._mmap.close()
        self.semantic.shards=[]

    def metrics(self):
        return {'backend':'bge-int8-rrf-v1','encoder_worker_peak':self.semantic.encoder.worker_peak,
                'scope':'encoder child process lifetime; not added to parent lifetime peaks'}
