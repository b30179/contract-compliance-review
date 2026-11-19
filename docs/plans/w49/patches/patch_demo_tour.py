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

rep('VIDEO = {"dir": None, "hold": 0.0, "t0": None}',
    'VIDEO = {"dir": None, "hold": 0.0, "t0": None}\n'
    'VIEWPORT = {"w": 1440, "h": 1000}\n'
    'TOUR = [\n'
    '    ("dashboard", "/ui/01-dashboard/", "工作台总览", ["真实身份作用域的指标与分母"]),\n'
    '    ("upload", "/ui/02-upload/", "上传审查", ["场景选择与上传入口"]),\n'
    '    ("review", "/ui/03-review/", "审查原文", ["条款原文与切片"]),\n'
    '    ("collaboration", "/ui/04-collaboration/", "协作审查", ["多 Agent 留痕与回放"]),\n'
    '    ("report", "/ui/05-report/", "合规报告", ["规则信号/方向标注/报告正文/技术详情"]),\n'
    '    ("version-diff", "/ui/06-version-diff/", "版本对比", ["两版文本与条款差异"]),\n'
    '    ("analytics", "/ui/07-analytics/", "审查统计", ["五类统计与样本不足提示"]),\n'
    '    ("auth-library", "/ui/08-auth-library/", "合同资料库", ["资料隔离与匿名记录认领"]),\n'
    '    ("obligation", "/ui/09-obligation/", "履约提醒", ["到期日与站内通知"]),\n'
    '    ("human-review", "/ui/10-human-review/", "人工复核", ["双人标注与仲裁入口"]),\n'
    ']\n'
    'TOUR_SLUGS = {key: slug for key, slug, title, steps in TOUR}\n'
    'TOUR_WITH_REVIEW = {"/ui/03-review/", "/ui/04-collaboration/", "/ui/05-report/", "/ui/06-version-diff/"}',
    "TOUR tables")

rep('    context = browser.new_context(offline=True, viewport={"width": 1440, "height": 1000}, service_workers="block",',
    '    context = browser.new_context(offline=True, viewport={"width": VIEWPORT["w"], "height": VIEWPORT["h"]}, service_workers="block",',
    "offline viewport")

rep('            context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True,',
    '            context = browser.new_context(viewport={"width": VIEWPORT["w"], "height": VIEWPORT["h"]}, accept_downloads=True,',
    "main viewport")

rep('        VIDEO["hold"] = float(args.hold_seconds)\n'
    '        original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()',
    '        VIDEO["hold"] = float(args.hold_seconds)\n'
    '        if args.tour:\n'
    '            SCENES.extend((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)\n'
    '        if args.viewport:\n'
    '            width, height = args.viewport.lower().split("x")\n'
    '            VIEWPORT["w"] = int(width)\n'
    '            VIEWPORT["h"] = int(height)\n'
    '        if VIDEO["dir"]:\n'
    '            from playwright.sync_api import Page as _Page\n'
    '            _original_click = _Page.click\n'
    '\n'
    '            def _click_with_cursor(self, selector, **kwargs):\n'
    '                try:\n'
    '                    box = self.locator(selector).first.bounding_box(timeout=4000)\n'
    '                    if box:\n'
    '                        self.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=14)\n'
    '                        self.wait_for_timeout(300)\n'
    '                except Exception:\n'
    '                    pass\n'
    '                return _original_click(self, selector, **kwargs)\n'
    '\n'
    '            _Page.click = _click_with_cursor\n'
    '        original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()',
    "worker tour+viewport+cursor")

rep('    p.add_argument("--hold-seconds",type=float,default=0.0,help=argparse.SUPPRESS)',
    '    p.add_argument("--hold-seconds",type=float,default=0.0,help=argparse.SUPPRESS)\n'
    '    p.add_argument("--tour",action="store_true",help=argparse.SUPPRESS)\n'
    '    p.add_argument("--viewport",type=str,default="",help=argparse.SUPPRESS)',
    "cli tour/viewport")

rep('    if VIDEO["dir"]:\n'
    '        worker_args += ["--video-dir", str(VIDEO["dir"]), "--hold-seconds", str(VIDEO["hold"])]',
    '    if VIDEO["dir"]:\n'
    '        worker_args += ["--video-dir", str(VIDEO["dir"]), "--hold-seconds", str(VIDEO["hold"])]\n'
    '    if args.tour:\n'
    '        worker_args += ["--tour"]\n'
    '    if args.viewport:\n'
    '        worker_args += ["--viewport", args.viewport]',
    "worker args tour")

rep('    VIDEO["hold"] = float(args.hold_seconds)\n'
    '    return command_run(out)',
    '    VIDEO["hold"] = float(args.hold_seconds)\n'
    '    if args.tour:\n'
    '        SCENES.extend((key, title, 1, list(steps), "巡览页") for key, slug, title, steps in TOUR)\n'
    '    return command_run(out)',
    "parent tour")

rep('            finally:\n'
    '                context.close()',
    '                if TOUR_SLUGS:\n'
    '                    for key, slug, title, steps in TOUR:\n'
    '                        with self.scene(len(self.state["scenes"]), ()) as row:\n'
    '                            row["tour_page"] = slug\n'
    '                            target = slug + ("?review_id=" + review_id) if slug in TOUR_WITH_REVIEW else slug\n'
    '                            try:\n'
    '                                page.goto(self.origin + target, wait_until="domcontentloaded", timeout=45000)\n'
    '                                page.wait_for_timeout(3000)\n'
    '                            except Exception as error:\n'
    '                                row["tour_navigation"] = self.safe(str(error))[:200]\n'
    '                            self.capture(page, row)\n'
    '            finally:\n'
    '                context.close()',
    "tour loop")

out = norm.replace("\n", "\r\n") if crlf else norm
TARGET.write_bytes(out.encode("utf-8"))
print("patched", TARGET, "crlf" if crlf else "lf", len(out))
