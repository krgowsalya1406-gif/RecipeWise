/* Router + app shell */
const TITLES = { dashboard: 'Dashboard', generator: 'AI Recipe Generator', explore: 'Explore Recipes', portion: 'Portion Calculator', pantry: 'Smart Pantry', planner: 'Meal Planner', nutrition: 'Nutrition Tracker', grocery: 'Grocery Manager', assistant: 'AI Chef Assistant', favourites: 'My Favourites', fridge: 'AI Fridge Scanner', receipts: 'Receipt Scanner', importer: 'Recipe Importer', family: 'Family Profiles', regional: 'Regional Cuisine', ideas: 'Cooking Ideas', waste: 'Food Waste Dashboard', community: 'Recipe Community', profile: 'My Profile', settings: 'Settings' };
function setUserBox() {
  if (!App.user) return;
  $('#uName').textContent = App.user.name; $('#uAvatar').textContent = App.user.profile?.avatar_emoji || '🧑‍🍳';
}
function updateBadge(a) {
  const n = a.expired.length + a.expiring.length + a.low.length, b = $('#pantryBadge');
  b.textContent = n; b.classList.toggle('d-none', !n);
}
let renderToken = 0;
async function route() {
  const page = (location.hash.slice(2).split('?')[0]) || 'dashboard';
  const name = Pages[page] ? page : 'dashboard';
  const token = ++renderToken;
  if (window.pageCleanup) { try { window.pageCleanup(); } catch (e) { } window.pageCleanup = null; }
  window.onFavChange = null;
  $$('.modal.show').forEach(m => { const i = bootstrap.Modal.getInstance(m); i && i.hide(); });
  $$('#nav .nav-link').forEach(a => a.classList.toggle('active', a.dataset.page === name));
  $('#pageTitle').textContent = TITLES[name]; document.title = `${TITLES[name]} – RecipeWise AI`;
  $('#sidebar').classList.remove('open'); $('#backdrop').classList.remove('show');
  window.refreshPage = () => route();
  const root = document.createElement('div'); $('#view').replaceChildren(root); root.innerHTML = spinner();
  try { await Pages[name](root); }
  catch (e) { if (token === renderToken) root.innerHTML = `<div class="card-soft">${empty('😕', 'Something went wrong', esc(e.message))}<div class="text-center"><button class="btn btn-primary" onclick="route()">Try again</button></div></div>`; console.error(e); }
  if (token === renderToken) scrollTo(0, 0);
}
window.refreshPage = () => route();
async function boot() {
  try {
    const me = await api.get('/api/auth/me');
    if (!me.authenticated) return location.href = '/login?next=/app';
    App.user = me.data; App.ai = me.ai; App.prefs = me.data.preferences; App.cur = App.prefs.currency || '₹';
  } catch (e) { return location.href = '/login'; }
  setUserBox();
  $('#aiStatus').innerHTML = App.ai.configured ? `<span class="ai-badge ai d-none d-md-inline-flex"><i class="bi bi-stars"></i> AI · ${esc(App.ai.model)}</span>` : `<a href="#/settings" class="ai-badge fb d-none d-md-inline-flex" title="No AI API key configured – features run in labelled fallback mode"><i class="bi bi-exclamation-triangle"></i> Fallback mode</a>`;
  $('#logoutBtn').onclick = async () => { try { await api.post('/api/auth/logout'); } finally { location.href = '/'; } };
  $('#menuBtn').onclick = () => { $('#sidebar').classList.add('open'); $('#backdrop').classList.add('show'); };
  $('#backdrop').onclick = () => { $('#sidebar').classList.remove('open'); $('#backdrop').classList.remove('show'); };
  $('#quickAdd').onclick = () => openRecipeForm(null, () => { if (location.hash.startsWith('#/explore')) route(); else location.hash = '#/explore'; });
  api.get('/api/pantry/alerts').then(r => updateBadge(r.data)).catch(() => { });
  window.addEventListener('hashchange', route);
  route();
}
boot();
