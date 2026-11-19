from pathlib import Path

TARGET = Path(r"D:/ZM/基于多Agent协作的合同合规审查系统/scripts/w46_demo_rehearsal.py")
raw = TARGET.read_bytes()
text = raw.decode("utf-8")
crlf = "\r\n" in text
norm = text.replace("\r\n", "\n")

def rep(old, new, why):
    global norm
    count = norm.count(old)
    if count != 1:
        raise SystemExit(f"anchor count {count} != 1 for {why}")
    norm = norm.replace(old, new)

rep("SCENES = (",
    'VIDEO = {"dir": None, "hold": 0.0, "t0": None}\n\n\nSCENES = (',
    "VIDEO dict")

rep('    context = browser.new_context(offline=True, viewport={"width": 1440, "height": 1000}, service_workers="block")',
    '    context = browser.new_context(offline=True, viewport={"width": 1440, "height": 1000}, service_workers="block",\n'
    '                                  **({"record_video_dir": str(VIDEO["dir"])} if VIDEO["dir"] else {}))',
    "offline_view context")

rep('            context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True,\n'
    '                                          service_workers="block")',
    '            context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True,\n'
    '                                          service_workers="block",\n'
    '                                          **({"record_video_dir": str(VIDEO["dir"])} if VIDEO["dir"] else {}))\n'
    '            if VIDEO["dir"]:\n'
    '                VIDEO["t0"] = time.perf_counter()',
    "main context")

rep('        self.state["scenes"].append(row)\n'
    '        print(f"{index+1}/8 {title}", flush=True)',
    '        self.state["scenes"].append(row)\n'
    '        if VIDEO["t0"] is not None:\n'
    '            row["video_t_start"] = round(time.perf_counter() - VIDEO["t0"], 3)\n'
    '        print(f"{index+1}/8 {title}", flush=True)',
    "scene start")

rep('        finally:\n'
    '            row.setdefault("seconds", round(time.perf_counter() - began, 3))\n'
    '            self.save()\n',
    '        finally:\n'
    '            row.setdefault("seconds", round(time.perf_counter() - began, 3))\n'
    '            if VIDEO["t0"] is not None:\n'
    '                row["video_t_end"] = round(time.perf_counter() - VIDEO["t0"], 3)\n'
    '            self.save()\n'
    '        if VIDEO["hold"]:\n'
    '            time.sleep(float(VIDEO["hold"]))\n',
    "scene end + hold")

rep('    p.add_argument("--out-dir",type=Path,default=ROOT/EVIDENCE/"W46")',
    '    p.add_argument("--out-dir",type=Path,default=ROOT/EVIDENCE/"W46")\n'
    '    p.add_argument("--video-dir",type=Path,help=argparse.SUPPRESS)\n'
    '    p.add_argument("--hold-seconds",type=float,default=0.0,help=argparse.SUPPRESS)',
    "cli args")

rep('    if args.worker:\n'
    '        original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()',
    '    if args.worker:\n'
    '        if args.video_dir:\n'
    '            VIDEO["dir"] = args.video_dir.resolve()\n'
    '        VIDEO["hold"] = float(args.hold_seconds)\n'
    '        original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()',
    "worker video args")

rep('    runner.job(log, ["scripts/w46_demo_rehearsal.py", "--worker", str(worker),\n'
    '                     "--scan-pdf", pre["inputs"]["scan"]["path"], "--ocr-threads",\n'
    '                     os.environ.get(OCR_THREADS_VARIABLE, "4")], project)',
    '    worker_args = ["scripts/w46_demo_rehearsal.py", "--worker", str(worker),\n'
    '                   "--scan-pdf", pre["inputs"]["scan"]["path"], "--ocr-threads",\n'
    '                   os.environ.get(OCR_THREADS_VARIABLE, "4")]\n'
    '    if VIDEO["dir"]:\n'
    '        worker_args += ["--video-dir", str(VIDEO["dir"]), "--hold-seconds", str(VIDEO["hold"])]\n'
    '    runner.job(log, worker_args, project)',
    "worker command")

rep('    return command_run(out)',
    '    if args.video_dir:\n'
    '        VIDEO["dir"] = args.video_dir.resolve()\n'
    '    VIDEO["hold"] = float(args.hold_seconds)\n'
    '    return command_run(out)',
    "parent video args")

out = norm.replace("\n", "\r\n") if crlf else norm
TARGET.write_bytes(out.encode("utf-8"))
print("patched", TARGET, "crlf" if crlf else "lf", len(out))
