"""账户入口、同源返回路径与账户维护接口。"""
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from src.persistence.database import StoreError
from src.ui.account_bar import ACCOUNT_JS, IDENTITY_HTML, IDENTITY_JS, auth_forms
from src.ui.navigation import LIBRARY_PATH, NAVIGATION

REFRESH_COOKIE = "contract_refresh"
_WORKSPACE_PATHS = {path.rstrip("/"): (key, path) for key, path, _ in NAVIGATION}
_RETURN_PARAMS = {key: {"review_id"} for key in ("auth-library", "review", "report", "collaboration")}
_RETURN_PARAMS["version-diff"] = {"left_id", "right_id"}


def account_target(value):
    """仅保留工作台已知页面和业务参数，最终权限仍由目标页判定。"""
    if not isinstance(value, str) or len(value) > 768 or any(ord(char) < 32 or char == "\\" for char in value):
        return LIBRARY_PATH
    try:
        parsed = urlsplit(value)
        route = _WORKSPACE_PATHS.get(parsed.path.rstrip("/"))
        if not route or not value.startswith("/ui/") or parsed.netloc or parsed.scheme:
            return LIBRARY_PATH
        pairs = parse_qsl(parsed.query, max_num_fields=8)
    except ValueError:
        return LIBRARY_PATH
    key, path = route
    allowed_keys = _RETURN_PARAMS.get(key, ())
    query = {"tab": "claim"} if path == LIBRARY_PATH and ("tab", "claim") in pairs else {}
    for key, item in pairs:
        if key in allowed_keys and item.isascii() and len(item) <= 128 and all(char.isalnum() or char in "-_." for char in item):
            query[key] = item
    return path + ("?" + urlencode(query) if query else "")


def register_account_routes(app, facade, credentials, auth_response):
    def no_store(payload):
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    @app.get("/api/auth/security")
    def security():
        return no_store(facade.auth.security_status())

    @app.post("/api/auth/verification/request")
    def request_verification(request: Request):
        principal = facade.principal(request)
        if principal.kind != "user":
            raise StoreError(401, "login_required", "请先登录，再申请邮箱验证。")
        return no_store(facade.auth.request_email_verification(principal))

    @app.post("/api/auth/verification/confirm")
    async def confirm_verification(request: Request):
        payload = await credentials(request)
        return no_store(facade.auth.verify_email(payload.get("token")))

    @app.post("/api/auth/password-reset/request")
    async def request_reset(request: Request):
        payload = await credentials(request)
        return no_store(facade.auth.request_password_reset(payload.get("email")))

    @app.post("/api/auth/password-reset/confirm")
    async def confirm_reset(request: Request):
        payload = await credentials(request)
        result = facade.auth.reset_password(payload.get("token"), payload.get("password"))
        response = no_store(result)
        response.delete_cookie("contract_auth", path="/")
        response.delete_cookie(REFRESH_COOKIE, path="/api/auth")
        return response

    @app.post("/api/auth/refresh")
    def refresh(request: Request):
        token = request.cookies.get(REFRESH_COOKIE)
        if not token:
            raise StoreError(401, "refresh_required", "没有可续期的登录，请重新登录。")
        result = facade.auth.refresh(token)
        return auth_response(request, result, {}, force_json=True)

    @app.get("/account", response_class=HTMLResponse)
    @app.get("/account/security", response_class=HTMLResponse)
    def account_page(request: Request, mode: str = "login", next: str = ""):
        return render_account_page(mode=mode, target=next, member=facade.identity(request)["kind"] == "user")


def render_account_page(*, mode, target, member=False, error="", email="", status_code=200):
    identity_script = "(function(element){" + IDENTITY_JS + "})(document.getElementById('account-identity'));"
    controls_script = "(function(element){" + ACCOUNT_JS + "})(document.getElementById('account-controls'));"
    target = account_target(target)
    mode = "register" if mode == "register" else "login"
    instructions = ("登录后进入认领页。请确认将本浏览器的游客记录转入当前账户。"
                    if target.startswith(LIBRARY_PATH + "?tab=claim")
                    else "登录后可在合同资料库回看报告、对比版本，并管理履约事项。")
    content = ACCOUNT_HTML.replace("<!--ACCOUNT_CSS-->", ACCOUNT_CSS)
    content = content.replace("<!--ACCOUNT_IDENTITY-->", IDENTITY_HTML)
    content = content.replace("<!--ACCOUNT_INSTRUCTIONS-->", instructions)
    content = content.replace("<!--ACCOUNT_SCRIPTS-->", "<script>" + identity_script + controls_script + "</script>")
    content = content.replace("<!--ACCOUNT_FORMS-->", auth_forms(mode=mode, target=target, member=member,
                                                                  error=error, email=email))
    return HTMLResponse(content, status_code=status_code, headers={"Cache-Control": "no-store"})


ACCOUNT_CSS = Path(__file__).resolve().parents[1].joinpath("ui", "account.css").read_text(encoding="utf-8")
ACCOUNT_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>账户中心｜合同合规审查</title>
<style><!--ACCOUNT_CSS--></style></head>
<body>
<header class="account-topbar">
  <a class="account-wordmark" href="/ui/01-dashboard/">合同合规审查系统</a>
  <div id="account-identity"><!--ACCOUNT_IDENTITY--></div>
</header>
<main class="account-main">
  <a class="account-back" href="/ui/08-auth-library/">← 返回合同资料库</a>
  <div class="account-layout">
    <aside class="account-guide" aria-labelledby="account-guide-title">
      <h2 id="account-guide-title">审查与合同管理</h2>
      <p><!--ACCOUNT_INSTRUCTIONS--></p>
      <hr>
      <h3>先审查一份合同</h3>
      <p>游客也可以上传合同和查看报告。需要长期留存时，登录并确认认领。</p>
      <a class="account-guest" href="/ui/02-upload/">直接上传合同 <span aria-hidden="true">→</span></a>
    </aside>
    <div id="account-controls"><!--ACCOUNT_FORMS--></div>
  </div>
</main><!--ACCOUNT_SCRIPTS-->
</body></html>"""
