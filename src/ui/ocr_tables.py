"""从审查存档渲染待复核的 OCR 表格，无 Gradio 依赖。"""
from html import escape


def _text(value) -> str:
    return escape("—" if value is None else str(value), quote=True)


def ocr_tables_html(rule: dict) -> str:
    rendered = []
    for dataset in rule.get("input_ocr_tables") or []:
        rows = dataset.get("rows") or []
        cells = dataset.get("cells") or []
        if not rows:
            continue
        by_row: dict[int, list[str]] = {}
        for cell in cells:
            row, height, width = cell.get("row"), cell.get("rowspan"), cell.get("colspan")
            if (type(row) is not int or not 0 <= row < len(rows)
                    or type(height) is not int or not 1 <= height <= 200
                    or type(width) is not int or not 1 <= width <= 50):
                continue
            by_row.setdefault(row, []).append(
                f'<td rowspan="{height}" colspan="{width}">{_text(cell.get("text"))}</td>')
        if sum(map(len, by_row.values())) != len(cells) or not by_row:
            by_row = {index: [f'<td>{_text(value)}</td>' for value in row]
                      for index, row in enumerate(rows)}
        grid = "".join('<tr>' + "".join(by_row.get(index, [])) + '</tr>' for index in range(len(rows)))
        rendered.append('<div class="data-table-wrap"><table class="data-table"><caption>第 '
                        + _text(dataset.get("page")) + ' 页 · OCR 表格</caption><tbody>'
                        + grid + '</tbody></table></div>')
    if not rendered:
        return ""
    return (f'<details class="od-scope-note"><summary>识别表格（待复核） · {len(rendered)} 张</summary>'
            '<p class="source-note">请对照原件核对行列、合并单元格和归属。</p>'
            + "".join(rendered) + '</details>')
