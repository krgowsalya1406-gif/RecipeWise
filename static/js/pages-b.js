/* recipe picker (search + choose) reused by portion calculator and planner */
function pickRecipe(cb, { meal = '' } = {}) {
  const m = modal({ title: 'Choose a recipe', size: 'modal-lg', body: `<input class="form-control mb-3" id="pq" placeholder="Search recipes…" autofocus><div id="pl"></div>` });
  const load = async () => { const l = $('#pl', m.el); l.innerHTML = spinner();
    try { const d = (await api.get('/api/recipes?' + qs({ q: $('#pq', m.el).value, meal_type: meal, limit: 24 }))).data;
      l.innerHTML = d.items.length ? `<div class="list-group">${d.items.map(r => `<button class="list-group-item list-group-item-action d-flex justify-content-between align-items-center" data-id="${r.id}"><span>${dietDot(r.diet_type)} <b>${esc(r.name)}</b> <small class="text-muted">${esc(r.cuisine)} · ${esc(r.meal_type)}</small></span><span class="small text-muted">${nf(r.calories)} kcal · ${r.total_time} min</span></button>`).join('')}</div>` : empty('🔍', 'No recipes found');
      $$('[data-id]', l).forEach(b => b.onclick = () => { m.close(); cb(+b.dataset.id); }); } catch (e) { l.innerHTML = esc(e.message); } };
  $('#pq', m.el).oninput = debounce(load, 250); load();
}

/* ============================ PORTION CALCULATOR ======================== */
Pages.portion = async root => {
  let rows = [{ q: '1 1/2', u: 'cup', n: 'wheat flour', p: '' }, { q: '1/2', u: 'tsp', n: 'salt', p: '' }, { q: '250', u: 'ml', n: 'milk', p: '' }, { q: '2', u: 'piece', n: 'onion', p: '' }];
  root.innerHTML = `<div class="row g-4"><div class="col-lg-6">
    <div class="card-soft mb-4"><div class="d-flex justify-content-between align-items-center mb-3"><h5 class="mb-0">Recipe &amp; servings</h5><button class="btn btn-soft btn-sm" id="loadR"><i class="bi bi-journal-arrow-down"></i> Load a recipe</button></div>
      <div class="row g-2"><div class="col-6"><label class="form-label">Original servings</label><input class="form-control" type="number" id="os" min="0.25" step="any" value="4"></div><div class="col-6"><label class="form-label">Desired servings</label><input class="form-control" type="number" id="ds" min="0.25" step="any" value="6"></div>
      <div class="col-6"><label class="form-label">Convert units to</label><select class="form-select" id="cs"><option value="none">Keep as entered</option><option value="metric">Metric (ml, g, kg)</option><option value="us">US (cups, oz, lb)</option></select></div>
      <div class="col-6"><label class="form-label">Extra buffer %</label><input class="form-control" type="number" id="bf" min="0" max="50" value="0"></div></div>
      <details class="mt-3"><summary class="fw-semibold">🎉 Portion Intelligence – how many servings for my guests?</summary><div class="row g-2 mt-1">
        ${[['adults', 'Adults', 4], ['teens', 'Teens', 0], ['children', 'Children', 2], ['seniors', 'Seniors', 0]].map(([k, l, v]) => `<div class="col-3"><label class="form-label">${l}</label><input class="form-control" type="number" min="0" id="g_${k}" value="${v}"></div>`).join('')}
        <div class="col-6"><label class="form-label">Appetite</label><select class="form-select" id="g_app">${opts([['light', 'Light'], ['normal', 'Normal'], ['hearty', 'Hearty']], 'normal')}</select></div>
        <div class="col-6"><label class="form-label">Occasion</label><select class="form-select" id="g_ev">${opts([['family_meal', 'Family meal'], ['party', 'Party (+10%)'], ['buffet', 'Buffet (+15%)'], ['wedding', 'Wedding / large event (+15%)']], 'family_meal')}</select></div>
        <div class="col-12"><button class="btn btn-primary btn-sm" id="gCalc">Calculate servings</button> <span class="small text-muted" id="gRes"></span></div></div></details></div>
    <div class="card-soft"><div class="d-flex justify-content-between align-items-center mb-2"><h5 class="mb-0">Ingredients</h5><button class="btn btn-soft btn-sm" id="addRow"><i class="bi bi-plus"></i> Add</button></div>
      <div class="small text-muted mb-2">Fractions like <code>1/2</code> or <code>1 1/2</code> work. Price (optional) is the cost of the original quantity; otherwise it's estimated for known ingredients.</div><div id="pr"></div></div></div>
    <div class="col-lg-6"><div class="card-soft mb-4" id="res"></div>
    <div class="card-soft"><h5>Unit converter</h5><div class="row g-2 align-items-end"><div class="col-3"><label class="form-label">Value</label><input class="form-control" type="number" id="cv" value="1" step="any" min="0"></div>
      <div class="col-3"><label class="form-label">From</label><select class="form-select" id="cf">${opts(UNITS, 'cup')}</select></div><div class="col-3"><label class="form-label">To</label><select class="form-select" id="ct">${opts(UNITS, 'ml')}</select></div>
      <div class="col-3"><label class="form-label">Ingredient*</label><input class="form-control" id="ci" placeholder="flour"></div></div>
      <div class="mt-2"><span class="fs-5 fw-bold" id="cr"></span><div class="form-text">*Needed only to convert between weight and volume (uses the ingredient's density).</div></div></div></div></div>`;
  const draw = () => { $('#pr', root).innerHTML = rows.map((r, i) => `<div class="row g-2 mb-2" data-i="${i}"><div class="col-3"><input class="form-control" data-k="q" placeholder="Qty" value="${esc(r.q)}"></div><div class="col-3"><select class="form-select" data-k="u">${opts(UNITS, r.u)}</select></div>
    <div class="col-4"><input class="form-control" data-k="n" placeholder="Ingredient" value="${esc(r.n)}"></div><div class="col-2 d-flex gap-1"><input class="form-control px-2" data-k="p" placeholder="${esc(App.cur)}" value="${esc(r.p)}"><button class="btn btn-icon btn-light flex-shrink-0" data-rm><i class="bi bi-x"></i></button></div></div>`).join(''); };
  draw();
  const calc = async () => {
    const res = $('#res', root);
    const items = rows.filter(r => r.n.trim() || String(r.q).trim()).map(r => ({ name: r.n, quantity: r.q, unit: r.u, price: r.p === '' ? undefined : r.p }));
    if (!items.length) return res.innerHTML = empty('🧮', 'Add ingredients to begin');
    try {
      const d = (await api.post('/api/portion/scale', { original_servings: +$('#os', root).value, desired_servings: +$('#ds', root).value, convert_system: $('#cs', root).value, buffer_percent: +$('#bf', root).value || 0, ingredients: items })).data;
      const c = d.cost, hasConv = d.lines.some(l => l.converted_display);
      res.innerHTML = `<div class="d-flex justify-content-between align-items-center mb-3"><h5 class="mb-0">Scaled recipe</h5><span class="chip orange fs-6">${d.scale_text}</span></div>
        <div class="text-muted small mb-2">${d.original_servings} → <b>${d.desired_servings}</b> servings${+$('#bf', root).value ? ` (+${+$('#bf', root).value}% buffer)` : ''}</div>
        <div class="table-responsive"><table class="table table-sm"><thead><tr><th>Ingredient</th><th>Original</th><th>Adjusted</th>${hasConv ? '<th>Converted</th>' : ''}<th class="text-end">Cost</th></tr></thead><tbody>
        ${d.lines.map(l => `<tr><td class="text-capitalize">${esc(l.name)}</td><td class="text-muted">${esc(l.original_display)} ${esc(unitLabel(l.unit))}</td><td class="fw-bold text-forest">${esc(l.scaled_display)} ${esc(unitLabel(l.unit))}${l.approx_grams ? `<div class="small text-muted fw-normal">≈ ${nf(l.approx_grams)} g</div>` : ''}</td>${hasConv ? `<td>${l.converted_display ? esc(l.converted_display) + ' ' + esc(unitLabel(l.converted_unit)) : '–'}</td>` : ''}<td class="text-end">${l.scaled_cost != null ? money(l.scaled_cost) : '<span class="text-muted">n/a</span>'}</td></tr>`).join('')}</tbody></table></div>
        <div class="row g-2 text-center"><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(c.original_total)}</b><span>Original total</span></div></div></div><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(c.scaled_total)}</b><span>Adjusted total</span></div></div></div><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(c.scaled_per_serving)}</b><span>Per serving (was ${money(c.original_per_serving)})</span></div></div></div></div>
        ${c.lines_without_price ? `<div class="small text-muted mt-2"><i class="bi bi-info-circle"></i> ${c.lines_without_price} ingredient(s) have no known price and are excluded from cost. Enter a price to include them.</div>` : ''}`;
    } catch (e) { res.innerHTML = `<div class="alert alert-danger mb-0">${esc(e.message)}</div>`; }
  };
  const dcalc = debounce(calc, 350);
  root.addEventListener('input', e => { const row = e.target.closest('[data-i]'); if (row && e.target.dataset.k) rows[+row.dataset.i][e.target.dataset.k] = e.target.value; if (e.target.closest('#pr') || ['os', 'ds', 'bf'].includes(e.target.id)) dcalc(); });
  root.addEventListener('change', e => { if (e.target.id === 'cs') calc(); if (e.target.dataset.k === 'u') { const row = e.target.closest('[data-i]'); rows[+row.dataset.i].u = e.target.value; calc(); } });
  root.addEventListener('click', e => { const rm = e.target.closest('[data-rm]'); if (rm) { rows.splice(+rm.closest('[data-i]').dataset.i, 1); if (!rows.length) rows.push({ q: '', u: 'g', n: '', p: '' }); draw(); calc(); } });
  $('#addRow', root).onclick = () => { rows.push({ q: '', u: 'g', n: '', p: '' }); draw(); };
  $('#loadR', root).onclick = () => pickRecipe(async id => { try { const r = (await api.get(`/api/recipes/${id}`)).data; rows = r.ingredients.map(i => ({ q: String(+i.quantity), u: i.unit, n: i.name, p: '' })); $('#os', root).value = r.base_servings; $('#ds', root).value = r.base_servings * 2; draw(); calc(); toast(`Loaded “${r.name}”`); } catch (e) { errToast(e); } });
  $('#gCalc', root).onclick = async () => { try { const g = k => +$('#g_' + k, root).value || 0; const d = (await api.post('/api/portion/people', { adults: g('adults'), teens: g('teens'), children: g('children'), seniors: g('seniors'), appetite: $('#g_app', root).value, event: $('#g_ev', root).value })).data;
    $('#ds', root).value = d.recommended_servings; $('#gRes', root).textContent = `${d.guests} guests ≈ ${d.adult_equivalents} adult portions → ${d.recommended_servings} servings. ${d.tip}`; calc(); } catch (e) { errToast(e); } };
  const conv = async () => { const out = $('#cr', root); try { const d = (await api.post('/api/portion/convert', { value: +$('#cv', root).value, from_unit: $('#cf', root).value, to_unit: $('#ct', root).value, ingredient: $('#ci', root).value || undefined })).data; out.className = 'fs-5 fw-bold text-forest'; out.textContent = `= ${d.display} ${unitLabel(d.unit)}`; } catch (e) { out.className = 'fs-6 text-danger'; out.textContent = e.message; } };
  ['cv', 'cf', 'ct', 'ci'].forEach(id => $('#' + id, root).oninput = debounce(conv, 300)); conv(); calc();
};

/* =============================== PANTRY ================================= */
Pages.pantry = async root => {
  const f = { category: '', status: '', q: '' };
  root.innerHTML = `<div class="row g-4"><div class="col-lg-4"><div class="card-soft sticky-side"><h5 id="pfTitle">Add ingredient</h5><form id="pf" novalidate>
    <div class="mb-2"><label class="form-label">Name *</label><input class="form-control" name="name" maxlength="120" required placeholder="e.g. paneer"></div>
    <div class="row g-2 mb-2"><div class="col-6"><label class="form-label">Quantity *</label><input class="form-control" type="number" step="any" min="0" name="quantity" required value="1"></div><div class="col-6"><label class="form-label">Unit</label><select class="form-select" name="unit">${opts(UNITS, 'piece')}</select></div></div>
    <div class="mb-2"><label class="form-label">Category</label><select class="form-select" name="category">${opts(CATS, '', 'Auto-detect')}</select></div>
    <div class="row g-2 mb-3"><div class="col-6"><label class="form-label">Expiry date</label><input class="form-control" type="date" name="expiry_date"></div><div class="col-6"><label class="form-label">Low-stock at</label><input class="form-control" type="number" step="any" min="0" name="min_quantity" value="0"></div></div>
    <div class="d-flex gap-2"><button class="btn btn-primary flex-grow-1" type="submit"><i class="bi bi-plus-lg"></i> <span id="pfBtn">Add to pantry</span></button><button type="button" class="btn btn-light d-none" id="pfCancel">Cancel</button></div></form></div></div>
    <div class="col-lg-8"><div id="alerts"></div>
      <div class="card-soft mb-4"><div class="row g-2 mb-3"><div class="col-md-5"><input class="form-control" id="sq" placeholder="Search pantry…"></div><div class="col-6 col-md-4"><select class="form-select" id="sc">${opts(CATS, '', 'All categories')}</select></div><div class="col-6 col-md-3"><select class="form-select" id="ss">${opts([['low', 'Low stock'], ['expiring', 'Expiring soon'], ['expired', 'Expired']], '', 'All items')}</select></div></div><div id="plist"></div></div>
      <div class="card-soft mb-4"><h5>📊 Food waste report</h5><div id="waste"></div></div>
      <div class="card-soft mb-4"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2"><h5 class="mb-0">🍳 Cook with what you have</h5><button class="btn btn-soft btn-sm" id="recBtn">Refresh</button></div><div id="recs"></div></div>
      <div class="card-soft"><div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2"><h5 class="mb-0">♻️ Zero-waste kitchen</h5><a class="btn btn-accent btn-sm" href="#/generator?zero"><i class="bi bi-magic"></i> AI recipe from expiring food</a></div><div id="zw"></div></div></div></div>`;
  let editing = null; const form = $('#pf', root);
  const statusChip = i => i.expired ? `<span class="chip red">Expired ${Math.abs(i.days_left)}d ago</span>` : i.expiring_soon ? `<span class="chip orange">${i.days_left === 0 ? 'Expires today' : i.days_left + 'd left'}</span>` : i.expiry_date ? `<span class="chip gray">${fmtDate(i.expiry_date)}</span>` : '';
  async function load() {
    const l = $('#plist', root);
    try {
      const [items, al] = await Promise.all([api.get('/api/pantry?' + qs(f)), api.get('/api/pantry/alerts')]);
      const a = al.data; $('#alerts', root).innerHTML = (a.expired.length + a.expiring.length + a.low.length) ? `<div class="alert alert-warning d-flex flex-wrap gap-3 align-items-center"><b><i class="bi bi-bell-fill"></i> Alerts:</b>${a.expired.length ? `<span>⚠️ ${a.expired.length} expired</span>` : ''}${a.expiring.length ? `<span>⏳ ${a.expiring.length} expiring within 3 days</span>` : ''}${a.low.length ? `<span>📉 ${a.low.length} low in stock</span>` : ''}</div>` : '';
      updateBadge(a);
      const by = {}; items.data.forEach(i => (by[i.category] = by[i.category] || []).push(i));
      l.innerHTML = items.data.length ? CATS.filter(c => by[c]).map(c => `<h6 class="text-muted text-uppercase small mt-3">${esc(c)}</h6><div class="table-responsive"><table class="table table-sm align-middle mb-0"><tbody>${by[c].map(i => `<tr><td class="text-capitalize fw-semibold">${esc(i.name)}</td><td style="width:170px"><div class="input-group input-group-sm"><input class="form-control" type="number" step="any" min="0" data-qty="${i.id}" value="${+i.quantity}"><span class="input-group-text">${esc(unitLabel(i.unit))}</span></div></td><td>${statusChip(i)} ${i.low_stock ? '<span class="chip red">Low stock</span>' : ''}</td><td class="text-end text-nowrap"><button class="btn btn-icon btn-light btn-sm text-success" data-out="used" data-id="${i.id}" title="Used up" aria-label="Used up"><i class="bi bi-check-lg"></i></button> <button class="btn btn-icon btn-light btn-sm text-warning" data-out="wasted" data-id="${i.id}" title="Thrown away" aria-label="Thrown away"><i class="bi bi-x-lg"></i></button> <button class="btn btn-icon btn-light btn-sm" data-edit="${i.id}"><i class="bi bi-pencil"></i></button> <button class="btn btn-icon btn-light btn-sm text-danger" data-del="${i.id}"><i class="bi bi-trash"></i></button></td></tr>`).join('')}</tbody></table></div>`).join('')
        : empty('🧺', f.q || f.category || f.status ? 'No items match' : 'Your pantry is empty', 'Add what you have at home to track expiry and get recipe ideas.');
      root._items = Object.fromEntries(items.data.map(i => [i.id, i]));
    } catch (e) { l.innerHTML = `<div class="alert alert-danger">${esc(e.message)}</div>`; }
  }
  async function loadRecs() {
    try { const d = await api.get('/api/pantry/recommendations'); $('#recs', root).innerHTML = d.data.length ? `<div class="row g-3">${d.data.slice(0, 6).map(r => recipeCard(r, { match: true, col: 'col-sm-6 col-xl-4', extra: r.missing.length ? `<div class="small text-muted">Missing: ${r.missing.slice(0, 3).map(esc).join(', ')}${r.missing.length > 3 ? '…' : ''}</div>` : '<div class="small text-forest">You have everything!</div>' })).join('')}</div>` : `<div class="text-muted small">${esc(d.message || 'No matching recipes yet — add more ingredients.')}</div>`;
      const z = (await api.get('/api/pantry/zero-waste')).data;
      $('#zw', root).innerHTML = z.expiring_items.length ? `<div class="mb-2">${z.expiring_items.map(i => `<span class="chip orange me-1">${esc(i.name)} · ${i.days_left === 0 ? 'today' : i.days_left + 'd'}</span>`).join('')}</div>` + (z.recipes.length ? `<div class="row g-3">${z.recipes.slice(0, 3).map(r => recipeCard(r, { match: true, col: 'col-sm-6 col-xl-4', extra: `<div class="small text-forest">Uses expiring: ${r.uses_priority.map(esc).join(', ')}</div>` })).join('')}</div>` : '<div class="text-muted small">No catalogue recipe uses these — try the AI generator.</div>') : '<div class="text-muted small">Nothing expires in the next 5 days. 🎉</div>';
    } catch (e) { $('#recs', root).innerHTML = esc(e.message); }
  }
  const syncLabels = () => { const t = $('#pfTitle', root), b = $('#pfBtn', root); if (t) t.textContent = editing ? 'Edit ingredient' : 'Add ingredient'; if (b) b.textContent = editing ? 'Save changes' : 'Add to pantry'; $('#pfCancel', root).classList.toggle('d-none', !editing); };
  const reset = () => { editing = null; form.reset(); form.quantity.value = 1; form.min_quantity.value = 0; syncLabels(); };
  form.onsubmit = e => { e.preventDefault(); busy($('button[type=submit]', form), async () => {
    const body = { name: form.name.value, quantity: form.quantity.value, unit: form.unit.value, category: form.category.value || undefined, expiry_date: form.expiry_date.value || undefined, min_quantity: form.min_quantity.value };
    try { editing ? await api.put(`/api/pantry/${editing}`, body) : await api.post('/api/pantry', body); toast(editing ? 'Item updated' : 'Added to pantry'); reset(); await load(); loadRecs(); } catch (err) { errToast(err); } }).then(syncLabels); };
  $('#pfCancel', root).onclick = reset;
  root.addEventListener('click', async e => {
    const ed = e.target.closest('[data-edit]'), dl = e.target.closest('[data-del]');
    if (ed) { const i = root._items[ed.dataset.edit]; editing = i.id; form.name.value = i.name; form.quantity.value = +i.quantity; form.unit.value = ['g', 'kg', 'ml', 'l', 'tsp', 'tbsp', 'cup', 'piece', 'pinch', 'oz', 'lb', 'fl_oz'].includes(i.unit) ? i.unit : 'piece'; form.category.value = i.category; form.expiry_date.value = i.expiry_date || ''; form.min_quantity.value = +i.min_quantity; $('#pfTitle', root).textContent = 'Edit ingredient'; $('#pfBtn', root).textContent = 'Save changes'; $('#pfCancel', root).classList.remove('d-none'); form.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
    const out = e.target.closest('[data-out]');
    if (out && await confirmBox(out.dataset.out === 'used' ? 'Mark this item as used up? It will leave your pantry.' : 'Mark this item as thrown away? It will leave your pantry.', 'Yes', 'btn-primary')) { try { await api.post(`/api/waste/${out.dataset.id}`, { outcome: out.dataset.out }); toast('Saved to your report'); await load(); loadRecs(); loadWaste($('#waste', root)); } catch (err) { errToast(err); } }
    if (dl && await confirmBox('Remove this item from your pantry?', 'Remove')) { try { await api.del(`/api/pantry/${dl.dataset.del}`); toast('Removed'); await load(); loadRecs(); } catch (err) { errToast(err); } }
  });
  root.addEventListener('change', async e => { const q = e.target.dataset.qty; if (q) { try { await api.patch(`/api/pantry/${q}/quantity`, { quantity: e.target.value }); toast('Quantity updated'); load(); } catch (err) { errToast(err); load(); } } });
  $('#sq', root).oninput = debounce(e => { f.q = e.target.value; load(); }, 300); $('#sc', root).onchange = e => { f.category = e.target.value; load(); }; $('#ss', root).onchange = e => { f.status = e.target.value; load(); };
  $('#recBtn', root).onclick = loadRecs; load(); loadRecs(); loadWaste($('#waste', root));
};

/* ============================== MEAL PLANNER ============================ */
Pages.planner = async root => {
  let plans = [], cur = null, genInfo = null;
  const p0 = App.prefs || {};
  const monday = () => { const d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
  root.innerHTML = `<div class="row g-4"><div class="col-lg-3"><div class="card-soft mb-3"><h5>Generate a weekly plan</h5><form id="gf" novalidate>
      <div class="mb-2"><label class="form-label">Plan name</label><input class="form-control" id="gn" placeholder="Optional"></div>
      <div class="mb-2"><label class="form-label">Diet</label><select class="form-select" id="gd">${opts([['any', 'Any'], ['vegetarian', 'Vegetarian'], ['non-vegetarian', 'Non-vegetarian'], ['vegan', 'Vegan']], p0.diet || 'any')}</select></div>
      <div class="mb-2"><label class="form-label">Daily calories</label><input class="form-control" type="number" id="gc" min="800" max="6000" value="${p0.calorie_target || 2000}"></div>
      <div class="mb-2"><label class="form-label">Weekly food budget (${esc(App.cur)})</label><input class="form-control" type="number" id="gb" min="0" value="${p0.weekly_budget || 3000}"></div>
      <div class="mb-3"><label class="form-label">Week starting</label><input class="form-control" type="date" id="gw" value="${monday()}"></div>
      <button class="btn btn-accent w-100" type="submit" id="gGo"><i class="bi bi-stars"></i> Generate plan</button></form></div>
      <div class="card-soft"><h6>Saved plans</h6><div id="plist"></div></div></div>
    <div class="col-lg-9" id="pview"></div></div>`;
  const list = () => { $('#plist', root).innerHTML = plans.length ? plans.map(p => `<button class="btn w-100 text-start mb-1 ${cur && cur.id === p.id ? 'btn-primary' : 'btn-light'}" data-pid="${p.id}"><div class="fw-semibold text-truncate">${esc(p.name)}</div><small class="${cur && cur.id === p.id ? '' : 'text-muted'}">${fmtDate(p.week_start)} · ${p.generated_by === 'ai' ? '✨ AI' : 'rules'}</small></button>`).join('') : '<div class="small text-muted">No plans yet.</div>'; };
  async function loadPlans(selectId) { plans = (await api.get('/api/planner')).data; const id = selectId || (cur && cur.id) || plans[0]?.id; if (id) await show(id); else { cur = null; list(); view(); } }
  async function show(id) { cur = (await api.get(`/api/planner/${id}`)).data; list(); view(); }
  function view() {
    const v = $('#pview', root);
    if (!cur) return v.innerHTML = `<div class="card-soft">${empty('📅', 'No meal plan yet', 'Choose your diet, calories and budget, then generate a seven-day plan.')}</div>`;
    const p = cur, tgt = p.calorie_target;
    v.innerHTML = `<div class="card-soft mb-3"><div class="d-flex flex-wrap justify-content-between align-items-start gap-2"><div><h4 class="mb-1">${esc(p.name)}</h4><div class="text-muted small">Week of ${fmtDate(p.week_start)} · ${esc(p.diet)} diet · target ${nf(tgt)} kcal/day</div>
      ${genInfo && genInfo.id === p.id ? `<div class="mt-2">${aiBadge({ mode: genInfo.mode, model: genInfo.model, notice: genInfo.notice })}</div>` : ''}</div>
      <div class="d-flex gap-2 flex-wrap"><button class="btn btn-accent btn-sm" id="mkList"><i class="bi bi-cart-plus"></i> Grocery list</button><button class="btn btn-soft btn-sm" id="regen"><i class="bi bi-pencil"></i> Rename / edit</button><button class="btn btn-outline-danger btn-sm" id="delPlan"><i class="bi bi-trash"></i></button></div></div>
      <div class="row g-3 mt-2 text-center"><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${nf(p.avg_calories)}</b><span>Avg kcal / day</span></div></div></div>
      <div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(p.total_cost)}</b><span>Estimated cost${p.weekly_budget > 0 ? ` of ${money(p.weekly_budget)}` : ''}</span></div></div></div>
      <div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b class="${p.within_budget === false ? 'text-danger' : 'text-forest'}">${p.within_budget === null ? '—' : p.within_budget ? 'Within budget ✓' : 'Over budget'}</b><span>Budget status</span></div></div></div></div></div>
      <div class="plan-grid">${p.days.map(d => `<div class="plan-day"><h6>${DAYS[d.day_index]}</h6>${d.items.map(it => `<div class="plan-meal"><div class="d-flex justify-content-between"><span class="mt">${it.meal_type}</span><span class="small text-muted">${nf(it.calories)} kcal</span></div>
        <div class="nm" ${it.recipe_id ? `data-open="${it.recipe_id}"` : ''}>${esc(it.name || 'Removed recipe')}</div>
        <div class="d-flex align-items-center gap-1 mt-1"><input type="number" class="form-control form-control-sm px-1" style="width:56px" min="0.25" step="0.25" value="${it.servings}" data-sv="${it.id}" title="Servings"><span class="small text-muted flex-grow-1 text-nowrap">serv · ${money(it.cost)}</span></div>
        <div class="d-flex justify-content-between mt-1 px-1"><button class="btn btn-link p-0 text-forest keep" data-act="auto" data-id="${it.id}" title="Swap for another meal"><i class="bi bi-shuffle"></i></button><button class="btn btn-link p-0 text-forest keep" data-act="pick" data-id="${it.id}" data-meal="${it.meal_type}" title="Choose a recipe"><i class="bi bi-search"></i></button>
        <button class="btn btn-link p-0 text-forest keep" data-act="log" data-id="${it.id}" title="I ate this – log nutrition"><i class="bi bi-check2-circle"></i></button><button class="btn btn-link p-0 text-danger keep" data-act="rm" data-id="${it.id}" title="Remove"><i class="bi bi-x-lg"></i></button></div></div>`).join('')}
        <div class="small mt-2 ${d.calories > tgt * 1.15 ? 'text-danger' : d.calories < tgt * .85 ? 'text-orange' : 'text-forest'} fw-semibold">${nf(d.calories)} kcal · P ${nf(d.protein)}g · ${money(d.cost)}</div></div>`).join('')}</div>`;
  }
  $('#gf', root).onsubmit = e => { e.preventDefault(); busy($('#gGo', root), async () => { try {
    $('#pview', root).innerHTML = `<div class="card-soft">${spinner(App.ai?.configured ? 'Your AI dietitian is planning the week…' : 'Planning your week…')}</div>`;
    const d = (await api.post('/api/planner/generate', { name: $('#gn', root).value, diet: $('#gd', root).value, calorie_target: +$('#gc', root).value, weekly_budget: +$('#gb', root).value, week_start: $('#gw', root).value })).data;
    genInfo = { id: d.id, ...d.generation }; toast('Meal plan created and saved ✅'); await loadPlans(d.id);
  } catch (err) { errToast(err); view(); } }); };
  root.addEventListener('click', async e => {
    const pid = e.target.closest('[data-pid]'); if (pid) return show(+pid.dataset.pid).catch(errToast);
    if (e.target.closest('#delPlan') && await confirmBox(`Delete the plan “${cur.name}”?`)) { try { await api.del(`/api/planner/${cur.id}`); cur = null; toast('Plan deleted'); loadPlans(); } catch (err) { errToast(err); } return; }
    if (e.target.closest('#mkList')) { const m = modal({ title: 'Create grocery list', size: 'modal-sm', body: `<p class="small text-muted">Merges every ingredient in this plan into one list with estimated prices.</p><div class="form-check"><input class="form-check-input" type="checkbox" id="up" checked><label for="up" class="form-check-label">Skip items I already have in my pantry</label></div>`, footer: '<button class="btn btn-primary" id="mk">Create list</button>' });
      $('#mk', m.el).onclick = ev => busy(ev.currentTarget, async () => { try { const d = (await api.post('/api/grocery/from-plan', { plan_id: cur.id, use_pantry: $('#up', m.el).checked })).data; m.close(); toast(`List created: ${d.totals.items} items, about ${money(d.totals.estimated)}`); location.hash = '#/grocery'; } catch (err) { errToast(err); } }); return; }
    if (e.target.closest('#regen')) { const m = modal({ title: 'Edit plan', size: 'modal-sm', body: `<div class="mb-2"><label class="form-label">Name</label><input class="form-control" id="en" value="${esc(cur.name)}"></div><div class="mb-2"><label class="form-label">Week start</label><input class="form-control" type="date" id="ew" value="${cur.week_start}"></div><div class="mb-2"><label class="form-label">Daily calories</label><input class="form-control" type="number" id="ec" value="${cur.calorie_target}"></div><div><label class="form-label">Weekly budget</label><input class="form-control" type="number" id="eb" value="${cur.weekly_budget}"></div>`, footer: '<button class="btn btn-primary" id="es">Save</button>' });
      $('#es', m.el).onclick = async () => { try { await api.put(`/api/planner/${cur.id}`, { name: $('#en', m.el).value, week_start: $('#ew', m.el).value, calorie_target: +$('#ec', m.el).value, weekly_budget: +$('#eb', m.el).value }); m.close(); toast('Plan updated'); loadPlans(cur.id); } catch (err) { errToast(err); } }; return; }
    const b = e.target.closest('[data-act]'); if (!b) return; const id = b.dataset.id, a = b.dataset.act, base = `/api/planner/${cur.id}/items/${id}`;
    try {
      if (a === 'auto') { cur = (await api.post(`${base}/replace`, {})).data; toast('Meal swapped'); view(); }
      else if (a === 'pick') pickRecipe(async rid => { try { cur = (await api.post(`${base}/replace`, { recipe_id: rid })).data; toast('Meal replaced'); view(); } catch (err) { errToast(err); } }, { meal: b.dataset.meal });
      else if (a === 'rm') { cur = (await api.del(base)).data; view(); }
      else if (a === 'log') { const d = await api.post(`${base}/log`, {}); toast(`Logged “${d.data.food_name}” to today's nutrition`); }
    } catch (err) { errToast(err); }
  });
  root.addEventListener('change', async e => { const s = e.target.dataset.sv; if (!s) return; try { cur = (await api.put(`/api/planner/${cur.id}/items/${s}`, { servings: +e.target.value })).data; view(); } catch (err) { errToast(err); view(); } });
  loadPlans().catch(errToast);
};
