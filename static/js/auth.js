const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
async function api(url, body) {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'RecipeWise' }, body: JSON.stringify(body), credentials: 'same-origin' });
  let d = {}; try { d = await res.json(); } catch (e) { }
  if (!res.ok || d.ok === false) throw new Error(d.error || 'Request failed');
  return d;
}
const params = new URLSearchParams(location.search);
const next = (() => { const n = params.get('next') || '/app'; return n.startsWith('/') && !n.startsWith('//') ? n : '/app'; })();
const view = $('#view');
function alertBox(msg, type = 'danger') { return `<div class="alert alert-${type} py-2 small">${msg}</div>`; }
function pwToggle() { document.querySelectorAll('[data-pw]').forEach(b => b.onclick = () => { const i = $(b.dataset.pw); i.type = i.type === 'password' ? 'text' : 'password'; b.innerHTML = `<i class="bi bi-eye${i.type === 'password' ? '' : '-slash'}"></i>`; }); }
function pwField(id, label, ac) { return `<div class="mb-3"><label class="form-label" for="${id}">${label}</label><div class="input-group"><input class="form-control" style="border-top-right-radius:0;border-bottom-right-radius:0" type="password" id="${id}" autocomplete="${ac}" required><button class="btn btn-outline-secondary" style="border-radius:0 12px 12px 0" type="button" data-pw="#${id}" tabindex="-1"><i class="bi bi-eye"></i></button></div></div>`; }
function submitting(form, fn) {
  form.onsubmit = async e => { e.preventDefault(); const b = $('button[type=submit]', form); const h = b.innerHTML; b.disabled = true; b.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';
    try { await fn(); } catch (err) { $('#msg').innerHTML = alertBox(esc(err.message)); } finally { b.disabled = false; b.innerHTML = h; } };
}
function login() {
  document.title = 'Log in – RecipeWise AI';
  view.innerHTML = `<h2 class="display-font">Welcome back 👋</h2><p class="text-muted">Log in to your kitchen.</p><div id="msg">${params.get('reset') ? alertBox('Password updated. Please log in.', 'success') : ''}</div>
  <form id="f"><div class="mb-3"><label class="form-label" for="email">Email</label><input class="form-control" type="email" id="email" autocomplete="email" required></div>${pwField('pw', 'Password', 'current-password')}
  <div class="d-flex justify-content-between mb-3"><span></span><a href="/forgot-password" class="small">Forgot password?</a></div>
  <button class="btn btn-primary w-100" type="submit">Log in</button></form><p class="text-center mt-4 small">New here? <a href="/register">Create an account</a></p>`;
  pwToggle();
  submitting($('#f'), async () => { await api('/api/auth/login', { email: $('#email').value, password: $('#pw').value }); location.href = next; });
}
function register() {
  document.title = 'Sign up – RecipeWise AI';
  view.innerHTML = `<h2 class="display-font">Create your account</h2><p class="text-muted">Free forever for home cooks.</p><div id="msg"></div>
  <form id="f"><div class="mb-3"><label class="form-label" for="name">Your name</label><input class="form-control" id="name" autocomplete="name" minlength="2" maxlength="100" required></div>
  <div class="mb-3"><label class="form-label" for="email">Email</label><input class="form-control" type="email" id="email" autocomplete="email" required></div>${pwField('pw', 'Password', 'new-password')}
  <div class="form-text mb-3 mt-n2">At least 8 characters with a letter and a number.</div>
  <button class="btn btn-accent w-100" type="submit">Create account</button></form><p class="text-center mt-4 small">Already registered? <a href="/login">Log in</a></p>`;
  pwToggle();
  submitting($('#f'), async () => { await api('/api/auth/register', { name: $('#name').value, email: $('#email').value, password: $('#pw').value }); location.href = '/app'; });
}
function forgot() {
  document.title = 'Forgot password – RecipeWise AI';
  view.innerHTML = `<h2 class="display-font">Forgot your password?</h2><p class="text-muted">Enter your email and we'll send a reset link.</p><div id="msg"></div>
  <form id="f"><div class="mb-3"><label class="form-label" for="email">Email</label><input class="form-control" type="email" id="email" required></div><button class="btn btn-primary w-100" type="submit">Send reset link</button></form>
  <p class="text-center mt-4 small"><a href="/login">Back to log in</a></p>`;
  submitting($('#f'), async () => {
    const d = await api('/api/auth/forgot-password', { email: $('#email').value });
    let html = alertBox(esc(d.data.message), 'success');
    if (d.reset_link) html += alertBox(`<b>Demo mode:</b> ${esc(d.demo_notice)}<br><a href="${esc(d.reset_link)}">Open reset link</a>`, 'warning');
    $('#msg').innerHTML = html;
  });
}
function reset() {
  document.title = 'Reset password – RecipeWise AI';
  const token = params.get('token') || '';
  view.innerHTML = `<h2 class="display-font">Choose a new password</h2><div id="msg">${token ? '' : alertBox('This link is missing its token. Request a new reset link.')}</div>
  <form id="f">${pwField('pw', 'New password', 'new-password')}<div class="form-text mb-3 mt-n2">At least 8 characters with a letter and a number.</div><button class="btn btn-primary w-100" type="submit">Update password</button></form>`;
  pwToggle();
  submitting($('#f'), async () => { await api('/api/auth/reset-password', { token, password: $('#pw').value }); location.href = '/login?reset=1'; });
}
({ '/login': login, '/register': register, '/forgot-password': forgot, '/reset-password': reset }[location.pathname] || login)();
