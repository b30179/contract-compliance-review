from pathlib import Path
TARGET = Path(r"D:/ZM/基于多Agent协作的合同合规审查系统/scripts/w46_demo_rehearsal.py")
raw = TARGET.read_bytes(); text = raw.decode("utf-8"); crlf = "\r\n" in text
norm = text.replace("\r\n", "\n")

def rep(old, new, why):
    global norm
    if norm.count(old) != 1:
        raise SystemExit(f"anchor count {norm.count(old)} != 1 for {why}")
    norm = norm.replace(old, new)

rep('    context = browser.new_context(offline=True, viewport={"width": VIEWPORT["w"], "height": VIEWPORT["h"]}, service_workers="block",\n'
    '                                  **({"record_video_dir": str(VIDEO["dir"])} if VIDEO["dir"] else {}))',
    '    context = browser.new_context(offline=True, viewport={"width": VIEWPORT["w"], "height": VIEWPORT["h"]}, service_workers="block",\n'
    '                                  **({"record_video_dir": str(VIDEO["dir"]),\n'
    '                                      "record_video_size": {"width": VIEWPORT["w"], "height": VIEWPORT["h"]}}\n'
    '                                     if VIDEO["dir"] else {}))',
    "offline context video size")

rep('            context = browser.new_context(viewport={"width": VIEWPORT["w"], "height": VIEWPORT["h"]}, accept_downloads=True,\n'
    '                                          service_workers="block",\n'
    '                                          **({"record_video_dir": str(VIDEO["dir"])} if VIDEO["dir"] else {}))',
    '            context = browser.new_context(viewport={"width": VIEWPORT["w"], "height": VIEWPORT["h"]}, accept_downloads=True,\n'
    '                                          service_workers="block",\n'
    '                                          **({"record_video_dir": str(VIDEO["dir"]),\n'
    '                                              "record_video_size": {"width": VIEWPORT["w"], "height": VIEWPORT["h"]}}\n'
    '                                             if VIDEO["dir"] else {}))',
    "main context video size")

out = norm.replace("\n", "\r\n") if crlf else norm
TARGET.write_bytes(out.encode("utf-8"))
print("patched video size")
