"""Account maintenance endpoints; bearer challenges never appear in responses."""
from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from src.persistence.database import StoreError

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

    @app.get("/account/security", response_class=HTMLResponse)
    def account_page():
        return HTMLResponse(ACCOUNT_HTML, headers={"Cache-Control": "no-store"})


ACCOUNT_HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>账户维护</title>
<style>body{font:16px/1.7 system-ui,sans-serif;color:#1f2937;background:#f8fafc;max-width:760px;margin:40px auto;padding:24px}
section{background:white;border:1px solid #64748b;border-radius:8px;padding:24px;margin:24px 0}h1,h2{color:#0f172a}
button,input{font:inherit;padding:10px;border:1px solid #64748b;border-radius:8px}button{color:white;background:#1e3a8a;cursor:pointer}
label{display:block;margin:12px 0}input{display:block;width:95%}a{color:#1e3a8a}#status{white-space:pre-wrap}</style>
<h1>账户维护</h1><p><a href="/ui/08-auth-library/">返回资料库登录</a></p>
<p>验证或重置链接需通过已配置的邮件通道送达。没有收到链接时，邮箱仍未验证。</p>
<section><h2>邮箱验证</h2><button id="request-verify">向已登录账户发送验证链接</button>
<form id="verify"><label>邮件中的验证令牌<input id="verify-token" autocomplete="off" required></label><button>确认邮箱验证</button></form></section>
<section><h2>找回密码</h2><form id="request-reset"><label>注册邮箱<input id="email" type="email" autocomplete="username" required></label><button>申请重置链接</button></form>
<form id="reset"><label>邮件中的重置令牌<input id="reset-token" autocomplete="off" required></label>
<label>新密码<input id="password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label><button>重置密码</button></form></section>
<section><h2>登录续期</h2><button id="refresh">尝试续期登录</button><p>续期资格已过期或被撤销时，请返回资料库重新登录。</p></section>
<p id="status" role="status" aria-live="polite"></p>
<script>
const field=id=>document.getElementById(id);
const fragment=new URLSearchParams(location.hash.slice(1));
const target=fragment.get('purpose')==='email_verify'?'verify-token':'reset-token';
if(fragment.get('token'))field(target).value=fragment.get('token');
history.replaceState(null,'',location.pathname);
async function send(path,data={}){try{const r=await fetch('/api/auth/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
const p=await r.json();field('status').textContent=p.message||p.detail?.message||p.status||'操作已返回，请核对账户状态。';}
catch{field('status').textContent='请求暂未完成，请稍后重试。';}}
field('request-verify').onclick=()=>send('verification/request');
field('verify').onsubmit=e=>{e.preventDefault();send('verification/confirm',{token:field('verify-token').value});field('verify-token').value='';};
field('request-reset').onsubmit=e=>{e.preventDefault();send('password-reset/request',{email:field('email').value});};
field('reset').onsubmit=e=>{e.preventDefault();send('password-reset/confirm',{token:field('reset-token').value,password:field('password').value});field('password').value='';field('reset-token').value='';};
field('refresh').onclick=()=>send('refresh');
</script></html>"""
