
import json, os, re, sys, time
from pathlib import Path
ROOT = Path(r"D:\ZM\基于多Agent协作的合同合规审查系统")
sys.path.insert(0, str(ROOT))
WORK = Path(r"D:\Yuki\logs\w8_reverify_codex-e-release-20261030")
IMG = ROOT / ".runtime/ocr-latency-attrib/table_page1.png"
PDF = ROOT / "data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf"

def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j-1] + (x != y)))
        prev = row
    return prev[-1]

def cer_metrics(reference, hypothesis):
    alnum = lambda s: re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", s)
    ref, hyp = alnum(reference), alnum(hypothesis)
    a, b = re.sub(r"\s+", "", reference), re.sub(r"\s+", "", hypothesis)
    return {"cer": 100 * lev(a, b) / len(a) if a else None,
            "alnum_cer": 100 * lev(ref, hyp) / len(ref) if ref else None,
            "reference_chars": len(a), "hypothesis_chars": len(b)}

def dup_fragments(text, minlen=8, reference=""):
    """只报**新增**重复：≥minlen 的片段在 hypothesis 里出现 ≥2 次，
    但在 reference 里不足 2 次。参照文本本身有并列结构（出卖人/买受人两块
    字段名相同），那些重复是真实的，不是缺陷，必须排除。"""
    flat = re.sub(r"\s+", "", text)
    ref = re.sub(r"\s+", "", reference)

    def counts(s, L):
        c = {}
        for i in range(len(s) - L + 1):
            k = s[i:i + L]
            c[k] = c.get(k, 0) + 1
        return c

    out = []
    for L in range(minlen, minlen + 17):
        ch = counts(flat, L)
        cr = counts(ref, L)
        for k, c in ch.items():
            if c >= 2 and cr.get(k, 0) < 2:
                if not any(k in o for o in out):
                    out.append(k)
    out.sort(key=len, reverse=True)
    return out[:40]

from pypdf import PdfReader
reference = PdfReader(PDF).pages[0].extract_text() or ""

from src.data_loader.ocr_runtime import OcrRuntime, OcrSettings, OcrPreparing
settings = OcrSettings(enabled=True, extra_libs=str(ROOT / ".runtime/ocr-extras"))
rt = OcrRuntime(settings)
t0 = time.monotonic()
rt.start()
# C commit 起表格模型改为后台分阶段加载（base ready ≠ full ready），
# 所以要同时等 primary/fallback 与 table 阶段都结束，才能测「完整 ready」。
base_ready = None
while time.monotonic() - t0 < settings.startup_timeout + 120:
    st = rt.status()
    if base_ready is None and st["primary"] in ("ready", "failed") and st["fallback"] in ("ready", "failed"):
        base_ready = time.monotonic() - t0
    tbl = st.get("table", {}).get("state")
    if (st["primary"] in ("ready", "failed") and st["fallback"] in ("ready", "failed")
            and tbl in ("ready", "failed", "not_applicable")):
        break
    time.sleep(0.2)
startup = time.monotonic() - t0
status = rt.status()
# 连续 3 次热态识别，取最小值：机器上有别的负载时单次测量会被拉高，
# 最小值最接近「无干扰时的真实耗时」，也就是仓库基线 25.3s 的口径。
per_runs = []
values = []
for _ in range(3):
    t1 = time.monotonic()
    while True:
        try:
            value = rt.recognize(str(IMG), timeout=180)
            break
        except OcrPreparing as exc:
            # 表格阶段仍在预热：等它就绪再重试（这正是 C commit 引入的语义）
            if time.monotonic() - t1 > 300:
                raise
            time.sleep(2.0)
    per_runs.append(time.monotonic() - t1)
    values.append(value)
per_page = min(per_runs)
per_page_first = per_runs[0]
rt.close()

hyp = value.get("text", "")
metrics = cer_metrics(reference, hyp)
out = {"status": status, "startup_seconds": startup, "base_ready_seconds": base_ready,
       "process_start_to_base_ready_seconds": status.get("process_start_to_base_ready_seconds"),
       "process_start_to_full_ready_seconds": status.get("process_start_to_full_ready_seconds"),
       "table_state": status.get("table", {}).get("state"),
       "table_init_seconds": status.get("table", {}).get("init_seconds"),
       "per_page_seconds": per_page,
       "per_page_runs": per_runs, "per_page_median": sorted(per_runs)[len(per_runs) // 2],
       "per_page_first_seconds": per_page_first, "cpu_threads": settings.cpu_threads,
       "warm_value_matches_first": values[0].get("text") == values[-1].get("text"),
       "engine": value.get("engine"), "structure_lost": value.get("structure_lost"),
       "table_count": len(value.get("tables", [])), "cer": metrics["cer"],
       "alnum_cer": metrics["alnum_cer"], "reference_chars": metrics["reference_chars"],
       "hypothesis_chars": metrics["hypothesis_chars"],
       "hyp_text": hyp, "reference_text": reference,
       "duplicate_fragments": dup_fragments(hyp, 8, reference),
       "duplicate_fragments_len4": dup_fragments(hyp, 4, reference),
       "image_sha256": __import__("hashlib").sha256(IMG.read_bytes()).hexdigest(),
       "pdf_sha256": __import__("hashlib").sha256(PDF.read_bytes()).hexdigest()}
(WORK / "cer_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k not in ("hyp_text", "reference_text")}, ensure_ascii=False, indent=1))
