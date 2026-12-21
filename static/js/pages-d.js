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
function photoPicker(host, label) {
  let data = null;
  host.innerHTML = `<label class="form-label">${esc(label)}</label><input class="form-control" type="file" accept="image/*" capture="environment"><div class="pp-prev mt-2"></div>`;
  $('input', host).onchange = async e => {
    const f = e.target.files[0]; data = null; $('.pp-prev', host).innerHTML = '';
    if (!f) return;
    try { data = await readImage(f); $('.pp-prev', host).innerHTML = `<img src="${data}" alt="Preview" class="img-fluid rounded-3 border" style="max-height:260px">`; }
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
