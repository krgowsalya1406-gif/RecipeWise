/* Recipe import, fridge photo scan and food-waste card */
function importRecipeDialog(onSaved) {
  const m = modal({ title: 'Import a recipe from a link', body: '<input class="form-control" id="iu" type="url" placeholder="https://…" maxlength="1000"><div class="form-text">Works with sites that publish standard recipe details. You can check everything before saving.</div>', footer: '<button class="btn btn-primary" id="ig">Import</button>' });
  $('#ig', m.el).onclick = ev => busy(ev.currentTarget, async () => {
    try {
      const d = (await api.post('/api/import-recipe', { url: $('#iu', m.el).value.trim() })).data;
      m.close(); openRecipeForm(null, onSaved, d);
    } catch (e) { errToast(e); }
  });
}

/* shrink the photo in the browser so it stays well under the 1 MB request limit */
async function photoToDataUrl(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image(); img.src = url; await img.decode();
    const k = Math.min(1, 1024 / Math.max(img.width, img.height)), c = document.createElement('canvas');
    c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL('image/jpeg', 0.8);
  } finally { URL.revokeObjectURL(url); }
}

function bindFridgeScan(button, input, tags) {
  button.onclick = () => input.click();
  input.onchange = () => busy(button, async () => {
    const file = input.files[0]; input.value = '';
    if (!file) return;
    try {
      const found = (await api.post('/api/scan-fridge', { image: await photoToDataUrl(file) })).data;
      if (!found.length) return toast('No ingredients found in that photo', 'warn');
      tags.set([...new Set([...tags.get(), ...found])].slice(0, 40));
      toast('Check the list, then tap Find recipes');
    } catch (e) { errToast(e); }
  });
}

async function loadWaste(host) {
  try {
    const d = (await api.get('/api/waste')).data;
    if (d.used_percent === null) { host.innerHTML = '<div class="text-muted small">Mark pantry items as used (✓) or thrown away (✗) to see your report.</div>'; return; }
    const box = (v, l) => `<div class="col-4"><div class="nutri-grid" style="grid-template-columns:1fr"><div><b>${v}</b><span>${l}</span></div></div></div>`;
    host.innerHTML = `<div class="row text-center g-2">${box(d.used_percent + '%', 'Used, not wasted')}${box(money(d.used.value), `Used (${d.used.items})`)}${box(money(d.wasted.value), `Thrown away (${d.wasted.items})`)}</div>
      ${d.most_wasted.length ? `<div class="small mt-2">Most often thrown away: <b class="text-capitalize">${d.most_wasted.map(esc).join(', ')}</b></div>` : ''}<div class="small text-muted mt-1">Last 30 days. Values are estimates.</div>`;
  } catch (e) { host.innerHTML = `<div class="text-muted small">${esc(e.message)}</div>`; }
}
