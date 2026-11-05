"""单步调试与状态回放命令行。

用法：
  python -B scripts/replay_review.py --review data/reviews/<id>/result.json --out <trace.json>
  python -B scripts/replay_review.py --text <文本文件> --out <trace.json>

回放模式会用存档里的输入（正文、审查日期、法规路径、索引路径、top_k）重新执行同一条链路，
并逐节点与存档输出比对；差异只报告，不改写任何业务结果。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agents.replay import (  # noqa: E402
    render_trace,
    replay_review,
    run_stepwise_state,
    snapshot,
)


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _run_text(text_path: Path, mode: str) -> dict:
    text = text_path.read_text(encoding="utf-8")
    steps, state = run_stepwise_state({"text": text, "mode": mode, "contract_id": text_path.stem},
                                      mode=mode)
    return {"meta": {"source": str(text_path), "mode": mode, "chars": len(text)},
            "steps": steps, "trace_text": render_trace(steps),
            "final_snapshot": snapshot(state)}


def _render_comparison(rows: list[dict]) -> list[str]:
    lines = ["| 字段 | 与存档一致 | 存档 | 回放 |", "| --- | --- | --- | --- |"]
    for row in rows:
        lines.append("| %s | %s | %s | %s |" % (
            row["key"], "是" if row["equal"] else "否",
            json.dumps(row["stored"], ensure_ascii=False),
            json.dumps(row["replayed"], ensure_ascii=False)))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--review", type=Path, help="存档审查 result.json 路径")
    group.add_argument("--text", type=Path, help="纯文本合同路径")
    parser.add_argument("--mode", default="rule_based", choices=["rule_based", "offline_stub"])
    parser.add_argument("--out", type=Path, help="轨迹 JSON 输出路径")
    args = parser.parse_args(argv)

    if args.review:
        payload = replay_review(args.review, args.mode)
        print(payload["trace_text"])
        print("\n# 与存档逐项比对\n")
        print("\n".join(_render_comparison(payload["comparison"])))
        print("\n整体一致：", "是" if payload["identical"] else "否")
    else:
        payload = _run_text(args.text, args.mode)
        print(payload["trace_text"])
        print("\n最终状态：", json.dumps(payload["final_snapshot"], ensure_ascii=False))

    if args.out:
        _write(args.out, payload)
        print("\n轨迹已写入：", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
