/* ============================ NUTRITION TRACKER ========================= */
Pages.nutrition = async root => {
  let day = todayStr(), charts = [];
  window.pageCleanup = () => charts.forEach(c => c.destroy());
  root.innerHTML = `<div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"><div class="d-flex align-items-center gap-2"><button class="btn btn-soft btn-icon" id="dPrev"><i class="bi bi-chevron-left"></i></button><input type="date" class="form-control" id="dPick" style="width:170px"><button class="btn btn-soft btn-icon" id="dNext"><i class="bi bi-chevron-right"></i></button><button class="btn btn-light btn-sm" id="dToday">Today</button></div>
    <a href="#/profile" class="small"><i class="bi bi-bullseye"></i> Edit daily goals</a></div>
  <div class="row g-4"><div class="col-lg-7"><div class="card-soft mb-4" id="prog"></div><div class="card-soft mb-4"><h5>This week</h5><div style="height:260px"><canvas id="cWeek"></canvas></div><div class="small text-muted mt-2" id="wAvg"></div></div>
    <div class="card-soft"><h5>Weekly macros (g)</h5><div style="height:240px"><canvas id="cMac"></canvas></div></div></div>
  <div class="col-lg-5"><div class="card-soft mb-4"><h5>Log food</h5><div class="tabs-pill mb-3" id="lt"><button class="active" data-m="recipe">From a recipe</button><button data-m="custom">Custom food</button></div><form id="lf" novalidate></form></div>
    <div class="card-soft mb-4"><h5>Calories by macro</h5><div style="height:200px"><canvas id="cDon"></canvas></div></div><div class="card-soft"><h5>Today's log</h5><div id="logs"></div></div></div></div>`;
  const dp = $('#dPick', root); dp.value = day;
  let lmode = 'recipe', picked = null;
  const form = $('#lf', root);
  const drawForm = () => {
    form.innerHTML = (lmode === 'recipe' ? `<div class="mb-2"><button type="button" class="btn btn-soft w-100 text-start" id="pickR">${picked ? `${esc(picked.name)} <small class="text-muted">· ${nf(picked.calories)} kcal/serving</small>` : '<i class="bi bi-search"></i> Choose a recipe…'}</button></div>`
      : `<div class="mb-2"><input class="form-control" id="fn" placeholder="Food name" maxlength="160"></div><div class="row g-2 mb-2">${['calories:kcal', 'protein:g protein', 'carbs:g carbs', 'fat:g fat'].map(x => { const [k, l] = x.split(':'); return `<div class="col-3"><input class="form-control px-2" type="number" min="0" step="any" id="n_${k}" placeholder="${l}"></div>`; }).join('')}</div>`) +
      `<div class="row g-2 mb-3"><div class="col-6"><select class="form-select" id="lm">${opts(['Breakfast', 'Lunch', 'Dinner', 'Snacks'], ['Breakfast', 'Lunch', 'Dinner', 'Snacks'][Math.min(3, Math.floor(new Date().getHours() / 6) - 1 < 0 ? 0 : [0, 0, 1, 2][Math.floor(new Date().getHours() / 6)])])}</select></div><div class="col-6"><input class="form-control" type="number" min="0.25" step="0.25" value="1" id="ls" title="Servings"></div></div><button class="btn btn-primary w-100" type="submit">Add to ${fmtDate(day)}</button>`;
    const pr = $('#pickR', form); if (pr) pr.onclick = () => pickRecipe(async id => { try { picked = (await api.get(`/api/recipes/${id}`)).data; drawForm(); } catch (e) { errToast(e); } });
  };
  drawForm();
  $('#lt', root).onclick = e => { const b = e.target.closest('[data-m]'); if (!b) return; lmode = b.dataset.m; $$('#lt button', root).forEach(x => x.classList.toggle('active', x === b)); drawForm(); };
  form.onsubmit = e => { e.preventDefault(); busy($('button[type=submit]', form), async () => { try {
    const body = { meal_type: $('#lm', form).value, servings: +$('#ls', form).value, date: day };
    if (lmode === 'recipe') { if (!picked) return toast('Choose a recipe first', 'warn'); body.recipe_id = picked.id; }
    else { body.food_name = $('#fn', form).value; ['calories', 'protein', 'carbs', 'fat'].forEach(k => body[k] = $('#n_' + k, form).value || (k === 'calories' ? '' : 0)); }
    await api.post('/api/nutrition/log', body); toast('Logged ✅'); picked = null; drawForm(); load();
  } catch (err) { errToast(err); } }); };
  const mk = (id, cfg) => { const c = new Chart($(id, root), cfg); charts.push(c); return c; };
  async function load() {
    dp.value = day; $('#logs', root).previousElementSibling.textContent = day === todayStr() ? "Today's log" : `Log for ${fmtDate(day)}`;
    try {
      const [dd, ww] = await Promise.all([api.get('/api/nutrition/daily?date=' + day), api.get('/api/nutrition/weekly?end=' + day)]);
      const d = dd.data, w = ww.data, g = d.goals;
      const bar = (k, l, u, cls) => { const p = d.percent[k]; return `<div class="mb-3"><div class="d-flex justify-content-between"><b>${l}</b><span><b>${nf(d.totals[k])}</b> / ${nf(g[k])} ${u} <span class="text-muted">(${p}%)</span></span></div><div class="progress" style="height:12px"><div class="progress-bar ${cls} ${p > 105 ? 'over' : ''}" style="width:${Math.min(p, 100)}%"></div></div></div>`; };
      $('#prog', root).innerHTML = `<h5>Daily progress</h5>${bar('calories', 'Calories', 'kcal', '')}${bar('protein', 'Protein', 'g', 'o')}${bar('carbs', 'Carbohydrates', 'g', '')}${bar('fat', 'Fat', 'g', 'o')}<div class="small text-muted">${d.totals.calories < g.calories ? `${nf(g.calories - d.totals.calories)} kcal remaining` : `${nf(d.totals.calories - g.calories)} kcal over your goal`}.</div>`;
      $('#logs', root).innerHTML = d.logs.length ? ['Breakfast', 'Lunch', 'Dinner', 'Snacks'].filter(m => d.logs.some(l => l.meal_type === m)).map(m => `<div class="mb-2"><div class="small fw-bold text-orange text-uppercase">${m} · ${nf(d.by_meal[m])} kcal</div>${d.logs.filter(l => l.meal_type === m).map(l => `<div class="d-flex justify-content-between align-items-center border-bottom py-1"><div><div class="fw-semibold">${esc(l.food_name)}</div><small class="text-muted">${+l.servings}× · ${nf(l.calories)} kcal · P${nf(l.protein)} C${nf(l.carbs)} F${nf(l.fat)}</small></div><button class="btn btn-link text-danger p-0" data-del="${l.id}"><i class="bi bi-trash"></i></button></div>`).join('')}</div>`).join('') : empty('🍽️', 'Nothing logged', 'Log a meal using the form.');
      charts.forEach(c => c.destroy()); charts = [];
      const green = '#1F5C3A', orange = '#F28C28';
      mk('#cWeek', { type: 'bar', data: { labels: w.days.map(x => x.label), datasets: [{ label: 'Calories', data: w.days.map(x => x.calories), backgroundColor: w.days.map(x => x.date === day ? orange : green), borderRadius: 8 }, { type: 'line', label: 'Goal', data: w.days.map(() => w.goals.calories), borderColor: '#999', borderDash: [6, 4], pointRadius: 0 }] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } }, scales: { y: { beginAtZero: true } } } });
      mk('#cMac', { type: 'line', data: { labels: w.days.map(x => x.label), datasets: [{ label: 'Protein', data: w.days.map(x => x.protein), borderColor: orange, tension: .3 }, { label: 'Carbs', data: w.days.map(x => x.carbs), borderColor: green, tension: .3 }, { label: 'Fat', data: w.days.map(x => x.fat), borderColor: '#8a6d3b', tension: .3 }] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom' } }, scales: { y: { beginAtZero: true } } } });
      const mc = d.macro_calories, any = mc.protein + mc.carbs + mc.fat > 0;
      mk('#cDon', { type: 'doughnut', data: { labels: ['Protein', 'Carbs', 'Fat'], datasets: [{ data: any ? [mc.protein, mc.carbs, mc.fat] : [1, 1, 1], backgroundColor: any ? [orange, green, '#8a6d3b'] : ['#eee', '#eee', '#eee'] }] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'right' }, tooltip: { enabled: any } } } });
      $('#wAvg', root).innerHTML = w.days_logged ? `Average on ${w.days_logged} logged day(s): <b>${nf(w.average.calories)} kcal</b>, ${nf(w.average.protein)}g protein, ${nf(w.average.carbs)}g carbs, ${nf(w.average.fat)}g fat.` : 'Log meals to see weekly averages.';
    } catch (e) { errToast(e); }
  }
  const setDay = d => { day = d; load(); drawForm(); };
  const shift = n => { const x = new Date(day + 'T00:00:00'); x.setDate(x.getDate() + n); setDay(new Date(x - x.getTimezoneOffset() * 6e4).toISOString().slice(0, 10)); };
  $('#dPrev', root).onclick = () => shift(-1); $('#dNext', root).onclick = () => shift(1); $('#dToday', root).onclick = () => setDay(todayStr()); dp.onchange = () => dp.value && setDay(dp.value);
  root.addEventListener('click', async e => { const b = e.target.closest('[data-del]'); if (b) { try { await api.del(`/api/nutrition/log/${b.dataset.del}`); load(); } catch (err) { errToast(err); } } });
  load();
};

/* ============================= GROCERY LIST ============================= */
/* plain-text version of the items still to buy, for sharing */
function groceryText(list) {
  const lines = list.items.filter(i => !i.purchased).map(i => `• ${i.name} – ${+i.quantity} ${unitLabel(i.unit)}`);
  return `🛒 ${list.name}\n\n${lines.join('\n')}`;
}

Pages.grocery = async root => {
  let lists = [], cur = null;
  root.innerHTML = `<div class="row g-4"><div class="col-lg-3"><div class="card-soft"><div class="d-flex justify-content-between align-items-center mb-2"><h5 class="mb-0">My lists</h5><button class="btn btn-accent btn-sm" id="newL"><i class="bi bi-plus-lg"></i></button></div><div id="lists"></div><hr><button class="btn btn-soft btn-sm w-100" id="fromPlan"><i class="bi bi-calendar-week"></i> From a meal plan</button></div></div><div class="col-lg-9" id="lview"></div></div>`;
  const drawLists = () => { $('#lists', root).innerHTML = lists.length ? lists.map(l => `<button class="btn w-100 text-start mb-1 ${cur && cur.id === l.id ? 'btn-primary' : 'btn-light'}" data-lid="${l.id}"><div class="fw-semibold text-truncate">${esc(l.name)}</div><small class="${cur && cur.id === l.id ? '' : 'text-muted'}">${l.purchased}/${l.items} bought · ${money(l.estimated)}</small></button>`).join('') : '<div class="small text-muted">No lists yet.</div>'; };
  async function reload(id) { lists = (await api.get('/api/grocery/lists')).data; const sel = id || (cur && lists.find(l => l.id === cur.id) && cur.id) || lists[0]?.id; if (sel) { cur = (await api.get(`/api/grocery/lists/${sel}`)).data; } else cur = null; drawLists(); view(); }
  function setCur(d) { cur = d; api.get('/api/grocery/lists').then(r => { lists = r.data; drawLists(); }); view(); }
  function view() {
    const v = $('#lview', root);
    if (!cur) return v.innerHTML = `<div class="card-soft">${empty('🛒', 'No grocery list yet', 'Create one, or generate it from a meal plan.')}</div>`;
    const t = cur.totals, by = {}; cur.items.forEach(i => (by[i.category] = by[i.category] || []).push(i));
    v.innerHTML = `<div class="card-soft mb-3"><div class="d-flex flex-wrap justify-content-between align-items-center gap-2"><div><h4 class="mb-0">${esc(cur.name)}</h4><div class="text-muted small">${t.purchased} of ${t.items} items bought</div></div>
      <div class="d-flex gap-2 flex-wrap"><button class="btn btn-soft btn-sm" id="waL" ${t.items > t.purchased ? '' : 'disabled'}><i class="bi bi-whatsapp"></i> Share</button><button class="btn btn-soft btn-sm" id="mvP" ${t.purchased ? '' : 'disabled'}><i class="bi bi-box-arrow-in-down"></i> Bought → pantry</button><button class="btn btn-soft btn-sm" id="clrP" ${t.purchased ? '' : 'disabled'}>Clear bought</button><button class="btn btn-soft btn-sm" id="renL"><i class="bi bi-pencil"></i></button><button class="btn btn-outline-danger btn-sm" id="delL"><i class="bi bi-trash"></i></button></div></div>
      <div class="progress mt-3"><div class="progress-bar" style="width:${t.items ? t.purchased / t.items * 100 : 0}%"></div></div>
      <div class="row text-center mt-3 g-2"><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(t.estimated)}</b><span>Estimated total</span></div></div></div><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(t.spent)}</b><span>In basket</span></div></div></div><div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${money(t.remaining)}</b><span>Remaining</span></div></div></div></div>
      ${cur.covered_by_pantry?.length ? `<div class="alert alert-success py-2 small mt-3 mb-0">✅ Skipped (already in pantry): ${cur.covered_by_pantry.map(esc).join(', ')}</div>` : ''}</div>
    <div class="card-soft mb-3"><form class="row g-2" id="addI" novalidate><div class="col-12 col-md-4"><input class="form-control" id="in" placeholder="Add item (e.g. tomatoes)" maxlength="120"></div><div class="col-4 col-md-2"><input class="form-control" type="number" min="0.01" step="any" value="1" id="iq"></div><div class="col-4 col-md-2"><select class="form-select" id="iu">${opts(UNITS, 'piece')}</select></div><div class="col-4 col-md-2"><input class="form-control" type="number" min="0" step="any" id="ip" placeholder="Price"></div><div class="col-12 col-md-2"><button class="btn btn-primary w-100" type="submit">Add</button></div></form></div>
    ${t.items ? CATS.filter(c => by[c]).map(c => `<div class="card-soft mb-3"><h6 class="text-uppercase small text-muted mb-2">${esc(c)}</h6>${by[c].map(i => `<div class="d-flex align-items-center gap-2 py-2 border-bottom ${i.purchased ? 'opacity-50' : ''}"><input type="checkbox" class="form-check-input mt-0" style="width:1.3rem;height:1.3rem" data-tg="${i.id}" ${i.purchased ? 'checked' : ''}><div class="flex-grow-1 ${i.purchased ? 'text-decoration-line-through' : ''}"><span class="text-capitalize fw-semibold">${esc(i.name)}</span> <span class="text-muted">· ${+i.quantity} ${esc(unitLabel(i.unit))}</span></div><span class="small text-muted">${i.est_price > 0 ? money(i.est_price) : '—'}</span><button class="btn btn-icon btn-light btn-sm" data-ed="${i.id}"><i class="bi bi-pencil"></i></button><button class="btn btn-icon btn-light btn-sm text-danger" data-rm="${i.id}"><i class="bi bi-x-lg"></i></button></div>`).join('')}</div>`).join('') : `<div class="card-soft">${empty('🧺', 'This list is empty', 'Add items above.')}</div>`}`;
  }
  root.addEventListener('submit', async e => { if (e.target.id !== 'addI') return; e.preventDefault(); try { setCur((await api.post(`/api/grocery/lists/${cur.id}/items`, { name: $('#in', root).value, quantity: +$('#iq', root).value, unit: $('#iu', root).value, est_price: $('#ip', root).value || undefined })).data); toast('Item added'); } catch (err) { errToast(err); } });
  root.addEventListener('change', async e => { const t = e.target.dataset.tg; if (t) { try { setCur((await api.post(`/api/grocery/lists/${cur.id}/items/${t}/toggle`)).data); } catch (err) { errToast(err); } } });
  root.addEventListener('click', async e => {
    const L = e.target.closest('[data-lid]'); if (L) { cur = (await api.get(`/api/grocery/lists/${L.dataset.lid}`)).data; drawLists(); return view(); }
    const rm = e.target.closest('[data-rm]'), ed = e.target.closest('[data-ed]');
    try {
      if (rm) setCur((await api.del(`/api/grocery/lists/${cur.id}/items/${rm.dataset.rm}`)).data);
      else if (ed) { const i = cur.items.find(x => x.id == ed.dataset.ed); const m = modal({ title: 'Edit item', size: 'modal-sm', body: `<div class="mb-2"><label class="form-label">Name</label><input class="form-control" id="en" value="${esc(i.name)}"></div><div class="row g-2 mb-2"><div class="col-6"><label class="form-label">Quantity</label><input class="form-control" id="eq" type="number" step="any" min="0.01" value="${+i.quantity}"></div><div class="col-6"><label class="form-label">Unit</label><select class="form-select" id="eu">${opts(UNITS.includes(i.unit) ? UNITS : [...UNITS, i.unit], i.unit)}</select></div></div><div class="row g-2"><div class="col-6"><label class="form-label">Category</label><select class="form-select" id="ec">${opts(CATS, i.category)}</select></div><div class="col-6"><label class="form-label">Price</label><input class="form-control" id="ep" type="number" step="any" min="0" value="${+i.est_price}"></div></div>`, footer: '<button class="btn btn-primary" id="es">Save</button>' });
        $('#es', m.el).onclick = async () => { try { setCur((await api.put(`/api/grocery/lists/${cur.id}/items/${i.id}`, { name: $('#en', m.el).value, quantity: +$('#eq', m.el).value, unit: $('#eu', m.el).value, category: $('#ec', m.el).value, est_price: $('#ep', m.el).value })).data); m.close(); } catch (err) { errToast(err); } }; }
      else if (e.target.closest('#waL')) window.open(`https://wa.me/?text=${encodeURIComponent(groceryText(cur))}`, '_blank', 'noopener');
      else if (e.target.closest('#clrP')) setCur((await api.post(`/api/grocery/lists/${cur.id}/clear-purchased`)).data);
      else if (e.target.closest('#mvP')) { const d = (await api.post(`/api/grocery/lists/${cur.id}/move-to-pantry`)).data; toast(`${d.moved} item(s) moved to your pantry 🧺`); setCur(d); }
      else if (e.target.closest('#renL')) { const m = modal({ title: 'Rename list', size: 'modal-sm', body: `<input class="form-control" id="rn" value="${esc(cur.name)}" maxlength="120">`, footer: '<button class="btn btn-primary" id="rs">Save</button>' }); $('#rs', m.el).onclick = async () => { try { setCur((await api.put(`/api/grocery/lists/${cur.id}`, { name: $('#rn', m.el).value })).data); m.close(); } catch (err) { errToast(err); } }; }
      else if (e.target.closest('#delL') && await confirmBox(`Delete the list “${cur.name}”?`)) { await api.del(`/api/grocery/lists/${cur.id}`); toast('List deleted'); cur = null; reload(); }
    } catch (err) { errToast(err); }
  });
  $('#newL', root).onclick = () => { const m = modal({ title: 'New grocery list', size: 'modal-sm', body: '<input class="form-control" id="nn" placeholder="e.g. Weekend shopping" maxlength="120">', footer: '<button class="btn btn-primary" id="ns">Create</button>' }); $('#ns', m.el).onclick = async () => { try { const d = (await api.post('/api/grocery/lists', { name: $('#nn', m.el).value || 'My shopping list' })).data; m.close(); reload(d.id); } catch (err) { errToast(err); } }; };
  $('#fromPlan', root).onclick = async () => { let plans = []; try { plans = (await api.get('/api/planner')).data; } catch (e) { return errToast(e); } if (!plans.length) return toast('Create a meal plan first.', 'warn');
    const m = modal({ title: 'Generate from meal plan', size: 'modal-sm', body: `<select class="form-select mb-2" id="fp">${opts(plans.map(p => [p.id, p.name]))}</select><div class="form-check"><input class="form-check-input" type="checkbox" id="fu" checked><label class="form-check-label" for="fu">Skip items already in my pantry</label></div>`, footer: '<button class="btn btn-primary" id="fg">Generate</button>' });
    $('#fg', m.el).onclick = ev => busy(ev.currentTarget, async () => { try { const d = (await api.post('/api/grocery/from-plan', { plan_id: +$('#fp', m.el).value, use_pantry: $('#fu', m.el).checked })).data; m.close(); toast('Grocery list generated'); await reload(d.id); cur = d; view(); } catch (err) { errToast(err); } }); };
  reload().catch(errToast);
};

/* ============================ COOKING ASSISTANT ========================= */
Pages.assistant = async root => {
  let tab = 'chat', history = [], tts = false, timers = [];
  root.innerHTML = `<div class="tabs-pill mb-3" id="aTabs">${[['chat', 'bi-chat-heart', 'Ask the chef'], ['swap', 'bi-arrow-left-right', 'Ingredient swap'], ['guide', 'bi-list-ol', 'Step-by-step'], ['timer', 'bi-stopwatch', 'Timers']].map(([k, i, l]) => `<button data-t="${k}" class="${k === tab ? 'active' : ''}"><i class="bi ${i}"></i> ${l}</button>`).join('')}</div><div id="aPanel"></div>`;
  const panel = $('#aPanel', root);
  window.pageCleanup = () => { Speech.stop(); timers.forEach(t => t.destroy()); };
  const render = () => {
    $$('#aTabs button', root).forEach(b => b.classList.toggle('active', b.dataset.t === tab));
    if (tab === 'chat') {
      panel.innerHTML = `<div class="row g-4"><div class="col-lg-8"><div class="card-soft"><div class="d-flex justify-content-between align-items-center mb-2"><div>${App.ai?.configured ? `<span class="ai-badge ai"><i class="bi bi-stars"></i> AI chef · ${esc(App.ai.model)}</span>` : '<span class="ai-badge fb">Fallback mode – limited answers (no AI key)</span>'}</div>
        <div class="form-check form-switch"><input class="form-check-input" type="checkbox" id="tts" ${tts ? 'checked' : ''}><label class="form-check-label small" for="tts"><i class="bi bi-volume-up"></i> Read replies aloud</label></div></div>
        <div class="chat-box mb-3" id="cb"></div><form class="d-flex gap-2" id="cf"><input class="form-control" id="cm" placeholder="Ask anything: “How long to boil chickpeas?”" maxlength="1500" autocomplete="off"><button class="btn btn-primary" type="submit"><i class="bi bi-send"></i></button></form></div></div>
        <div class="col-lg-4"><div class="card-soft"><h6>Try asking</h6>${['What can I use instead of butter?', 'How long to boil eggs?', 'Substitute for paneer', 'Give me a cooking tip', 'How do I fix a curry that is too spicy?', 'Make something from leftover rice and dal'].map(q => `<button class="btn btn-soft btn-sm mb-2 d-block text-start w-100" data-q="${esc(q)}">${esc(q)}</button>`).join('')}<div class="small text-muted mt-2">Need a recipe from leftovers? Use <a href="#/generator">Leftover Magic</a>.</div></div></div></div>`;
      const cb = $('#cb', panel); const add = (role, text) => { const d = document.createElement('div'); d.className = `msg ${role === 'user' ? 'user' : 'bot'}`; d.textContent = text; cb.appendChild(d); cb.scrollTop = cb.scrollHeight; return d; };
      add('bot', "Hi! I'm your cooking assistant. Ask me about techniques, timings, substitutions or tips. 👩‍🍳");
      history.forEach(h => add(h.role === 'user' ? 'user' : 'bot', h.content));
      const send = async text => { if (!text.trim()) return; add('user', text); const ph = add('bot', '…');
        try { const d = (await api.post('/api/ai/assistant', { message: text, history })).data; const reply = d.reply.replace(/\*\*/g, ''); ph.textContent = reply + (d.mode === 'fallback' ? '' : ''); history.push({ role: 'user', content: text }, { role: 'assistant', content: reply }); history = history.slice(-20); if (tts) Speech.speak(reply); } catch (e) { ph.textContent = '⚠️ ' + e.message; } };
      $('#cf', panel).onsubmit = e => { e.preventDefault(); const i = $('#cm', panel); const t = i.value; i.value = ''; send(t); };
      panel.onclick = e => { const q = e.target.closest('[data-q]'); if (q) send(q.dataset.q); };
      $('#tts', panel).onchange = e => { tts = e.target.checked; if (!tts) Speech.stop(); else if (!Speech.supported) { toast('Text-to-speech is not supported in this browser.', 'warn'); } };
    } else if (tab === 'swap') {
      panel.innerHTML = `<div class="row g-4"><div class="col-lg-5"><div class="card-soft"><h5>Smart Ingredient Swap</h5><p class="text-muted small">Missing something or avoiding an ingredient? Get alternatives with ratios.</p><form id="sf"><div class="mb-2"><label class="form-label">Ingredient</label><input class="form-control" id="si" placeholder="e.g. paneer" required maxlength="80"></div><div class="mb-2"><label class="form-label">Dish (optional)</label><input class="form-control" id="sc" placeholder="e.g. palak curry" maxlength="200"></div><div class="mb-3"><label class="form-label">Diet</label><select class="form-select" id="sd">${opts([['any', 'Any'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan']], App.prefs?.diet === 'non-vegetarian' ? 'any' : App.prefs?.diet)}</select></div><button class="btn btn-accent w-100" type="submit">Find substitutes</button></form></div></div><div class="col-lg-7" id="so"></div></div>`;
      $('#sf', panel).onsubmit = e => { e.preventDefault(); busy($('button', e.target), async () => { try { const d = (await api.post('/api/ai/substitute', { ingredient: $('#si', panel).value, context: $('#sc', panel).value, diet: $('#sd', panel).value })).data;
        $('#so', panel).innerHTML = `<div class="card-soft">${aiBadge(d)}<h5 class="mt-3 text-capitalize">Instead of ${esc(d.ingredient)}</h5>${d.substitutes.length ? `<ul class="list-group list-group-flush">${d.substitutes.map(s => `<li class="list-group-item px-0"><b>${esc(s.name)}</b><div class="small text-muted">${esc(s.note)}</div></li>`).join('')}</ul>` : `<div class="text-muted">${esc(d.message || 'No substitutes found.')}</div>`}</div>`; } catch (err) { errToast(err); } }); };
    } else if (tab === 'guide') {
      panel.innerHTML = `<div class="card-soft" style="max-width:640px"><h5>Cook with me</h5><p class="text-muted small">Pick a recipe and cook step by step with large text, timers, read-aloud and voice commands ("next", "back", "repeat").</p><button class="btn btn-accent" id="gp"><i class="bi bi-search"></i> Choose a recipe</button>${Speech.supported ? '' : '<div class="alert alert-warning mt-3 small mb-0">Your browser does not support text-to-speech; the steps will still show on screen.</div>'}</div>`;
      $('#gp', panel).onclick = () => pickRecipe(async id => { try { cookMode((await api.get(`/api/recipes/${id}`)).data); } catch (e) { errToast(e); } });
    } else {
      panel.innerHTML = `<div class="row g-4"><div class="col-lg-4"><div class="card-soft"><h5>New timer</h5><div class="mb-2"><label class="form-label">Label</label><input class="form-control" id="tl" value="Timer" maxlength="30"></div><div class="mb-2"><label class="form-label">Minutes</label><input class="form-control" type="number" id="tm" min="0.5" step="0.5" value="10"></div><div class="d-flex flex-wrap gap-1 mb-3">${[1, 3, 5, 10, 15, 20, 30].map(m => `<button class="btn btn-soft btn-sm" data-m="${m}">${m}m</button>`).join('')}</div><button class="btn btn-accent w-100" id="tgo"><i class="bi bi-plus-lg"></i> Start timer</button></div></div><div class="col-lg-8"><div class="row g-3" id="tlist"><div class="col-12 text-muted small" id="tnone">No timers running. Timers beep when they finish — keep this tab open.</div></div></div></div>`;
      panel.onclick = e => { const m = e.target.closest('[data-m]'); if (m) $('#tm', panel).value = m.dataset.m; };
      $('#tgo', panel).onclick = () => { const min = +$('#tm', panel).value; if (!(min > 0)) return toast('Enter minutes', 'warn'); $('#tnone', panel)?.remove(); const c = document.createElement('div'); c.className = 'col-sm-6'; $('#tlist', panel).appendChild(c); const t = makeTimer(c, { minutes: min, label: $('#tl', panel).value || 'Timer' }); t.start(); timers.push(t); };
    }
  };
  $('#aTabs', root).onclick = e => { const b = e.target.closest('[data-t]'); if (b) { tab = b.dataset.t; render(); } };
  render();
};

/* ============================== FAVOURITES ============================== */
Pages.favourites = async root => {
  root.innerHTML = spinner();
  const draw = async () => { const d = (await api.get('/api/favourites')).data;
    root.innerHTML = d.length ? `<div class="text-muted small mb-3">${d.length} saved recipe${d.length > 1 ? 's' : ''}</div><div class="row g-3">${d.map(r => recipeCard(r)).join('')}</div>` : `<div class="card-soft">${empty('💚', 'No favourites yet', 'Tap the heart on any recipe to save it here. <a href="#/explore">Explore recipes</a>')}</div>`; };
  window.onFavChange = (id, on) => { if (!on) draw(); };
  await draw();
};

/* ================================ PROFILE =============================== */
Pages.profile = async root => {
  const u = (await api.get('/api/profile')).data, p = u.profile, pr = u.preferences;
  const cus = (pr.cuisines || '').split(',').filter(Boolean);
  root.innerHTML = `<div class="row g-4"><div class="col-lg-5"><div class="card-soft"><div class="text-center mb-3"><div style="font-size:4rem" id="avP">${esc(p.avatar_emoji)}</div><h4 class="mb-0">${esc(u.name)}</h4><div class="text-muted small">${esc(u.email)}</div></div>
    <form id="pf" novalidate><div class="mb-2"><label class="form-label">Name</label><input class="form-control" name="name" value="${esc(u.name)}" maxlength="100" required></div>
    <div class="mb-2"><label class="form-label">Avatar</label><div class="d-flex flex-wrap gap-1">${['🧑‍🍳', '👩‍🍳', '👨‍🍳', '🍳', '🥘', '🍜', '🥗', '🍕', '🌶️', '🥑'].map(e => `<button type="button" class="btn btn-sm ${e === p.avatar_emoji ? 'btn-primary' : 'btn-light'}" data-av="${e}">${e}</button>`).join('')}</div><input type="hidden" name="avatar_emoji" value="${esc(p.avatar_emoji)}"></div>
    <div class="mb-2"><label class="form-label">About me</label><textarea class="form-control" name="bio" rows="2" maxlength="500">${esc(p.bio)}</textarea></div>
    <div class="row g-2 mb-3"><div class="col-6"><label class="form-label">Phone</label><input class="form-control" name="phone" maxlength="30" value="${esc(p.phone)}"></div><div class="col-6"><label class="form-label">Region / city</label><input class="form-control" name="region" maxlength="80" value="${esc(p.region)}"></div><div class="col-6"><label class="form-label">Household size</label><input class="form-control" type="number" min="1" max="50" name="household_size" value="${p.household_size}"></div></div>
    <button class="btn btn-primary w-100" type="submit">Save profile</button></form></div></div>
    <div class="col-lg-7"><div class="card-soft"><h5>🧂 Taste profile &amp; goals</h5><p class="text-muted small">Used for recommendations, meal plans and the AI.</p><form id="tf" novalidate><div class="row g-2">
      <div class="col-md-6"><label class="form-label">Diet</label><select class="form-select" name="diet">${opts([['any', 'No restriction'], ['vegetarian', 'Vegetarian'], ['non-vegetarian', 'Non-vegetarian'], ['vegan', 'Vegan']], pr.diet)}</select></div>
      <div class="col-md-6"><label class="form-label">Spice level</label><select class="form-select" name="spice_level">${opts(['mild', 'medium', 'hot'], pr.spice_level)}</select></div>
      <div class="col-12"><label class="form-label">Favourite cuisines</label><div class="d-flex flex-wrap gap-3">${['Indian', 'Chinese', 'Italian', 'Continental'].map(c => `<div class="form-check"><input class="form-check-input" type="checkbox" name="cu" value="${c}" id="cu${c}" ${cus.includes(c) ? 'checked' : ''}><label class="form-check-label" for="cu${c}">${c}</label></div>`).join('')}</div></div>
      <div class="col-md-6"><label class="form-label">Allergies <small class="text-muted">(comma separated)</small></label><input class="form-control" name="allergies" maxlength="255" value="${esc(pr.allergies)}" placeholder="peanuts, shellfish"></div>
      <div class="col-md-6"><label class="form-label">Dislikes</label><input class="form-control" name="disliked" maxlength="255" value="${esc(pr.disliked)}" placeholder="brinjal, mushroom"></div>
      <div class="col-6 col-md-3"><label class="form-label">Calories/day</label><input class="form-control" type="number" name="calorie_target" min="800" max="6000" value="${pr.calorie_target}"></div>
      <div class="col-6 col-md-3"><label class="form-label">Protein (g)</label><input class="form-control" type="number" name="protein_target" min="10" value="${pr.protein_target}"></div>
      <div class="col-6 col-md-3"><label class="form-label">Carbs (g)</label><input class="form-control" type="number" name="carbs_target" min="20" value="${pr.carbs_target}"></div>
      <div class="col-6 col-md-3"><label class="form-label">Fat (g)</label><input class="form-control" type="number" name="fat_target" min="10" value="${pr.fat_target}"></div>
      <div class="col-6 col-md-4"><label class="form-label">Weekly food budget</label><input class="form-control" type="number" name="weekly_budget" min="0" value="${pr.weekly_budget}"></div>
      <div class="col-6 col-md-4"><label class="form-label">Currency symbol</label><input class="form-control" name="currency" maxlength="4" value="${esc(pr.currency)}"></div>
      <div class="col-12 col-md-4"><label class="form-label">Preferred units</label><select class="form-select" name="unit_system">${opts([['metric', 'Metric'], ['us', 'US']], pr.unit_system)}</select></div></div>
      <button class="btn btn-accent mt-3" type="submit">Save preferences</button></form></div></div></div>`;
  const keep = d => { App.user = d; App.prefs = d.preferences; App.cur = d.preferences.currency || '₹'; setUserBox(); };
  root.addEventListener('click', e => { const a = e.target.closest('[data-av]'); if (a) { $('[name=avatar_emoji]', root).value = a.dataset.av; $('#avP', root).textContent = a.dataset.av; $$('[data-av]', root).forEach(b => b.className = `btn btn-sm ${b === a ? 'btn-primary' : 'btn-light'}`); } });
  $('#pf', root).onsubmit = e => { e.preventDefault(); const f = e.target; busy($('button[type=submit]', f), async () => { try { keep((await api.put('/api/profile', { name: f.name.value, bio: f.bio.value, phone: f.phone.value, region: f.region.value, household_size: f.household_size.value, avatar_emoji: f.avatar_emoji.value })).data); toast('Profile saved ✅'); } catch (err) { errToast(err); } }); };
  $('#tf', root).onsubmit = e => { e.preventDefault(); const f = e.target; busy($('button[type=submit]', f), async () => { try { const b = Object.fromEntries(['diet', 'spice_level', 'allergies', 'disliked', 'calorie_target', 'protein_target', 'carbs_target', 'fat_target', 'weekly_budget', 'currency', 'unit_system'].map(k => [k, f[k].value])); b.cuisines = $$('[name=cu]:checked', f).map(x => x.value); keep((await api.put('/api/profile/preferences', b)).data); toast('Preferences saved ✅'); } catch (err) { errToast(err); } }); };
};

/* ================================ SETTINGS ============================== */
/* Appearance: saved in this browser and applied as soon as the app loads */
const Look = {
  theme: 'light', size: 'normal',
  apply() {
    const h = document.documentElement;
    h.dataset.theme = this.theme;
    h.dataset.size = this.size;
    h.dataset.bsTheme = this.theme === 'dark' ? 'dark' : 'light';
  },
  set(key, value) {
    this[key] = value;
    try { localStorage.setItem('rw-' + key, value); } catch (e) { /* storage blocked */ }
    this.apply();
  }
};
try {
  Look.theme = localStorage.getItem('rw-theme') || 'light';
  Look.size = localStorage.getItem('rw-size') || 'normal';
} catch (e) { /* storage blocked */ }
Look.apply();

/* ================================ SETTINGS ============================== */
Pages.settings = async root => {
  const choices = (key, list) => list.map(([v, t]) => `<button type="button" class="btn btn-sm" data-set="${key}" data-val="${v}">${t}</button>`).join('');

  root.innerHTML = `
    <div class="row g-4">
      <div class="col-lg-6">
        <div class="card-soft">
          <h5>🔐 Change password</h5>
          <form id="cp" novalidate>
            <div class="mb-2">
              <label class="form-label" for="cur">Current password</label>
              <input class="form-control" type="password" id="cur" autocomplete="current-password">
            </div>
            <div class="mb-3">
              <label class="form-label" for="new">New password</label>
              <input class="form-control" type="password" id="new" autocomplete="new-password">
              <div class="form-text">8+ characters with a letter and a number.</div>
            </div>
            <button class="btn btn-primary" type="submit">Update password</button>
          </form>
        </div>
      </div>
      <div class="col-lg-6">
        <div class="card-soft mb-4">
          <h5>🎨 Appearance</h5>
          <div class="form-label">Colour mode</div>
          <div class="d-flex flex-wrap gap-2 mb-3">
            ${choices('theme', [['light', 'Light'], ['dark', 'Dark'], ['ocean', 'Ocean'], ['rose', 'Rose'], ['purple', 'Purple']])}
          </div>
          <div class="form-label">Text size</div>
          <div class="d-flex flex-wrap gap-2">
            ${choices('size', [['small', 'Small'], ['normal', 'Normal'], ['large', 'Large'], ['xlarge', 'Extra large']])}
          </div>
        </div>
        <div class="card-soft mb-4">
          <h5>📦 Your data</h5>
          <p class="small text-muted">Download your profile, pantry, plans, lists, nutrition logs and recipes.</p>
          <button class="btn btn-soft" type="button" id="exp"><i class="bi bi-download"></i> Export my data (JSON)</button>
        </div>
        <div class="card-soft border-danger">
          <h5 class="text-danger">Danger zone</h5>
          <p class="small text-muted">Permanently delete your account and all data. This cannot be undone.</p>
          <button class="btn btn-outline-danger" type="button" id="del">Delete my account</button>
        </div>
      </div>
    </div>`;

  const mark = () => $$('[data-set]', root).forEach(b => {
    const on = Look[b.dataset.set] === b.dataset.val;
    b.className = `btn btn-sm ${on ? 'btn-primary' : 'btn-soft'}`;
    b.setAttribute('aria-pressed', on);
  });
  $$('[data-set]', root).forEach(b => { b.onclick = () => { Look.set(b.dataset.set, b.dataset.val); mark(); }; });
  mark();

  $('#cp', root).onsubmit = e => {
    e.preventDefault();
    const form = e.target;
    busy($('button', form), async () => {
      try {
        await api.post('/api/profile/change-password', {
          current_password: $('#cur', root).value,
          new_password: $('#new', root).value
        });
        toast('Password changed ✅');
        form.reset();
      } catch (err) { errToast(err); }
    });
  };

  $('#exp', root).onclick = async () => {
    try {
      downloadJSON((await api.get('/api/profile/export')).data, 'recipewise-data.json');
    } catch (err) { errToast(err); }
  };

  $('#del', root).onclick = () => {
    const m = modal({
      title: 'Delete account',
      size: 'modal-sm',
      body: '<p class="small">Enter your password to permanently delete your account.</p><input class="form-control" type="password" id="dp" autocomplete="current-password">',
      footer: '<button class="btn btn-danger" id="dgo">Delete forever</button>'
    });
    $('#dgo', m.el).onclick = async () => {
      try {
        await api.del('/api/profile', { password: $('#dp', m.el).value });
        location.href = '/';
      } catch (err) { errToast(err); }
    };
  };
};
