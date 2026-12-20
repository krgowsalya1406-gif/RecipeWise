document.getElementById('yr').textContent = new Date().getFullYear();
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
fetch('/api/auth/me').then(r => r.json()).then(d => {
  if (d.authenticated) document.getElementById('navAuth').innerHTML = '<a href="/app" class="btn btn-accent btn-sm">Open my kitchen <i class="bi bi-arrow-right"></i></a>';
}).catch(() => { });
fetch('/api/public/featured').then(r => r.json()).then(d => {
  document.getElementById('catSize').textContent = d.data.catalogue_size;
  const E = { Breakfast: '🥞', Lunch: '🍛', Dinner: '🍽️', Snacks: '🥗', Dessert: '🍮' };
  document.getElementById('featured').innerHTML = d.data.recipes.map((r, i) => `
    <div class="col-md-6 col-lg-4"><a href="/register" class="text-decoration-none text-reset"><div class="recipe-card">
      <div class="img-wrap g${1 + i % 4}"><img loading="lazy" alt="${esc(r.name)}" src="${esc(r.image_url)}" onerror="this.parentNode.classList.add('noimg');this.remove()"><span class="ph">${E[r.meal_type] || "🍽️"}</span></div>
      <div class="body"><h5>${esc(r.name)}</h5><p class="small text-muted mb-1">${esc(r.description)}</p>
      <div class="meta"><span><i class="bi bi-clock"></i> ${r.total_time} min</span><span><i class="bi bi-fire"></i> ${Math.round(r.calories || 0)} kcal</span><span><i class="bi bi-speedometer2"></i> ${esc(r.difficulty)}</span><span class="chip gray">${esc(r.cuisine)}</span></div></div></div></a></div>`).join('');
}).catch(() => { document.getElementById('featured').innerHTML = '<div class="col-12 text-center text-muted">Could not load recipes right now.</div>'; });
