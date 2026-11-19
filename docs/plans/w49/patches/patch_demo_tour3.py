from pathlib import Path
TARGET = Path(r"D:/ZM/基于多Agent协作的合同合规审查系统/scripts/w46_demo_rehearsal.py")
raw = TARGET.read_bytes(); text = raw.decode("utf-8"); crlf = "\r\n" in text
norm = text.replace("\r\n", "\n")

def rep(old, new, why):
    global norm
    if norm.count(old) != 1:
        raise SystemExit(f"anchor count {norm.count(old)} != 1 for {why}")
    norm = norm.replace(old, new)

rep('VIDEO = {"dir": None, "hold": 0.0, "t0": None}',
    'VIDEO = {"dir": None, "hold": 0.0, "t0": None, "viewport": ""}\nTOUR_ON = {"enabled": False}',
    "TOUR_ON flag")

rep('    if args.tour:\n'
    '        worker_args += ["--tour"]\n'
    '    if args.viewport:\n'
    '        worker_args += ["--viewport", args.viewport]',
    '    if TOUR_ON["enabled"]:\n'
    '        worker_args += ["--tour"]\n'
    '    if VIDEO["viewport"]:\n'
    '        worker_args += ["--viewport", VIDEO["viewport"]]',
    "worker args use flags")

rep('    VIDEO["hold"] = float(args.hold_seconds)\n'
    '    if args.tour:\n'
    '        global SCENES\n'
    '        SCENES = tuple(SCENES) + tuple((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)\n'
    '    return command_run(out)',
    '    VIDEO["hold"] = float(args.hold_seconds)\n'
    '    VIDEO["viewport"] = args.viewport or ""\n'
    '    TOUR_ON["enabled"] = bool(args.tour)\n'
    '    if args.tour:\n'
    '        SCENES = tuple(SCENES) + tuple((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)\n'
    '    return command_run(out)',
    "parent set flags")

out = norm.replace("\n", "\r\n") if crlf else norm
TARGET.write_bytes(out.encode("utf-8"))
print("patched")
