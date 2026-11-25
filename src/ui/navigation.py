"""工作台页面路径与导航标签。"""

LIBRARY_PATH = "/ui/08-auth-library/"
NAVIGATION = (
    ("dashboard", "/ui/01-dashboard/", "工作台总览"),
    ("upload", "/ui/02-upload/", "上传审查"),
    ("review", "/ui/03-review/", "审查原文"),
    ("collaboration", "/ui/04-collaboration/", "协作审查"),
    ("report", "/ui/05-report/", "合规报告"),
    ("version-diff", "/ui/06-version-diff/", "版本对比"),
    ("analytics", "/ui/07-analytics/", "审查统计"),
    ("auth-library", LIBRARY_PATH, "合同资料库"),
    ("obligation", "/ui/09-obligation/", "履约提醒"),
    ("human-review", "/ui/10-human-review/", "人工复核"),
)
