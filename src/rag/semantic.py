"""Optional, strictly local BGE ONNX passage index; independent of Chroma files."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import time
import os
import subprocess
import sys
import threading
import numpy as np

QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, data):
    with Path(path).open("xb") as stream:
        stream.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


class OfflineEncoder:
    def __init__(self, model_dir, *, max_length=512):
        self.directory = Path(model_dir).resolve()
        self.manifest = json.loads((self.directory / "manifest.json").read_bytes())
        for row in self.manifest["files"]:
            path = (self.directory / row["path"]).resolve()
            if not path.is_relative_to(self.directory) or digest(path) != row["sha256"]:
                raise ValueError("本地语义模型文件摘要不符")
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(self.directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=max_length)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        self.session = ort.InferenceSession(str(self.directory / "onnx/model_quantized.onnx"),
            sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}
        self.truncated = 0
        self.max_length = max_length

    def encode(self, texts, *, query=False):
        if not texts or len(texts) > 64:
            raise ValueError("语义编码批次须为1到64条")
        encoded = self.tokenizer.encode_batch([(QUERY_INSTRUCTION + x) if query else x for x in texts])
        self.truncated += sum(bool(x.overflowing) for x in encoded)
        feed = {"input_ids": np.asarray([x.ids for x in encoded], dtype=np.int64),
            "attention_mask": np.asarray([x.attention_mask for x in encoded], dtype=np.int64),
            "token_type_ids": np.asarray([x.type_ids for x in encoded], dtype=np.int64)}
        hidden = self.session.run(None, {k:v for k,v in feed.items() if k in self.inputs})[0]
        vectors = hidden[:, 0, :].astype(np.float32, copy=True)
        vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), np.finfo(np.float32).tiny)
        return vectors


class WorkerEncoder:
    """Keep the ONNX session out of the Chroma process; public text stays on this machine."""
    def __init__(self,model_dir):
        self.lock=threading.Lock();self.worker_peak={}
        env={k:v for k,v in os.environ.items() if not k.startswith('CONTRACT_REVIEW_')}
        env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
        self.process=subprocess.Popen([sys.executable,'-B','-m','src.rag.semantic','--worker',str(Path(model_dir).resolve())],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf-8',env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        try:
            hello=json.loads(self.process.stdout.readline())
            if 'error' in hello:raise ValueError(hello['error'])
            self.manifest=hello['manifest'];self.max_length=hello['max_length'];self.worker_peak=hello['peak_memory']
        except Exception:
            self.close();raise

    def encode(self,texts,*,query=False):
        with self.lock:
            self.process.stdin.write(json.dumps({'texts':texts,'query':query},ensure_ascii=False)+'\n')
            self.process.stdin.flush()
            response=json.loads(self.process.stdout.readline())
            if 'error' in response:raise ValueError(response['error'])
            self.worker_peak=response['peak_memory']
            return np.asarray(response['vectors'],dtype=np.float32)

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.stdin.close();self.process.wait(timeout=10)
            except (OSError,subprocess.TimeoutExpired):
                self.process.terminate();self.process.wait(timeout=10)
        if self.process.stdout:self.process.stdout.close()


def passage(record):
    ref = record["law_ref"][0]
    raw = record.get("raw_fields", {})
    headings = " ".join(str(raw.get(k) or "") for k in ("chapter", "section")).strip()
    return "\n".join(filter(None, (ref["law_title"], headings, record["text"])))


def build_semantic(laws, output, encoder, *, as_of="2026-11-01", pilot=False, batch_size=16):
    from src.rag.index import eligible_law
    from src.rag.resources import peak_memory
    if not 1 <= batch_size <= 64:
        raise ValueError("语义构建批量超出1到64")
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("语义索引只写新目录")
    output.mkdir(parents=True)
    began = time.perf_counter()
    ids, metadata = [], []

    def selected(row):
        return eligible_law(row, as_of)[0] and (not pilot or int(hashlib.sha256(row["record_id"].encode()).hexdigest()[:8],16)%4==0)

    with Path(laws).open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if selected(row):
                ids.append(row["record_id"])
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("语义索引记录缺失或重复")
    shards=[];offset=0;batch=[];mapping=None

    def flush():
        nonlocal mapping, offset
        vectors=encoder.encode(batch)
        if mapping is None or offset == len(mapping):
            if mapping is not None:
                mapping.flush()
                del mapping
            n=min(20000,len(ids)-sum(s['rows'] for s in shards))
            name=f"vectors-{len(shards):02d}.npy"
            mapping=np.lib.format.open_memmap(output/name,mode="w+",dtype=np.float32,shape=(n,vectors.shape[1]))
            shards.append({'path':name,'rows':n,'dimensions':int(vectors.shape[1])});offset=0
        take=min(len(vectors),len(mapping)-offset)
        mapping[offset:offset+take]=vectors[:take];offset+=take
        if take<len(vectors):
            mapping.flush();del mapping
            n=min(20000,len(ids)-sum(s['rows'] for s in shards))
            name=f"vectors-{len(shards):02d}.npy"
            mapping=np.lib.format.open_memmap(output/name,mode="w+",dtype=np.float32,shape=(n,vectors.shape[1]))
            shards.append({'path':name,'rows':n,'dimensions':int(vectors.shape[1])})
            mapping[:len(vectors)-take]=vectors[take:];offset=len(vectors)-take
        batch.clear()

    with Path(laws).open(encoding="utf-8") as source:
        count=0
        for line in source:
            row=json.loads(line)
            if not selected(row):continue
            metadata.append({'record_id':row['record_id'],'law_ref':row['law_ref']})
            batch.append(passage(row));count+=1
            if len(batch)>=batch_size:flush()
            if count%1000==0:print(f"encoded {count}/{len(ids)}",flush=True)
    if batch:flush()
    if mapping is not None:mapping.flush();del mapping
    for shard in shards:shard['sha256']=digest(output/shard['path'])
    save(output/'rows.json',metadata)
    result={'version':'w30-semantic-v1','as_of':as_of,'laws_sha256':digest(laws),'rows':len(ids),
        'shards':shards,'rows_sha256':digest(output/'rows.json'),'batch_size':batch_size,
        'max_shard_rows':20000,'pilot':pilot,'model':encoder.manifest,
        'pooling':'CLS + L2 normalization','query_instruction':QUERY_INSTRUCTION,
        'passage':'real law title + raw_fields.chapter/section when present + article text',
        'max_tokens':encoder.max_length,'truncated_passages':encoder.truncated,
        'seconds':round(time.perf_counter()-began,3),'peak_memory':peak_memory(),'network_access':False}
    save(output/'manifest.json',result)
    return result


class SemanticIndex:
    def __init__(self, directory, encoder, laws_sha256):
        self.directory=Path(directory).resolve();self.encoder=encoder
        self.manifest=json.loads((self.directory/'manifest.json').read_bytes())
        if self.manifest['laws_sha256']!=laws_sha256 or self.manifest['pilot']:
            raise ValueError('语义索引与候选语料不一致或仍为试跑')
        if self.manifest['model']!=encoder.manifest:
            raise ValueError('语义模型与索引记录不一致')
        if digest(self.directory/'rows.json')!=self.manifest['rows_sha256']:
            raise ValueError('语义记录摘要不符')
        self.rows=json.loads((self.directory/'rows.json').read_bytes())
        self.ids=[r['record_id'] for r in self.rows]
        self.shards=[]
        for shard in self.manifest['shards']:
            p=(self.directory/shard['path']).resolve()
            if not p.is_relative_to(self.directory) or digest(p)!=shard['sha256']:
                raise ValueError('语义向量摘要不符')
            values=np.load(p,mmap_mode='r',allow_pickle=False)
            if values.shape!=(shard['rows'],shard['dimensions']):raise ValueError('语义向量形状不符')
            self.shards.append(values)
        if sum(len(x) for x in self.shards)!=len(self.ids):raise ValueError('语义索引条数不符')

    def search(self,text,k=50):
        q=self.encoder.encode([text],query=True)[0]
        scores=np.concatenate([np.asarray(shard@q) for shard in self.shards])
        order=np.lexsort((np.asarray(self.ids),-scores))[:min(k,len(scores))]
        return [(self.ids[i],float(scores[i])) for i in order]


def rrf(*ranked_lists, constant=60):
    scores={}
    for rows in ranked_lists:
        seen=set()
        for rank,ident in enumerate(rows,1):
            if ident in seen:continue
            seen.add(ident);scores[ident]=scores.get(ident,0.0)+1/(constant+rank)
    return sorted(scores,key=lambda ident:(-scores[ident],ident)),scores


def worker_main(model_dir):
    import socket
    from src.rag.resources import peak_memory
    def blocked(*args,**kwargs):raise RuntimeError('语义推理进程禁止联网')
    socket.socket.connect=blocked;socket.getaddrinfo=blocked;socket.create_connection=blocked
    try:
        encoder=OfflineEncoder(model_dir)
        print(json.dumps({'manifest':encoder.manifest,'max_length':encoder.max_length,'peak_memory':peak_memory()}),flush=True)
        for line in sys.stdin:
            request=json.loads(line)
            vectors=encoder.encode(request['texts'],query=request['query'])
            print(json.dumps({'vectors':vectors.tolist(),'peak_memory':peak_memory()}),flush=True)
    except Exception as error:
        print(json.dumps({'error':str(error)}),flush=True)
        return 1
    return 0


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--worker',required=True)
    raise SystemExit(worker_main(parser.parse_args().worker))
