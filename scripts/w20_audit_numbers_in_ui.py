"""Reconcile UI and thesis numeric claims against local archived evidence."""
from __future__ import annotations

from argparse import ArgumentParser
import ast
from collections import Counter
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tokenize
import unicodedata

ROOT = next(path for path in Path(__file__).resolve().parents if (path / "scripts/w11_materials.py").is_file())
sys.path.insert(0, str(ROOT))
from scripts.w11_materials import json_locations, pointer_value

EVIDENCE = "docs/reports/evidence"
SHEET = "docs/reports/W9_答辩数字速查.md"
COUNTS = f"{EVIDENCE}/W12/doc_assets_20261105/counts.json"
W13 = f"{EVIDENCE}/W20/baseline_20261109/numbers.json"
MATERIAL = re.compile(r"说明书|答辩|演示.*视频|章节.*合稿")
NUMBER = r"\d+(?:\.\d+)?"
UNITS = re.compile(
    rf"(?<![A-Za-z0-9_.]){NUMBER}\s*(?:MiB|GiB|MB|KB|bytes|subtests?|passed|failed|tokens?|毫秒|分钟|秒|字节|个|项|条|份|张|页|组|次|天|人|%)",
    re.I,
)
PYTEST_NAMED = re.compile(
    r"(?P<passed>\d+)\s*passed[\s,/、]*(?P<subtests>\d+)\s*subtests?(?:\s*passed)?"
    r"(?:[\s,/、]*(?P<failed>\d+)\s*failed)?", re.I
)
PYTEST_SLASH = re.compile(r"(?<![\d/.])(?P<passed>\d{2,5})\s*/\s*(?P<subtests>\d+)\s*/\s*(?P<failed>\d+)(?![\d/.])")
PYTEST_LOG = re.compile(r"(?m)^([^\n]*\b\d+ passed[^\n]*\bin [\d.]+s[^\n]*)$")
SECONDS = re.compile(rf"(?<![\d.])(?P<value>{NUMBER})\s*(?:秒|s\b)")
INDEX_MARK = re.compile("法规|索引|合格集合|重建|复用")
REBUILD_MARK = re.compile("冷建|重建|冷启动|build_mode=fresh")
INDEX_ROWS = re.compile(r"(?<![\d.])(?P<value>\d{4,6})\s*条(?:法规|法条)?")
REBUILD_SOURCES = (
    (f"{EVIDENCE}/W9/final-audit-v2/index_preparation.json", "/state"),
    (f"{EVIDENCE}/W4/round3-20261029/api-latency.json", "/initial_health"),
)
PYTEST_REF = re.compile(r"(?:docs/reports/)?evidence/[A-Za-z0-9_.\-/]+/pytest\.txt")
COUNT_SPECS = {
    "workspace_custom_endpoints": ("工作台(?:端点)?|workspace", r"端点|HTTP|API|legacy"),
    "legacy_custom_endpoints": ("遗留(?:只读)?(?:端点)?|legacy", r"端点|HTTP|API|workspace"),
    "business_tables": ("业务表", r"."),
    "authentication_tables": ("认证表", r"."),
    "total_tables": ("总表数|总表|表总数|数据库表", r"."),
    "table_fields": ("表字段|字段总数|数据库字段", r"."),
    "agent_nodes": (r"Agent\s*节点|编排节点", r"."),
    "state_fields": ("状态字段", r"."),
}
LABELS = {
    "all_source_custom_endpoints": "自定义 HTTP 端点",
    "api_decorators": "src/api 装饰器端点",
    "font_static_endpoint": "字体静态端点",
    "workspace_custom_endpoints": "工作台端点",
    "legacy_custom_endpoints": "遗留端点",
    "business_tables": "业务表",
    "authentication_tables": "认证表",
    "total_tables": "总表数",
    "table_fields": "表字段",
    "agent_nodes": "Agent 节点",
    "state_fields": "状态字段",
    "reviewed_pairs": "实际人工复核版本对",
    "pytest": "回归计数",
    "pytest_floor": "回归验收下限",
    "index_count": "索引合格条数",
    "rebuild_seconds": "冷建耗时",
    "crossday_seconds": "跨日复用耗时",
    "variant_count": "当前合成降质不同图像",
    "ocr_pages": "公开扫描件实测页数",
    "recall_pair": "规则限定组合召回及误报",
    "unbound": "数量或计量断言",
}


@dataclass(frozen=True)
class Claim:
    metric: str
    value: object
    span: tuple[int, int]


@dataclass(frozen=True)
class Observed:
    value: object
    path: str
    line: int

    def receipt(self):
        return {"value": self.value, "path": self.path, "line": self.line}


def document_text(raw):
    text = unicodedata.normalize("NFKC", raw)
    text = re.sub(r"~~[^~]+~~|(?:表|图)\s*\d+[-.]\d+", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?:[A-Za-z]:[/\\]|(?:docs|src|scripts|data)/)[^\s|;，、》`]+", " ", text)
    text = re.sub(r"https?://[^\s)`]+|\b20\d\d[-/]\d{1,2}[-/]\d{1,2}\b", " ", text)
    return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))|[*`]", "", text)


def clause_bounds(line, span):
    edges = [0, *(match.end() for match in re.finditer(r"[|。;()]",line)), len(line)]
    return max(edge for edge in edges if edge <= span[0]), min(edge for edge in edges if edge >= span[1])


def extract(raw):
    line = document_text(raw)
    rows = []

    def add(metric, value, span):
        if not any(row.span[0] < span[1] and row.span[1] > span[0] for row in rows):
            rows.append(Claim(metric, value, span))

    for match in PYTEST_NAMED.finditer(line):
        add("pytest", [int(match["passed"]), int(match["subtests"]), int(match["failed"] or 0)], match.span())
    if re.search("回归|pytest|基线|subtests", line, re.I):
        for match in PYTEST_SLASH.finditer(line):
            prefix = line[max(0,match.start()-16):match.start()]
            metric = "pytest_floor" if re.search(r"不低于|至少|最低|下限",prefix) else "pytest"
            add(metric, list(map(int,match.groups())), match.span())
    for metric, (keyword, context) in COUNT_SPECS.items():
        if not re.search(context,line,re.I):
            continue
        if metric=="state_fields" and re.search(r"并发|子集|比对",line):
            continue
        count_unit = r"个|条|项" if metric=="table_fields" else r"个|张|条|项"
        for pattern in (
            rf"(?<![\d.])(?P<value>\d+)\s*(?:{count_unit})?\s*(?:{keyword})",
            rf"(?:{keyword})\s*(?:为|合计|总计|[:=|])?\s*(?P<value>\d+)(?!\d|\s*(?:次|秒|%))",
        ):
            for match in re.finditer(pattern, line, re.I):
                add(metric, int(match["value"]), match.span("value"))
    for match in re.finditer(r"字体静态端点\s*(?P<value>\d+)\s*个|(?P<before>\d+)\s*个字体静态端点",line):
        group = "value" if match["value"] else "before"
        add("font_static_endpoint",int(match[group]),match.span(group))
    for match in re.finditer(r"端点\s*(\d+)\s*\+\s*(\d+)(?!\d)",line):
        add("all_source_custom_endpoints",sum(map(int,match.groups())),match.span())
    for pattern in (
        r"(?P<value>\d+)\s*(?:条|个)?\s*(?:(?:HTTP|API|REST)\s*)?(?:自定义|业务)?\s*端点",
        r"(?:HTTP\s*)?端点(?:总数|合计)?\s*(?:为|[:=|])?\s*(?P<value>\d+)",
    ):
        for match in re.finditer(pattern, line, re.I):
            prefix = raw.partition(match["value"])[0][-40:]
            subset = bool(re.search(r"grep|src[/\\]api[/\\]?\s*(?:下|中)|装饰器", prefix, re.I))
            add("api_decorators" if subset else "all_source_custom_endpoints",
                int(match["value"]), match.span("value"))
    for metric, pattern in (
        ("reviewed_pairs", r"(?:已(?:完整)?复核(?:版本对)?|人工复核)\s*(?P<value>\d+)\s*组"),
        ("variant_count", r"(?P<value>\d+)\s*个(?:降质|合成退化|不同(?:的)?(?:图像|PNG))\s*(?:变体|SHA)?"),
        ("ocr_pages", r"(?P<value>\d+)\s*页(?:公开披露|公开|真实)(?:合同)?扫描件"),
    ):
        for match in re.finditer(pattern, line, re.I):
            add(metric, int(match["value"]), match.span("value"))
    if INDEX_MARK.search(line):
        for match in INDEX_ROWS.finditer(line):
            add("index_count", int(match["value"]), match.span("value"))
        for match in SECONDS.finditer(line):
            left,right = clause_bounds(line,match.span("value"))
            local = line[left:right]
            if re.search(r"跨日|跨天|复用",local) and not REBUILD_MARK.search(local):
                add("crossday_seconds",match["value"],match.span("value"))
            elif REBUILD_MARK.search(local) or (REBUILD_MARK.search(line) and re.search(r"隔离根|资源受限",local)):
                add("rebuild_seconds",match["value"],match.span("value"))
    for match in re.finditer(r"召回\s*(?P<a>\d+)\s*/\s*7.{0,28}?误报\s*(?P<b>\d+)\s*/\s*112", line):
        add("recall_pair", [int(match["a"]), int(match["b"])], match.span())
    for match in UNITS.finditer(line):
        if not re.search(r"第\s*$",line[max(0,match.start()-4):match.start()]):
            add("unbound", match[0].strip(), match.span())
    return sorted(rows, key=lambda row: row.span)


def equal_number(claim, observed):
    if isinstance(claim, (int,list)):
        return claim == observed
    try:
        left, right = Decimal(claim), Decimal(str(observed))
        return left == right.quantize(Decimal(1).scaleb(left.as_tuple().exponent), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return claim == observed


def decision(claim, candidates, *, bound=False):
    matching = [item for item in candidates if equal_number(claim,item.value)]
    if matching:
        return "MATCH", matching[:1]
    return ("MISMATCH", candidates) if bound and candidates else ("无归档", [])


def archive_ref(path):
    return path if path.startswith("docs/") else f"docs/reports/{path}"


class Archive:
    def __init__(self, root):
        self.root = root
        self.data = {}
        self.pytests = []
        self.rebuilds = []

    def get(self, path, pointer):
        if path not in self.data:
            text = (self.root/path).read_text(encoding="utf-8-sig")
            self.data[path] = (json.loads(text), json_locations(text))
        data, lines = self.data[path]
        return Observed(pointer_value(data,pointer),path,lines[pointer])

    def build(self):
        paths = subprocess.check_output(["git","ls-files","-z","--",EVIDENCE],cwd=self.root)
        for path in paths.decode("utf-8").rstrip("\0").split("\0"):
            if not path.endswith("/pytest.txt"):
                continue
            text = (self.root/path).read_text(encoding="utf-8-sig",errors="replace")
            matches = list(PYTEST_LOG.finditer(text))
            if matches:
                last = matches[-1]
                counts = [re.search(pattern,last[0]) for pattern in
                          (r"(\d+) passed",r"(\d+) subtests? passed",r"(\d+) failed")]
                value = [int(count[1]) if count else 0 for count in counts]
                self.pytests.append(Observed(value,path,text.count("\n",0,last.start())+1))
        scopes = list(REBUILD_SOURCES)
        path = f"{EVIDENCE}/W19/delivery_walkthrough_retry_20261109/checks.json"
        steps = self.get(path,"/steps").value
        i = next(i for i, item in enumerate(steps) if item.get("build_mode")=="fresh")
        scopes.append((path,f"/steps/{i}"))
        for path,pointer in scopes:
            self.rebuilds.append((self.get(path,f"{pointer}/preparation_seconds"),
                                  self.get(path,f"{pointer}/indexed_count")))
        return self

    def w13(self, identifier, suffix=""):
        items = self.get(W13,"/checks").value
        i = next(i for i,row in enumerate(items) if row["id"]==identifier)
        return self.get(W13,f"/checks/{i}/evidence_value{suffix}")

    def bind(self, claim, raw, siblings):
        metric = claim.metric
        if metric in {"pytest","pytest_floor"}:
            refs = {archive_ref(path) for path in PYTEST_REF.findall(raw.replace("\\","/"))}
            selected = [item for item in self.pytests if item.path in refs] if refs else self.pytests
            if metric=="pytest_floor":
                if len(selected)!=1 or not refs:
                    return "无归档",[]
                minimum, subtests, failures = claim.value
                seen = selected[0].value
                return ("MATCH" if seen[0]>=minimum and seen[1]>=subtests and seen[2]<=failures else "MISMATCH"),selected
            return decision(claim.value,selected,bound=len(selected)==1 and bool(refs))
        if metric in COUNT_SPECS or metric=="all_source_custom_endpoints":
            return decision(claim.value,[self.get(COUNTS,f"/{metric}")],bound=True)
        if metric in {"api_decorators","font_static_endpoint"}:
            path = f"{EVIDENCE}/W12/doc_assets_20261105/http_endpoints.csv"
            prefix = "src/api/" if metric=="api_decorators" else "src/ui/layout.py"
            with (self.root/path).open(encoding="utf-8-sig",newline="") as stream:
                rows = [index for index,row in enumerate(csv.DictReader(stream),2) if row["source"].startswith(prefix)]
            return decision(claim.value,[Observed(len(rows),path,rows[0])],bound=True)
        if metric=="reviewed_pairs":
            path = f"{EVIDENCE}/W13/human_review_20261107/progress.json"
            return decision(claim.value,[self.get(path,"/reviewed_pairs")],bound=True)
        if metric=="index_count":
            line = document_text(raw)
            left,right = clause_bounds(line,claim.span)
            local = line[left:right]
            if re.search(r"跨日|跨天|复用",local) and not REBUILD_MARK.search(local):
                crossday = self.get(f"{EVIDENCE}/W12/index_build_20261106/crossday_result.json","/runner_payload/indexed_count")
                return decision(claim.value,[crossday],bound="17.17" in local or "crossday_result" in raw)
            scopes = [pair[1] for pair in self.rebuilds if any(
                item.metric=="rebuild_seconds" and left<=item.span[0]<right
                and equal_number(item.value,pair[0].value) for item in siblings)]
            if len(scopes)==1 or len(scopes)>1 and re.search(r"均|各为|都为",local):
                return ("MATCH" if all(equal_number(claim.value,record.value) for record in scopes) else "MISMATCH"), scopes
            return decision(claim.value,[pair[1] for pair in self.rebuilds])
        if metric=="rebuild_seconds":
            return decision(claim.value,[pair[0] for pair in self.rebuilds])
        if metric=="crossday_seconds":
            return decision(claim.value,[self.w13("reuse-17")])
        if metric=="variant_count":
            return decision(claim.value,[self.w13("variant-count")])
        if metric=="ocr_pages":
            return decision(claim.value,[self.w13("real-scan","/pages")])
        if metric=="recall_pair" and re.search(r"帕累托|前沿|最高",raw):
            path = f"{EVIDENCE}/W20/absolute_exemption_spec_20261109/metrics.json"
            item = self.get(path,"/pareto_frontier/0")
            record = Observed([item.value["anchors"],item.value["insurance_fp"]],path,item.line)
            return decision(claim.value,[record],bound=True)
        return "无归档", []


def ui_lines(path):
    with tokenize.open(path) as stream:
        tree = ast.parse(stream.read())
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and ast.get_docstring(node):
            expr = node.body[0]
            docstrings.update(range(expr.lineno,expr.end_lineno+1))
    with tokenize.open(path) as stream:
        for token in tokenize.generate_tokens(stream.readline):
            if token.type==tokenize.STRING and token.start[0] not in docstrings and re.search(r"[\u3400-\u9fff]",token.string):
                for i,line in enumerate(token.string.splitlines()):
                    yield token.start[0]+i,re.sub(r"\{[^{}]*\}"," ",line)


def sheet_rows(archive):
    observed = []
    for group in ("checks","withdrawn"):
        for i,row in enumerate(archive.get(W13,f"/{group}").value):
            status = "WITHDRAWN" if group=="withdrawn" else row["status"]
            value = archive.get(W13,f"/{group}/{i}/evidence_value")
            observed.append({"file":SHEET,"line":row["claim_line"],"metric":row["metric"],"value":row["claim"],
                             "status":status,"evidence":[value.receipt()],"raw_sources":row["evidence_paths"],
                             "reason":row["reason"]})
    return observed


def audit(projects, root=ROOT):
    archive = Archive(root).build()
    result = sheet_rows(archive)
    mapped = {row["line"] for row in result}
    ui = sorted((root/"src/ui").glob("*.py"))
    materials = sorted(path for path in projects.glob("毕设-*.md") if MATERIAL.search(path.name))
    inputs = {}
    for file in [*ui,*materials,root/SHEET]:
        path = file.resolve()
        key = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        inputs[key] = sha256(file.read_bytes()).hexdigest()
        lines = ui_lines(file) if file.suffix==".py" else enumerate(file.read_text(encoding="utf-8-sig").splitlines(),1)
        for number,raw in lines:
            if key==SHEET and number in mapped:
                continue
            claims = extract(raw)
            for claim in claims:
                status, evidence = archive.bind(claim,raw,claims)
                reason = ""
                if status=="无归档":
                    reason = "缺少能按同一指标和范围绑定的归档。"
                if status=="MISMATCH":
                    reason = "以所列归档的数值和范围为准，由作者核定措辞。"
                    if claim.metric=="index_count":
                        reason = "将各次归档耗时分别配对到同次的 indexed_count。"
                    if claim.metric=="all_source_custom_endpoints":
                        reason = "采用冻结总数 35，或注明此处只列举了端点子集。"

                result.append({"file":key,"line":number,"metric":LABELS[claim.metric],"value":claim.value,
                               "status":status,"evidence":[item.receipt() for item in evidence],"reason":reason})
    counts = Counter(row["status"] for row in result)
    return {"input_sha256":inputs,"ui_files":len(ui),"material_files":len(materials),
            "counts":{key:counts[key] for key in ("MATCH","MISMATCH","无归档","WITHDRAWN")},
            "rows":result}


def markdown(report):
    def cell(value):
        if value is None:
            return "—"
        text = json.dumps(value,ensure_ascii=False) if isinstance(value,(list,dict)) else str(value)
        return text.replace("|","&#124;").replace("\n"," ")
    counts = report["counts"]
    lines = [
        "# W20 数字口径巡检（2026-11-09）","",
        f"扫描 {report['ui_files']} 个 UI 源文件、{report['material_files']} 份说明书／答辩 Markdown 及数字速查表。"
        f"实测 MATCH {counts['MATCH']}、MISMATCH {counts['MISMATCH']}、无归档 {counts['无归档']}。"
        f"另列 WITHDRAWN {counts['WITHDRAWN']} 项已撤断言。",
        "",
        "扫描界面字符串及 Markdown 中的阿拉伯数字计量断言。日期、路径、版本和章节编号作为标识处理。"
        "速查表已绑定行复用 W13 取证，其余行补扫。冻结计数和历史回归按原有范围比对。"
        "缺少同口径映射的候选列为无归档，其中含计划、示例及尚需人工定位出处的数值。",
        "",
        "## 差异与建议","",
        "| 出现位置 | 指标 | 声明值 | 建议核对的证据 | 建议 |",
        "| --- | --- | --- | --- | --- |",
    ]
    def location(row):
        return f"{row['file']}:{row['line']}" if row["line"] else row["file"]
    def evidence(row, include_value=False):
        values = [f"{item['path']}:{item['line']}" + (f"（{cell(item['value'])}）" if include_value else "")
                  for item in row["evidence"]]
        return " · ".join(values) or "—"
    for row in report["rows"]:
        if row["status"]=="MISMATCH":
            lines.append("| " + " | ".join(map(cell,(location(row),row["metric"],row["value"],evidence(row,True),row["reason"]))) + " |")
    lines += ["","## 逐条巡检","",
              "| 出现位置 | 数值 | 证据文件与行号 | 结论 |",
              "| --- | --- | --- | --- |"]
    for row in report["rows"]:
        lines.append("| " + " | ".join(map(cell,(location(row),f"{row['metric']} {cell(row['value'])}",
                                                   evidence(row),row["status"]))) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--projects", type=Path, default=Path("D:/Yuki/projects"))
    parser.add_argument("--out-dir", required=True,type=Path)
    parser.add_argument("--report",type=Path)
    args = parser.parse_args(argv)
    if not args.projects.is_dir():
        parser.error("说明书与答辩材料目录不存在")
    if args.out_dir.exists() or args.report and args.report.exists():
        parser.error("使用新的巡检证据路径")
    data = audit(args.projects.resolve())
    args.out_dir.mkdir(parents=True,exist_ok=False)
    (args.out_dir/"checks.json").write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    target = args.report or args.out_dir/"report.md"
    with target.open("xb") as stream:
        stream.write(markdown(data).encode("utf-8"))
    print(json.dumps(data["counts"],ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
