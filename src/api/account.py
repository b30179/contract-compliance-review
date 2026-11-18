"""Account entry and maintenance endpoints."""
from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from src.persistence.database import StoreError
from src.ui.account_bar import ACCOUNT_JS, IDENTITY_HTML, IDENTITY_JS, auth_forms

REFRESH_COOKIE = "contract_refresh"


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
    def account_page():
        identity_script = "(function(element){" + IDENTITY_JS + "})(document.getElementById('account-identity'));"
        controls_script = "(function(element){" + ACCOUNT_JS + "})(document.getElementById('account-controls'));"
        content = ACCOUNT_HTML.replace("<!--ACCOUNT_IDENTITY-->", IDENTITY_HTML)
        content = content.replace("<!--ACCOUNT_FORMS-->", auth_forms())
        content = content.replace("<!--ACCOUNT_SCRIPTS-->", "<script>" + identity_script + controls_script + "</script>")
        return HTMLResponse(content, headers={"Cache-Control": "no-store"})


ACCOUNT_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>登录注册与账户维护</title>
<style>
:root{color-scheme:light}
body{font:16px/1.6 system-ui,sans-serif;color:#1f2937;background:#f8fafc;max-width:820px;margin:24px auto;padding:0 24px 32px}
main{border-top:1px solid #cbd5e1;margin-top:16px;padding-top:18px}
h1{color:#0f172a;margin:0;font-size:28px}
a{color:#1e3a8a;text-underline-offset:3px}
.btn{font:inherit;padding:8px 14px;border:1px solid #1e3a8a;border-radius:7px;cursor:pointer}
.btn-primary{color:white;background:#1e3a8a}
.btn-secondary{color:#1e3a8a;background:#fff}
.btn:disabled{opacity:.65;cursor:wait}
a:focus-visible{outline:3px solid #0f766e;outline-offset:3px}
</style></head>
<body>
<div id="account-identity"><!--ACCOUNT_IDENTITY--></div>
<main>
<h1>登录注册与账户维护</h1>
<p><a href="/ui/08-auth-library/">返回个人合同库</a></p>
<div id="account-controls"><!--ACCOUNT_FORMS--></div>
</main><!--ACCOUNT_SCRIPTS-->
</body></html>"""
