const Pages = {};

/* ============================== DASHBOARD ============================== */
Pages.dashboard = async root => {
  root.innerHTML = spinner('Setting your table…');
  const d = (await api.get('/api/dashboard')).data;
  const h = new Date().getHours(), greet = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  const n = d.nutrition, bar = (k, label, unit, cls = '') => { const p = n.percent[k]; return `<div class="mb-3"><div class="d-flex justify-content-between small"><b>${label}</b><span>${nf(n.totals[k])} / ${nf(n.goals[k])} ${unit}</span></div><div class="progress"><div class="progress-bar ${cls} ${p > 105 ? 'over' : ''}" style="width:${Math.min(p, 100)}%"></div></div></div>`; };
  const al = d.alerts;
  root.innerHTML = `
  <div class="card-soft mb-4" style="background:linear-gradient(135deg,var(--forest),#2c7a4e);color:#fff;border:0">
    <div class="row align-items-center g-3"><div class="col-md-8"><h2 class="mb-1">${greet}, ${esc(d.name.split(' ')[0])}! 👋</h2><p class="mb-0 opacity-75">What are we cooking today? Your kitchen has ${d.stats.recipes} recipes ready and ${d.stats.pantry} pantry items tracked.</p></div>
    <div class="col-md-4 text-md-end"><a href="#/generator" class="btn btn-accent"><i class="bi bi-magic"></i> Generate a recipe</a></div></div></div>
  <div class="row g-3 mb-4">
    ${[['bi-journal-richtext', 'Available recipes', d.stats.recipes, '#/explore', ''], ['bi-heart-fill', 'Favourites', d.stats.favourites, '#/favourites', 'o'], ['bi-calendar-week', 'Meal plans', d.stats.meal_plans, '#/planner', ''], ['bi-basket3', 'Pantry items', d.stats.pantry, '#/pantry', 'o']].map(s => `
    <div class="col-6 col-lg-3"><a href="${s[3]}" class="text-reset"><div class="card-soft stat"><div class="ico ${s[4]}"><i class="bi ${s[0]}"></i></div><div><div class="val">${s[2]}</div><div class="small text-muted">${s[1]}</div></div></div></a></div>`).join('')}</div>
  <div class="row g-4">
    <div class="col-lg-8">
      <div class="card-soft mb-4"><div class="section-title"><i class="bi bi-lightning-charge-fill text-orange"></i> Quick actions</div><div class="d-flex flex-wrap gap-2">
        <a class="btn btn-soft" href="#/generator"><i class="bi bi-magic"></i> AI recipe</a><a class="btn btn-soft" href="#/planner"><i class="bi bi-calendar-plus"></i> Plan my week</a><a class="btn btn-soft" href="#/pantry"><i class="bi bi-plus-circle"></i> Add pantry item</a>
        <a class="btn btn-soft" href="#/nutrition"><i class="bi bi-journal-plus"></i> Log a meal</a><a class="btn btn-soft" href="#/portion"><i class="bi bi-sliders"></i> Scale a recipe</a><a class="btn btn-soft" href="#/assistant"><i class="bi bi-chat-heart"></i> Ask the chef</a><a class="btn btn-soft" href="#/grocery"><i class="bi bi-cart3"></i> Grocery list</a></div></div>
      <div class="card-soft mb-4"><div class="section-title"><i class="bi bi-calendar-check text-forest"></i> Today's meals ${d.latest_plan ? `<small class="text-muted fw-normal ms-1">· ${esc(d.latest_plan.name)}</small>` : ''}</div>
        ${d.today_meals.length ? `<div class="row g-2">${d.today_meals.map(m => `<div class="col-6 col-md-3"><div class="plan-meal h-100" ${m.recipe_id ? `data-open="${m.recipe_id}" style="cursor:pointer"` : ''}><div class="mt">${m.meal_type}</div><div class="nm">${esc(m.name || '—')}</div><small class="text-muted">${+m.servings} serving(s)</small></div></div>`).join('')}</div>`
          : `<div class="text-muted">${d.latest_plan ? 'Your latest plan does not cover today.' : 'No meal plan yet.'} <a href="#/planner">Generate a weekly plan →</a></div>`}</div>
      <div class="section-title"><i class="bi bi-clock-history text-forest"></i> Recently viewed</div>
      ${d.recent.length ? `<div class="row g-3">${d.recent.slice(0, 3).map(r => recipeCard(r, { col: 'col-sm-6 col-xl-4' })).join('')}</div>` : `<div class="card-soft">${empty('👀', 'Nothing viewed yet', '<a href="#/explore">Explore recipes</a> and they will show up here.')}</div>`}
    </div>
    <div class="col-lg-4">
      <div class="card-soft mb-4"><div class="section-title"><i class="bi bi-activity text-forest"></i> Today's nutrition</div>${bar('calories', 'Calories', 'kcal')}${bar('protein', 'Protein', 'g', 'o')}${bar('carbs', 'Carbs', 'g')}${bar('fat', 'Fat', 'g', 'o')}<a href="#/nutrition" class="small">Open tracker →</a></div>
      <div class="card-soft"><div class="section-title"><i class="bi bi-bell-fill text-orange"></i> Pantry alerts ${al.count ? `<span class="badge bg-danger">${al.count}</span>` : ''}</div>
        ${al.count ? `${al.expired.map(i => `<div class="chip red mb-1 w-100">⚠️ ${esc(i.name)} expired ${Math.abs(i.days_left)}d ago</div>`).join('')}${al.expiring.map(i => `<div class="chip orange mb-1 w-100">⏳ ${esc(i.name)} – ${i.days_left === 0 ? 'today' : i.days_left + 'd left'}</div>`).join('')}${al.low.map(i => `<div class="chip gray mb-1 w-100">📉 ${esc(i.name)} low (${+i.quantity} ${esc(i.unit)})</div>`).join('')}<a href="#/pantry" class="small d-block mt-2">Manage pantry →</a>`
          : `<div class="text-muted small">All clear — nothing expiring or running low. ${d.stats.pantry ? '' : '<a href="#/pantry">Add pantry items</a> to get alerts.'}</div>`}</div>
    </div>
  </div>`;
};

/* ============================ AI GENERATOR ============================== */
Pages.generator = async root => {
  let mode = 'ingredients';
  const diet0 = App.prefs?.diet || 'any';
  const MODES = { ingredients: ['bi-magic', 'From ingredients'], leftovers: ['bi-recycle', 'Leftover Magic'], budget: ['bi-wallet2', 'Budget Chef'], zero: ['bi-leaf', 'Zero-Waste Kitchen'] };
  root.innerHTML = `<div class="row g-4"><div class="col-lg-5"><div class="card-soft sticky-side">
    <div class="d-flex justify-content-between align-items-center mb-2"><h4 class="mb-0">AI Recipe Generator</h4><span id="aiNow"></span></div>
    <div class="tabs-pill mb-3" id="gTabs">${Object.entries(MODES).map(([k, v]) => `<button data-m="${k}" class="${k === mode ? 'active' : ''}"><i class="bi ${v[0]}"></i> ${v[1]}</button>`).join('')}</div>
    <p class="small text-muted" id="gHelp"></p>
    <form id="gForm" novalidate>
      <div id="fIng" class="mb-3"><label class="form-label" id="ingLabel">Ingredients you have</label><div id="ingBox"></div><div class="form-text">Press Enter or comma after each item.</div></div>
      <div id="fBudget" class="mb-3 d-none"><label class="form-label">Budget for this meal (${esc(App.cur)})</label><input class="form-control" type="number" id="budget" min="10" value="150"></div>
      <div class="row g-2">
        <div class="col-6"><label class="form-label">Diet</label><select class="form-select" id="diet">${opts([['any', 'Any'], ['vegetarian', 'Vegetarian'], ['non-vegetarian', 'Non-vegetarian'], ['vegan', 'Vegan']], diet0)}</select></div>
        <div class="col-6"><label class="form-label">Cuisine</label><select class="form-select" id="cuisine">${opts(['Indian', 'Chinese', 'Italian', 'Continental'], '', 'Any')}</select></div>
        <div class="col-6"><label class="form-label">Meal</label><select class="form-select" id="meal">${opts(['Breakfast', 'Lunch', 'Dinner', 'Snacks', 'Dessert'], '', 'Any')}</select></div>
        <div class="col-6"><label class="form-label">Servings</label><input class="form-control" type="number" id="servings" min="1" max="50" value="2"></div>
        <div class="col-6" id="fTime"><label class="form-label">Max time (min)</label><input class="form-control" type="number" id="maxTime" min="5" placeholder="Any"></div>
        <div class="col-6" id="fDiff"><label class="form-label">Difficulty</label><select class="form-select" id="diff">${opts(['Easy', 'Medium', 'Hard'], '', 'Any')}</select></div>
      </div>
      <button class="btn btn-accent w-100 mt-3" type="submit" id="gGo"><i class="bi bi-stars"></i> <span id="goLbl">Generate recipe</span></button>
    </form></div></div>
    <div class="col-lg-7" id="gOut"><div class="card-soft">${empty('🍳', 'Your recipe will appear here', 'Add what you have and hit Generate.')}</div></div></div>`;
  const ing = tagInput($('#ingBox', root), { placeholder: 'e.g. paneer, spinach, rice…' });
  const aiNow = () => { $('#aiNow', root).innerHTML = App.ai?.configured ? `<span class="ai-badge ai"><i class="bi bi-stars"></i> AI on</span>` : `<span class="ai-badge fb" title="Add an API key on the server to enable real AI">Fallback mode</span>`; };
  aiNow();
  const HELP = { ingredients: 'List ingredients and get a complete recipe with steps, timing and nutrition.', leftovers: 'List cooked leftovers (e.g. cooked rice, dal, roti) and get a brand-new dish — not just reheating.', budget: 'Set a budget and servings. You get the best-value catalogue meals, plus an AI recipe if AI is on.', zero: 'Uses the items in your pantry that expire in the next 5 days.' };
  const setMode = k => {
    mode = k; $$('#gTabs button', root).forEach(b => b.classList.toggle('active', b.dataset.m === k));
    $('#gHelp', root).textContent = HELP[k]; $('#fIng', root).classList.toggle('d-none', k === 'budget' || k === 'zero'); $('#fBudget', root).classList.toggle('d-none', k !== 'budget');
    $('#fTime', root).classList.toggle('d-none', k === 'budget' || k === 'zero'); $('#fDiff', root).classList.toggle('d-none', k === 'budget' || k === 'zero');
    $('#ingLabel', root).textContent = k === 'leftovers' ? 'Leftovers you have' : 'Ingredients you have';
    $('#goLbl', root).textContent = { ingredients: 'Generate recipe', leftovers: 'Create from leftovers', budget: 'Find budget meals', zero: 'Rescue my expiring food' }[k];
  };
  setMode('ingredients');
  $('#gTabs', root).onclick = e => { const b = e.target.closest('[data-m]'); if (b) setMode(b.dataset.m); };
  const out = $('#gOut', root);

  function renderRecipeResult(host, res) {
    let html = `<div class="card-soft"><div class="mb-2">${aiBadge(res)}</div>`;
    if (res.explanation) html += `<div class="alert alert-light border py-2 small"><i class="bi bi-info-circle"></i> ${esc(res.explanation)}</div>`;
    (res.warnings || []).forEach(w => html += `<div class="alert alert-warning py-2 small">${esc(w)}</div>`);
    if (!res.recipe) { host.innerHTML = html + empty('🤔', 'No recipe found', 'Try relaxing the filters.') + '</div>'; return; }
    const r = res.recipe;
    html += `<h3 class="mb-3">${esc(r.name)}</h3>`;
    if (res.missing_ingredients?.length) html += `<div class="small mb-3"><b>You still need:</b> ${res.missing_ingredients.map(x => `<span class="chip orange">${esc(x)}</span>`).join(' ')}</div>`;
    html += `<div class="rv"></div><div class="d-flex flex-wrap gap-2 mt-3 pt-3 border-top gAct"></div></div>`;
    host.innerHTML = html;
    const v = mountRecipeView($('.rv', host), r, !!res.existing_recipe_id);
    const act = $('.gAct', host);
    act.innerHTML = `<button class="btn btn-accent" data-a="cook"><i class="bi bi-play-circle"></i> Cook mode</button>` + (res.existing_recipe_id
      ? `<button class="btn btn-primary" data-a="open"><i class="bi bi-box-arrow-up-right"></i> Open full recipe</button>`
      : `<button class="btn btn-primary" data-a="save"><i class="bi bi-bookmark-plus"></i> Save to My Recipes</button><button class="btn btn-soft" data-a="edit"><i class="bi bi-pencil"></i> Edit &amp; save</button>`);
    act.onclick = e => { const b = e.target.closest('[data-a]'); if (!b) return; const a = b.dataset.a;
      if (a === 'cook') cookMode(r, v.servings()); else if (a === 'open') openRecipe(res.existing_recipe_id); else if (a === 'edit') openRecipeForm(null, () => { }, r);
      else if (a === 'save') busy(b, async () => { try { const d = await api.post('/api/recipes', { ...r, is_ai_generated: res.mode === 'ai' }); toast('Saved to My Recipes ✅'); act.innerHTML = `<button class="btn btn-primary" data-a="open2">Open saved recipe</button>`; act.onclick = () => openRecipe(d.data.id); } catch (err) { errToast(err); } }); };
  }
  const showRecipe = res => renderRecipeResult(out, res);
  function showBudget(res) {
    let html = `<div class="card-soft mb-3">${aiBadge(res)}<h5 class="mt-3">Best-value catalogue meals within ${money(res.budget)} for ${res.servings} serving(s)</h5><div class="small text-muted mb-2">Up to ${money(res.per_serving_cap)} per serving, ranked by protein per ${esc(App.cur)}.</div>`;
    html += res.options.length ? `<div class="row g-3">${res.options.map(o => recipeCard({ ...o, base_servings: 1 }, { extra: `<div class="small fw-bold text-forest">Total ≈ ${money(o.total_cost)} · ${nf(o.protein, 1)}g protein/serving</div>`, col: 'col-sm-6' })).join('')}</div>` : empty('💸', 'Nothing fits that budget', 'Try a higher budget or fewer servings.');
    out.innerHTML = html + '</div><div id="bAi"></div>';
    if (res.recipe) renderRecipeResult($('#bAi', out), res);
  }

  $('#gForm', root).onsubmit = e => { e.preventDefault(); busy($('#gGo', root), async () => {
    const base = { diet: $('#diet', root).value, cuisine: $('#cuisine', root).value, meal_type: $('#meal', root).value, servings: +$('#servings', root).value || 2 };
    out.innerHTML = `<div class="card-soft">${spinner(App.ai?.configured ? 'Your AI chef is thinking…' : 'Searching the recipe engine…')}</div>`;
    try {
      if (mode === 'budget') return showBudget((await api.post('/api/ai/budget-chef', { ...base, budget: +$('#budget', root).value })).data);
      if (mode === 'zero') return showRecipe((await api.post('/api/ai/zero-waste', {})).data);
      const items = ing.get(); if (!items.length) { out.innerHTML = ''; return toast('Add at least one ingredient', 'warn'); }
      const body = { ...base, ingredients: items, max_time: +$('#maxTime', root).value || undefined, difficulty: $('#diff', root).value };
      showRecipe((await api.post(mode === 'leftovers' ? '/api/ai/leftovers' : '/api/ai/generate-recipe', body)).data);
    } catch (err) { out.innerHTML = `<div class="card-soft"><div class="alert alert-danger mb-0">${esc(err.message)}</div></div>`; }
  }); };
  if (location.hash.includes('zero')) setMode('zero');
};

/* ============================ EXPLORE RECIPES =========================== */
Pages.explore = async root => {
  const st = { tab: 'all', page: 1, f: { q: '', cuisine: '', meal_type: '', diet: '', difficulty: '', max_time: '', ingredient: '', sort: 'name', region: '' } };
  const meta = (await api.get('/api/recipes/meta')).data;
  root.innerHTML = `<div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"><div class="tabs-pill" id="eTabs">
    ${[['all', 'All recipes'], ['mine', 'My recipes'], ['fridge', "What's in my fridge?"], ['regional', 'Regional Discovery'], ['foryou', 'For you']].map(([k, l]) => `<button data-t="${k}" class="${k === 'all' ? 'active' : ''}">${l}</button>`).join('')}</div>
    <div class="d-flex gap-2"><button class="btn btn-soft" id="impR"><i class="bi bi-link-45deg"></i> Import from link</button><button class="btn btn-accent" id="addR"><i class="bi bi-plus-lg"></i> Add my recipe</button></div></div><div id="ePanel"></div>`;
  const panel = $('#ePanel', root);
  const filtersHtml = () => `<div class="card-soft mb-4"><div class="row g-2 align-items-end">
    <div class="col-12 col-md-4"><label class="form-label">Search</label><div class="input-group"><span class="input-group-text bg-white"><i class="bi bi-search"></i></span><input class="form-control" id="fq" placeholder="Name, cuisine or ingredient" value="${esc(st.f.q)}"></div></div>
    <div class="col-6 col-md-2"><label class="form-label">Cuisine</label><select class="form-select" id="fc">${opts(meta.cuisines, st.f.cuisine, 'All')}</select></div>
    <div class="col-6 col-md-2"><label class="form-label">Meal</label><select class="form-select" id="fm">${opts(meta.meal_types, st.f.meal_type, 'All')}</select></div>
    <div class="col-6 col-md-2"><label class="form-label">Diet</label><select class="form-select" id="fd">${opts([['vegetarian', 'Vegetarian'], ['non-vegetarian', 'Non-veg'], ['vegan', 'Vegan']], st.f.diet, 'All')}</select></div>
    <div class="col-6 col-md-2"><label class="form-label">Difficulty</label><select class="form-select" id="ff">${opts(meta.difficulties, st.f.difficulty, 'All')}</select></div>
    <div class="col-6 col-md-3"><label class="form-label">Cooking time</label><select class="form-select" id="ft">${opts([[15, '≤ 15 min'], [30, '≤ 30 min'], [45, '≤ 45 min'], [60, '≤ 1 hour']], st.f.max_time, 'Any')}</select></div>
    <div class="col-6 col-md-4"><label class="form-label">Has ingredients</label><input class="form-control" id="fi" placeholder="e.g. paneer, onion" value="${esc(st.f.ingredient)}"></div>
    <div class="col-6 col-md-3"><label class="form-label">Sort by</label><select class="form-select" id="fs">${opts([['name', 'Name'], ['time', 'Quickest'], ['calories', 'Lowest calories'], ['protein', 'Highest protein'], ['cost', 'Cheapest'], ['newest', 'Newest']], st.f.sort)}</select></div>
    <div class="col-6 col-md-2"><button class="btn btn-light w-100" id="fx">Clear</button></div></div></div><div id="eGrid"></div>`;
  async function loadGrid() {
    const g = $('#eGrid', panel); g.innerHTML = spinner();
    try {
      const scope = st.tab === 'mine' ? 'mine' : '';
      const d = (await api.get('/api/recipes?' + qs({ ...st.f, scope, page: st.page, limit: 12 }))).data;
      g.innerHTML = `<div class="text-muted small mb-2">${d.total} recipe${d.total === 1 ? '' : 's'} found${st.f.region ? ` in ${esc(st.f.region)}` : ''}</div>` +
        (d.items.length ? `<div class="row g-3">${d.items.map(r => recipeCard(r)).join('')}</div>` : `<div class="card-soft">${empty('🔍', 'No recipes match', st.tab === 'mine' ? 'You have not added any recipes yet. Use “Add my recipe”.' : 'Try clearing a filter.')}</div>`) +
        (d.pages > 1 ? `<nav class="d-flex justify-content-center gap-2 mt-4 align-items-center"><button class="btn btn-soft btn-sm" id="pp" ${d.page <= 1 ? 'disabled' : ''}>← Prev</button><span class="small">Page ${d.page} of ${d.pages}</span><button class="btn btn-soft btn-sm" id="pn" ${d.page >= d.pages ? 'disabled' : ''}>Next →</button></nav>` : '');
      const pp = $('#pp', g), pn = $('#pn', g); if (pp) pp.onclick = () => { st.page--; loadGrid(); scrollTo(0, 0); }; if (pn) pn.onclick = () => { st.page++; loadGrid(); scrollTo(0, 0); };
    } catch (e) { g.innerHTML = `<div class="alert alert-danger">${esc(e.message)}</div>`; }
  }
  function bindFilters() {
    const map = { fq: 'q', fc: 'cuisine', fm: 'meal_type', fd: 'diet', ff: 'difficulty', ft: 'max_time', fi: 'ingredient', fs: 'sort' };
    const go = debounce(() => { st.page = 1; loadGrid(); }, 300);
    Object.entries(map).forEach(([id, key]) => { const el = $('#' + id, panel); el.oninput = el.onchange = () => { st.f[key] = el.value; go(); }; });
    $('#fx', panel).onclick = () => { Object.keys(st.f).forEach(k => st.f[k] = k === 'sort' ? 'name' : ''); st.page = 1; renderTab(); };
  }
  async function renderTab() {
    $$('#eTabs button', root).forEach(b => b.classList.toggle('active', b.dataset.t === st.tab));
    if (st.tab === 'all' || st.tab === 'mine') { panel.innerHTML = filtersHtml(); bindFilters(); loadGrid(); }
    else if (st.tab === 'fridge') {
      panel.innerHTML = `<div class="card-soft mb-4"><h5>🧊 What's in my fridge?</h5><p class="text-muted small">Enter what you have; we rank every recipe by how many of your ingredients it uses. Salt, oil and basic spices are assumed.</p>
        <div class="row g-2"><div class="col-md-8"><div id="fbox"></div><button type="button" class="btn btn-soft btn-sm mt-2" id="fscan"><i class="bi bi-camera"></i> Scan a photo</button><input type="file" accept="image/*" class="d-none" id="fphoto"></div><div class="col-md-2"><select class="form-select" id="fdiet">${opts([['any', 'Any diet'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan']], App.prefs?.diet)}</select></div><div class="col-md-2"><button class="btn btn-primary w-100" id="fgo">Find recipes</button></div></div></div><div id="fres"></div>`;
      const t = tagInput($('#fbox', panel), { placeholder: 'tomato, onion, paneer…' });
      bindFridgeScan($('#fscan', panel), $('#fphoto', panel), t);
      $('#fgo', panel).onclick = e => busy(e.currentTarget, async () => { const items = t.get(); if (!items.length) return toast('Add at least one ingredient', 'warn');
        try { const d = (await api.post('/api/recipes/by-ingredients', { ingredients: items, diet: $('#fdiet', panel).value })).data;
          $('#fres', panel).innerHTML = d.length ? `<div class="row g-3">${d.map(r => recipeCard(r, { match: true, extra: `<div class="small mt-1"><span class="text-forest fw-semibold">Uses: ${r.used.map(esc).join(', ')}</span>${r.missing.length ? `<br><span class="text-muted">Missing: ${r.missing.slice(0, 5).map(esc).join(', ')}${r.missing.length > 5 ? '…' : ''}</span>` : '<br><span class="text-forest">You have everything!</span>'}</div>` })).join('')}</div>` : `<div class="card-soft">${empty('🤷', 'No matches', 'Try adding more common ingredients.')}</div>`; } catch (err) { errToast(err); } });
    } else if (st.tab === 'regional') {
      panel.innerHTML = spinner(); const regs = (await api.get('/api/recipes/regions')).data;
      const G = ['linear-gradient(135deg,#1F5C3A,#4c9a6b)', 'linear-gradient(135deg,#F28C28,#f7b267)', 'linear-gradient(135deg,#8a3b2b,#d27a5f)', 'linear-gradient(135deg,#4b3a8a,#8c7bd0)', 'linear-gradient(135deg,#0f6b7a,#4fb0bd)'];
      panel.innerHTML = `<h5 class="mb-1">🇮🇳 Regional Food Discovery</h5><p class="text-muted small">Explore Indian dishes by region.</p><div class="row g-3 mb-4">${regs.map((r, i) => `<div class="col-6 col-md-3"><button class="region-card w-100" style="background:${G[i % G.length]}" data-region="${esc(r.region)}"><b class="fs-5">${esc(r.region)}</b><span class="small opacity-75">${r.recipes} recipe${r.recipes > 1 ? 's' : ''}</span></button></div>`).join('')}</div><div id="eGrid"></div>`;
      panel.onclick = e => { const b = e.target.closest('[data-region]'); if (!b) return; st.f.region = b.dataset.region; st.page = 1; loadGrid(); $('#eGrid', panel).scrollIntoView({ behavior: 'smooth' }); };
    } else if (st.tab === 'foryou') {
      panel.innerHTML = spinner(); const d = (await api.get('/api/recipes/recommended')).data;
      panel.innerHTML = `<div class="card-soft mb-4"><h5>✨ Picked for your taste</h5><p class="text-muted small mb-0">Ranked using your diet, favourite cuisines, spice level, allergies and what you've saved or cooked. Update them in <a href="#/profile">My Profile</a>.</p></div>` +
        (d.length ? `<div class="row g-3">${d.map(r => recipeCard(r, { match: true, extra: `<div class="small text-muted">${r.reasons.map(esc).join(' · ')}</div>` })).join('')}</div>` : empty('🍽️', 'No recommendations yet', 'Set your preferences in your profile.'));
    }
  }
  $('#eTabs', root).onclick = e => { const b = e.target.closest('[data-t]'); if (b) { st.tab = b.dataset.t; st.page = 1; st.f.region = ''; panel.onclick = null; renderTab(); } };
  $('#addR', root).onclick = () => openRecipeForm(null, () => { st.tab = 'mine'; st.page = 1; Object.keys(st.f).forEach(k => st.f[k] = k === 'sort' ? 'name' : ''); renderTab(); });
  $('#impR', root).onclick = () => importRecipeDialog(() => { st.tab = 'mine'; st.page = 1; Object.keys(st.f).forEach(k => st.f[k] = k === 'sort' ? 'name' : ''); renderTab(); });
  window.onFavChange = null; window.refreshPage = () => renderTab(); renderTab();
};
