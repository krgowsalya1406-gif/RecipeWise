/* Shared recipe UI: cards, detail modal, cook mode, add/edit form, plan/grocery/log actions */
function recipeCard(r, o = {}) {
  const col = o.col || 'col-sm-6 col-xl-4';
  return `<div class="${col}"><div class="recipe-card" data-open="${r.id}" tabindex="0">
    ${o.match != null ? `<span class="match-badge">${r.match_pct}% match</span>` : ''}
    <button class="fav-btn ${r.is_favourite ? 'on' : ''}" data-fav="${r.id}" aria-label="Favourite"><i class="bi bi-heart${r.is_favourite ? '-fill' : ''}"></i></button>
    ${imgBlock(r)}
    <div class="body"><div class="d-flex gap-2 align-items-start">${dietDot(r.diet_type)}<h5 class="flex-grow-1">${esc(r.name)}</h5></div>
      <div class="meta"><span><i class="bi bi-clock"></i> ${r.total_time} min</span><span><i class="bi bi-fire"></i> ${nf(r.calories)} kcal</span><span><i class="bi bi-speedometer2"></i> ${esc(r.difficulty)}</span><span><i class="bi bi-cash"></i> ${money(r.cost_per_serving)}/serving</span></div>
      <div class="mt-auto pt-1 d-flex flex-wrap gap-1"><span class="chip gray">${esc(r.cuisine)}</span><span class="chip">${esc(r.meal_type)}</span>${r.region ? `<span class="chip orange">${esc(r.region)}</span>` : ''}${r.is_mine ? '<span class="chip orange">Mine</span>' : ''}${r.is_ai_generated ? '<span class="chip gray">AI</span>' : ''}</div>
      ${o.extra || ''}</div></div></div>`;
}
document.addEventListener('click', async e => {
  const f = e.target.closest('[data-fav]');
  if (f) { e.stopPropagation(); e.preventDefault(); try { const d = await api.post(`/api/recipes/${f.dataset.fav}/favourite`); setFav(f.dataset.fav, d.data.is_favourite); toast(d.data.is_favourite ? 'Added to favourites ❤️' : 'Removed from favourites'); window.onFavChange && window.onFavChange(+f.dataset.fav, d.data.is_favourite); } catch (err) { errToast(err); } return; }
  const o = e.target.closest('[data-open]');
  if (o && !e.target.closest('a,button.keep')) openRecipe(+o.dataset.open);
});
document.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches?.('.recipe-card')) openRecipe(+e.target.dataset.open); });
function setFav(id, on) { $$(`[data-fav="${id}"]`).forEach(b => { b.classList.toggle('on', on); const i = $('i', b); if (i) i.className = `bi bi-heart${on ? '-fill' : ''}`; }); }

/* ---------- recipe view (used by detail modal and generator preview) ---------- */
function recipeViewHtml(r, saved) {
  const n = r.nutrition || { calories: r.calories, protein: r.protein, carbs: r.carbs, fat: r.fat, fiber: r.fiber };
  const diff = r.difficulty_analysis;
  return `<div class="row g-4"><div class="col-lg-5">
    ${r.image_url || saved ? `<div class="hero-recipe-img mb-3">${imgBlock(r)}</div>` : ''}
    <p class="text-muted">${esc(r.description || '')}</p>
    <div class="d-flex flex-wrap gap-2 mb-3">${dietDot(r.diet_type)} <span class="chip gray">${esc(r.diet_type)}</span><span class="chip">${esc(r.cuisine)}</span><span class="chip">${esc(r.meal_type)}</span>${r.region ? `<span class="chip orange">${esc(r.region)}</span>` : ''}
      <span class="chip orange" ${diff ? `title="Score ${diff.score}/100: ${diff.factors.steps} steps, ${diff.factors.total_time_min} min, ${diff.factors.ingredients} ingredients"` : ''}><i class="bi bi-speedometer2"></i> ${esc(r.difficulty)}</span></div>
    <div class="meta mb-3 fs-6"><span><i class="bi bi-clock"></i> Prep ${r.prep_time}m</span><span><i class="bi bi-fire"></i> Cook ${r.cook_time}m</span><span><i class="bi bi-cash"></i> ~${money(r.cost_per_serving)}/serving</span></div>
    <div class="section-title">Nutrition <small class="text-muted fw-normal">per serving · approx.</small></div>
    <div class="nutri-grid mb-3"><div><b>${nf(n.calories)}</b><span>kcal</span></div><div><b>${nf(n.protein, 1)}g</b><span>Protein</span></div><div><b>${nf(n.carbs, 1)}g</b><span>Carbs</span></div><div><b>${nf(n.fat, 1)}g</b><span>Fat</span></div></div>
    ${diff ? `<div class="small text-muted mb-3"><i class="bi bi-info-circle"></i> Difficulty analysis: score ${diff.score}/100 from ${diff.factors.steps} steps, ${diff.factors.total_time_min} min total and ${diff.factors.ingredients} ingredients.</div>` : ''}
    ${r.serving_suggestions ? `<div class="card-soft py-2 mb-2"><b>🍽️ Serving suggestion</b><div class="small">${esc(r.serving_suggestions)}</div></div>` : ''}
    ${r.tips ? `<div class="card-soft py-2"><b>💡 Tip</b><div class="small">${esc(r.tips)}</div></div>` : ''}
  </div><div class="col-lg-7">
    ${(r.warnings || []).map(w => `<div class="alert alert-warning py-2 small"><i class="bi bi-exclamation-triangle"></i> ${esc(w)}</div>`).join('')}
    <div class="d-flex align-items-center justify-content-between mb-2 flex-wrap gap-2"><div class="section-title mb-0">Ingredients</div>
      <div class="d-flex align-items-center gap-2"><span class="small text-muted">Servings</span><button class="btn btn-soft btn-icon btn-sm" data-sv="-1">−</button><b id="svVal" style="min-width:2ch;text-align:center">${r.base_servings}</b><button class="btn btn-soft btn-icon btn-sm" data-sv="1">+</button></div></div>
    <ul class="list-group list-group-flush mb-3" id="ingList"></ul>
    <div class="section-title">Method</div>
    <ol class="step-list">${r.steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>
  </div></div>`;
}
function mountRecipeView(host, r, saved) {
  host.innerHTML = recipeViewHtml(r, saved);
  let sv = r.base_servings;
  const draw = () => {
    const f = sv / r.base_servings; $('#svVal', host).textContent = sv;
    $('#ingList', host).innerHTML = r.ingredients.map((i, ix) => `<li class="list-group-item px-0"><div class="d-flex align-items-center gap-2"><span style="min-width:96px" class="fw-semibold">${fmtQty(i.quantity * f, i.unit)} ${esc(unitLabel(i.unit))}</span><span class="flex-grow-1 text-capitalize">${esc(i.name)}${i.note ? ` <small class="text-muted">(${esc(i.note)})</small>` : ''}</span><button class="btn btn-sm btn-link text-orange p-0" data-swap="${ix}" title="Find a substitute"><i class="bi bi-arrow-left-right"></i></button></div><div data-swapbox="${ix}"></div></li>`).join('');
  };
  draw();
  host.addEventListener('click', async e => {
    const s = e.target.closest('[data-sv]');
    if (s) { sv = Math.max(1, Math.min(200, sv + +s.dataset.sv)); draw(); host.dispatchEvent(new CustomEvent('servings', { detail: sv })); return; }
    const w = e.target.closest('[data-swap]');
    if (w) {
      const ix = +w.dataset.swap, box = $(`[data-swapbox="${ix}"]`, host);
      if (box.innerHTML) { box.innerHTML = ''; return; }
      box.innerHTML = '<div class="swap-box">Finding substitutes…</div>';
      try {
        const d = (await api.post('/api/ai/substitute', { ingredient: r.ingredients[ix].name, context: r.name, diet: r.diet_type === 'vegan' ? 'vegan' : r.diet_type === 'vegetarian' ? 'vegetarian' : 'any' })).data;
        box.innerHTML = `<div class="swap-box">${aiBadge(d)}<div class="mt-1">${d.substitutes.length ? '<ul class="mb-0 ps-3">' + d.substitutes.map(x => `<li><b>${esc(x.name)}</b> – ${esc(x.note)}</li>`).join('') + '</ul>' : esc(d.message || 'No substitutes found.')}</div></div>`;
      } catch (err) { box.innerHTML = ''; errToast(err); }
    }
  });
  return { servings: () => sv };
}

async function openRecipe(id) {
  const m = modal({ title: 'Loading…', size: 'modal-xl', body: spinner('Loading recipe…') });
  let r;
  try { r = (await api.get(`/api/recipes/${id}`)).data; } catch (e) { m.close(); return errToast(e); }
  $('.modal-title', m.el).innerHTML = `${esc(r.name)}`;
  m.body.innerHTML = '<div id="rv"></div>';
  const view = mountRecipeView($('#rv', m.body), r, true);
  m.footer = m.footer || (() => { const f = document.createElement('div'); f.className = 'modal-footer flex-wrap gap-2'; $('.modal-content', m.el).appendChild(f); return f; })();
  m.footer.className = 'modal-footer flex-wrap justify-content-start gap-2';
  m.footer.innerHTML = `<button class="btn btn-accent" data-a="cook"><i class="bi bi-play-circle"></i> Cook mode</button>
    <button class="btn btn-soft" data-a="plan"><i class="bi bi-calendar-plus"></i> Add to plan</button>
    <button class="btn btn-soft" data-a="cart"><i class="bi bi-cart-plus"></i> Grocery list</button>
    <button class="btn btn-soft" data-a="log"><i class="bi bi-check2-circle"></i> I ate this</button>
    <button class="btn btn-soft" data-a="fav" data-fav="${r.id}"><i class="bi bi-heart${r.is_favourite ? '-fill' : ''}"></i> Favourite</button>
    ${r.is_mine ? '<button class="btn btn-outline-primary ms-auto" data-a="edit"><i class="bi bi-pencil"></i> Edit</button><button class="btn btn-outline-danger" data-a="del"><i class="bi bi-trash"></i></button>' : ''}`;
  m.footer.onclick = async e => {
    const b = e.target.closest('[data-a]'); if (!b || b.dataset.a === 'fav') return;
    const a = b.dataset.a;
    if (a === 'cook') cookMode(r, view.servings());
    if (a === 'plan') addToPlanDialog(r, view.servings());
    if (a === 'cart') addToGroceryDialog(r, view.servings());
    if (a === 'log') logMealDialog(r, 1);
    if (a === 'edit') { m.close(); openRecipeForm(r, () => window.refreshPage && window.refreshPage()); }
    if (a === 'del' && await confirmBox(`Delete "${r.name}"? This cannot be undone.`)) { try { await api.del(`/api/recipes/${r.id}`); toast('Recipe deleted'); m.close(); window.refreshPage && window.refreshPage(); } catch (err) { errToast(err); } }
  };
}

/* ---------- action dialogs ---------- */
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
async function addToPlanDialog(r, servings) {
  let plans = []; try { plans = (await api.get('/api/planner')).data; } catch (e) { return errToast(e); }
  if (!plans.length) return toast('Create a meal plan first (Meal Planner page).', 'warn');
  const m = modal({ title: 'Add to meal plan', size: 'modal-sm', body: `<div class="mb-2"><label class="form-label">Plan</label><select class="form-select" id="pp">${opts(plans.map(p => [p.id, p.name]))}</select></div>
    <div class="mb-2"><label class="form-label">Day</label><select class="form-select" id="pd">${opts(DAYS.map((d, i) => [i, d]))}</select></div>
    <div class="mb-2"><label class="form-label">Meal</label><select class="form-select" id="pm">${opts(['Breakfast', 'Lunch', 'Dinner', 'Snacks'], r.meal_type === 'Dessert' ? 'Snacks' : r.meal_type)}</select></div>
    <div><label class="form-label">Servings</label><input class="form-control" id="ps" type="number" min="0.25" step="0.25" value="1"></div>`, footer: '<button class="btn btn-primary" id="pgo">Add</button>' });
  $('#pgo', m.el).onclick = async ev => busy(ev.currentTarget, async () => { try { await api.post(`/api/planner/${$('#pp', m.el).value}/items`, { recipe_id: r.id, day_index: +$('#pd', m.el).value, meal_type: $('#pm', m.el).value, servings: +$('#ps', m.el).value }); toast('Added to plan'); m.close(); } catch (e) { errToast(e); } });
}
async function addToGroceryDialog(r, servings) {
  let lists = []; try { lists = (await api.get('/api/grocery/lists')).data; } catch (e) { return errToast(e); }
  const m = modal({ title: 'Add ingredients to grocery list', size: 'modal-sm', body: `<div class="mb-2"><label class="form-label">List</label><select class="form-select" id="gl"><option value="">➕ New list</option>${opts(lists.map(l => [l.id, l.name]))}</select></div>
    <div class="mb-2"><label class="form-label">Servings</label><input class="form-control" id="gs" type="number" min="1" value="${servings}"></div>
    <div class="form-check"><input class="form-check-input" type="checkbox" id="gp" checked><label class="form-check-label" for="gp">Skip what's already in my pantry</label></div>`, footer: '<button class="btn btn-primary" id="ggo">Add</button>' });
  $('#ggo', m.el).onclick = ev => busy(ev.currentTarget, async () => { try { const d = await api.post('/api/grocery/from-recipe', { recipe_id: r.id, servings: +$('#gs', m.el).value, list_id: $('#gl', m.el).value || undefined, use_pantry: $('#gp', m.el).checked }); toast(`Added to “${d.data.name}”`); m.close(); } catch (e) { errToast(e); } });
}
function logMealDialog(r, sv) {
  const m = modal({ title: 'Log this meal', size: 'modal-sm', body: `<div class="mb-2"><label class="form-label">Meal</label><select class="form-select" id="lm">${opts(['Breakfast', 'Lunch', 'Dinner', 'Snacks'], r.meal_type === 'Dessert' ? 'Snacks' : r.meal_type)}</select></div><div><label class="form-label">Servings eaten</label><input class="form-control" id="ls" type="number" min="0.25" step="0.25" value="${sv}"></div>`, footer: '<button class="btn btn-primary" id="lgo">Log</button>' });
  $('#lgo', m.el).onclick = ev => busy(ev.currentTarget, async () => { try { await api.post(`/api/recipes/${r.id}/cooked`, { log_nutrition: true, meal_type: $('#lm', m.el).value, servings: +$('#ls', m.el).value, date: todayStr() }); toast('Logged to your nutrition tracker 🎉'); m.close(); } catch (e) { errToast(e); } });
}

/* ---------- cook mode (step-by-step, timers, text-to-speech, voice commands) ---------- */
function cookMode(r, servings) {
  let i = 0, auto = false, rec = null, timer = null;
  const f = (servings || r.base_servings) / r.base_servings;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const m = modal({ title: `👩‍🍳 ${esc(r.name)}`, size: 'modal-lg', body: '<div id="cm"></div>', onClose: () => { Speech.stop(); rec && rec.stop(); timer && timer.destroy(); } });
  const mins = s => { const x = [...s.matchAll(/(\d+)(?:\s*[-–]\s*(\d+))?\s*(?:minutes?|mins?)\b/gi)].pop(); return x ? +(x[2] || x[1]) : 0; };
  const say = () => Speech.speak(`Step ${i + 1}. ${r.steps[i]}`);
  const render = () => {
    const s = r.steps[i], t = mins(s);
    $('#cm', m.el).innerHTML = `<div class="d-flex justify-content-between align-items-center mb-2"><span class="chip">Step ${i + 1} of ${r.steps.length}</span>
      <div class="d-flex gap-2"><button class="btn btn-soft btn-sm" data-c="ing"><i class="bi bi-list-ul"></i> Ingredients</button><button class="btn btn-soft btn-sm" data-c="say"><i class="bi bi-volume-up"></i> Read aloud</button>
      <div class="form-check form-switch pt-1"><input class="form-check-input" type="checkbox" id="auto" ${auto ? 'checked' : ''}><label class="form-check-label small" for="auto">Auto-read</label></div>
      ${SR ? `<button class="btn btn-soft btn-sm ${rec ? 'active' : ''}" data-c="mic"><i class="bi bi-mic${rec ? '-fill text-danger' : ''}"></i> Voice</button>` : ''}</div></div>
      <div class="progress mb-3"><div class="progress-bar" style="width:${(i + 1) / r.steps.length * 100}%"></div></div>
      <div class="cook-step">${esc(s)}</div>
      ${t ? `<div class="mt-3"><button class="btn btn-accent btn-sm" data-c="timer" data-min="${t}"><i class="bi bi-stopwatch"></i> Start ${t} min timer</button></div>` : ''}
      <div id="tm" class="mt-3" style="max-width:320px"></div>
      <div class="d-flex justify-content-between mt-4"><button class="btn btn-outline-primary" data-c="prev" ${i === 0 ? 'disabled' : ''}><i class="bi bi-arrow-left"></i> Back</button>
      <button class="btn ${i === r.steps.length - 1 ? 'btn-accent' : 'btn-primary'}" data-c="next">${i === r.steps.length - 1 ? 'Finish 🎉' : 'Next <i class="bi bi-arrow-right"></i>'}</button></div>
      ${SR ? '<div class="small text-muted mt-3">Voice commands: say “next”, “back”, “repeat”, “start timer”.</div>' : ''}`;
    if (timer) { timer.destroy(); timer = null; }
    if (auto) say();
  };
  const go = d => { if (d > 0 && i === r.steps.length - 1) { Speech.stop(); toast('Enjoy your meal! 🍽️'); return m.close(); } i = Math.max(0, Math.min(r.steps.length - 1, i + d)); render(); };
  const startTimer = min => { timer && timer.destroy(); timer = makeTimer($('#tm', m.el), { minutes: min, label: `Step ${i + 1} timer` }); timer.start(); };
  m.el.addEventListener('change', e => { if (e.target.id === 'auto') { auto = e.target.checked; if (auto) say(); else Speech.stop(); } });
  m.el.addEventListener('click', e => {
    const b = e.target.closest('[data-c]'); if (!b) return; const c = b.dataset.c;
    if (c === 'next') go(1); else if (c === 'prev') go(-1); else if (c === 'say') say();
    else if (c === 'timer') startTimer(+b.dataset.min);
    else if (c === 'ing') modal({ title: 'Ingredients', size: 'modal-sm', body: '<ul class="list-unstyled mb-0">' + r.ingredients.map(x => `<li class="mb-1"><b>${fmtQty(x.quantity * f, x.unit)} ${esc(unitLabel(x.unit))}</b> ${esc(x.name)}</li>`).join('') + '</ul>' });
    else if (c === 'mic') {
      if (rec) { rec.stop(); rec = null; render(); return; }
      rec = new SR(); rec.continuous = true; rec.lang = 'en-IN';
      rec.onresult = ev => { const t = ev.results[ev.results.length - 1][0].transcript.toLowerCase();
        if (/\bnext\b/.test(t)) go(1); else if (/\b(back|previous)\b/.test(t)) go(-1); else if (/\b(repeat|again)\b/.test(t)) say(); else if (/start.*timer/.test(t)) { const mm = mins(r.steps[i]); if (mm) startTimer(mm); } };
      rec.onend = () => { if (rec) try { rec.start(); } catch (e) { } };
      rec.onerror = ev => { if (ev.error === 'not-allowed') { toast('Microphone permission denied.', 'error'); rec = null; render(); } };
      try { rec.start(); render(); } catch (e) { rec = null; }
    }
  });
  render();
}

/* ---------- add / edit personal recipe ---------- */
function openRecipeForm(r, onSaved, prefill) {
  const src = r || prefill || {};
  const ings = (src.ingredients && src.ingredients.length ? src.ingredients : [{ name: '', quantity: '', unit: 'g' }]);
  const m = modal({ title: r ? 'Edit recipe' : 'Add your own recipe', size: 'modal-xl', body: `<form id="rf" novalidate><div class="row g-3">
    <div class="col-md-8"><label class="form-label">Recipe name *</label><input class="form-control" name="name" maxlength="160" required value="${esc(src.name || '')}"></div>
    <div class="col-md-4"><label class="form-label">Servings *</label><input class="form-control" type="number" name="base_servings" min="1" max="100" value="${src.base_servings || 2}"></div>
    <div class="col-12"><label class="form-label">Description</label><input class="form-control" name="description" maxlength="600" value="${esc(src.description || '')}"></div>
    <div class="col-6 col-md-3"><label class="form-label">Cuisine</label><input class="form-control" name="cuisine" list="cuis" value="${esc(src.cuisine || 'Indian')}"><datalist id="cuis"><option>Indian</option><option>Chinese</option><option>Italian</option><option>Continental</option></datalist></div>
    <div class="col-6 col-md-3"><label class="form-label">Diet</label><select class="form-select" name="diet_type">${opts(['vegetarian', 'non-vegetarian', 'vegan'], src.diet_type || 'vegetarian')}</select></div>
    <div class="col-6 col-md-3"><label class="form-label">Meal type</label><select class="form-select" name="meal_type">${opts(['Breakfast', 'Lunch', 'Dinner', 'Snacks', 'Dessert'], src.meal_type || 'Lunch')}</select></div>
    <div class="col-6 col-md-3"><label class="form-label">Difficulty</label><select class="form-select" name="difficulty">${opts(['Easy', 'Medium', 'Hard'], r ? src.difficulty : '', 'Auto-detect')}</select></div>
    <div class="col-6 col-md-3"><label class="form-label">Prep time (min)</label><input class="form-control" type="number" name="prep_time" min="0" value="${src.prep_time ?? 10}"></div>
    <div class="col-6 col-md-3"><label class="form-label">Cook time (min)</label><input class="form-control" type="number" name="cook_time" min="0" value="${src.cook_time ?? 20}"></div>
    <div class="col-md-6"><label class="form-label">Image URL (optional)</label><input class="form-control" name="image_url" placeholder="https://…" value="${esc(src.image_url || '')}"></div>
    <div class="col-12"><div class="d-flex justify-content-between align-items-center"><label class="form-label mb-0">Ingredients *</label><button type="button" class="btn btn-soft btn-sm" id="addIng"><i class="bi bi-plus"></i> Add</button></div>
      <div class="small text-muted mb-2">Quantities accept fractions like 1/2 or 1 1/2.</div><div id="ingRows"></div></div>
    <div class="col-12"><label class="form-label">Steps * <span class="text-muted fw-normal">(one per line)</span></label><textarea class="form-control" rows="6" name="steps">${esc((src.steps || []).join('\n'))}</textarea></div>
    <div class="col-md-6"><label class="form-label">Tips</label><input class="form-control" name="tips" maxlength="600" value="${esc(src.tips || '')}"></div>
    <div class="col-md-6"><label class="form-label">Serving suggestions</label><input class="form-control" name="serving_suggestions" maxlength="400" value="${esc(src.serving_suggestions || '')}"></div>
    <div class="col-12"><details><summary class="fw-semibold">Nutrition per serving (optional – estimated from ingredients if left blank)</summary><div class="row g-2 mt-1">
      ${['calories', 'protein', 'carbs', 'fat', 'fiber'].map(k => `<div class="col"><label class="form-label text-capitalize">${k}</label><input class="form-control" type="number" min="0" step="0.1" name="n_${k}" value="${r && src[k] ? src[k] : (src.nutrition && src.nutrition[k]) || ''}"></div>`).join('')}</div></details></div>
    </div><div id="rfErr" class="text-danger small mt-2"></div></form>`, footer: '<button class="btn btn-light" data-bs-dismiss="modal">Cancel</button><button class="btn btn-primary" id="rfSave">Save recipe</button>' });
  const rows = $('#ingRows', m.el);
  const addRow = (i = { name: '', quantity: '', unit: 'g' }) => { const d = document.createElement('div'); d.className = 'row g-2 mb-2 ing-row';
    d.innerHTML = `<div class="col-3 col-md-2"><input class="form-control" placeholder="Qty" data-f="q" value="${esc(i.quantity)}"></div><div class="col-3 col-md-2"><select class="form-select" data-f="u">${opts(UNITS, i.unit)}</select></div><div class="col-5 col-md-7"><input class="form-control" placeholder="Ingredient" data-f="n" maxlength="120" value="${esc(i.name)}"></div><div class="col-1"><button type="button" class="btn btn-icon btn-light" data-rm><i class="bi bi-x"></i></button></div>`; rows.appendChild(d); };
  ings.forEach(addRow);
  $('#addIng', m.el).onclick = () => addRow();
  rows.onclick = e => { const b = e.target.closest('[data-rm]'); if (b && $$('.ing-row', rows).length > 1) b.closest('.ing-row').remove(); };
  $('#rfSave', m.el).onclick = ev => busy(ev.currentTarget, async () => {
    const f = $('#rf', m.el), v = n => f.elements[n].value;
    const nut = {}; let anyN = false; ['calories', 'protein', 'carbs', 'fat', 'fiber'].forEach(k => { const x = v('n_' + k); if (x !== '') { nut[k] = +x; anyN = true; } });
    const body = { name: v('name'), description: v('description'), cuisine: v('cuisine'), diet_type: v('diet_type'), meal_type: v('meal_type'), difficulty: v('difficulty') || undefined, prep_time: +v('prep_time'), cook_time: +v('cook_time'),
      base_servings: +v('base_servings'), image_url: v('image_url'), tips: v('tips'), serving_suggestions: v('serving_suggestions'), steps: v('steps').split('\n').map(s => s.trim()).filter(Boolean), nutrition: anyN ? nut : undefined,
      region: src.region || '', is_ai_generated: !!src.is_ai_generated,
      ingredients: $$('.ing-row', rows).map(x => ({ name: $('[data-f=n]', x).value, quantity: $('[data-f=q]', x).value, unit: $('[data-f=u]', x).value })).filter(i => i.name.trim() || String(i.quantity).trim()) };
    try { const d = r ? await api.put(`/api/recipes/${r.id}`, body) : await api.post('/api/recipes', body); toast(r ? 'Recipe updated' : 'Recipe saved to My Recipes'); m.close(); onSaved && onSaved(d.data); }
    catch (e) { $('#rfErr', m.el).textContent = e.message; }
  });
}
