"""Shared same-origin controls for the workspace and the standalone account page."""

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
<span aria-hidden="true">·</span>
<a href="/account" data-identity-link>登录 / 注册</a>
<form action="/api/auth/logout" method="post" hidden data-identity-logout><button type="submit">退出</button></form>
<span data-identity-message role="status" aria-live="polite" hidden></span>
</nav>"""

# Only the server's HttpOnly cookies carry the session. The browser event
# carries the public identity returned by /me so separate blocks update together.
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
function wireSessionForm(form, status) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    if (submit.disabled) return;
    const password = form.elements.namedItem('password');
    const login = form.elements.namedItem('login');
    const path = form.getAttribute('action');
    const loggingOut = path === '/api/auth/logout';
    submit.disabled = true;
    showStatus(status, '');
    try {
      await postAccount(path, loggingOut ? {} : {login:login.value, password:password.value});
      const identity = await readIdentity();
      if (identity.kind !== (loggingOut ? 'anonymous' : 'user')) {
        throw new Error('会话状态暂未更新，请重试。');
      }
      publishIdentity(identity);
      if (status.hasAttribute('data-account-status')) {
        showStatus(status, loggingOut ? '已退出登录。' : (path.endsWith('/register') ? '注册成功，已登录。' : '已登录。'));
      }
    } catch (error) {
      showStatus(status, error instanceof SyntaxError ? '请求暂未完成，请重试。' : error.message);
    } finally {
      if (password) password.value = '';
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
wireSessionForm(logout, nav.querySelector('[data-identity-message]'));

let lastIdentity;
let requestNumber = 0;
function resetWorkspaceView() {
  const libraryRefresh = root.querySelector('#library-session-refresh button, button#library-session-refresh');
  if (libraryRefresh) {
    libraryRefresh.click();
    return;
  }
  // Legacy pages have no in-place loader for every panel. Stop showing the
  // previous identity's workspace without reloading the current document.
  const content = root.querySelector('#od-page, #review-tabs');
  if (!content || content.inert) return;
  content.inert = true;
  content.style.display = 'none';
  const notice = document.createElement('p');
  notice.setAttribute('role', 'status');
  notice.textContent = '身份已更新。';
  const library = document.createElement('a');
  library.href = '/ui/08-auth-library/';
  library.textContent = '打开合同资料库';
  notice.append(' ', library);
  content.before(notice);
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
    logout.hidden = true;
  }
}
function placeIdentity() {
  const target = root.querySelector('.topbar-meta');
  const libraryPage = location.pathname.replace(/\/$/, '') === '/ui/08-auth-library';
  const tabs = root.querySelector('#workspace-library-tabs');
  if (tabs) {
    // Preserve the original Gradio label in the config and the account id.
    // The rendered tab exposes the current label to keyboard/AT and visitors.
    for (const tab of tabs.querySelectorAll('[role="tab"]')) {
      if (tab.textContent.trim() === '登录/注册') tab.textContent = '账户';
    }
  }
  if (!target) return false;
  if (nav.parentNode !== target) target.append(nav);
  return !libraryPage || Boolean(tabs && Array.from(tabs.querySelectorAll('[role="tab"]')).some(
    tab => tab.textContent.trim() === '账户'
  ));
}
if (element.id !== 'account-identity' && !placeIdentity()) {
  const observer = new MutationObserver(() => { if (placeIdentity()) observer.disconnect(); });
  observer.observe(root, {childList:true,subtree:true});
  setTimeout(() => observer.disconnect(), 10000);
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

_CONTROLS_STYLE = """
<style>
.account-controls .account-forms{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr));gap:18px}
.account-controls .od-native-form,.account-controls details{border:1px solid #cbd5e1;border-radius:9px;background:#fff;padding:18px;margin:0}
.account-controls details{margin-top:12px}
.account-controls summary{cursor:pointer;color:#1e3a8a;font-weight:650}
.account-controls h3{margin:0 0 12px;color:#0f172a}
.account-controls label{display:block;margin:10px 0;color:#1e293b;font-weight:550}
.account-controls input:not([type=hidden]){display:block;width:100%;box-sizing:border-box;padding:9px 10px;border:1px solid #64748b;border-radius:6px;background:#fff;color:#0f172a;font:inherit}
.account-controls .btn{margin-top:6px}
.account-controls [data-account-status]{margin:.75em 0;color:#334155}
.account-controls [data-session-logout]{margin:.6em 0}
.account-controls .helper{font-size:14px;color:#475569}
</style>
"""

_MAINTENANCE_HTML = """
<details id="email-verification"><summary>邮箱验证</summary>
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
<p class="helper">验证和重置链接通过已配置的邮件通道送达。</p>
"""


def auth_forms() -> str:
    def form(action, label, autocomplete):
        return (
            f'<form class="od-native-form" action="/api/auth/{action}" method="post" data-session-form>'
            '<input type="hidden" name="next" value="/ui/08-auth-library/">'
            f'<h3>{label}</h3><label>登录名<input name="login" required autocomplete="username" maxlength="254"></label>'
            f'<label>密码<input type="password" name="password" required autocomplete="{autocomplete}" '
            f'minlength="8" maxlength="128"></label><button class="btn btn-primary" type="submit">{label}</button></form>'
        )
    return (
        _CONTROLS_STYLE + '<section class="account-controls" aria-label="账户操作">'
        '<div class="account-forms" data-guest-forms>' + form("login", "登录", "current-password")
        + form("register", "注册", "new-password") + '</div>'
        '<form action="/api/auth/logout" method="post" data-session-form data-session-logout hidden>'
        '<button class="btn btn-secondary" type="submit">退出登录</button></form>'
        '<p id="status" role="status" aria-live="polite" data-account-status hidden></p>'
        + _MAINTENANCE_HTML + '</section>'
    )


ACCOUNT_JS = _SESSION_JS + r"""
if (!element || element.dataset.accountReady === '1') return;
element.dataset.accountReady = '1';
const field = id => element.querySelector('#'+id);
const status = field('status');
const guests = element.querySelector('[data-guest-forms]');
const logout = element.querySelector('[data-session-logout]');
function renderControls(identity) {
  guests.hidden = identity.kind === 'user';
  logout.hidden = !guests.hidden;
}
for (const form of element.querySelectorAll('form[data-session-form]')) wireSessionForm(form, status);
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
  field(verification ? 'email-verification' : 'password-recovery').open = true;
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
