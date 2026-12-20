/* RecipeWise AI – shared helpers */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const App = { user: null, ai: null, prefs: null, cur: '₹' };

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
async function api(method, url, body) {
  const opt = { method, headers: { 'X-Requested-With': 'RecipeWise' }, credentials: 'same-origin' };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(url, opt); } catch (e) { throw new Error('Network error – please check your connection.'); }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON */ }
  if (res.status === 401 && !url.includes('/auth/')) { location.href = '/login?next=' + encodeURIComponent(location.pathname); throw new Error('Please log in.'); }
  if (!res.ok || data.ok === false) { const err = new Error(data.error || `Request failed (${res.status})`); err.status = res.status; throw err; }
  return data;
}
api.get = u => api('GET', u); api.post = (u, b) => api('POST', u, b ?? {}); api.put = (u, b) => api('PUT', u, b ?? {});
api.patch = (u, b) => api('PATCH', u, b ?? {}); api.del = (u, b) => api('DELETE', u, b);
const qs = o => Object.entries(o).filter(([, v]) => v !== '' && v != null).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join('&');

function toast(msg, type = 'success') {
  const w = $('#toasts'); if (!w) return;
  const el = document.createElement('div'); el.className = `toast-lite ${type === 'error' ? 'error' : type === 'warn' ? 'warn' : ''}`;
  el.innerHTML = `<div class="small fw-semibold">${esc(msg)}</div>`; w.appendChild(el);
  setTimeout(() => el.remove(), type === 'error' ? 6000 : 3500);
}
const errToast = e => toast(e.message || 'Something went wrong', 'error');
const money = v => App.cur + Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 0 });
const nf = (v, d = 0) => Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: d });
const debounce = (fn, ms = 350) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const spinner = (t = 'Loading…') => `<div class="spinner-box"><div class="spinner-border text-success mb-2"></div><div>${esc(t)}</div></div>`;
const empty = (emoji, title, sub = '') => `<div class="empty"><div class="em">${emoji}</div><h5 class="mt-2">${esc(title)}</h5><p>${sub}</p></div>`;
const todayStr = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const fmtDate = s => s ? new Date(s + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
const UNITS = ['g', 'kg', 'ml', 'l', 'tsp', 'tbsp', 'cup', 'piece', 'pinch', 'oz', 'lb', 'fl_oz'];
const unitLabel = u => ({ fl_oz: 'fl oz', piece: 'pc' }[u] || u);
const CATS = ['Vegetables', 'Fruits', 'Grains & Cereals', 'Pulses & Legumes', 'Dairy & Eggs', 'Meat & Seafood', 'Spices & Herbs', 'Oils & Condiments', 'Nuts & Dry Fruits', 'Bakery', 'Snacks & Beverages', 'Frozen', 'Other'];
const opts = (list, sel, blank) => (blank != null ? `<option value="">${esc(blank)}</option>` : '') + list.map(x => { const [v, l] = Array.isArray(x) ? x : [x, x]; return `<option value="${esc(v)}" ${String(v) === String(sel) ? 'selected' : ''}>${esc(l)}</option>`; }).join('');

/* fraction display (mirrors server) */
function fmtFrac(x) {
  if (x == null || isNaN(x)) return '';
  if (x < 0.0625) return x > 0 ? 'a pinch' : '0';
  const whole = Math.floor(x), frac = x - whole;
  if (frac < 0.03) return String(whole); if (frac > 0.97) return String(whole + 1);
  const F = [[1, 2, '½'], [1, 3, '⅓'], [2, 3, '⅔'], [1, 4, '¼'], [3, 4, '¾'], [1, 8, '⅛'], [3, 8, '⅜'], [5, 8, '⅝'], [7, 8, '⅞']];
  let best = null, err = 0.03;
  for (const [n, d, ch] of F) { const e = Math.abs(frac - n / d); if (e < err) { best = ch; err = e; } }
  if (best) return whole ? `${whole} ${best}` : best;
  return String(+x.toFixed(2));
}
const fmtQty = (q, unit) => ['tsp', 'tbsp', 'cup', 'piece', 'pinch', 'fl_oz'].includes(unit) ? fmtFrac(q) : String(+(+q).toFixed(q < 100 ? 1 : 0));

/* images */
const MEAL_EMOJI = { Breakfast: '🥞', Lunch: '🍛', Dinner: '🍽️', Snacks: '🥗', Dessert: '🍮' };
function foodEmoji(r) {
  const n = (r.name || '').toLowerCase();
  if (/dosa|upma|poha|paratha|chilla|oats/.test(n)) return '🫓'; if (/pasta|noodle/.test(n)) return /noodle/.test(n) ? '🍜' : '🍝'; if (/rice|pulao|khichdi|biryani/.test(n)) return '🍚';
  if (/soup/.test(n)) return '🥣'; if (/sandwich|toast/.test(n)) return '🥪'; if (/salad|chaat|bowl/.test(n)) return '🥗'; if (/pancake|cookie/.test(n)) return '🥞'; if (/fish/.test(n)) return '🐟'; if (/chicken/.test(n)) return '🍗';
  if (r.meal_type === 'Dessert') return '🍮'; if (r.cuisine === 'Chinese') return '🥡'; if (r.cuisine === 'Italian') return '🍝'; if (r.meal_type === 'Breakfast') return '🥞';
  return r.cuisine === 'Indian' ? '🍛' : (MEAL_EMOJI[r.meal_type] || '🍽️');
}
function imgBlock(r, cls = '') {
  const g = 'g' + (1 + ((r.id || r.name?.length || 0) % 4));
  const ph = `<span class="ph">${foodEmoji(r)}</span>`;
  if (!r.image_url) return `<div class="img-wrap nourl ${g} ${cls}">${ph}</div>`;
  return `<div class="img-wrap ${g} ${cls}"><img loading="lazy" alt="${esc(r.name)}" src="${esc(r.image_url)}" onerror="this.parentNode.classList.add('noimg');this.remove()">${ph}</div>`;
}
const dietDot = d => `<span class="dot ${d === 'non-vegetarian' ? 'nonveg' : d === 'vegan' ? 'vegan' : 'veg'}" title="${esc(d)}"></span>`;

/* modal helper */
function modal({ title = '', body = '', footer = '', size = '', onClose, scroll = true }) {
  const el = document.createElement('div'); el.className = 'modal fade'; el.tabIndex = -1;
  el.innerHTML = `<div class="modal-dialog ${size} ${scroll ? 'modal-dialog-scrollable' : ''} modal-dialog-centered"><div class="modal-content">
    <div class="modal-header"><h5 class="modal-title display-font">${title}</h5><button class="btn-close" data-bs-dismiss="modal"></button></div>
    <div class="modal-body">${body}</div>${footer ? `<div class="modal-footer">${footer}</div>` : ''}</div></div>`;
  document.body.appendChild(el);
  const m = new bootstrap.Modal(el); el.addEventListener('hidden.bs.modal', () => { onClose && onClose(); m.dispose(); el.remove(); });
  m.show();
  return { el, body: $('.modal-body', el), footer: $('.modal-footer', el), close: () => m.hide() };
}
function confirmBox(message, okText = 'Delete', cls = 'btn-danger') {
  return new Promise(res => {
    let done = false;
    const m = modal({ title: 'Please confirm', size: 'modal-sm', body: `<p class="mb-0">${esc(message)}</p>`, footer: `<button class="btn btn-light" data-bs-dismiss="modal">Cancel</button><button class="btn ${cls}" id="cOk">${esc(okText)}</button>`, onClose: () => !done && res(false) });
    $('#cOk', m.el).onclick = () => { done = true; res(true); m.close(); };
  });
}
async function busy(btn, fn) {
  if (!btn) return fn();
  const html = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Working…';
  try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = html; }
}
function aiBadge(res) {
  if (!res) return '';
  if (res.mode === 'ai') return `<span class="ai-badge ai"><i class="bi bi-stars"></i> Generated by AI${res.model ? ' · ' + esc(res.model) : ''}</span>`;
  return `<span class="ai-badge fb"><i class="bi bi-exclamation-triangle"></i> Fallback mode (not AI)</span>` + (res.notice ? `<div class="small text-muted mt-1">${esc(res.notice)}</div>` : '');
}

/* tag input */
function tagInput(host, { placeholder = 'Type and press Enter…', initial = [] } = {}) {
  let tags = [...initial];
  host.classList.add('tag-input');
  const render = () => {
    host.innerHTML = tags.map((t, i) => `<span class="chip">${esc(t)} <button type="button" data-i="${i}" aria-label="remove">×</button></span>`).join('') + `<input type="text" placeholder="${esc(placeholder)}">`;
    const inp = $('input', host);
    const add = () => { inp.value.split(',').map(s => s.trim()).filter(Boolean).forEach(v => { if (!tags.includes(v.toLowerCase()) && tags.length < 40) tags.push(v.toLowerCase()); }); inp.value = ''; render(); $('input', host).focus(); };
    inp.onkeydown = e => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); if (inp.value.trim()) add(); } else if (e.key === 'Backspace' && !inp.value && tags.length) { tags.pop(); render(); $('input', host).focus(); } };
    inp.onblur = () => { if (inp.value.trim()) add(); };
    $$('button', host).forEach(b => b.onclick = () => { tags.splice(+b.dataset.i, 1); render(); });
  };
  render();
  return { get: () => { const i = $('input', host); if (i && i.value.trim()) { i.value.split(',').map(s => s.trim()).filter(Boolean).forEach(v => tags.push(v.toLowerCase())); i.value = ''; render(); } return [...tags]; }, set: t => { tags = [...t]; render(); }, add: v => { if (!tags.includes(v)) { tags.push(v); render(); } } };
}

/* timers + sound + speech */
function beep() {
  try { const c = new (window.AudioContext || window.webkitAudioContext)(); [0, .35, .7].forEach(t => { const o = c.createOscillator(), g = c.createGain(); o.frequency.value = 880; o.connect(g); g.connect(c.destination); g.gain.setValueAtTime(.2, c.currentTime + t); o.start(c.currentTime + t); o.stop(c.currentTime + t + .25); }); } catch (e) { }
}
const Speech = {
  supported: 'speechSynthesis' in window,
  speak(text, { onend } = {}) {
    if (!this.supported) { toast('Text-to-speech is not supported in this browser.', 'warn'); return false; }
    speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(String(text).replace(/[*_#`]/g, '')); u.rate = 0.95; if (onend) u.onend = onend; speechSynthesis.speak(u); return true;
  },
  stop() { if (this.supported) speechSynthesis.cancel(); },
};
function makeTimer(host, { minutes = 0, label = 'Timer', onDone } = {}) {
  let total = Math.round(minutes * 60), left = total, iv = null;
  host.innerHTML = `<div class="timer-card"><div class="small opacity-75 timer-label"></div><div class="t">00:00</div>
   <div class="d-flex gap-2 justify-content-center mt-2"><button class="btn btn-accent btn-sm" data-t="go"><i class="bi bi-play-fill"></i> Start</button><button class="btn btn-light btn-sm" data-t="pause"><i class="bi bi-pause-fill"></i></button><button class="btn btn-light btn-sm" data-t="reset"><i class="bi bi-arrow-counterclockwise"></i></button><button class="btn btn-light btn-sm" data-t="add">+1m</button></div></div>`;
  const card = $('.timer-card', host), t = $('.t', host); $('.timer-label', host).textContent = label;
  const draw = () => { const m = Math.floor(left / 60), s = left % 60; t.textContent = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`; };
  const stop = () => { clearInterval(iv); iv = null; };
  const go = () => { if (iv || left <= 0) return; iv = setInterval(() => { left--; draw(); if (left <= 0) { stop(); card.classList.add('done'); beep(); toast(`${label} finished!`, 'warn'); onDone && onDone(); } }, 1000); };
  host.onclick = e => { const b = e.target.closest('[data-t]'); if (!b) return; const a = b.dataset.t;
    if (a === 'go') go(); else if (a === 'pause') stop(); else if (a === 'reset') { stop(); left = total; card.classList.remove('done'); draw(); } else if (a === 'add') { left += 60; total += 60; card.classList.remove('done'); draw(); } };
  draw();
  return { start: go, stop, set(min) { stop(); total = left = Math.round(min * 60); card.classList.remove('done'); draw(); }, destroy: stop };
}
function downloadJSON(obj, name) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' })); a.download = name; a.click(); URL.revokeObjectURL(a.href);
}

/* Escape closes the top-most modal even when focus was lost by a re-render */
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape' || e.defaultPrevented) return;
  const open = [...document.querySelectorAll('.modal.show')];
  if (!open.length || (e.target.closest && e.target.closest('.modal.show'))) return;
  const inst = bootstrap.Modal.getInstance(open[open.length - 1]); inst && inst.hide();
});
