/* RecipeWise AI 2.0 pages: Fridge Scanner, Receipt Scanner, Recipe Importer, Family Profiles, Regional Cuisine, Food Waste */

/* ---------- shared helpers ---------- */
function readImage(file, maxDim = 1600) {
  return new Promise((resolve, reject) => {
    if (!file || !/^image\//.test(file.type)) return reject(new Error('Please choose an image file (JPG, PNG or WebP).'));
    const url = URL.createObjectURL(file), img = new Image();
    img.onload = () => {
      const k = Math.min(1, maxDim / Math.max(img.width, img.height)), c = document.createElement('canvas');
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
      resolve(c.toDataURL('image/jpeg', 0.85));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('That image could not be opened.')); };
    img.src = url;
  });
}
function photoPicker(host, label, maxDim = 1600) {
  let data = null;
  host.innerHTML = `<label class="form-label">${esc(label)}</label><input class="form-control" type="file" accept="image/*" capture="environment"><div class="pp-prev mt-2"></div>`;
  $('input', host).onchange = async e => {
    const f = e.target.files[0]; data = null; $('.pp-prev', host).innerHTML = '';
    if (!f) return;
    try { data = await readImage(f, maxDim); $('.pp-prev', host).innerHTML = `<img src="${data}" alt="Preview" class="img-fluid rounded-3 border" style="max-height:260px">`; }
    catch (err) { errToast(err); e.target.value = ''; }
  };
  return { get: () => data };
}
const addDaysStr = n => { const d = new Date(); d.setDate(d.getDate() + n); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const SCAN_UNITS = ['g', 'kg', 'ml', 'l', 'piece'];
let _charts = [];
function drawChart(canvas, cfg) { const c = new Chart(canvas, cfg); _charts.push(c); return c; }
function killCharts() { _charts.forEach(c => { try { c.destroy(); } catch (e) { } }); _charts = []; }
const noAiNotice = `<div class="alert alert-warning small mb-3"><i class="bi bi-exclamation-triangle"></i> Photo scanning needs an AI key with image support (ANTHROPIC_API_KEY or OPENAI_API_KEY) on the server. Until then this feature is switched off — it never shows made-up results.</div>`;

/* compact AI-recipe result with save / cook buttons (same actions as the generator) */
function showGenRecipe(host, res) {
  if (!res.recipe) { host.innerHTML = `<div class="card-soft">${empty('🤔', 'No recipe found', 'Try fewer or different ingredients.')}</div>`; return; }
  const r = res.recipe;
  host.innerHTML = `<div class="card-soft"><div class="mb-2">${aiBadge(res)}</div><h4>${esc(r.name)}</h4><div class="rv"></div><div class="d-flex flex-wrap gap-2 mt-3 pt-3 border-top act"></div></div>`;
  const v = mountRecipeView($('.rv', host), r, false), act = $('.act', host);
  act.innerHTML = `<button class="btn btn-accent" data-a="cook"><i class="bi bi-play-circle"></i> Cook mode</button><button class="btn btn-primary" data-a="save"><i class="bi bi-bookmark-plus"></i> Save to My Recipes</button>`;
  act.onclick = e => { const b = e.target.closest('[data-a]'); if (!b) return;
    if (b.dataset.a === 'cook') cookMode(r, v.servings());
    else busy(b, async () => { try { const d = await api.post('/api/recipes', { ...r, is_ai_generated: res.mode === 'ai' }); toast('Saved to My Recipes ✅'); act.innerHTML = `<button class="btn btn-primary" data-a="o">Open saved recipe</button>`; act.onclick = () => openRecipe(d.data.id); } catch (err) { errToast(err); } }); };
}

/* ============================== AI FRIDGE SCANNER ============================== */
Pages.fridge = async root => {
  const aiOn = (await api.get('/api/scan/status')).data.available;
  root.innerHTML = `<div class="row g-4"><div class="col-lg-4"><div class="card-soft sticky-side"><h4>AI Fridge Scanner</h4>
    <p class="text-muted small">Photograph your fridge, a shelf or a grocery bag. An AI model lists what it can see; you fix anything it got wrong, then add it to your pantry or cook with it.</p>
    ${aiOn ? '' : noAiNotice}<div id="pick"></div><button class="btn btn-accent w-100 mt-3" id="scan" ${aiOn ? '' : 'disabled'}><i class="bi bi-camera"></i> Scan photo</button></div></div>
    <div class="col-lg-8" id="out"><div class="card-soft">${empty('🧊', 'Your detected ingredients will appear here', 'Upload a clear, well-lit photo to begin.')}</div></div></div>`;
  const pick = photoPicker($('#pick', root), 'Fridge or grocery photo'), out = $('#out', root);
  const row = (it, i) => `<tr data-i="${i}"><td><input type="checkbox" class="form-check-input" data-f="on" checked></td>
    <td><input class="form-control form-control-sm" data-f="name" value="${esc(it.name)}" maxlength="120"></td>
    <td style="width:90px"><input class="form-control form-control-sm" type="number" min="0.01" step="any" data-f="q" value="${it.quantity}"></td>
    <td style="width:90px"><select class="form-select form-select-sm" data-f="u">${opts(SCAN_UNITS, it.unit)}</select></td>
    <td style="width:110px"><input class="form-control form-control-sm" type="number" min="0" max="365" data-f="days" placeholder="days" value="${it.shelf_days ?? ''}" title="Days until it should be used (AI estimate)"></td>
    <td><span class="chip ${it.confidence === 'high' ? '' : it.confidence === 'low' ? 'red' : 'orange'}">${esc(it.confidence)}</span></td></tr>`;
  const collect = () => $$('tr[data-i]', out).filter(r => $('[data-f=on]', r).checked && $('[data-f=name]', r).value.trim()).map(r => {
    const days = $('[data-f=days]', r).value; return { name: $('[data-f=name]', r).value.trim(), quantity: +$('[data-f=q]', r).value || 1, unit: $('[data-f=u]', r).value, expiry_date: days !== '' ? addDaysStr(+days) : undefined }; });
  $('#scan', root).onclick = e => busy(e.currentTarget, async () => {
    const img = pick.get(); if (!img) return toast('Choose a photo first', 'warn');
    out.innerHTML = `<div class="card-soft">${spinner('The AI is looking at your photo…')}</div>`;
    try {
      const d = (await api.post('/api/scan/fridge', { image: img })).data;
      if (!d.items.length) { out.innerHTML = `<div class="card-soft">${empty('🤷', 'No food detected', esc(d.notes || 'Try a closer, brighter photo.'))}</div>`; return; }
      const soon = d.items.filter(i => i.perishable && i.shelf_days != null && i.shelf_days <= 5);
      out.innerHTML = `<div class="card-soft"><div class="mb-2">${aiBadge(d)}</div><div class="small text-muted mb-3">${esc(d.note)}</div>
        ${soon.length ? `<div class="alert alert-warning py-2 small"><b>⏳ May need using soon (estimate):</b> ${soon.map(i => `${esc(i.name)} (~${i.shelf_days}d)`).join(', ')}</div>` : ''}
        <div class="table-responsive"><table class="table table-sm align-middle"><thead><tr><th></th><th>Item</th><th>Qty</th><th>Unit</th><th>Use within</th><th>Confidence</th></tr></thead><tbody>${d.items.map(row).join('')}</tbody></table></div>
        <div class="d-flex flex-wrap gap-2 mt-2"><button class="btn btn-primary" id="toPantry"><i class="bi bi-basket3"></i> Add selected to pantry</button><button class="btn btn-accent" id="toRecipe"><i class="bi bi-magic"></i> Cook with selected</button></div></div><div id="genOut" class="mt-4"></div>`;
      $('#toPantry', out).onclick = ev => busy(ev.currentTarget, async () => { const items = collect(); if (!items.length) return toast('Select at least one item', 'warn');
        try { const r = (await api.post('/api/scan/add-to-pantry', { items })).data; toast(`Pantry updated: ${r.added} new, ${r.merged} topped up ✅`); } catch (err) { errToast(err); } });
      $('#toRecipe', out).onclick = ev => busy(ev.currentTarget, async () => { const items = collect(); if (!items.length) return toast('Select at least one item', 'warn');
        const g = $('#genOut', out); g.innerHTML = `<div class="card-soft">${spinner('Your AI chef is thinking…')}</div>`;
        try { showGenRecipe(g, (await api.post('/api/ai/generate-recipe', { ingredients: items.map(i => i.name).slice(0, 40), diet: App.prefs?.diet || 'any', servings: 2 })).data); } catch (err) { g.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`; } });
    } catch (err) { out.innerHTML = `<div class="card-soft"><div class="alert alert-danger mb-0">${esc(err.message)}</div></div>`; }
  });
};

/* ============================== RECEIPT SCANNER + SPENDING ============================== */
Pages.receipts = async root => {
  window.pageCleanup = killCharts;
  const aiOn = (await api.get('/api/scan/status')).data.available;
  root.innerHTML = `<div class="row g-4"><div class="col-lg-4"><div class="card-soft sticky-side"><h4>Receipt Scanner</h4>
    <p class="text-muted small">Upload a grocery receipt. An AI model reads the lines; you verify them before anything is saved or added to your pantry.</p>
    ${aiOn ? '' : noAiNotice}<div id="pick"></div><button class="btn btn-accent w-100 mt-3" id="scan" ${aiOn ? '' : 'disabled'}><i class="bi bi-receipt"></i> Read receipt</button>
    <button class="btn btn-soft w-100 mt-2" id="manual"><i class="bi bi-pencil-square"></i> Enter receipt manually</button></div></div>
    <div class="col-lg-8"><div id="form"></div><div class="card-soft mb-4"><div class="section-title"><i class="bi bi-graph-up text-forest"></i> Grocery spending</div><div id="rep">${spinner()}</div></div>
    <div class="card-soft"><div class="section-title"><i class="bi bi-clock-history text-forest"></i> Saved receipts</div><div id="list">${spinner()}</div></div></div></div>`;
  const pick = photoPicker($('#pick', root), 'Receipt photo'), form = $('#form', root);
  const lineRow = (it = { name: '', quantity: 1, unit: 'piece', price: 0 }) => `<tr><td><input class="form-control form-control-sm" data-f="name" value="${esc(it.name)}" maxlength="120"></td>
    <td style="width:80px"><input class="form-control form-control-sm" type="number" min="0.01" step="any" data-f="q" value="${it.quantity}"></td>
    <td style="width:90px"><select class="form-select form-select-sm" data-f="u">${opts(SCAN_UNITS, it.unit)}</select></td>
    <td style="width:100px"><input class="form-control form-control-sm" type="number" min="0" step="any" data-f="p" value="${it.price}"></td>
    <td style="width:36px"><button class="btn btn-icon btn-light btn-sm" data-rm type="button"><i class="bi bi-x"></i></button></td></tr>`;
  function showForm(d, src) {
    form.innerHTML = `<div class="card-soft mb-4"><div class="mb-2">${d.mode === 'ai' ? aiBadge(d) : ''}</div>${d.note ? `<div class="small text-muted mb-3">${esc(d.note)}</div>` : ''}
      <div class="row g-2 mb-3"><div class="col-md-5"><label class="form-label">Store</label><input class="form-control" id="rStore" maxlength="120" value="${esc(d.store || '')}"></div>
      <div class="col-md-4"><label class="form-label">Date</label><input class="form-control" type="date" id="rDate" max="${todayStr()}" value="${esc(d.date || todayStr())}"></div>
      <div class="col-md-3"><label class="form-label">Total (${esc(App.cur)})</label><input class="form-control" type="number" min="0" step="any" id="rTotal" value="${d.total ?? ''}"></div></div>
      <div class="table-responsive"><table class="table table-sm align-middle"><thead><tr><th>Item</th><th>Qty</th><th>Unit</th><th>Price</th><th></th></tr></thead><tbody id="lines">${(d.items.length ? d.items : [undefined]).map(i => lineRow(i)).join('')}</tbody></table></div>
      <button class="btn btn-soft btn-sm mb-3" id="addLine" type="button"><i class="bi bi-plus"></i> Add line</button>
      <div class="form-check mb-3"><input class="form-check-input" type="checkbox" id="rPantry" checked><label class="form-check-label" for="rPantry">Add these items to my pantry</label></div>
      <div class="d-flex gap-2"><button class="btn btn-primary" id="rSave"><i class="bi bi-check2-circle"></i> Confirm &amp; save</button><button class="btn btn-light" id="rCancel">Cancel</button></div></div>`;
    const tb = $('#lines', form);
    $('#addLine', form).onclick = () => tb.insertAdjacentHTML('beforeend', lineRow());
    tb.onclick = e => { const b = e.target.closest('[data-rm]'); if (b && $$('tr', tb).length > 1) b.closest('tr').remove(); };
    $('#rCancel', form).onclick = () => { form.innerHTML = ''; };
    $('#rSave', form).onclick = e => busy(e.currentTarget, async () => {
      const items = $$('tr', tb).map(r => ({ name: $('[data-f=name]', r).value.trim(), quantity: +$('[data-f=q]', r).value || 1, unit: $('[data-f=u]', r).value, price: +$('[data-f=p]', r).value || 0 })).filter(i => i.name);
      if (!items.length) return toast('Add at least one item', 'warn');
      try { const total = $('#rTotal', form).value;
        const r = (await api.post('/api/receipts', { store: $('#rStore', form).value, purchased_on: $('#rDate', form).value, total: total === '' ? undefined : +total, items, add_to_pantry: $('#rPantry', form).checked, source: src })).data;
        toast(`Receipt saved (${money(r.total)})${r.pantry ? ' · pantry updated' : ''} ✅`); form.innerHTML = ''; loadAll(); } catch (err) { errToast(err); } });
  }
  $('#manual', root).onclick = () => showForm({ items: [], mode: 'manual' }, 'manual');
  $('#scan', root).onclick = e => busy(e.currentTarget, async () => {
    const img = pick.get(); if (!img) return toast('Choose a receipt photo first', 'warn');
    form.innerHTML = `<div class="card-soft mb-4">${spinner('Reading your receipt…')}</div>`;
    try { showForm((await api.post('/api/scan/receipt', { image: img })).data, 'scan'); } catch (err) { form.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`; } });
  async function loadAll() {
    try {
      const [rep, list] = await Promise.all([api.get('/api/receipts/report'), api.get('/api/receipts')]), r = rep.data;
      $('#rep', root).innerHTML = `<div class="row g-3 align-items-center"><div class="col-md-4"><div class="display-6 fw-bold text-forest">${money(r.this_month)}</div><div class="small text-muted">spent this month</div>
        ${r.monthly_budget_estimate ? `<div class="small mt-2">Budget estimate: <b>${money(r.monthly_budget_estimate)}</b> <span class="text-muted">(your weekly budget × 52 ÷ 12)</span></div>` : ''}
        ${r.categories_this_month.slice(0, 5).map(c => `<div class="small d-flex justify-content-between"><span>${esc(c.category)}</span><b>${money(c.spent)}</b></div>`).join('')}</div>
        <div class="col-md-8"><canvas id="spendChart" height="150"></canvas></div></div>`;
      killCharts();
      drawChart($('#spendChart', root), { type: 'bar', data: { labels: r.months.map(m => m.month), datasets: [{ label: 'Spent', data: r.months.map(m => m.spent), backgroundColor: '#1F5C3A', borderRadius: 6 }] }, options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } } });
      $('#list', root).innerHTML = list.data.length ? list.data.map(x => `<div class="d-flex justify-content-between align-items-start border-bottom py-2"><div><b>${esc(x.store || 'Receipt')}</b> <span class="text-muted small">· ${fmtDate(String(x.purchased_on).slice(0, 10))}</span><div class="small text-muted">${x.items.slice(0, 6).map(i => esc(i.name)).join(', ')}${x.items.length > 6 ? '…' : ''}</div></div>
        <div class="text-end"><b>${money(x.total)}</b><div><button class="btn btn-link btn-sm text-danger p-0" data-del="${x.id}">Delete</button></div></div></div>`).join('') : empty('🧾', 'No receipts yet', 'Scan or enter a receipt to start tracking spending.');
    } catch (err) { $('#rep', root).innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`; }
  }
  root.addEventListener('click', async e => { const b = e.target.closest('[data-del]'); if (b && await confirmBox('Delete this receipt? Pantry items already added stay.')) { try { await api.del(`/api/receipts/${b.dataset.del}`); toast('Receipt deleted'); loadAll(); } catch (err) { errToast(err); } } });
  loadAll();
};

/* ============================== RECIPE IMPORTER ============================== */
Pages.importer = async root => {
  root.innerHTML = `<div class="row g-4"><div class="col-lg-5"><div class="card-soft"><h4>Recipe Importer</h4>
    <p class="text-muted small">Paste the link of a recipe web page. RecipeWise reads the recipe data the page publishes (title, ingredients, steps, times), lets you edit it, then saves it to your collection.</p>
    <form id="iForm" novalidate><label class="form-label">Recipe web page link</label><input class="form-control" id="iUrl" type="url" placeholder="https://…" required>
    <button class="btn btn-accent w-100 mt-3" type="submit"><i class="bi bi-cloud-download"></i> Import recipe</button></form>
    <div class="small text-muted mt-3"><b>Works with</b> pages that include standard recipe data (most recipe sites). <b>Not supported:</b> YouTube/Instagram/video links, and pages without recipe data — for those, add the recipe manually.</div></div></div>
    <div class="col-lg-7" id="iOut"><div class="card-soft">${empty('🔗', 'Paste a recipe link to begin', '')}</div></div></div>`;
  const out = $('#iOut', root);
  $('#iForm', root).onsubmit = e => { e.preventDefault(); busy($('button', e.target), async () => {
    const url = $('#iUrl', root).value.trim(); if (!/^https?:\/\//i.test(url)) return toast('Paste a full link starting with http:// or https://', 'warn');
    out.innerHTML = `<div class="card-soft">${spinner('Reading the page…')}</div>`;
    try {
      const r = (await api.post('/api/import/preview', { url })).data;
      out.innerHTML = `<div class="card-soft"><h4>${esc(r.name)}</h4><p class="text-muted">${esc(r.description)}</p>
        <div class="d-flex flex-wrap gap-2 mb-3"><span class="chip"><i class="bi bi-people"></i> ${r.base_servings} servings</span><span class="chip"><i class="bi bi-clock"></i> ${r.prep_time + r.cook_time} min</span><span class="chip gray">${esc(r.cuisine)}</span></div>
        <div class="row"><div class="col-md-6"><h6>Ingredients (${r.ingredients.length})</h6><ul class="small">${r.ingredients.map(i => `<li>${esc(fmtQty(i.quantity, i.unit))} ${esc(unitLabel(i.unit))} ${esc(i.name)}${i.note ? ` <span class="text-muted">(${esc(i.note)})</span>` : ''}</li>`).join('')}</ul></div>
        <div class="col-md-6"><h6>Steps (${r.steps.length})</h6><ol class="small">${r.steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol></div></div>
        <div class="alert alert-light border small">Please check the quantities and units — they are parsed from text and may need a tweak.</div>
        <button class="btn btn-primary" id="iEdit"><i class="bi bi-pencil"></i> Review, edit &amp; save</button></div>`;
      $('#iEdit', out).onclick = () => openRecipeForm(null, d => { toast('Imported recipe saved ✅'); out.innerHTML = `<div class="card-soft text-center">${empty('✅', 'Saved to My Recipes', '')}<button class="btn btn-primary" onclick="openRecipe(${d.id})">Open recipe</button></div>`; }, r);
    } catch (err) { out.innerHTML = `<div class="card-soft"><div class="alert alert-danger mb-0">${esc(err.message)}</div></div>`; }
  }); };
};

/* ============================== FAMILY PROFILES ============================== */
Pages.family = async root => {
  const DIETS = [['any', 'No restriction'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['non-vegetarian', 'Non-vegetarian']];
  let members = [];
  root.innerHTML = `<div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"><div><h4 class="mb-0">Family Profiles</h4><div class="small text-muted">Everyone's diet, allergies and likes in one place — then get meals that suit the whole table.</div></div><button class="btn btn-accent" id="addM"><i class="bi bi-person-plus"></i> Add member</button></div>
    <div id="mList"></div><div class="card-soft mt-4"><div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2"><div class="section-title mb-0"><i class="bi bi-stars text-orange"></i> Meals for the family</div>
    <div class="d-flex gap-2"><select class="form-select form-select-sm" id="rMeal">${opts(['Breakfast', 'Lunch', 'Dinner', 'Snacks'], '', 'Any meal')}</select><button class="btn btn-primary btn-sm" id="rGo">Suggest meals</button></div></div><div id="recs" class="text-muted small">Add family members, then tap “Suggest meals”.</div></div>`;
  async function load() {
    members = (await api.get('/api/family')).data;
    $('#mList', root).innerHTML = members.length ? `<div class="row g-3">${members.map(m => `<div class="col-md-6 col-xl-4"><div class="card-soft h-100"><div class="d-flex justify-content-between"><h5 class="mb-1">${esc(m.name)}</h5><div><button class="btn btn-icon btn-light btn-sm" data-edit="${m.id}"><i class="bi bi-pencil"></i></button> <button class="btn btn-icon btn-light btn-sm" data-del="${m.id}"><i class="bi bi-trash"></i></button></div></div>
      <span class="chip gray mb-2">${esc(DIETS.find(d => d[0] === m.diet)[1])}</span>
      ${m.allergies.length ? `<div class="small mb-1"><b class="text-danger">Allergies:</b> ${m.allergies.map(esc).join(', ')}</div>` : ''}${m.dislikes.length ? `<div class="small mb-1"><b>Dislikes:</b> ${m.dislikes.map(esc).join(', ')}</div>` : ''}${m.favourites.length ? `<div class="small mb-1"><b class="text-forest">Loves:</b> ${m.favourites.map(esc).join(', ')}</div>` : ''}${m.notes ? `<div class="small text-muted">${esc(m.notes)}</div>` : ''}</div></div>`).join('')}</div>`
      : `<div class="card-soft">${empty('👨‍👩‍👧', 'No family members yet', 'Add the people you cook for.')}</div>`;
  }
  function form(m) {
    const mod = modal({ title: m ? 'Edit member' : 'Add family member', body: `<form id="mf" novalidate><div class="row g-3"><div class="col-12"><label class="form-label">Name *</label><input class="form-control" name="name" maxlength="80" value="${esc(m?.name || '')}"></div>
      <div class="col-12"><label class="form-label">Diet</label><select class="form-select" name="diet">${opts(DIETS, m?.diet || 'any')}</select></div>
      <div class="col-12"><label class="form-label">Allergies <span class="text-muted fw-normal">(comma separated)</span></label><input class="form-control" name="allergies" placeholder="peanut, milk" value="${esc((m?.allergies || []).join(', '))}"></div>
      <div class="col-12"><label class="form-label">Dislikes</label><input class="form-control" name="dislikes" placeholder="brinjal, bitter gourd" value="${esc((m?.dislikes || []).join(', '))}"></div>
      <div class="col-12"><label class="form-label">Favourite foods</label><input class="form-control" name="favourites" placeholder="paneer, dosa" value="${esc((m?.favourites || []).join(', '))}"></div>
      <div class="col-12"><label class="form-label">Notes</label><input class="form-control" name="notes" maxlength="300" value="${esc(m?.notes || '')}"></div></div><div class="text-danger small mt-2" id="mErr"></div></form>`,
      footer: '<button class="btn btn-light" data-bs-dismiss="modal">Cancel</button><button class="btn btn-primary" id="mSave">Save</button>' });
    $('#mSave', mod.el).onclick = e => busy(e.currentTarget, async () => { const f = $('#mf', mod.el).elements; const body = { name: f.name.value, diet: f.diet.value, allergies: f.allergies.value, dislikes: f.dislikes.value, favourites: f.favourites.value, notes: f.notes.value };
      try { m ? await api.put(`/api/family/${m.id}`, body) : await api.post('/api/family', body); toast('Saved ✅'); mod.close(); load(); } catch (err) { $('#mErr', mod.el).textContent = err.message; } });
  }
  $('#addM', root).onclick = () => form(null);
  root.addEventListener('click', async e => {
    const ed = e.target.closest('[data-edit]'), dl = e.target.closest('[data-del]');
    if (ed) form(members.find(x => x.id === +ed.dataset.edit));
    if (dl && await confirmBox('Remove this family member?', 'Remove')) { try { await api.del(`/api/family/${dl.dataset.del}`); load(); } catch (err) { errToast(err); } }
  });
  const list = rs => rs.length ? `<div class="d-flex flex-wrap gap-2">${rs.map(r => `<button class="btn btn-soft btn-sm" data-open="${r.id}">${dietDot(r.diet_type)} ${esc(r.name)} <span class="text-muted">· ${r.total_time}m</span></button>`).join('')}</div>` : '<div class="text-muted small">No recipe in the catalogue fits all of these rules.</div>';
  $('#rGo', root).onclick = e => busy(e.currentTarget, async () => {
    try { const d = (await api.get('/api/family/recommendations?' + qs({ meal_type: $('#rMeal', root).value }))).data, p = d.combined.profile;
      $('#recs', root).innerHTML = `<div class="mb-3"><b>Everyone together</b> <span class="small text-muted">— ${esc(p.diet)}${p.allergies.length ? `, no ${p.allergies.map(esc).join('/')}` : ''}${p.dislikes.length ? `, skipping ${p.dislikes.map(esc).join('/')}` : ''}</span><div class="mt-2">${list(d.combined.recipes)}</div></div>`
        + d.members.map(m => `<div class="mb-3"><b>${esc(m.name)}</b><div class="mt-2">${list(m.recipes)}</div></div>`).join('') + `<div class="small text-muted">${esc(d.disclaimer)}</div>`;
    } catch (err) { $('#recs', root).innerHTML = `<div class="text-danger">${esc(err.message)}</div>`; } });
  await load();
};

/* ============================== REGIONAL CUISINE ============================== */
Pages.regional = async root => {
  const rows = (await api.get('/api/regional')).data;
  const by = {}; rows.forEach(r => (by[r.cuisine] = by[r.cuisine] || []).push(r));
  root.innerHTML = `<div class="mb-3"><h4 class="mb-0">Regional Cuisine</h4><div class="small text-muted">Browse dishes by region. Tap a region to see its recipes with times, ingredients and nutrition.</div></div>
    ${rows.length ? Object.entries(by).map(([c, rs]) => `<div class="mb-3"><div class="text-uppercase small text-muted mb-1">${esc(c)}</div><div class="d-flex flex-wrap gap-2">${rs.map(r => `<button class="btn btn-soft" data-region="${esc(r.region)}">${esc(r.region)} <span class="badge bg-light text-dark">${r.recipes}</span></button>`).join('')}</div></div>`).join('') : empty('🗺️', 'No regional recipes yet', 'Recipes that have a region set will show up here.')}
    <div id="rOut" class="mt-4"></div>`;
  root.addEventListener('click', async e => {
    const b = e.target.closest('[data-region]'); if (!b) return; const out = $('#rOut', root); out.innerHTML = spinner();
    try { const d = (await api.get('/api/recipes?' + qs({ region: b.dataset.region, limit: 24 }))).data;
      out.innerHTML = `<h5 class="mb-3">${esc(b.dataset.region)} <span class="text-muted small">· ${d.total} recipe${d.total === 1 ? '' : 's'}</span></h5><div class="row g-3">${d.items.map(r => recipeCard(r)).join('')}</div>`; out.scrollIntoView({ behavior: 'smooth' }); }
    catch (err) { out.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`; } });
};

/* ============================== FOOD WASTE & SAVINGS ============================== */
async function removePantryItem(item) {
  return new Promise(res => {
    let done = false;
    const m = modal({ title: `Remove ${esc(item.name)}`, size: 'modal-sm', body: `<p class="small text-muted">What happened to it? This feeds your Food Waste dashboard.</p>
      <div class="d-grid gap-2"><button class="btn btn-soft" data-o="used">✅ I used it</button><button class="btn btn-soft" data-o="donated">🤝 I donated it</button><button class="btn btn-soft" data-o="wasted">🗑️ It was wasted</button><button class="btn btn-light" data-o="none">Just delete (added by mistake)</button></div>`,
      onClose: () => !done && res(false) });
    m.body.onclick = async e => { const b = e.target.closest('[data-o]'); if (!b) return; done = true;
      try { if (b.dataset.o === 'none') await api.del(`/api/pantry/${item.id}`); else await api.post('/api/waste', { pantry_id: item.id, outcome: b.dataset.o }); toast('Removed'); res(true); }
      catch (err) { errToast(err); res(false); } m.close(); };
  });
}
Pages.waste = async root => {
  window.pageCleanup = killCharts;
  const d = (await api.get('/api/waste/dashboard')).data, t = d.this_month;
  const tile = (ico, label, val, sub = '') => `<div class="col-6 col-lg-3"><div class="card-soft stat"><div class="ico"><i class="bi ${ico}"></i></div><div><div class="val">${val}</div><div class="small text-muted">${label}</div>${sub ? `<div class="small text-muted">${sub}</div>` : ''}</div></div></div>`;
  root.innerHTML = `<div class="mb-3"><h4 class="mb-0">Food Waste &amp; Savings</h4><div class="small text-muted">This month, from what you log in your pantry and receipts.</div></div>
    <div class="row g-3 mb-4">${tile('bi-shield-check', 'Saved from expiry', t.rescued.count, `≈ ${money(t.money_saved)}`)}${tile('bi-trash3', 'Wasted', t.wasted.count, `≈ ${money(t.wasted.value)}`)}
      ${tile('bi-cart3', 'Groceries spent', money(d.spend.this_month))}${tile('bi-recycle', 'Sustainability score', d.sustainability_score == null ? '—' : d.sustainability_score + '%', 'items used, saved or donated')}</div>
    <div class="row g-4 mb-4"><div class="col-lg-6"><div class="card-soft"><h6>Grocery spend by month</h6><canvas id="cSpend" height="150"></canvas></div></div>
      <div class="col-lg-6"><div class="card-soft"><h6>Value of food wasted by month</h6><canvas id="cWaste" height="150"></canvas></div></div></div>
    <div class="row g-4"><div class="col-lg-6"><div class="card-soft h-100"><h6>Right now in your pantry</h6><div class="small mb-2">Pantry utilisation: <b>${d.pantry_utilisation_pct == null ? '—' : d.pantry_utilisation_pct + '% in date'}</b></div>
      ${d.expired_now.length ? d.expired_now.map(i => `<div class="chip red mb-1 me-1">⚠️ ${esc(i.name)} · expired ${i.days_ago}d ago</div>`).join('') : '<div class="text-muted small">Nothing expired 🎉</div>'}
      ${d.expiring_soon.length ? `<div class="mt-2">${d.expiring_soon.map(i => `<span class="chip orange me-1">⏳ ${esc(i.name)} · ${i.days_left === 0 ? 'today' : i.days_left + 'd'}</span>`).join('')}</div><a class="btn btn-accent btn-sm mt-3" href="#/generator?zero"><i class="bi bi-magic"></i> Cook with these</a>` : ''}</div></div>
      <div class="col-lg-6"><div class="card-soft h-100"><h6>Recent activity</h6>${d.recent.length ? d.recent.map(r => `<div class="d-flex justify-content-between border-bottom py-1 small"><span>${esc(r.name)} <span class="chip ${r.outcome === 'wasted' ? 'red' : ''}">${r.outcome === 'rescued' ? 'saved from expiry' : esc(r.outcome)}</span></span><span class="text-muted">${fmtDate(r.date)}</span></div>`).join('') : '<div class="text-muted small">Nothing logged yet. When you remove a pantry item, tell RecipeWise what happened to it.</div>'}</div></div></div>
    <div class="small text-muted mt-3">${esc(d.note)}</div>`;
  killCharts();
  const bar = (id, label, rows, key, color) => drawChart($(id, root), { type: 'bar', data: { labels: rows.map(m => m.month), datasets: [{ label, data: rows.map(m => m[key]), backgroundColor: color, borderRadius: 6 }] }, options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } } });
  bar('#cSpend', 'Spent', d.spend.months, 'spent', '#1F5C3A'); bar('#cWaste', 'Wasted', d.wasted_by_month, 'value', '#C0392B');
};


/* ============================== SMART PANTRY PREDICTIONS ============================== */
async function mountPredictions(host) {
  try {
    const d = (await api.get('/api/pantry/predictions')).data, items = d.items;
    if (!items.length) { host.innerHTML = `<div class="card-soft mb-4 small text-muted"><b>🔮 Smart restock:</b> predictions appear after you've reduced an ingredient's quantity a few times over a few days (use the quantity box in your list when you cook).</div>`; return; }
    host.innerHTML = `<div class="card-soft mb-4"><div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2"><h5 class="mb-0">🔮 Running out soon</h5><button class="btn btn-accent btn-sm" id="restock" ${items.some(i => i.restock) ? '' : 'disabled'}><i class="bi bi-cart-plus"></i> Add low items to a shopping list</button></div>
      <div class="table-responsive"><table class="table table-sm align-middle mb-1"><tbody>${items.slice(0, 8).map(i => `<tr><td class="text-capitalize">${esc(i.name)}</td><td>${fmtQty(i.quantity, i.unit)} ${esc(unitLabel(i.unit))} left</td>
        <td>${i.restock ? '<span class="chip orange">' : '<span class="chip gray">'}~${nf(i.days_left, 0)} day${Math.round(i.days_left) === 1 ? '' : 's'}</span></td><td class="text-muted small">${i.runs_out_on ? 'around ' + fmtDate(i.runs_out_on) : ''} · ${esc(i.confidence)} confidence</td></tr>`).join('')}</tbody></table></div>
      <div class="small text-muted">${esc(d.note)}</div></div>`;
    $('#restock', host).onclick = e => busy(e.currentTarget, async () => {
      const list = items.filter(i => i.restock).map(i => ({ name: i.name, unit: i.unit, quantity: Math.max(+i.suggested_buy.toFixed(2), 0.1) }));
      try { const r = (await api.post('/api/pantry/predictions/restock-list', { items: list })).data; toast(`Shopping list created with ${r.items} item(s) ✅`); setTimeout(() => { location.hash = '#/grocery'; }, 600); } catch (err) { errToast(err); } });
  } catch (err) { host.innerHTML = ''; }
}

/* ============================== RECIPE COMMUNITY ============================== */
const stars = (n, cls = '') => `<span class="text-warning ${cls}">${[1, 2, 3, 4, 5].map(i => `<i class="bi bi-star${n >= i - 0.25 ? '-fill' : n >= i - 0.75 ? '-half' : ''}"></i>`).join('')}</span>`;
Pages.community = async root => {
  const st = { scope: '', q: '', sort: 'new', page: 1 };
  root.innerHTML = `<div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"><div><h4 class="mb-0">Recipe Community</h4><div class="small text-muted">Share your recipes, discover what other home cooks make, and save the ones you love.</div></div><button class="btn btn-accent" id="pub"><i class="bi bi-send"></i> Publish a recipe</button></div>
    <div class="card-soft mb-3"><div class="row g-2 align-items-center"><div class="col-md-5"><div class="input-group"><span class="input-group-text bg-white"><i class="bi bi-search"></i></span><input class="form-control" id="cq" placeholder="Search recipes or cooks…"></div></div>
    <div class="col-md-4"><div class="tabs-pill" id="cTabs">${[['', 'Discover'], ['following', 'Following'], ['mine', 'My posts']].map(([k, l]) => `<button data-s="${k}" class="${k === '' ? 'active' : ''}">${l}</button>`).join('')}</div></div>
    <div class="col-md-3"><select class="form-select" id="cs"><option value="new">Newest</option><option value="top">Most liked</option></select></div></div></div><div id="cGrid">${spinner()}</div>`;
  const grid = $('#cGrid', root);
  async function load(append) {
    if (!append) grid.innerHTML = spinner();
    try {
      const d = (await api.get('/api/community/posts?' + qs(st))).data;
      const card = p => `<div class="col-sm-6 col-xl-4"><div class="recipe-card" data-post="${p.id}" tabindex="0">
        ${p.has_photo ? `<div class="img-wrap"><img loading="lazy" alt="" src="/api/community/posts/${p.id}/photo" style="width:100%;height:100%;object-fit:cover"></div>` : imgBlock({ id: p.recipe_id, name: p.name, image_url: p.image_url, cuisine: p.cuisine, meal_type: p.meal_type })}
        <div class="body"><div class="d-flex gap-2 align-items-start">${dietDot(p.diet_type)}<h5 class="flex-grow-1">${esc(p.name)}</h5></div>
        <div class="small text-muted mb-1">by <b>${esc(p.author)}</b>${p.is_mine ? ' (you)' : ''}</div>${p.caption ? `<div class="small mb-2">${esc(p.caption)}</div>` : ''}
        <div class="meta"><span>${p.avg_rating != null ? stars(p.avg_rating) + ' ' + p.avg_rating : '<span class="text-muted">No ratings</span>'}</span><span><i class="bi bi-heart${p.liked ? '-fill text-danger' : ''}"></i> ${p.likes}</span><span><i class="bi bi-chat"></i> ${p.comments}</span><span><i class="bi bi-clock"></i> ${p.total_time}m</span></div></div></div></div>`;
      const html = d.items.map(card).join('');
      if (append) { $('#cRow', grid).insertAdjacentHTML('beforeend', html); } else grid.innerHTML = d.items.length ? `<div class="row g-3" id="cRow">${html}</div>` : `<div class="card-soft">${empty('🍲', st.scope === 'following' ? 'Nobody followed yet' : 'Nothing here yet', st.scope === 'following' ? 'Open a recipe and tap Follow on a cook you like.' : 'Be the first — publish one of your recipes!')}</div>`;
      $('#more', grid)?.remove();
      if (d.has_more) grid.insertAdjacentHTML('beforeend', `<div class="text-center mt-3" id="more"><button class="btn btn-soft">Load more</button></div>`), $('#more button', grid).onclick = () => { st.page++; load(true); };
    } catch (err) { grid.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`; }
  }
  const reload = () => { st.page = 1; load(); };
  $('#cq', root).oninput = debounce(e => { st.q = e.target.value; reload(); }, 350);
  $('#cs', root).onchange = e => { st.sort = e.target.value; reload(); };
  $('#cTabs', root).onclick = e => { const b = e.target.closest('[data-s]'); if (!b) return; st.scope = b.dataset.s; $$('#cTabs button', root).forEach(x => x.classList.toggle('active', x === b)); reload(); };
  grid.onclick = e => { const c = e.target.closest('[data-post]'); if (c) openPost(+c.dataset.post, reload); };
  $('#pub', root).onclick = async () => {
    let mine; try { mine = (await api.get('/api/recipes?scope=mine&limit=50')).data.items; } catch (err) { return errToast(err); }
    if (!mine.length) return toast('Add or generate a recipe of your own first (Explore Recipes → Add my recipe).', 'warn');
    const m = modal({ title: 'Publish a recipe', body: `<form id="pf2" novalidate><div class="mb-3"><label class="form-label">Which recipe?</label><select class="form-select" id="pr">${mine.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join('')}</select></div>
      <div class="mb-3"><label class="form-label">Say something about it <span class="text-muted fw-normal">(optional)</span></label><textarea class="form-control" id="pc" rows="2" maxlength="500"></textarea></div><div id="pph"></div>
      <div class="alert alert-light border small mt-3 mb-0">Published recipes are visible to every RecipeWise user. You can delete the post any time.</div><div class="text-danger small mt-2" id="pe"></div></form>`,
      footer: '<button class="btn btn-light" data-bs-dismiss="modal">Cancel</button><button class="btn btn-primary" id="pgo">Publish</button>' });
    const pp = photoPicker($('#pph', m.el), 'Food photo (optional)', 900);
    $('#pgo', m.el).onclick = ev => busy(ev.currentTarget, async () => { try { await api.post('/api/community/posts', { recipe_id: +$('#pr', m.el).value, caption: $('#pc', m.el).value, photo: pp.get() || undefined }); toast('Published 🎉'); m.close(); reload(); } catch (err) { $('#pe', m.el).textContent = err.message; } });
  };
  load();
};
async function openPost(id, onChange) {
  const m = modal({ title: 'Loading…', size: 'modal-xl', body: spinner() });
  const render = async () => {
    let p; try { p = (await api.get(`/api/community/posts/${id}`)).data; } catch (e) { m.close(); return errToast(e); }
    $('.modal-title', m.el).textContent = p.name;
    m.body.innerHTML = `<div class="d-flex flex-wrap align-items-center gap-2 mb-3"><span>by <b>${esc(p.author)}</b></span>${p.is_mine ? '' : `<button class="btn btn-sm ${p.following ? 'btn-soft' : 'btn-outline-primary'}" id="fol">${p.following ? 'Following ✓' : 'Follow'}</button>`}
      <span class="ms-auto">${p.avg_rating != null ? stars(p.avg_rating) + ` <b>${p.avg_rating}</b> <span class="text-muted small">(${p.rating_count})</span>` : '<span class="text-muted small">No ratings yet</span>'}</span></div>
      ${p.has_photo ? `<img class="img-fluid rounded-3 mb-3" style="max-height:340px" alt="" src="/api/community/posts/${p.id}/photo">` : ''}${p.caption ? `<p>${esc(p.caption)}</p>` : ''}<div id="prv"></div>
      <hr><div class="d-flex flex-wrap gap-2 align-items-center mb-3"><button class="btn btn-soft btn-sm" id="lk"><i class="bi bi-heart${p.liked ? '-fill text-danger' : ''}"></i> ${p.likes}</button>
      ${p.is_mine ? '' : `<span class="small ms-2">Rate:</span><span id="rt">${[1, 2, 3, 4, 5].map(i => `<button class="btn btn-link p-0 text-warning" data-star="${i}"><i class="bi bi-star${(p.my_rating || 0) >= i ? '-fill' : ''}"></i></button>`).join('')}</span>`}
      <button class="btn btn-primary btn-sm ms-auto" id="sv"><i class="bi bi-bookmark-plus"></i> Save to my recipes</button>${p.is_mine ? '<button class="btn btn-outline-danger btn-sm" id="dp"><i class="bi bi-trash"></i> Delete post</button>' : '<button class="btn btn-link btn-sm text-danger" id="rp">Report</button>'}</div>
      <h6>Comments (${p.comments})</h6><div id="cl">${p.comment_list.length ? p.comment_list.map(c => `<div class="border-bottom py-2"><div class="small"><b>${esc(c.author)}</b> <span class="text-muted">· ${fmtDate(String(c.created_at).slice(0, 10))}</span>${c.is_mine || p.is_mine ? ` <button class="btn btn-link btn-sm text-danger p-0 ms-2" data-dc="${c.id}">delete</button>` : ''}</div><div>${esc(c.body)}</div></div>`).join('') : '<div class="text-muted small">Be the first to comment.</div>'}</div>
      <form class="d-flex gap-2 mt-3" id="cf2"><input class="form-control" id="cb2" maxlength="600" placeholder="Add a comment…"><button class="btn btn-primary">Post</button></form>`;
    if (p.recipe) mountRecipeView($('#prv', m.body), p.recipe, true);
    const act = (fn, msg) => async e => { try { await fn(e); if (msg) toast(msg); onChange && onChange(); await render(); } catch (err) { errToast(err); } };
    const on = (sel, fn, msg) => { const el = $(sel, m.body); if (el) el.onclick = act(fn, msg); };
    on('#fol', () => api.post(`/api/community/users/${p.user_id}/follow`)); on('#lk', () => api.post(`/api/community/posts/${id}/like`));
    on('#sv', async () => { await api.post(`/api/community/posts/${id}/save`); }, 'Saved to My Recipes ✅');
    on('#dp', async () => { if (await confirmBox('Delete this post? The recipe itself stays in your collection.')) { await api.del(`/api/community/posts/${id}`); m.close(); onChange && onChange(); toast('Post deleted'); } });
    on('#rp', async () => { const reason = prompt('What is wrong with this post? (optional)'); if (reason === null) return; await api.post(`/api/community/posts/${id}/report`, { reason }); }, 'Thanks — reported.');
    $$('[data-star]', m.body).forEach(b => b.onclick = act(() => api.post(`/api/community/posts/${id}/rate`, { stars: +b.dataset.star }), 'Rating saved'));
    $$('[data-dc]', m.body).forEach(b => b.onclick = act(() => api.del(`/api/community/comments/${b.dataset.dc}`)));
    $('#cf2', m.body).onsubmit = async e => { e.preventDefault(); const v = $('#cb2', m.body).value.trim(); if (!v) return; try { await api.post(`/api/community/posts/${id}/comments`, { body: v }); onChange && onChange(); await render(); } catch (err) { errToast(err); } };
  };
  await render();
}

/* ============================== COOKING IDEAS (emergency / mood / festival / cost) ============================== */
Pages.ideas = async root => {
  const opt = (await api.get('/api/extras/options')).data;
  let tab = 'emergency';
  root.innerHTML = `<div class="mb-3"><h4 class="mb-0">Cooking Ideas</h4><div class="small text-muted">Quick answers for busy days, moods and festivals. Mood and festival picks are simple rules over the recipe catalogue, not AI.</div></div>
    <div class="tabs-pill mb-3" id="iTabs">${[['emergency', 'bi-lightning-charge', 'Emergency'], ['mood', 'bi-emoji-smile', 'By mood'], ['festival', 'bi-stars', 'Festival'], ['cost', 'bi-piggy-bank', 'Cost saver']]
      .map(([k, i, l]) => `<button class="${k === tab ? 'active' : ''}" data-t="${k}"><i class="bi ${i}"></i> ${l}</button>`).join('')}</div><div id="iBody"></div>`;
  const body = $('#iBody', root);
  const cards = (d, note) => `${note ? `<div class="small text-muted mb-2">${note}</div>` : ''}${d.length ? `<div class="row g-3">${d.map(r => recipeCard(r)).join('')}</div>` : empty('🍽️', 'Nothing matched yet. Add more recipes and try again.')}`;
  const views = {
    async emergency() {
      body.innerHTML = `<div class="card-soft mb-3"><div class="row g-2 align-items-end"><div class="col-6 col-md-3"><label class="form-label small">Max main ingredients</label><select class="form-select" id="eN"><option>2</option><option selected>3</option><option>4</option><option>5</option></select></div>
        <div class="col-6 col-md-5"><div class="form-check mt-4"><input class="form-check-input" type="checkbox" id="eP"><label class="form-check-label small" for="eP">Show what I'm missing from my pantry</label></div></div>
        <div class="col-md-4"><button class="btn btn-brand w-100" id="eGo">Find recipes</button></div></div><div class="small text-muted mt-2">Salt, water, oil, sugar and basic spices don't count.</div></div><div id="eOut"></div>`;
      const go = async () => { const out = $('#eOut', body); out.innerHTML = spinner();
        try { const r = await api.get('/api/extras/emergency?' + qs({ max: $('#eN', body).value, pantry: $('#eP', body).checked ? 1 : 0 }));
          out.innerHTML = cards(r.data.map(x => ({ ...x, description: (x.missing.length ? 'Need: ' + x.missing.join(', ') : 'You have everything') })), `${r.total} recipe${r.total === 1 ? '' : 's'} found`); }
        catch (e) { out.innerHTML = `<div class="alert alert-danger">${esc(e.message)}</div>`; } };
      $('#eGo', body).onclick = go; go();
    },
    async mood() {
      body.innerHTML = `<div class="d-flex flex-wrap gap-2 mb-3">${opt.moods.map(m => `<button class="btn btn-soft" data-m="${m.key}">${esc(m.label)}</button>`).join('')}</div><div id="mOut">${empty('🙂', 'How are you feeling? Pick one.')}</div>`;
      body.onclick = async e => { const b = e.target.closest('[data-m]'); if (!b) return; const out = $('#mOut', body); out.innerHTML = spinner();
        try { const r = await api.get('/api/extras/mood?' + qs({ mood: b.dataset.m })); out.innerHTML = cards(r.data, `${esc(r.why)}${r.max_time ? ` Dishes under ${r.max_time} min.` : ''}`); } catch (er) { out.innerHTML = `<div class="alert alert-danger">${esc(er.message)}</div>`; } };
    },
    async festival() {
      body.innerHTML = `<div class="d-flex flex-wrap gap-2 mb-3">${opt.festivals.map(m => `<button class="btn btn-soft" data-f="${m.key}">${esc(m.label)}</button>`).join('')}</div><div id="fOut">${empty('🪔', 'Pick a festival to see matching dishes.')}</div>`;
      body.onclick = async e => { const b = e.target.closest('[data-f]'); if (!b) return; const out = $('#fOut', body); out.innerHTML = spinner();
        try { const r = await api.get('/api/extras/festival?' + qs({ festival: b.dataset.f })); out.innerHTML = cards(r.data, esc(r.note)); } catch (er) { out.innerHTML = `<div class="alert alert-danger">${esc(er.message)}</div>`; } };
    },
    async cost() {
      const list = (await api.get('/api/recipes?' + qs({ limit: 100 }))).data.items;
      body.innerHTML = `<div class="card-soft mb-3"><label class="form-label small">Choose a recipe</label><select class="form-select" id="cR"><option value="">Select…</option>${list.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join('')}</select></div><div id="cOut"></div>`;
      $('#cR', body).onchange = async e => { const out = $('#cOut', body); if (!e.target.value) { out.innerHTML = ''; return; } out.innerHTML = spinner();
        try { const d = (await api.get('/api/extras/cost/' + e.target.value)).data;
          out.innerHTML = `<div class="card-soft"><div class="d-flex justify-content-between flex-wrap mb-2"><h6 class="mb-0">${esc(d.recipe)}</h6><div><b>${money(d.total)}</b> total · <b>${money(d.per_serving)}</b> per serving</div></div>
            <div class="table-responsive"><table class="table table-sm align-middle mb-2"><thead><tr><th>Ingredient</th><th class="text-end">Cost</th><th>Cheaper or alternative options</th></tr></thead><tbody>${d.items.map(i => `<tr><td>${esc(i.name)}<div class="small text-muted">${i.quantity} ${esc(i.unit)}</div></td><td class="text-end">${money(i.cost)}</td>
            <td class="small">${i.subs.length ? i.subs.map(s => `${esc(s.name)} <span class="text-muted">(${esc(s.how)})</span>${s.saving != null && s.saving > 0 ? ` <span class="badge bg-success">save ≈ ${money(s.saving)}</span>` : ''}`).join('<br>') : '<span class="text-muted">—</span>'}</td></tr>`).join('')}</tbody></table></div>
            <div class="small text-muted">${esc(d.note)}</div></div>`; } catch (er) { out.innerHTML = `<div class="alert alert-danger">${esc(er.message)}</div>`; } };
    },
  };
  const show = async t => { tab = t; body.onclick = null; $$('#iTabs button', root).forEach(b => b.classList.toggle('active', b.dataset.t === t)); try { await views[t](); } catch (e) { body.innerHTML = `<div class="alert alert-danger">${esc(e.message)}</div>`; } };
  $('#iTabs', root).onclick = e => { const b = e.target.closest('[data-t]'); if (b) show(b.dataset.t); };
  show('emergency');
};
