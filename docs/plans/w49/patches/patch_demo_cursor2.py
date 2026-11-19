from pathlib import Path
TARGET = Path(r"D:/ZM/基于多Agent协作的合同合规审查系统/scripts/w46_demo_rehearsal.py")
raw = TARGET.read_bytes(); text = raw.decode("utf-8"); crlf = "\r\n" in text
norm = text.replace("\r\n", "\n")

def rep(old, new, why):
    global norm
    if norm.count(old) != 1:
        raise SystemExit(f"anchor count != 1 for {why}")
    norm = norm.replace(old, new)

rep('        if VIDEO["dir"]:\n'
    '            from playwright.sync_api import Page as _Page\n'
    '            _original_click = _Page.click\n',
    '        if VIDEO["dir"]:\n'
    '            from playwright.sync_api import Page as _Page\n'
    '            from playwright.sync_api import Locator as _Locator\n'
    '            _original_click = _Page.click\n'
    '            _original_locator_click = _Locator.click\n'
    '\n'
    '            def _locator_click_with_cursor(self, **kwargs):\n'
    '                try:\n'
    '                    box = self.bounding_box(timeout=4000)\n'
    '                    if box:\n'
    '                        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=14)\n'
    '                        self.page.wait_for_timeout(300)\n'
    '                except Exception:\n'
    '                    pass\n'
    '                return _original_locator_click(self, **kwargs)\n'
    '\n'
    '            _Locator.click = _locator_click_with_cursor\n',
    "locator cursor")

out = norm.replace("\n", "\r\n") if crlf else norm
TARGET.write_bytes(out.encode("utf-8"))
print("patched")
