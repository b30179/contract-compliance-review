from pathlib import Path
TARGET = Path(r"D:/ZM/基于多Agent协作的合同合规审查系统/scripts/w46_demo_rehearsal.py")
raw = TARGET.read_bytes(); text = raw.decode("utf-8"); crlf = "\r\n" in text
norm = text.replace("\r\n", "\n")

def rep(old, new, why):
    global norm
    if norm.count(old) != 1:
        raise SystemExit(f"anchor count {norm.count(old)} != 1 for {why}")
    norm = norm.replace(old, new)

rep('def main(argv=None):\n    p = argparse.ArgumentParser(description=__doc__)',
    'def main(argv=None):\n    global SCENES\n    p = argparse.ArgumentParser(description=__doc__)',
    "global SCENES")

rep('        if args.tour:\n'
    '            SCENES.extend((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)',
    '        if args.tour:\n'
    '            SCENES = tuple(SCENES) + tuple((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)',
    "worker tour extend")

rep('    if args.tour:\n'
    '        SCENES.extend((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)',
    '    if args.tour:\n'
    '        SCENES = tuple(SCENES) + tuple((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)',
    "parent tour extend")

out = norm.replace("\n", "\r\n") if crlf else norm
TARGET.write_bytes(out.encode("utf-8"))
print("patched")
