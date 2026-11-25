"""工作台身份条及统一账户页的同源会话交互。"""

from html import escape
from urllib.parse import urlencode

from src.ui.navigation import LIBRARY_PATH


def account_link(*, mode="login", target=LIBRARY_PATH):
    params = {}
    if mode == "register":
        params["mode"] = "register"
    if target != LIBRARY_PATH:
        params["next"] = target
    return "/account" + ("?" + urlencode(params) if params else "")

_IDENTITY_STYLE = """
<style>
.account-identity{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:10px;min-height:38px;color:#334155;font:14px/1.5 system-ui,sans-serif}
.account-identity [data-identity-name]{max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:650}
.account-identity a{color:#1e3a8a;font-weight:650;text-underline-offset:4px}
.account-identity form{margin:0}
.account-identity button{font:inherit;border:1px solid #94a3b8;border-radius:7px;background:#fff;color:#1e3a8a;padding:6px 12px;cursor:pointer}
.account-identity :is(a,button):focus-visible,.account-controls :is(a,button,input,summary):focus-visible{outline:3px solid #0f766e;outline-offset:3px}
.account-identity [hidden],.account-controls [hidden]{display:none!important}
.account-identity [data-identity-message]{color:#991b1b}
</style>
"""

IDENTITY_HTML = _IDENTITY_STYLE + """<nav class="account-identity" aria-label="当前账户" data-account-identity>
<span data-identity-name role="status" aria-live="polite">正在读取身份</span>
<a href="/account" data-identity-link>登录 / 注册</a>
<form action="/api/auth/logout" method="post" hidden data-identity-logout><button type="submit">退出</button></form>
<span data-identity-message role="status" aria-live="polite" hidden></span>
</nav>"""

# 登录态继续使用服务端 HttpOnly Cookie。浏览器仅传递 /me 的公开身份。
_SESSION_JS = r"""
const sessionChange = 'contract-review:account-changed';
async function readIdentity() {
  const response = await fetch('/api/auth/me', {credentials:'same-origin', cache:'no-store', headers:{Accept:'application/json'}});
  if (!response.ok) throw new Error('身份暂不可确认，请重试。');
  const identity = await response.json();
  if (identity.kind === 'user' && typeof identity.email === 'string' && identity.email) {
    return {kind:'user', email:identity.email};
  }
  if (identity.kind === 'anonymous') return {kind:'anonymous'};
  throw new Error('身份暂不可确认，请重试。');
}
async function postAccount(path, data={}) {
  const response = await fetch(path, {
    method:'POST', credentials:'same-origin', cache:'no-store', redirect:'manual',
    headers:{Accept:'application/json','Content-Type':'application/json'}, body:JSON.stringify(data)
  });
  // The existing logout endpoint returns a 303 and clears both cookies.
  if (path === '/api/auth/logout' && response.type === 'opaqueredirect') return {};
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.detail?.message || '操作未完成，请重试。');
  return payload;
}
function showStatus(target, message) {
  target.textContent = message;
  target.hidden = !message;
}
function publishIdentity(identity) {
  window.dispatchEvent(new CustomEvent(sessionChange, {detail:identity}));
}
function wireLogout(form, status) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    if (submit.disabled) return;
    submit.disabled = true;
    showStatus(status, '');
    try {
      await postAccount(form.getAttribute('action'));
      const identity = await readIdentity();
      if (identity.kind !== 'anonymous') {
        throw new Error('会话状态暂未更新，请重试。');
      }
      publishIdentity(identity);
      showStatus(status, '已退出登录。');
    } catch (error) {
      showStatus(status, error instanceof SyntaxError ? '请求暂未完成，请重试。' : error.message);
    } finally {
      submit.disabled = false;
    }
  });
}
"""

IDENTITY_JS = _SESSION_JS + r"""
if (!element || element.dataset.identityReady === '1') return;
element.dataset.identityReady = '1';
const root = element.getRootNode();
const nav = element.querySelector('[data-account-identity]');
const label = nav.querySelector('[data-identity-name]');
const link = nav.querySelector('[data-identity-link]');
const logout = nav.querySelector('[data-identity-logout]');
wireLogout(logout, nav.querySelector('[data-identity-message]'));

let lastIdentity;
let requestNumber = 0;
function resetWorkspaceView() {
  const content = root.querySelector('#od-page, #review-tabs');
  if (content) {
    content.hidden = true;
    content.inert = true;
    location.replace('/ui/08-auth-library/');
  }
}
function renderIdentity(identity) {
  const user = identity.kind === 'user';
  const nextIdentity = user ? identity.email : identity.kind;
  const changed = lastIdentity !== undefined && lastIdentity !== nextIdentity;
  lastIdentity = nextIdentity;
  label.textContent = user ? identity.email : '游客';
  if (user) label.title = identity.email;
  else label.removeAttribute('title');
  link.textContent = user ? '账户管理' : '登录 / 注册';
  link.href = user ? '/account/security' : '/account';
  logout.hidden = !user;
  if (changed) resetWorkspaceView();
}
async function refreshIdentity() {
  if (!nav.isConnected) return;
  const request = ++requestNumber;
  try {
    const identity = await readIdentity();
    if (request === requestNumber) renderIdentity(identity);
  } catch {
    if (request !== requestNumber) return;
    label.textContent = '身份暂不可确认';
    label.removeAttribute('title');
    link.textContent = '登录 / 注册';
    link.href = '/account';
    logout.hidden = true;
  }
}
window.addEventListener(sessionChange, event => {
  if (!nav.isConnected) return;
  ++requestNumber;
  renderIdentity(event.detail);
});
window.addEventListener('focus', refreshIdentity);
window.addEventListener('pageshow', refreshIdentity);
refreshIdentity();
"""

_MAINTENANCE_HTML = """
<details id="email-verification" {guest_hidden}><summary>邮箱验证</summary>
<button id="request-verify" class="btn btn-secondary" type="button">向已登录账户发送验证链接</button>
<form id="verify"><label>邮件中的验证令牌<input id="verify-token" autocomplete="off" required></label>
<button class="btn btn-primary" type="submit">确认邮箱验证</button></form></details>
<details id="password-recovery"><summary>找回密码</summary>
<form id="request-reset"><label>注册邮箱<input id="email" type="email" autocomplete="username" required></label>
<button class="btn btn-secondary" type="submit">申请重置链接</button></form>
<form id="reset"><label>邮件中的重置令牌<input id="reset-token" autocomplete="off" required></label>
<label>新密码<input id="password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>
<button class="btn btn-primary" type="submit">重置密码</button></form></details>
<details id="session-renewal"><summary>登录续期</summary>
<button id="refresh" class="btn btn-secondary" type="button">尝试续期登录</button></details>
<p id="status" role="status" aria-live="polite" data-account-status hidden></p>
"""


def auth_forms(*, mode, target, member, error="", email="") -> str:
    def form(action, label, autocomplete):
        selected = action == mode
        hint = '<small id="password-hint">8 到 128 个字符</small>' if action == "register" else ""
        description = ' aria-describedby="password-hint"' if hint else ""
        return (
            f'<form class="od-native-form" action="/api/auth/{action}" method="post" data-session-form'
            + ('' if selected else ' hidden') + '>'
            f'<input type="hidden" name="next" value="{escape(target)}">'
            '<input type="hidden" name="from_account" value="1">'
            f'<label for="{action}-email">邮箱</label>'
            f'<input id="{action}-email" name="login" inputmode="email" required autocomplete="username" '
            f'maxlength="254" value="{escape(email if selected else "")}">'
            f'<label for="{action}-password">密码</label>{hint}'
            f'<input id="{action}-password" type="password" name="password" required '
            f'autocomplete="{autocomplete}" minlength="8" maxlength="128"{description}>'
            f'<button class="btn btn-primary" type="submit">{label}</button></form>'
        )
    tabs = ''.join(
        f'<a href="{escape(account_link(mode=action, target=target))}"'
        + (' aria-current="page"' if mode == action else '') + f'>{label}</a>'
        for action, label in (("login", "登录"), ("register", "注册"))
    )
    title = "登录账户" if mode == "login" else "创建账户"
    error_html = f'<p class="account-error" role="alert">{escape(error)}</p>' if error else ""
    claim_next = target.startswith(LIBRARY_PATH + "?tab=claim")
    after_login = ("继续认领记录" if claim_next else "进入合同资料库"
                   if target == LIBRARY_PATH else "继续使用工作台")
    return (
        '<section class="account-controls" aria-label="账户操作">'
        f'<div data-guest-forms{" hidden" if member else ""}>'
        f'<h1>{title}</h1><nav class="account-mode" aria-label="账户操作方式">{tabs}</nav>'
        + error_html + form("login", "登录", "current-password") + form("register", "注册", "new-password") + '</div>'
        f'<div data-member-panel{"" if member else " hidden"}>'
        '<h1>账户管理</h1><p>当前账户可查看自己的合同与审查报告。</p>'
        f'<a class="btn btn-primary" href="{escape(target)}">{after_login}</a>'
        '<form action="/api/auth/logout" method="post" data-session-form data-session-logout>'
        '<button class="btn btn-secondary" type="submit">退出登录</button></form></div>'
        '<section class="account-maintenance" aria-label="账户维护">'
        + _MAINTENANCE_HTML.format(guest_hidden="" if member else "hidden") + '</section></section>'
    )


ACCOUNT_JS = _SESSION_JS + r"""
if (!element || element.dataset.accountReady === '1') return;
element.dataset.accountReady = '1';
const field = id => element.querySelector('#'+id);
const status = field('status');
const guests = element.querySelector('[data-guest-forms]');
const member = element.querySelector('[data-member-panel]');
const verify = field('email-verification');
wireLogout(element.querySelector('[data-session-logout]'), status);
function renderControls(identity) {
  guests.hidden = identity.kind === 'user';
  member.hidden = !guests.hidden;
  verify.hidden = !guests.hidden && !verify.open;
}
let controlsRequest = 0;
window.addEventListener(sessionChange, event => {
  if (!element.isConnected) return;
  ++controlsRequest;
  renderControls(event.detail);
});
async function syncControls() {
  if (!element.isConnected) return;
  const request = ++controlsRequest;
  try {
    const identity = await readIdentity();
    if (request === controlsRequest) renderControls(identity);
  } catch { /* Keep the form available to retry. */ }
}
window.addEventListener('focus', syncControls);
syncControls();

const fragment = new URLSearchParams(location.hash.slice(1));
const verification = fragment.get('purpose') === 'email_verify';
if (element.id === 'account-controls' && fragment.get('token')) {
  const panel = field(verification ? 'email-verification' : 'password-recovery');
  panel.hidden = false;
  panel.open = true;
  field(verification ? 'verify-token' : 'reset-token').value = fragment.get('token');
  history.replaceState(null, '', location.pathname + location.search);
}
async function maintenance(path, data={}, changesSession=false) {
  try {
    const payload = await postAccount('/api/auth/'+path, data);
    if (changesSession) publishIdentity(await readIdentity());
    showStatus(status, payload.message || payload.status || '操作已完成。');
  } catch (error) {
    showStatus(status, error instanceof SyntaxError ? '请求暂未完成，请重试。' : error.message);
  }
}
field('request-verify').onclick = () => maintenance('verification/request');
field('verify').onsubmit = event => {
  event.preventDefault();
  maintenance('verification/confirm', {token:field('verify-token').value});
  field('verify-token').value = '';
};
field('request-reset').onsubmit = event => {
  event.preventDefault();
  maintenance('password-reset/request', {email:field('email').value});
};
field('reset').onsubmit = event => {
  event.preventDefault();
  maintenance('password-reset/confirm', {token:field('reset-token').value, password:field('password').value}, true);
  field('reset-token').value = '';
  field('password').value = '';
};
field('refresh').onclick = () => maintenance('refresh', {}, true);
"""
