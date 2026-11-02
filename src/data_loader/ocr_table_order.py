"""W9 B：按检测几何重建表格阅读顺序。

表格识别器只给出 HTML，没有逐格坐标。劣化图上这份 HTML 会失真：签署区
可能变成"每行三格"，也可能整块塌成"一行两格"，现有的列优先渲染因此被
跳过，两个主体的字段被逐行交错，阅读顺序整个塌掉。

这里用检测器给出的文字框重建顺序：先在表内找到两个主体（出卖人/买受人
之类）的横向锚点，再把每个文字框归到更近的锚点一侧，组内按 y 聚成视觉行、
行内按 x 排序，最后"列块优先 + 块内行优先"输出——和参考文字层的读法一致。

本模块只做几何与文本的纯函数计算，不改写 OCR 原文、不新增依赖。
"""
from __future__ import annotations

import re

from .ocr_layout import bounds, contains_center

PARTY_NAMES = ("出卖人", "买受人", "卖方", "买方", "甲方", "乙方",
               "出租人", "承租人", "委托人", "受托人")

PARTY_PAIRS = (("出卖人", "买受人"), ("卖方", "买方"), ("甲方", "乙方"),
               ("出租人", "承租人"), ("委托人", "受托人"))

_NOISE = re.compile(r"[\s：:（）()【】\[\]、,，。．\.·_*#]")

_MIN_DETECTIONS = 4
_ROW_OVERLAP_RATIO = 0.5
_ROW_CENTRE_RATIO = 0.6
_MIN_ANCHOR_GAP = 1.0


def _clean_map(text):
    """返回 [(原文字下标, 字符)]，去掉空白与标点噪声。"""
    pairs = []
    for index, char in enumerate(text or ""):
        if not _NOISE.match(char):
            pairs.append((index, char))
    return pairs


def _cleaned(text):
    return "".join(char for _, char in _clean_map(text))


def party_names_in(text):
    """文本里出现的全部主体名（按出现顺序，去重保序）。"""
    cleaned = _cleaned(text)
    if not cleaned:
        return []
    found = []
    for name in PARTY_NAMES:
        position = cleaned.find(name)
        if position >= 0:
            found.append((position, name))
    found.sort()
    names = []
    for _, name in found:
        if name not in names:
            names.append(name)
    return names


def party_name(text):
    names = party_names_in(text)
    return names[0] if names else ""


def row_major_text(rows):
    """表格的行优先正文（现有 table_body 的回落形态）。"""
    return "\n".join("\t".join(row) for row in rows)


def _header_pair(rows):
    """从前几行里找出成对的主体名，返回 [左, 右]；找不到返回 None。"""
    for row in rows[:3]:
        names = []
        for cell in row:
            for name in party_names_in(cell):
                if name not in names:
                    names.append(name)
        for index, first in enumerate(names):
            for second in names[index + 1:]:
                if (first, second) in PARTY_PAIRS:
                    return [first, second]
                if (second, first) in PARTY_PAIRS:
                    return [second, first]
    return None


def table_det_items(overall, bbox):
    """表内的检测文字框，按 (y, x) 排序。"""
    if overall is None or bbox is None:
        return []
    texts = overall.get("rec_texts")
    if texts is None:texts=[]
    geometry = overall.get("rec_polys")
    if geometry is None or len(geometry)==0:
        geometry = overall.get("rec_boxes")
    if geometry is None or len(geometry)==0 or len(texts) != len(geometry):
        return []
    items = []
    for text, shape in zip(texts, geometry):
        box = bounds(shape)
        if box is None:
            continue
        if not contains_center(bbox, box):
            continue
        raw = str(text).strip()
        if not raw:
            continue
        items.append({
            "text": raw,
            "bbox": list(box),
            "x": (box[0] + box[2]) / 2.0,
            "y": (box[1] + box[3]) / 2.0,
        })
    items.sort(key=lambda item: (item["bbox"][1], item["bbox"][0]))
    return items


def _fragment(item, pairs, start, end):
    """把检测框按去噪字符区间切成一段，返回同尺寸的片段。"""
    if end <= start or start < 0 or end > len(pairs):
        return None
    original_start = pairs[start][0]
    original_end = pairs[end - 1][0] + 1
    text = item["text"][original_start:original_end].strip()
    if not text:
        return None
    width = item["bbox"][2] - item["bbox"][0]
    step = width / len(pairs) if pairs else 0.0
    box = [item["bbox"][0] + step * start, item["bbox"][1],
           item["bbox"][0] + step * end, item["bbox"][3]]
    return {"text": text, "bbox": box,
            "x": (box[0] + box[2]) / 2.0, "y": item["y"]}


def _split_by_names(item, names):
    """一个检测框里同时出现多个主体名时，按字符位置切成多个片段。"""
    pairs = _clean_map(item["text"])
    if not pairs:
        return None
    cleaned = "".join(char for _, char in pairs)
    marks = []
    for name in names:
        position = cleaned.find(name)
        if position >= 0:
            marks.append(position)
    if len(marks) < 2:
        return None
    marks = sorted(set(marks))
    edges = [0] + marks + [len(pairs)]
    fragments = []
    seen = set()
    for index in range(len(edges) - 1):
        fragment = _fragment(item, pairs, edges[index], edges[index + 1])
        if fragment is None or fragment["text"] in seen:
            continue
        seen.add(fragment["text"])
        fragments.append(fragment)
    return fragments or None


def _row_tolerance(items):
    heights = sorted(max(1.0, item["bbox"][3] - item["bbox"][1]) for item in items)
    return max(4.0, heights[len(heights) // 2] * _ROW_CENTRE_RATIO)


def _same_row(span, box, tolerance):
    top = max(span[1], box[1])
    bottom = min(span[3], box[3])
    overlap = bottom - top
    if overlap > 0:
        shorter = min(span[3] - span[1], box[3] - box[1])
        return overlap >= _ROW_OVERLAP_RATIO * shorter
    centre_a = (span[1] + span[3]) / 2.0
    centre_b = (box[1] + box[3]) / 2.0
    return abs(centre_a - centre_b) <= tolerance


def cluster_rows(items):
    """按 y 把文字框聚成视觉行，行内按 x 排序。"""
    ordered = sorted(items, key=lambda item: (item["bbox"][1], item["bbox"][0]))
    if not ordered:
        return []
    tolerance = _row_tolerance(ordered)
    rows = []
    for item in ordered:
        placed = False
        for row in rows:
            if _same_row(row["span"], item["bbox"], tolerance):
                row["items"].append(item)
                row["span"] = [min(row["span"][0], item["bbox"][0]),
                               min(row["span"][1], item["bbox"][1]),
                               max(row["span"][2], item["bbox"][2]),
                               max(row["span"][3], item["bbox"][3])]
                placed = True
                break
        if not placed:
            rows.append({"span": list(item["bbox"]), "items": [item]})
    rows.sort(key=lambda row: row["span"][1])
    for row in rows:
        row["items"].sort(key=lambda item: (item["bbox"][0], item["bbox"][1]))
    return rows


def _render_group(items):
    lines = []
    for row in cluster_rows(items):
        lines.append("\t".join(item["text"] for item in row["items"]))
    return "\n".join(lines)


def _contains_box(outer, inner):
    """inner 框是否整体落在 outer 框里（允许 2px 抖动）。"""
    return (inner[0] >= outer[0] - 2 and inner[1] >= outer[1] - 2
            and inner[2] <= outer[2] + 2 and inner[3] <= outer[3] + 2)


def _drop_merged_boxes(items):
    """丢掉把若干字段并成一行的合并框。

    噪声下 OCR 会把整块签署区并成一行（它的框盖住了各字段小框），这类合并框
    会让同一批字段被输出两遍。只在「子框文本完整出现在合并框里、且子框被合并
    框包住」时才丢合并框，字段小框一律保留。
    """
    kept = []
    for index, item in enumerate(items):
        text = _cleaned(item["text"])
        contained = []
        for other_index, other in enumerate(items):
            if other_index == index:
                continue
            other_text = _cleaned(other["text"])
            if len(other_text) < 6 or other_text not in text:
                continue
            if len(text) < len(other_text) + 4:
                continue
            if _contains_box(item["bbox"], other["bbox"]):
                contained.append(other_text)
        if not contained:
            kept.append(item)
            continue
        residual = text
        for other_text in contained:
            residual = residual.replace(other_text, "", 1)
        if len(residual) > 1:
            kept.append(item)
    return kept


def reconstruct_party_groups(items, names):
    """把表内文字框分成两个主体块；返回 (groups, detail)。"""
    fragments = []
    for item in items:
        parts = _split_by_names(item, names)
        if parts:
            fragments.extend(parts)
        else:
            fragments.append(item)
    anchors = []
    for name in names:
        anchor = None
        for item in fragments:
            if name in _cleaned(item["text"]):
                anchor = item["x"]
                break
        if anchor is None:
            return None, {"reason": "header_not_detected"}
        anchors.append(anchor)
    if abs(anchors[1] - anchors[0]) < _MIN_ANCHOR_GAP:
        return None, {"reason": "anchors_too_close"}
    groups = [[], []]
    for item in fragments:
        index = 0 if abs(item["x"] - anchors[0]) <= abs(item["x"] - anchors[1]) else 1
        groups[index].append(item)
    if not groups[0] or not groups[1]:
        return None, {"reason": "empty_group"}
    return groups, {"anchors": anchors}


def geometry_table_body(rows, cells, overall, bbox):
    """按检测几何重建双栏签署区的阅读顺序。

    返回 (text, audit)。text 为 None 表示这条路径不适用，调用方应回落到
    现有的 table_body 结果。audit 记录采用/回落原因，供 layout_audit 留痕。
    """
    audit = {"stage": "table_order", "mode": "geometry", "applied": False}
    if not rows or overall is None or bbox is None:
        audit["reason"] = "no_geometry"
        return None, audit
    names = _header_pair(rows)
    if not names:
        audit["reason"] = "no_party_header"
        return None, audit
    items = table_det_items(overall, bbox)
    if len(items) < _MIN_DETECTIONS:
        audit["reason"] = "too_few_detections"
        return None, audit
    kept = _drop_merged_boxes(items)
    dropped_merged = len(items) - len(kept)
    items = kept
    if len(items) < _MIN_DETECTIONS:
        audit["reason"] = "too_few_detections"
        audit["dropped_merged"] = dropped_merged
        return None, audit
    groups, detail = reconstruct_party_groups(items, names)
    if groups is None:
        audit["reason"] = detail.get("reason", "unknown")
        return None, audit
    region_texts = [_render_group(group) for group in groups]
    text = "\n\n".join(region_texts)
    party_regions = []
    for index, (name, group, rendered) in enumerate(zip(names, groups, region_texts)):
        party_regions.append({
            "stage": "signature_region", "party_index": index, "party": name,
            "bbox": [min(item["bbox"][0] for item in group), min(item["bbox"][1] for item in group),
                     max(item["bbox"][2] for item in group), max(item["bbox"][3] for item in group)],
            "text": rendered, "detection_count": len(group),
            "basis": "detected_geometry_party_group",
        })
    audit.update({
        "applied": True,
        "group_count": len(groups),
        "parties": list(names),
        "anchors": [round(value, 1) for value in detail.get("anchors", [])],
        "detection_count": len(items),
        "dropped_merged": dropped_merged,
        "group_sizes": [len(group) for group in groups],
        "party_regions": party_regions,
    })
    return text, audit


def _normalized(text):
    """去掉空白后的文字，便于比较同一段内容。"""
    return "".join((text or "").split())


def _is_subsequence(needle, haystack):
    """needle 的字符是否按顺序出现在 haystack 里。"""
    if not needle:
        return True
    position = 0
    for char in haystack:
        if char == needle[position]:
            position += 1
            if position == len(needle):
                return True
    return False


def body_covered_by_geometry(body, text):
    """几何正文是否覆盖了表格正文里的每一段内容。

    表格正文（HTML 渲染）在劣化图上是失真产物：合并行会把同一批字段重复两遍，
    所以不能拿长度直接比较。但它也可能含有检测框没抓到的内容。这里只做单向
    检查——正文里的每一段都要能在几何正文里按顺序找到；找不到就说明几何路径
    丢了字，这种情况下调用方应当继续用原表格正文。
    """
    if not text:
        return False
    haystack = _normalized(text)
    for segment in re.split(r"[\n\t]", body or ""):
        needle = _normalized(segment)
        if len(needle) < 2:
            continue
        if not _is_subsequence(needle, haystack):
            return False
    return True
