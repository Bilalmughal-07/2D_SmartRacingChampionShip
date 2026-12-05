/* Smart Racing Championship - web frontend.
   Five "Pit Wall Lux" screens driven by the Python game through the JSON API
   in src/smart_racing/web (start it with `python run_web.py`). Routes,
   races, algorithm traces and standings all come from the same planner,
   engine, algorithms and scoring code as the Arcade game. */
(function () {
  'use strict';

  const app = document.getElementById('app');
  let cleanup = [];

  const ICON = {
    back: '<svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M10 3L5 8l5 5"/></svg>',
    chevron: '<svg width="22" height="22" viewBox="0 0 20 20" fill="none" stroke="#939CB3" stroke-width="1.5" aria-hidden="true"><path d="M7 5l6 5-6 5"/></svg>',
    bolt: (fill, op) => `<svg width="22" height="22" viewBox="0 0 18 18" fill="${fill}" ${op ? `opacity="${op}"` : ''} aria-hidden="true"><path d="M10 2l-3 7h4l-3 7 7-9h-5l3-5z"/></svg>`,
    caret: '<svg width="14" height="14" viewBox="0 0 12 12" fill="none" stroke="#939CB3" stroke-width="1.5" aria-hidden="true"><path d="M3 5l3 3 3-3"/></svg>',
  };
  const MONO = 'Space Mono, monospace';
  const ROAD = '#565F76';
  const GREY = '#939CB3';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const glow = (id, sd, extent = 50) =>
    `<filter id="${id}" x="-${extent}%" y="-${extent}%" width="${100 + 2 * extent}%" height="${100 + 2 * extent}%">
       <feGaussianBlur in="SourceGraphic" stdDeviation="${sd}" result="blur"/>
       <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>`;
  const fmtTime = s => {
    if (s == null) return '-';
    const m = Math.floor(s / 60), r = s - m * 60;
    return `${String(m).padStart(2, '0')}:${r.toFixed(1).padStart(4, '0')}`;
  };
  const fmt = (v, d = 1) => (v == null ? '-' : Number(v).toFixed(d));

  /* ---------------------------------------------------------- API -------- */
  const store = { tracks: null, trackId: null, preset: 'balanced', algorithm: 'dijkstra', blocked: [], raceId: null, nextSeed: 1,
    explorerMode: 'race', freeSource: null, freeDest: null, routeBPreset: null, selectedRoute: null, explorerPlan: null, raceMode: 'quick' };

  async function api(path, body) {
    const opts = body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {};
    let res;
    try {
      res = await fetch(path, opts);
    } catch (e) {
      throw new Error('OFFLINE');
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function tracks() {
    if (!store.tracks) {
      store.tracks = (await api('/api/tracks')).tracks;
      store.trackId = store.trackId || store.tracks[0].id;
    }
    return store.tracks;
  }
  const currentTrack = () => store.tracks.find(t => t.id === store.trackId) || store.tracks[0];

  function offline(err) {
    const msg = err && err.message === 'OFFLINE'
      ? 'The game server is not running. Start it from the project folder with <code>python run_web.py</code> and reload this page.'
      : esc(err && err.message);
    return `<div class="screen col center-msg"><div class="msg-card">
      <div class="label c-red">CONNECTION</div><p>${msg}</p><a class="btn-ghost" href="#/">Back to menu</a></div></div>`;
  }

  /* ---------------------------------------------------- graph drawing ---- */
  function bbox(track, pad = 48) {
    const xs = track.vertices.map(v => v.x), ys = track.vertices.map(v => v.y);
    const x0 = Math.min(...xs) - pad, y0 = Math.min(...ys) - pad;
    return { x0, y0, w: Math.max(...xs) - x0 + pad, h: Math.max(...ys) - y0 + pad };
  }
  function vLabel(track, id) {
    const v = track.vertices.find(x => x.id === id);
    if (!v) return `V${id}`;
    if (v.type === 'Start') return 'S';
    if (v.type === 'Finish') return 'F';
    if (v.order) return `C${v.order}`;
    if (v.type === 'FuelStation') return 'FU';
    if (v.type === 'NitroPickup') return 'N';
    if (v.type === 'DeadEnd') return 'DE';
    return `V${v.id}`;
  }
  const sameSpot = (a, b) => a && b && Math.abs(a.x - b.x) < 1 && Math.abs(a.y - b.y) < 1;

  /* opts: route (edge ids), status (edge id -> status), visited, active, activeEdge,
     dist (id -> value), mst (pairs), placed (vertex ids), cars, clickable, labels */
  function graphSVG(track, opts = {}) {
    const vById = Object.fromEntries(track.vertices.map(v => [v.id, v]));
    const route = new Set(opts.route || []);
    const status = opts.status || {};
    const visited = new Set(opts.visited || []);
    const placed = new Set(opts.placed || []);
    const mst = new Set((opts.mst || []).map(([a, b]) => [Math.min(a, b), Math.max(a, b)].join('-')));
    const box = bbox(track);
    const start = vById[track.start], finish = vById[track.finish];
    const edgeKey = e => [Math.min(e.from, e.to), Math.max(e.from, e.to)].join('-');
    const activeKey = opts.activeEdge ? [Math.min(...opts.activeEdge), Math.max(...opts.activeEdge)].join('-') : null;
    const roadW = opts.thick ? 6 : 2.5;
    let base = '', top = '', marks = '', hits = '';
    for (const e of track.edges) {
      const a = vById[e.from], b = vById[e.to];
      if (!a || !b) continue;
      const st = status[e.id] || e.status;
      const blocked = st === 'Blocked';
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      const dash = e.shortcut ? 'stroke-dasharray="7 5"' : '';
      const hit = opts.clickable ? `<line class="hit" data-edge="${e.id}" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="transparent" stroke-width="16"><title>Road E${e.id} ${esc(vLabel(track, e.from))}-${esc(vLabel(track, e.to))} · ${e.distance} · ${blocked ? 'BLOCKED (click to reopen)' : 'click to close'}</title></line>` : '';
      if (blocked) {
        base += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#FF3D57" stroke-width="${roadW}" stroke-dasharray="8 6" stroke-linecap="round"/>`;
        marks += `<g stroke="#FF3D57" stroke-width="2.5"><line x1="${mx - 6}" y1="${my - 6}" x2="${mx + 6}" y2="${my + 6}"/><line x1="${mx - 6}" y1="${my + 6}" x2="${mx + 6}" y2="${my - 6}"/></g>`;
      } else {
        base += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${ROAD}" stroke-width="${roadW}" stroke-linecap="round" ${dash}/>`;
      }
      if (e.obstacle > 0 && !blocked) {
        marks += `<g transform="translate(${mx},${my})"><polygon points="0,-8 8,6 -8,6" fill="#05060A" stroke="#F5C518" stroke-width="1.5"/><text y="4.5" text-anchor="middle" fill="#F5C518" font-family="${MONO}" font-size="9" font-weight="700">!</text><title>Obstacle (penalty ${e.obstacle})</title></g>`;
      }
      const k = edgeKey(e);
      if (route.has(e.id) && !blocked) {
        top += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#00E5FF" stroke-width="${opts.thick ? 4 : 3}" filter="url(#cyanglow)" stroke-linecap="round"/>`;
      }
      if (mst.has(k)) top += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#00E5FF" stroke-width="3" filter="url(#cyanglow)"/>`;
      if (activeKey === k) top += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#F5C518" stroke-width="3" stroke-dasharray="8 4" filter="url(#goldglow)"/>`;
      if (opts.weights && (route.has(e.id) || activeKey === k)) {
        marks += `<text x="${mx}" y="${my - 6}" text-anchor="middle" stroke="#05060A" stroke-width="4" paint-order="stroke" fill="${activeKey === k ? '#F5C518' : '#00E5FF'}" font-family="${MONO}" font-size="11">${e.distance}</text>`;
      }
      hits += hit;
    }
    let nodes = '';
    for (const v of track.vertices) {
      if (v.type === 'Finish' && sameSpot(v, start)) continue; // drawn as S/F
      const lbl = v.type === 'Start' && sameSpot(start, finish) ? 'S/F' : vLabel(track, v.id);
      const isVisited = visited.has(v.id);
      const ring = v.id === opts.active ? `<circle cx="${v.x}" cy="${v.y}" r="21" fill="none" stroke="#F5C518" stroke-width="2.5" filter="url(#goldglow)"/>` : '';
      const d = opts.dist && opts.dist[v.id] != null ? `<text x="${v.x}" y="${v.y + 30}" text-anchor="middle" stroke="#05060A" stroke-width="4" paint-order="stroke" fill="${isVisited ? '#00E5FF' : GREY}" font-family="${MONO}" font-size="10">d:${opts.dist[v.id]}</text>` : '';
      let shape;
      if (v.type === 'Start') {
        shape = `<rect x="${v.x - 13}" y="${v.y - 13}" width="26" height="26" fill="#F5C518" transform="rotate(45 ${v.x} ${v.y})" filter="url(#goldglow)"/>
          <text x="${v.x}" y="${v.y + 4}" text-anchor="middle" fill="#05060A" font-family="${MONO}" font-size="${lbl.length > 1 ? 9 : 12}" font-weight="700">${lbl}</text>`;
      } else {
        const style = isVisited ? ['rgba(0,229,255,0.18)', '#00E5FF', '#00E5FF']
          : placed.has(v.id) ? ['rgba(245,197,24,0.2)', '#F5C518', '#F5C518']
          : v.type === 'Checkpoint' ? ['rgba(0,229,255,0.15)', '#00E5FF', '#00E5FF']
          : v.type === 'FuelStation' ? ['rgba(45,212,160,0.15)', '#2DD4A0', '#2DD4A0']
          : v.type === 'NitroPickup' ? ['rgba(245,197,24,0.12)', '#F5C518', '#F5C518']
          : v.type === 'Finish' ? ['rgba(245,197,24,0.15)', '#F5C518', '#F5C518']
          : v.type === 'DeadEnd' ? ['rgba(255,61,87,0.1)', '#FF3D57', '#FF3D57']
          : ['#0C0E15', GREY, GREY];
        const inactive = opts.inactive && opts.inactive.has(v.id);
        const r = v.type === 'Checkpoint' || isVisited ? 14 : 12;
        shape = v.type === 'NitroPickup' && !isVisited
          ? `<rect x="${v.x - 11}" y="${v.y - 11}" width="22" height="22" fill="#05060A"/><rect x="${v.x - 11}" y="${v.y - 11}" width="22" height="22" fill="${style[0]}" stroke="${style[1]}" stroke-width="1.5" stroke-dasharray="3 2" ${inactive ? 'opacity="0.35"' : ''}/>`
          : `<circle cx="${v.x}" cy="${v.y}" r="${r}" fill="#05060A"/><circle cx="${v.x}" cy="${v.y}" r="${r}" fill="${style[0]}" stroke="${style[1]}" stroke-width="${isVisited ? 2 : 1.5}" ${isVisited ? 'filter="url(#cyanglow)"' : ''} ${inactive ? 'opacity="0.35"' : ''}/>`;
        shape += `<text x="${v.x}" y="${v.y + 3.5}" text-anchor="middle" fill="${style[2]}" font-family="${MONO}" font-size="${lbl.length > 2 ? 8.5 : 10}" font-weight="${isVisited ? 700 : 400}">${lbl}</text>`;
      }
      nodes += `<g>${ring}${shape}${d}<title>${esc(lbl)} · ${esc(v.type)} (V${v.id})</title></g>`;
    }
    let cars = '';
    for (const c of opts.cars || []) {
      if (c.human) {
        cars += `<g class="car"><rect x="${c.x - 11}" y="${c.y - 11}" width="22" height="22" fill="#F5C518" transform="rotate(45 ${c.x} ${c.y})" filter="url(#playerglow)"/><text x="${c.x}" y="${c.y + 4}" text-anchor="middle" fill="#05060A" font-family="${MONO}" font-size="11" font-weight="700">P</text><title>Player</title></g>`;
      } else {
        cars += `<g class="car"><circle cx="${c.x}" cy="${c.y}" r="12" fill="#0C0E15" stroke="${c.dnf ? '#FF3D57' : '#F0F1F4'}" stroke-width="1.5"/><text x="${c.x}" y="${c.y + 4}" text-anchor="middle" fill="#F0F1F4" font-family="${MONO}" font-size="11">${c.id}</text><title>${esc(c.name)}</title></g>`;
      }
    }
    return `<svg viewBox="${box.x0} ${box.y0} ${box.w} ${box.h}" role="img" aria-label="${esc(track.name)} graph" class="graph-svg">
      <defs>${glow('cyanglow', 4)}${glow('goldglow', 3)}${glow('playerglow', 6, 100)}</defs>
      ${base}${top}${marks}<g>${hits}</g>${nodes}${cars}${opts.extra || ''}</svg>`;
  }

  function trackSelect(id, selected, extraOptions = '') {
    return `<label class="select-wrap"><span class="sr-only">Circuit</span><select id="${id}" class="select">
      ${store.tracks.map(t => `<option value="${t.id}" ${t.id === selected ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}
      ${extraOptions}</select>${ICON.caret}</label>`;
  }

  /* =========================================================
     1. MAIN MENU
     ========================================================= */
  function mainMenu() {
    const cards = [
      { href: '#/dashboard', title: 'Championship', desc: 'Plan a route, then race 3 circuits for the title.', accent: '#F5C518', bg: 'rgba(245,197,24,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M10 2l2.5 5 5.5 1-4 4 1 5.5L10 14.5 4.5 17.5l1-5.5-4-4 5.5-1z" fill="#F5C518"/></svg>' },
      { href: '#/explorer', title: 'Quick Race', desc: 'Choose a feasible route, then race the field.', accent: '#00E5FF', bg: 'rgba(0,229,255,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 16l4-6 4 3 4-9" stroke="#00E5FF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>' },
      { href: '#/lab', title: 'Algorithm Lab', desc: 'Step through 12 algorithms. See every move.', accent: '#2DD4A0', bg: 'rgba(45,212,160,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><rect x="3" y="3" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/><rect x="11" y="3" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/><rect x="3" y="11" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/><rect x="11" y="11" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/></svg>' },
      { href: '#/dashboard', title: 'Dashboard', desc: 'Standings, records, and race-by-race stats.', accent: '#FF3D57', bg: 'rgba(255,61,87,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 14h3V6H3v8zm5 2h3V4H8v12zm5-6h3v-6h-3v6z" fill="#FF3D57"/></svg>' },
    ];
    const nCircuits = store.tracks ? store.tracks.filter(t => !t.id.startsWith('generated')).length : 3;
    const stats = [[String(nCircuits), 'CIRCUITS', 'c-gold glow-gold'], ['12', 'ALGORITHMS', 'c-cyan glow-cyan'], ['4', 'RACERS', 'c-green glow-green'], ['6', 'EVENT TYPES', 'c-red glow-red']];
    return `
<div class="screen menu">
  <div class="atmos" style="top:-200px;right:-100px;width:600px;height:600px;background:radial-gradient(circle, rgba(245,197,24,0.06) 0%, transparent 70%);"></div>
  <div class="atmos" style="bottom:-200px;left:-100px;width:500px;height:500px;background:radial-gradient(circle, rgba(0,229,255,0.04) 0%, transparent 70%);"></div>
  <svg viewBox="0 0 400 400" style="position:absolute;right:60px;top:50%;transform:translateY(-50%) rotate(45deg);width:520px;height:520px;opacity:0.03;pointer-events:none;" aria-hidden="true">
    <rect x="20" y="20" width="360" height="360" fill="none" stroke="#F5C518" stroke-width="2"/><rect x="60" y="60" width="280" height="280" fill="none" stroke="#F5C518" stroke-width="1"/><rect x="100" y="100" width="200" height="200" fill="none" stroke="#F5C518" stroke-width="0.5"/>
  </svg>
  <svg viewBox="0 0 500 500" style="position:absolute;right:100px;top:120px;width:400px;height:400px;opacity:0.05;pointer-events:none;" aria-hidden="true">
    <g stroke="#00E5FF" stroke-width="1.5"><line x1="250" y1="40" x2="420" y2="120"/><line x1="420" y1="120" x2="460" y2="280"/><line x1="460" y1="280" x2="380" y2="420"/><line x1="380" y1="420" x2="200" y2="460"/><line x1="200" y1="460" x2="80" y2="380"/><line x1="80" y1="380" x2="40" y2="220"/><line x1="40" y1="220" x2="100" y2="100"/><line x1="100" y1="100" x2="250" y2="40"/></g>
    <line x1="250" y1="40" x2="300" y2="250" stroke="#00E5FF" stroke-width="1" stroke-dasharray="6 4"/><line x1="420" y1="120" x2="300" y2="250" stroke="#00E5FF" stroke-width="1" stroke-dasharray="6 4"/>
    <g fill="#00E5FF"><circle cx="250" cy="40" r="6"/><circle cx="420" cy="120" r="5"/><circle cx="460" cy="280" r="5"/><circle cx="380" cy="420" r="5"/><circle cx="200" cy="460" r="5"/><circle cx="80" cy="380" r="5"/><circle cx="40" cy="220" r="5"/><circle cx="100" cy="100" r="5"/></g><circle cx="300" cy="250" r="4" fill="#F5C518"/>
  </svg>
  <header class="topbar">
    <div class="logo"><div class="logo-mark" aria-hidden="true"></div><div><div class="logo-name">SMART RACING</div><div class="logo-sub">CHAMPIONSHIP v1.0</div></div></div>
    <div class="menu-right"><span class="badge-text">DAA &mdash; FAST-NUCES ISB</span>
      <span class="server-dot ${store.tracks ? 'on' : ''}" title="${store.tracks ? 'Game server connected' : 'Game server not reachable'}">${store.tracks ? 'ENGINE ONLINE' : 'ENGINE OFFLINE'}</span></div>
  </header>
  <section class="hero"><div class="stripe"></div><h1>Smart Racing<br><span>Championship</span></h1>
    <p>A graph-based racing game demonstrating 12 algorithms from pathfinding to sorting. Build routes, race opponents, and visualize every step.</p></section>
  <nav class="nav-cards" aria-label="Main navigation">
    ${cards.map(c => `<a class="nav-card" href="${c.href}" style="--accent:${c.accent};--accent-bg:${c.bg};"><div class="head"><div class="ico">${c.icon}</div>${ICON.chevron}</div><div><h3>${c.title}</h3><p>${c.desc}</p></div><div class="bar"></div></a>`).join('')}
  </nav>
  <div class="stat-strip">${stats.map(([n, k, cls]) => `<div><span class="num ${cls}">${n}</span><span class="label">${k}</span></div>`).join('')}</div>
</div>`;
  }
  async function mainMenuMount() {
    app.querySelectorAll('.nav-card').forEach(card => card.addEventListener('click', () => {
      if (card.getAttribute('href') === '#/explorer') {
        store.raceMode = 'quick'; store.selectedRoute = null; store.raceId = null;
      }
    }));
    if (store.tracks) return;
    try { await tracks(); render(); } catch (e) { /* menu still works offline */ }
  }

  /* =========================================================
     2. TRACK EXPLORER
     ========================================================= */
  function chain(track, path) {
    const arrow = '<svg width="16" height="8" viewBox="0 0 16 8" aria-hidden="true"><line x1="0" y1="4" x2="16" y2="4" stroke="#00E5FF" stroke-width="1.5"/></svg>';
    return path.map(id => {
      const l = vLabel(track, id);
      const cls = l === 'S' || l === 'F' ? 'c-gold' : l.startsWith('C') ? 'c-cyan' : l === 'FU' ? 'c-green' : '';
      return `<span class="${cls}">${l}</span>`;
    }).join(arrow);
  }

  function routeCard(track, r, opts) {
    if (!r) return `<section class="route grow"><div class="route-head"><div class="tick" style="background:#FF3D57;"></div><span class="name">No route</span><span class="tag red">UNREACHABLE</span></div><p class="muted">The closed roads leave no legal route through every checkpoint in order. Reopen a road on the map.</p></section>`;
    const badge = opts.primary
      ? (r.optimizes_weighted_cost ? '<span class="tag cyan">OPTIMAL</span>' : `<span class="tag gold">${r.algorithm === 'BFS' ? 'FEWEST ROADS' : 'DFS PATH'}</span>`)
      : `<span class="tag grey">${esc(r.preset.toUpperCase())} PRESET</span>`;
    const res = r.resources;
    const chosen = store.selectedRoute === opts.key;
    const feasible = r.valid && r.path.length > 1 && res.fuel_feasible;
    return `<section class="route ${opts.primary ? 'grow' : 'alternative'}${chosen ? ' chosen' : ''}" data-route-card="${opts.key}">
      <div class="route-head"><div class="tick" style="background:${opts.primary ? '#00E5FF;box-shadow:0 0 8px rgba(0,229,255,0.4)' : GREY};"></div>
        <span class="name">${opts.title}</span>${badge}</div>
      <div class="path-chain">${chain(track, r.path)}</div>
      ${(opts.primary || chosen) ? `<div class="stat-grid">
        <div class="stat-box"><div class="label">DISTANCE</div><div class="v">${fmt(r.distance, 0)}<small>units</small></div></div>
        <div class="stat-box"><div class="label">TIME</div><div class="v">${fmt(r.time)}<small>s</small></div></div>
        <div class="stat-box"><div class="label">FUEL COST</div><div class="v c-green">${fmt(r.fuel, 0)}</div></div>
        <div class="stat-box"><div class="label">DIFFICULTY</div><div class="v">${fmt(r.difficulty)}<small>/5</small></div></div>
      </div>
      <div class="wcost"><span class="label">WEIGHTED COST${r.optimizes_weighted_cost ? '' : ' (not optimised)'}</span><span class="v">${fmt(r.weighted_cost, 3)}</span></div>
      <div class="mini-rows">
        <div><span class="label">FUEL PLAN · ${store.explorerMode === 'free' ? 1 : track.laps} LAP${store.explorerMode === 'free' || track.laps === 1 ? '' : 'S'} (DP)</span><span class="${res.fuel_feasible ? 'c-green' : 'c-red'}">${res.fuel_feasible ? 'feasible' : 'infeasible'} · ${res.stops.length} stop${res.stops.length === 1 ? '' : 's'}${res.stops.length ? ' at ' + res.stops.map(s => `${vLabel(track, s.vertex_id)} +${s.buy}`).join(', ') : ''}</span></div>
        <div><span class="label">NITRO DP vs GREEDY</span><span>${res.nitro_dp ? `${res.nitro_dp.value} vs ${res.nitro_greedy.value}` : 'no pickups on route'}</span></div>
        <div><span class="label">SEARCH</span><span>${esc(r.algorithm)} · ${r.counters.expanded_vertices || r.counters.visited_vertices || 0} expanded · ${r.counters.relaxed_edges || 0} relaxed · ${r.counters.heap_operations || 0} heap ops · ${fmt(r.elapsed_ms, 2)} ms</span></div>
        <div><span class="label">OBSTACLES ON ROUTE</span><span class="${r.obstacles ? 'c-gold' : ''}">${r.obstacles}</span></div>
      </div>`
      : `<div class="mono alt-line">distance ${fmt(r.distance, 0)} · time ${fmt(r.time)} s · fuel ${fmt(r.fuel, 0)} · cost ${fmt(r.weighted_cost, 3)}</div>`}
      ${store.explorerMode === 'free'
        ? '<div class="route-choice"><span class="muted">Free exploration (graph analysis only)</span></div>'
        : `<div class="route-choice">
        <span class="${feasible ? 'c-green' : 'c-red'}">${feasible ? 'Fuel feasible' : 'Infeasible — cannot race'}</span>
        <button class="btn-ghost choose-route" data-select-route="${opts.key}" aria-pressed="${chosen}" ${feasible ? '' : 'disabled'}>${chosen ? 'Selected for race' : 'Select ' + opts.title}</button>
      </div>`}
    </section>`;
  }

  async function explorer() {
    await tracks();
    const track = currentTrack();
    const isFree = store.explorerMode === 'free';
    let data, sel;
    if (isFree) {
      const src = store.freeSource != null ? store.freeSource : track.start;
      const dst = store.freeDest != null ? store.freeDest : track.finish;
      const q = new URLSearchParams({ track: track.id, source: src, destination: dst, preset: store.preset, algorithm: store.algorithm, blocked: store.blocked.join(',') });
      data = await api(`/api/free-route?${q}`);
      sel = data.selected;
    } else {
      const q = new URLSearchParams({ track: track.id, preset: store.preset, algorithm: store.algorithm, blocked: store.blocked.join(',') });
      data = await api(`/api/routes?${q}`);
      sel = data.selected;
    }
    const status = Object.fromEntries(store.blocked.map(id => [id, 'Blocked']));
    const genOpt = `<option value="__generate">+ Generate new circuit (MST + backtracking)…</option>`;
    const generation = store.generation && store.generation[track.id];

    // Manual Route B: let user pick any preset to compare
    const routeBPreset = store.routeBPreset;
    const routeB = routeBPreset ? (data.presets || {})[routeBPreset] : (data.alternative || Object.values(data.presets || {}).find(r => r && sel && JSON.stringify(r.path) !== JSON.stringify(sel.path)));
    const chosen = store.selectedRoute === 'A' ? sel : store.selectedRoute === 'B' ? routeB : null;
    const canStart = !!(chosen && chosen.valid && chosen.path.length > 1 && chosen.resources.fuel_feasible);
    store.explorerPlan = { A: sel, B: routeB, source: isFree ? (store.freeSource ?? track.start) : track.start, destination: isFree ? (store.freeDest ?? track.finish) : track.finish, checkpoint_aware: !isFree };
    const routeBSame = routeB && sel && JSON.stringify(routeB.path) === JSON.stringify(sel.path);
    const presetNames = { balanced: 'Balanced', speed: 'Speed', economy: 'Economy', safety: 'Safety' };

    // In free mode, mark source/destination vertices
    const srcV = isFree ? (store.freeSource != null ? store.freeSource : track.start) : null;
    const dstV = isFree ? (store.freeDest != null ? store.freeDest : track.finish) : null;
    let freeExtra = '';
    if (isFree) {
      const sv = track.vertices.find(v => v.id === srcV);
      const dv = track.vertices.find(v => v.id === dstV);
      if (sv) freeExtra += `<circle cx="${sv.x}" cy="${sv.y}" r="20" fill="none" stroke="#2DD4A0" stroke-width="3" stroke-dasharray="5 3" filter="url(#cyanglow)"/>
        <text x="${sv.x}" y="${sv.y - 24}" text-anchor="middle" fill="#2DD4A0" font-family="${MONO}" font-size="11" font-weight="700">SRC</text>`;
      if (dv) freeExtra += `<circle cx="${dv.x}" cy="${dv.y}" r="20" fill="none" stroke="#FF3D57" stroke-width="3" stroke-dasharray="5 3" filter="url(#goldglow)"/>
        <text x="${dv.x}" y="${dv.y - 24}" text-anchor="middle" fill="#FF3D57" font-family="${MONO}" font-size="11" font-weight="700">DST</text>`;
    }
    return `
<div class="screen col explorer">
  <header class="topbar">
    <div class="tb-left"><a class="back" href="#/">${ICON.back} Menu</a><div class="vsep"></div><span class="page-title">Track Explorer</span>
      <div class="mode-toggle" role="radiogroup" aria-label="Explorer mode">
        <button class="mode-btn${!isFree ? ' active' : ''}" data-mode="race">Full Race Plan</button>
        <button class="mode-btn${isFree ? ' active' : ''}" data-mode="free">Free Exploration</button>
      </div>
    </div>
    <div class="tb-right">
      ${trackSelect('circuit', track.id, genOpt)}
      <label class="select-wrap"><span class="sr-only">Algorithm</span><select id="algorithm" class="select small">
        ${['dijkstra', 'astar', 'bfs', 'dfs'].map(a => `<option value="${a}" ${a === store.algorithm ? 'selected' : ''}>${{ dijkstra: 'Dijkstra', astar: 'A*', bfs: 'BFS', dfs: 'DFS' }[a]}</option>`).join('')}
      </select>${ICON.caret}</label>
      <div class="presets" role="radiogroup" aria-label="Strategy preset">
        ${['balanced', 'speed', 'economy', 'safety'].map(p => `<button class="preset${p === store.preset ? ' active' : ''}" role="radio" aria-checked="${p === store.preset}" data-preset="${p}">${p[0].toUpperCase() + p.slice(1)}</button>`).join('')}
      </div>
    </div>
  </header>
  ${isFree ? `<div class="free-bar">
    <span class="label">FREE EXPLORATION</span>
    <span class="free-info">Click any vertex on the graph to set source (left-click) or destination (right-click)</span>
    <span class="free-endpoints"><span class="c-green">SRC: ${srcV != null ? vLabel(track, srcV) : 'click a vertex'}</span>
      <span style="margin:0 8px;">→</span>
      <span class="c-red">DST: ${dstV != null ? vLabel(track, dstV) : 'right-click a vertex'}</span></span>
  </div>` : ''}
  <div class="main-row">
    <div class="graph-area">
      <div class="atmos" style="width:400px;height:400px;background:radial-gradient(circle, rgba(0,229,255,0.05) 0%, transparent 70%);"></div>
      ${graphSVG(track, { route: chosen ? chosen.edges : [], status, clickable: true, weights: true, extra: freeExtra })}
      <div class="legend">
        <div><span class="lg-diamond"></span>Start/Finish</div>
        <div><span class="lg-dot" style="border-color:#00E5FF;background:rgba(0,229,255,0.15);"></span>Checkpoint</div>
        <div><span class="lg-dot" style="border-color:#2DD4A0;background:rgba(45,212,160,0.15);"></span>Fuel</div>
        <div><span class="lg-sq"></span>Nitro</div>
        <div><span class="lg-tri">!</span>Obstacle</div>
        <div><span class="lg-dash"></span>Shortcut</div>
      </div>
      <div class="graph-info"><span class="muted">G=(V,E)</span><span style="margin-left:10px;">|V|=${track.stats.vertices}</span><span style="margin-left:8px;">|E|=${track.stats.edges}</span>
        <span class="hint-inline">${isFree ? 'Click vertex = set source · Right-click = set destination · Click road to block' : 'Click a road to close or reopen it'}</span></div>
      ${generation ? `<div class="gen-card"><div class="label c-gold">GENERATED CIRCUIT</div>
        <div>${generation.candidate_roads} candidate roads → Kruskal MST ${generation.mst_edges.length} roads → +ring, shortcuts, pit lanes</div>
        <div>Attempts: ${generation.attempts.length} · services explored ${generation.service_placement.explored} states (${generation.service_placement.pruned} pruned)</div>
        <div class="c-red">Validator rejects a broken variant (${esc(generation.rejected_example.change)}): ${esc(generation.rejected_example.errors.join('; '))}</div></div>` : ''}
    </div>
    <aside class="route-panel" aria-label="Route details">
      ${routeCard(track, sel, { primary: true, title: 'Route A', key: 'A' })}
      <section class="route-b-picker">
        <div class="label">ROUTE B${isFree ? '' : ' (compare preset)'}</div>
        <div class="rb-buttons" role="radiogroup" aria-label="Route B preset">
          <button class="rb-btn${!routeBPreset ? ' active' : ''}" data-rb="">Auto</button>
          ${Object.entries(presetNames).map(([k, v]) => `<button class="rb-btn${routeBPreset === k ? ' active' : ''}${k === store.preset ? ' current' : ''}" data-rb="${k}">${v}</button>`).join('')}
        </div>
      </section>
      ${routeB ? routeCard(track, routeB, { primary: false, title: 'Route B', key: 'B' }) : '<section class="route alternative"><div class="route-head"><span class="name">Route B</span><span class="tag grey">NO ALTERNATIVE</span></div><p class="muted">Choose a comparison preset above.</p></section>'}
      ${routeBSame ? '<div class="muted same-route-note">Both presets produce the same path.</div>' : ''}
      ${store.blocked.length ? `<section class="route closures"><div class="label c-red">CLOSED ROADS</div><div class="chips">${store.blocked.map(id => `<button class="chip red" data-unblock="${id}">E${id} ✕</button>`).join('')}</div></section>` : ''}
      <div class="actions">
        ${isFree
          ? `<div id="plan-status" class="free-note" role="status">Free exploration is for graph analysis only. Switch to Full Race Plan to start a race with all checkpoints.</div>
             <button class="btn-gold" id="switch-to-race">Switch to Full Race Plan</button>
             <button class="btn-ghost" id="recalc">Recalculate</button>`
          : `<div id="plan-status" role="status">${canStart ? `Route ${store.selectedRoute} selected for race` : 'Select a fuel-feasible route to start.'}</div>
             <button class="btn-gold" id="start" ${canStart ? '' : 'disabled'}>Start Race</button>
             <button class="btn-ghost" id="recalc">Recalculate</button>`}
      </div>
    </aside>
  </div>
</div>`;
  }

  function explorerMount() {
    const go = () => { store.selectedRoute = null; store.explorerPlan = null; render(); };
    if (store.selectedRoute) {
      const selected = app.querySelector(`[data-route-card="${store.selectedRoute}"]`);
      if (selected) selected.scrollIntoView({ block: 'nearest' });
    }
    app.querySelectorAll('[data-select-route]').forEach(button => button.addEventListener('click', () => {
      store.selectedRoute = button.dataset.selectRoute;
      render();
    }));
    // Mode toggle
    app.querySelectorAll('.mode-btn').forEach(b => b.addEventListener('click', () => {
      store.explorerMode = b.dataset.mode;
      if (b.dataset.mode === 'race') { store.freeSource = null; store.freeDest = null; }
      go();
    }));
    app.querySelectorAll('.preset').forEach(b => b.addEventListener('click', () => { store.preset = b.dataset.preset; go(); }));
    app.querySelector('#algorithm').addEventListener('change', e => { store.algorithm = e.target.value; go(); });
    app.querySelector('#circuit').addEventListener('change', async e => {
      if (e.target.value === '__generate') {
        const seed = store.nextSeed++;
        try {
          const data = await api(`/api/generate?seed=${seed}`);
          if (data.track) {
            store.tracks = store.tracks.filter(t => t.id !== data.track.id).concat([data.track]);
            store.generation = Object.assign(store.generation || {}, { [data.track.id]: data.generation });
            store.trackId = data.track.id;
          }
        } catch (err) { alert(err.message); }
      } else {
        store.trackId = e.target.value;
      }
      store.blocked = []; store.freeSource = null; store.freeDest = null;
      go();
    });
    // Road blocking
    app.querySelectorAll('.hit').forEach(h => h.addEventListener('click', () => {
      const id = Number(h.dataset.edge);
      store.blocked = store.blocked.includes(id) ? store.blocked.filter(x => x !== id) : store.blocked.concat([id]);
      go();
    }));
    app.querySelectorAll('[data-unblock]').forEach(b => b.addEventListener('click', () => {
      store.blocked = store.blocked.filter(x => x !== Number(b.dataset.unblock)); go();
    }));
    // Route B preset picker
    app.querySelectorAll('.rb-btn').forEach(b => b.addEventListener('click', () => {
      store.routeBPreset = b.dataset.rb || null;
      go();
    }));
    // Free exploration: vertex clicks to set source / destination
    if (store.explorerMode === 'free') {
      const svg = app.querySelector('.graph-svg');
      if (svg) {
        const track = currentTrack();
        const findVertex = (evt) => {
          const pt = svg.createSVGPoint();
          pt.x = evt.clientX; pt.y = evt.clientY;
          const svgPt = pt.matrixTransform(svg.getScreenCTM().inverse());
          let best = null, bestDist = Infinity;
          for (const v of track.vertices) {
            const d = Math.hypot(v.x - svgPt.x, v.y - svgPt.y);
            if (d < bestDist && d < 30) { best = v.id; bestDist = d; }
          }
          return best;
        };
        svg.addEventListener('click', e => {
          const vid = findVertex(e);
          if (vid != null) { store.freeSource = vid; go(); }
        });
        svg.addEventListener('contextmenu', e => {
          e.preventDefault();
          const vid = findVertex(e);
          if (vid != null) { store.freeDest = vid; go(); }
        });
      }
    }
    app.querySelector('#recalc').addEventListener('click', go);
    const switchBtn = app.querySelector('#switch-to-race');
    if (switchBtn) {
      switchBtn.addEventListener('click', () => {
        store.explorerMode = 'race';
        store.freeSource = null;
        store.freeDest = null;
        go();
      });
    }
    const startBtn = app.querySelector('#start');
    if (startBtn) {
      startBtn.addEventListener('click', async () => {
        try {
          const plan = store.explorerPlan;
          const chosen = plan && plan[store.selectedRoute];
          if (!chosen || !chosen.valid || !chosen.resources.fuel_feasible) throw new Error('Select a fuel-feasible route before racing.');
          startBtn.disabled = true;
          const st = await api('/api/race', { track: store.trackId, preset: chosen.preset, algorithm: store.algorithm,
            blocked: store.blocked, player_path: chosen.path, source: plan.source, destination: plan.destination,
            checkpoint_aware: plan.checkpoint_aware, laps: plan.checkpoint_aware ? currentTrack().laps : 1,
            race_mode: store.raceMode });
          store.raceId = st.race_id;
          location.hash = '#/race';
        } catch (err) { startBtn.disabled = false; alert(err.message); }
      });
    }
  }

  /* =========================================================
     3. RACING SCREEN - full-screen game view (see race-game.js)
     ========================================================= */
  const race = { speed: 1, paused: false, timer: null, track: null, game: null, audio: null, started: false, prev: null, toasts: [] };

  async function racing() {
    await tracks();
    if (store.explorerMode === 'free' && !store.raceId) {
      store.explorerMode = 'race';
      store.freeSource = null;
      store.freeDest = null;
      return `<div class="screen col center-msg"><div class="msg-card"><h2>Free exploration cannot start a race</h2><p>Free exploration is for graph analysis only. Switching to Full Race Plan where you can select a checkpoint route and start racing.</p><a class="btn-gold" href="#/explorer">Go to Full Race Plan</a></div></div>`;
    }
    if (!store.raceId) {
      return `<div class="screen col center-msg"><div class="msg-card"><h2>Plan your race</h2><p>Select a fuel-feasible route in Track Explorer before starting.</p><a class="btn-gold" href="#/explorer">Choose a route</a></div></div>`;
    }
    const st = await api(`/api/race/${store.raceId}?advance=0`);
    race.track = store.tracks.find(t => t.id === st.track);
    race.initial = st;
    return `
<div class="screen race-game" id="race-game">
  <svg class="world" aria-label="Live race on ${esc(st.track_name)}" role="img"></svg>

  <div class="hud tower-hud" aria-label="Standings"><div class="hud-title">${esc(st.track_name.toUpperCase())}</div><div id="positions"></div></div>

  <div class="hud top-center">
    <div class="tc-block"><span class="hud-label">LAP</span><span class="tc-big" id="lap">1</span><span class="tc-small">/${st.laps}</span></div>
    <div class="tc-timer" id="race-timer">00:00.0</div>
    <div class="tc-block"><span class="hud-label">POS</span><span class="tc-big" id="pos">-</span><span class="tc-small">/${st.racers.length}</span></div>
  </div>

  <div class="hud top-right">
    <button class="hud-btn" id="cam" title="Camera (C)">Camera: Follow</button>
    <button class="hud-btn" id="speedx" title="Simulation speed">Sim ×${race.speed}</button>
    <button class="hud-btn" id="pause" title="Pause (P)">Pause</button>
    <button class="hud-btn" id="mute" title="Sound (M)">Sound: On</button>
    <button class="hud-btn" id="end-race">End Race</button>
    <a class="hud-btn" href="#/explorer" title="Back to planning">Exit</a>
  </div>

  <div class="toasts" id="toasts" aria-live="polite"></div>
  <div class="banner-center" id="banner"></div>

  <div class="hud dash" aria-label="Car telemetry">
    <div class="speedo">${window.RaceGame.gaugeSVG()}<div class="speedo-read"><span id="speed">0</span><span class="hud-label">KM/H</span></div></div>
    <div class="dash-right">
      <div class="dash-row"><span class="hud-label">FUEL</span><span class="dash-val" id="fuel-v">100</span></div>
      <div class="fuelbar"><div id="fuel-bar"></div><span class="fuel-mark" title="25 % refuel threshold"></span></div>
      <div class="dash-row"><span class="hud-label">CHECKPOINTS</span><span class="dash-val c-cyan" id="cp-v">0/${st.checkpoints}</span></div>
      <div class="cps" id="cps"></div>
      <div class="dash-actions">
        <button class="act nitro-btn" id="nitro"><span class="key">N</span>NITRO <span id="nitro-n">3</span></button>
        <button class="act" id="sprint"><span class="key">S</span>SPRINT</button>
        <button class="act" id="refuel"><span class="key">R</span>PIT</button>
      </div>
      <div class="dash-row small"><span class="hud-label">BEST LAP</span><span class="dash-val c-gold" id="best">-</span></div>
    </div>
  </div>

  <div class="hud minimap-hud"><svg class="minimap" aria-label="Minimap"></svg></div>

  <div class="overlay" id="start-overlay">
    <div class="start-card">
      <div class="hud-label c-gold">${esc(st.preset.toUpperCase())} · ${esc(st.algorithm)}</div>
      <h2>${esc(st.track_name)}</h2>
      <div class="lights" id="lights">${'<span></span>'.repeat(5)}</div>
      <button class="btn-gold" id="go">Start engines</button>
      <a class="btn-ghost" href="#/explorer">Back to planner</a>
      <div class="keys">N nitro · S sprint · R pit stop at a station · C camera · P pause · M sound</div>
    </div>
  </div>
  <div class="overlay hidden" id="results"></div>
</div>`;
  }

  function toast(text, kind) {
    const box = app.querySelector('#toasts');
    if (!box) return;
    const item = document.createElement('div');
    item.className = `toast ${kind}`;
    item.textContent = text;
    box.prepend(item);
    while (box.children.length > 4) box.lastChild.remove();
    setTimeout(() => item.classList.add('fade'), 5000);
    setTimeout(() => item.remove(), 5800);
  }
  function banner(text, cls = '') {
    const b = app.querySelector('#banner');
    if (!b) return;
    b.className = `banner-center show ${cls}`;
    b.textContent = text;
    clearTimeout(race.bannerTimer);
    race.bannerTimer = setTimeout(() => { b.className = 'banner-center'; }, 1600);
  }

  function updateRace(st) {
    const $ = id => app.querySelector('#' + id);
    if (!$('race-timer') || !race.game) return;
    const me = st.racers.find(r => r.human) || st.racers[0];
    const prev = race.prev;
    const prevMe = prev && prev.racers.find(r => r.human);
    race.game.update(st);

    $('race-timer').textContent = fmtTime(st.elapsed);
    $('lap').textContent = me.lap;
    $('pos').textContent = me.position;
    $('positions').innerHTML = st.racers.map(r => {
      const team = window.RaceGame.TEAM[r.id] || {};
      return `<div class="tw-row ${r.human ? 'me' : ''} ${r.dnf ? 'out' : ''}"><span class="tw-pos">${r.position}</span><span class="tw-bar" style="background:${team.body}"></span>
        <span class="tw-name">${esc(r.name)}</span><span class="tw-sub">${r.dnf ? 'DNF' : r.finished ? (r.gap != null ? `+${r.gap}s` : 'FINISH') : r.refuelling ? 'PIT' : `L${r.lap} · CP${r.checkpoint}`}</span></div>`;
    }).join('');

    $('speed').textContent = me.speed;
    const needle = app.querySelector('.needle');
    const frac = Math.min(1, me.speed / 260);
    if (needle) needle.style.transform = `rotate(${135 + frac * 270}deg)`;
    const fill = app.querySelector('.gauge-fill');
    if (fill) fill.setAttribute('stroke-dasharray', `${frac * 100} 100`);
    $('fuel-v').textContent = Math.round(me.fuel);
    $('fuel-bar').style.width = `${Math.max(0, Math.min(100, me.fuel / st.max_fuel * 100))}%`;
    $('fuel-bar').classList.toggle('low', me.fuel < st.max_fuel * 0.25);
    const cps = me.laps_done >= st.laps ? st.checkpoints : me.checkpoint;
    $('cp-v').textContent = `${cps}/${st.checkpoints}`;
    $('cps').innerHTML = Array.from({ length: st.checkpoints }, (_, i) => `<div class="${i < cps ? 'on' : ''}"></div>`).join('');
    $('best').textContent = me.best_lap != null ? fmtTime(me.best_lap) : '-';
    $('nitro-n').textContent = me.nitro;
    $('nitro').disabled = me.nitro <= 0 || me.nitro_active || me.finished || me.dnf;
    $('nitro').classList.toggle('active', !!me.nitro_active);
    $('sprint').disabled = !me.sprint_ready || me.finished || me.dnf;
    $('refuel').classList.toggle('hot', me.fuel < st.max_fuel * 0.25);

    const audio = race.audio;
    audio.engine(me.speed, me.nitro_active, !me.finished && !me.dnf && !race.paused);
    // Moments worth a sound / banner
    if (prevMe) {
      if (me.checkpoint !== prevMe.checkpoint && me.checkpoint > 0) { audio.checkpoint(); banner(`CHECKPOINT ${me.checkpoint}/${st.checkpoints}`, 'cyan'); }
      if (me.laps_done > prevMe.laps_done && !me.finished) { audio.good(); banner(`LAP ${me.lap} / ${st.laps}`, 'gold'); }
      if (me.nitro_active && !prevMe.nitro_active) { audio.nitro(); banner('NITRO!', 'gold'); }
      if (me.refuelling && !prevMe.refuelling) { audio.refuel(); banner('PIT STOP · REFUELLING', 'green'); }
      if (me.dnf && !prevMe.dnf) { audio.dnf(); banner('OUT OF THE RACE', 'red'); }
    }
    const seen = new Set((prev ? prev.events : []).map(e => e.text));
    for (const ev of st.events) {
      if (!seen.has(ev.text)) { toast(ev.text, ev.kind); if (prev) (ev.kind === 'red' ? audio.alert() : ev.kind === 'green' ? audio.good() : null); }
    }
    race.prev = st;

    if (st.finished && st.results && !race.resultsShown) {
      race.resultsShown = true;
      clearInterval(race.timer);
      audio.engine(0, false, false);
      audio.stopMusic();
      const mine = st.results.find(r => r.racer_id === 1);
      audio.finish(mine && mine.position === 1);
      const podium = st.results.slice(0, 3);
      const order = [podium[1], podium[0], podium[2]].filter(Boolean);
      const res = $('results');
      res.classList.remove('hidden');
      res.innerHTML = `<div class="results-card big"><div class="hud-label c-gold">RACE COMPLETE · ${esc(st.track_name)}</div>
        <div class="podium">${order.map(r => `<div class="pod p${r.position}"><div class="pod-car" style="background:${(window.RaceGame.TEAM[r.racer_id] || {}).body}"></div><div class="pod-name">${esc(r.racer)}</div><div class="pod-block"><span>${r.position}</span></div></div>`).join('')}</div>
        ${st.results.map(r => `<div class="res-row ${r.racer_id === 1 ? 'me' : ''}"><span class="n">${r.position}</span><span class="nm">${esc(r.racer)}</span><span class="mono">${r.dnf ? 'DNF' : fmtTime(r.time)}</span><span class="mono">${r.best_lap != null ? 'best ' + fmtTime(r.best_lap) : ''}</span><span class="mono c-gold">+${r.points}</span></div>`).join('')}
        <div class="actions-row"><button class="btn-gold" id="again">${st.mode === 'championship' ? 'Standings / Next round' : 'Race again'}</button><a class="btn-ghost" href="#/explorer">Plan another route</a><a class="btn-ghost" href="#/dashboard">Championship</a></div></div>`;
      app.querySelector('#again').addEventListener('click', newRace);
    }
  }

  async function control(action) {
    try { updateRace(await api(`/api/race/${store.raceId}/control`, { action })); } catch (e) { /* ignore */ }
  }
  async function newRace() {
    store.raceId = null;
    store.selectedRoute = null;
    location.hash = store.raceMode === 'championship' ? '#/dashboard' : '#/explorer';
  }

  function racingMount() {
    const root = app.querySelector('#race-game');
    if (!root) return;
    race.audio = race.audio || new window.RaceGame.GameAudio();
    race.game = new window.RaceGame.RaceGame(root, race.track, race.audio);
    race.prev = null; race.resultsShown = false; race.paused = false; race.started = false; race.counting = false;
    race.game.update(race.initial);
    updateRace(race.initial);
    const $ = id => app.querySelector('#' + id);
    $('mute').textContent = `Sound: ${race.audio.muted ? 'Off' : 'On'}`;

    let busy = false, disposed = false, lastPoll = performance.now();
    const countdownTimers = [];
    const tick = async () => {
      if (!race.started || race.paused || busy) return;
      busy = true;
      try {
        const now = performance.now();
        const advance = Math.min(2, (now - lastPoll) / 1000 * race.speed);
        lastPoll = now;
        const st = await api(`/api/race/${store.raceId}?advance=${advance.toFixed(3)}`);
        if (!disposed) updateRace(st);
      } catch (e) { if (!disposed) toast('Race update failed: ' + e.message + '. Retrying…', 'red'); }
      busy = false;
    };

    const begin = () => {
      if (race.started || race.counting) return;
      race.counting = true;
      race.audio.init();
      $('go').disabled = true;
      const lights = [...app.querySelectorAll('#lights span')];
      lights.forEach((l, i) => countdownTimers.push(setTimeout(() => { if (!disposed) { l.classList.add('on'); race.audio.countdownBeep(false); } }, 500 + i * 600)));
      countdownTimers.push(setTimeout(() => {
        if (disposed) return;
        lights.forEach(l => l.classList.remove('on'));
        race.audio.countdownBeep(true);
        $('start-overlay').classList.add('hidden');
        banner('GO!', 'green');
        race.started = true; race.counting = false;
        race.audio.startMusic();
        lastPoll = performance.now();
        race.timer = setInterval(tick, 100);
      }, 500 + 5 * 600 + 400));
    };
    $('go').addEventListener('click', begin);

    const togglePause = () => {
      if (!race.started) return;
      race.paused = !race.paused;
      lastPoll = performance.now();
      $('pause').textContent = race.paused ? 'Resume' : 'Pause';
      if (race.paused) { race.audio.stopMusic(); race.audio.engine(0, false, false); banner('PAUSED'); } else race.audio.startMusic();
    };
    const toggleMute = () => { race.audio.setMuted(!race.audio.muted); $('mute').textContent = `Sound: ${race.audio.muted ? 'Off' : 'On'}`; };
    const toggleCam = () => { $('cam').textContent = `Camera: ${race.game.toggleCamera() === 'follow' ? 'Follow' : 'Full track'}`; };
    $('pause').addEventListener('click', togglePause);
    $('mute').addEventListener('click', toggleMute);
    $('cam').addEventListener('click', toggleCam);
    $('speedx').addEventListener('click', e => { race.speed = race.speed >= 4 ? 1 : race.speed * 2; e.target.textContent = `Sim ×${race.speed}`; });
    $('nitro').addEventListener('click', () => control('nitro'));
    $('sprint').addEventListener('click', () => control('sprint'));
    $('refuel').addEventListener('click', () => control('refuel'));
    $('end-race').addEventListener('click', () => {
      if (window.confirm('End this race? Unfinished racers will be classified DNF.')) control('end');
    });

    const onKey = e => {
      if (e.target.closest && e.target.closest('input, select, textarea')) return;
      const k = e.key.toLowerCase();
      if (!race.started && (k === 'enter' || k === ' ')) { e.preventDefault(); begin(); return; }
      if (k === 'n') control('nitro');
      else if (k === 's' || k === 'shift') control('sprint');
      else if (k === 'r') control('refuel');
      else if (k === 'p') togglePause();
      else if (k === 'm') toggleMute();
      else if (k === 'c') toggleCam();
    };
    window.addEventListener('keydown', onKey);
    cleanup.push(() => {
      disposed = true;
      countdownTimers.forEach(clearTimeout);
      race.counting = false;
      clearInterval(race.timer);
      window.removeEventListener('keydown', onKey);
      race.audio.shutdown();
      if (race.game) race.game.destroy();
      race.game = null;
    });
  }

  /* =========================================================
     4. ALGORITHM LAB
     ========================================================= */
  const ALGOS = [
    { cat: 'PATHFINDING', items: [['dijkstra', "Dijkstra's", 'Shortest weighted path'], ['bfs', 'BFS', 'Fewest roads'], ['dfs', 'DFS', 'Cycles & dead ends'], ['astar', 'A* Search', 'Heuristic shortest path']] },
    { cat: 'OPTIMIZATION', items: [['dp', 'DP (Knapsack)', 'Optimal pickups'], ['greedy', 'Greedy', 'Benefit / cost'], ['backtracking', 'Backtracking', 'Service placement']] },
    { cat: 'MST', items: [['prim', "Prim's", 'Grow one tree'], ['kruskal', "Kruskal's", 'Union-find']] },
    { cat: 'SORTING', items: [['merge', 'Merge Sort', 'Stable ranking'], ['quick', 'Quick Sort', 'Seeded random pivot'], ['heap', 'Heap Sort', 'In-place heap']] },
    { cat: 'EVENTS', items: [['eventheap', 'Event Min-Heap', 'Race event queue']] },
  ];
  const lab = { algo: 'dijkstra', step: 0, playing: false, speed: 50, data: null, target: '' };

  async function labScreen() {
    await tracks();
    const track = currentTrack();
    const q = new URLSearchParams({ algorithm: lab.algo, track: track.id, target: lab.target, preset: store.preset });
    lab.data = await api(`/api/lab?${q}`);
    if (lab.step > lab.data.total_steps) lab.step = lab.data.total_steps;
    const d = lab.data;
    const graphAlgo = d.view === 'graph';
    return `
<div class="screen">
  <nav class="algo-list" aria-label="Algorithms">
    <div class="head"><a class="back" href="#/">&larr; Back</a><span class="page-title">Algorithm Lab</span></div>
    ${ALGOS.map(g => `<div class="cat label">${g.cat}</div>${g.items.map(([id, name, sub]) => `
      <button class="algo${id === lab.algo ? ' active' : ''}" data-algo="${id}" aria-pressed="${id === lab.algo}"><div class="t">${name}</div>${id === lab.algo ? `<div class="d">${sub}</div>` : ''}</button>`).join('')}`).join('')}
  </nav>
  <section class="lab-center">
    <div class="lab-top">
      <div><div class="t">${esc(d.title)}</div><div class="d">${esc(d.complexity)} · real trace from the game's implementation</div></div>
      <div class="controls">
        ${graphAlgo ? `${trackSelect('lab-track', track.id)}
          ${['dijkstra', 'astar', 'bfs', 'dfs'].includes(lab.algo) ? `<label class="select-wrap"><span class="sr-only">Target</span><select id="lab-target" class="select small">
            ${track.vertices.filter(v => v.order || v.type === 'Finish').map(v => `<option value="${v.id}" ${v.id === d.target ? 'selected' : ''}>to ${vLabel(track, v.id)}</option>`).join('')}</select>${ICON.caret}</label>` : ''}` : ''}
        <div class="playback" role="group" aria-label="Playback">
          <button class="pb" data-pb="first" aria-label="First step">&#9664;&#9664;</button>
          <button class="pb" data-pb="prev" aria-label="Step back">&#9664;</button>
          <button class="pb play" data-pb="play" aria-label="${lab.playing ? 'Pause' : 'Play'}">${lab.playing
            ? '<svg width="16" height="16" viewBox="0 0 14 14" fill="#05060A" aria-hidden="true"><rect x="2" y="1" width="3.5" height="12"/><rect x="8.5" y="1" width="3.5" height="12"/></svg>'
            : '<svg width="16" height="16" viewBox="0 0 14 14" fill="#05060A" aria-hidden="true"><polygon points="3,1 12,7 3,13"/></svg>'}</button>
          <button class="pb" data-pb="next" aria-label="Step forward">&#9654;</button>
          <button class="pb" data-pb="last" aria-label="Last step">&#9654;&#9654;</button>
        </div>
        <div class="step">Step <b id="step-n">${lab.step}</b>/${d.total_steps}</div>
        <label class="speed-ctl">Speed <input type="range" min="0" max="100" value="${lab.speed}" id="speed" aria-label="Playback speed"></label>
        <button class="btn-ghost small" id="lab-export">Export</button>
      </div>
    </div>
    <div class="lab-graph" id="lab-view"></div>
  </section>
  <aside class="ds" aria-label="Data structures" id="lab-side">
    ${d.pseudocode ? `<section class="pseudo-section"><div class="label c-gold">PSEUDOCODE</div><pre class="pseudocode">${esc(d.pseudocode)}</pre></section>` : ''}
  </aside>
</div>`;
  }

  function labState() {
    const d = lab.data;
    return lab.step > 0 ? d.steps[lab.step - 1] : null;
  }

  function drawLab() {
    const d = lab.data;
    const s = labState();
    const done = lab.step >= d.total_steps;
    const view = app.querySelector('#lab-view');
    const side = app.querySelector('#lab-side');
    if (!view) return;
    const stepEl = app.querySelector('#step-n');
    if (stepEl) stepEl.textContent = lab.step;
    const op = `<div class="op"><div class="label">${done ? 'RESULT' : 'CURRENT OPERATION'}</div><div class="txt">${esc(s ? s.text : 'Press play or step forward to start the trace.')}</div></div>`;
    const track = currentTrack();
    const counters = (s && s.counters) || {};
    let center = '';
    let panels = '';
    if (d.view === 'graph') {
      const isWeighted = lab.algo === 'dijkstra' || lab.algo === 'astar';
      const finalEdges = done && Array.isArray(d.result.edges) ? d.result.edges : [];
      const finalPath = done && Array.isArray(d.result.path) ? d.result.path : null;
      let route = finalEdges;
      if (done && !finalEdges.length && finalPath) {
        route = track.edges.filter(e => finalPath.some((v, i) => i && ((finalPath[i - 1] === e.from && v === e.to) || (finalPath[i - 1] === e.to && v === e.from)))).map(e => e.id);
      }
      center = graphSVG(track, {
        route, visited: s ? s.visited : [lab.data.source], active: s ? s.active : lab.data.source, activeEdge: s && s.edge,
        dist: isWeighted && s ? s.dist : null, mst: s && s.mst, placed: s && s.placed, weights: isWeighted,
      });
      if (isWeighted || lab.algo === 'bfs' || lab.algo === 'dfs') {
        const title = isWeighted ? 'PRIORITY QUEUE (min-heap)' : lab.algo === 'bfs' ? 'QUEUE (FIFO)' : 'STACK (top last)';
        const queue = s ? s.queue : [[lab.data.source, isWeighted ? 0 : null]];
        panels += `<section><div class="label c-gold">${title}</div><div class="pq">${queue.length ? queue.map(([v, dd], i) => `<div class="${i === 0 ? 'top' : ''}"><span>${vLabel(track, v)}</span><span>${dd == null ? '' : dd}</span></div>`).join('') : '<div><span>empty</span><span></span></div>'}</div></section>
          <section><div class="label c-cyan">VISITED (${(s ? s.visited : []).length})</div><div class="chips">${(s ? s.visited : []).map(v => `<span class="chip">${vLabel(track, v)}</span>`).join('')}</div></section>`;
        if (isWeighted && s) {
          const entries = Object.entries(s.dist).sort((a, b) => a[1] - b[1]).slice(0, 16);
          panels += `<section><div class="label">DISTANCE TABLE</div><div class="dist">${entries.map(([v, dd]) => `<div class="${s.visited.includes(Number(v)) ? 'v' : ''}"><span>${vLabel(track, Number(v))}</span><span>${dd}</span></div>`).join('')}</div></section>`;
        }
        panels += `<section><div class="label">COUNTERS</div><div class="counters">
          <div><div class="n c-gold glow-gold">${counters.relaxed_edges ?? counters.examined_edges ?? 0}</div><div class="k">${isWeighted ? 'Relaxed' : 'Edges'}</div></div>
          <div><div class="n c-cyan glow-cyan">${counters.heap_operations ?? counters.visited_vertices ?? 0}</div><div class="k">${isWeighted ? 'Heap Ops' : 'Visited'}</div></div>
          <div><div class="n c-green glow-green">${(s ? s.visited.length : 0)}<small>/${track.stats.vertices}</small></div><div class="k">Explored</div></div></div></section>`;
      } else if (lab.algo === 'prim' || lab.algo === 'kruskal') {
        panels += `<section><div class="label c-cyan">TREE EDGES</div><div class="big-num c-cyan glow-cyan">${s ? s.mst.length : 0}<small>/${track.stats.vertices - 1}</small></div></section>`;
      } else {
        panels += `<section><div class="label c-gold">PLACED SERVICES</div><div class="chips">${(s ? s.placed : []).map(v => `<span class="chip gold">${vLabel(track, v)}</span>`).join('') || '<span class="muted">none yet</span>'}</div></section>
          <section><div class="label">SEARCH</div><div class="counters"><div><div class="n c-gold">${counters.states ?? 0}</div><div class="k">States</div></div><div><div class="n c-red">${counters.pruned_states ?? 0}</div><div class="k">Pruned</div></div><div><div class="n c-green">${(s ? s.placed : []).length}<small>/3</small></div><div class="k">Placed</div></div></div></section>`;
      }
    } else if (d.view === 'table') {
      if (lab.algo === 'dp') {
        const table = s ? s.table : [Array(d.budget + 1).fill(0)];
        center = `<div class="dp-wrap"><div class="label">dp[item][budget] · budget ${d.budget}</div><table class="dp"><thead><tr><th></th>${Array.from({ length: d.budget + 1 }, (_, b) => `<th>${b}</th>`).join('')}</tr></thead><tbody>
          ${table.map((row, i) => `<tr class="${s && i === s.row ? 'cur' : ''}"><th>${i === 0 ? '∅' : d.items[i - 1].name}</th>${row.map((v, b) => `<td class="${b === d.budget && i === table.length - 1 ? 'hl' : ''}">${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
      } else {
        center = `<div class="dp-wrap"><div class="label">items sorted by benefit / cost · budget ${d.budget}</div>${d.items.slice().sort((a, b) => b.benefit / b.cost - a.benefit / a.cost || a.id - b.id).map(it => {
          const taken = s && s.selected.includes(it.name);
          return `<div class="item-row ${taken ? 'take' : ''}"><span class="nm">${it.name}</span><span>cost ${it.cost}</span><span>benefit ${it.benefit}</span><span>ratio ${(it.benefit / it.cost).toFixed(2)}</span><span>${taken ? 'TAKEN' : ''}</span></div>`;
        }).join('')}</div>`;
      }
      panels += `<section><div class="label">DP vs GREEDY (spec example)</div><div class="counters two"><div><div class="n c-cyan glow-cyan">${d.result.dp_value}</div><div class="k">DP ${d.result.dp_selected.join('+')}</div></div><div><div class="n c-red glow-red">${d.result.greedy_value}</div><div class="k">Greedy ${d.result.greedy_selected.join('+')}</div></div></div></section>`;
    } else if (d.view === 'list') {
      const order = (s && s.order) || d.records.map(r => r.name);
      const byName = Object.fromEntries(d.records.map(r => [r.name, r]));
      const max = Math.max(...d.records.map(r => r.points), 1);
      center = `<div class="dp-wrap"><div class="label">current order (championship comparator)</div>${order.map((n, i) => `<div class="bar-row"><span class="pos-n">${i + 1}</span><span class="nm">${esc(n)}</span><div class="bar"><div style="width:${(byName[n] ? byName[n].points : 0) / max * 100}%"></div></div><span class="mono">${byName[n] ? byName[n].points : ''} pts</span></div>`).join('')}</div>`;
      panels += `<section><div class="label">COMPARISONS</div><div class="big-num c-gold glow-gold">${counters.comparisons ?? 0}</div></section><section><div class="label">FINAL RANKING</div><div class="chips">${d.result.order.map((n, i) => `<span class="chip">${i + 1}. ${esc(n)}</span>`).join('')}</div></section>`;
    } else {
      const heap = s ? s.heap : [];
      center = `<div class="dp-wrap"><div class="label">heap array (event ids, root first)</div><div class="heap-row">${heap.map((id, i) => `<div class="hnode ${i === 0 ? 'root' : ''}">E${id}</div>`).join('') || '<span class="muted">empty</span>'}</div></div>`;
      panels += `<section><div class="label">HEAP OPERATIONS</div><div class="big-num c-cyan glow-cyan">${counters.heap_operations ?? 0}</div></section>`;
    }
    view.innerHTML = `<div class="atmos" style="width:400px;height:400px;background:radial-gradient(circle, rgba(0,229,255,0.04) 0%, transparent 70%);"></div>${center}${op}`;
    const pseudoHtml = d.pseudocode ? `<section class="pseudo-section"><div class="label c-gold">PSEUDOCODE</div><pre class="pseudocode">${esc(d.pseudocode)}</pre></section>` : '';
    side.innerHTML = `<section><div class="label">ABOUT</div><div class="about">${esc(d.about)}</div></section>${pseudoHtml}${panels}
      ${done ? `<section><div class="label c-green">RESULT</div><pre class="result">${esc(JSON.stringify(d.result, null, 1))}</pre></section>` : ''}`;
  }

  function labMount() {
    drawLab();
    let timer = null;
    const stop = () => { if (timer) { clearInterval(timer); timer = null; } };
    const setStep = n => { lab.step = Math.max(0, Math.min(lab.data.total_steps, n)); drawLab(); };
    const start = () => {
      stop();
      timer = setInterval(() => {
        if (lab.step >= lab.data.total_steps) { lab.playing = false; stop(); render(); return; }
        setStep(lab.step + 1);
      }, 1100 - lab.speed * 10);
    };
    cleanup.push(stop);
    if (lab.playing) start();
    app.querySelectorAll('.algo').forEach(b => b.addEventListener('click', () => { lab.algo = b.dataset.algo; lab.step = 0; lab.playing = false; lab.target = ''; render(); }));
    const t = app.querySelector('#lab-track');
    if (t) t.addEventListener('change', e => { store.trackId = e.target.value; lab.step = 0; lab.target = ''; render(); });
    const tg = app.querySelector('#lab-target');
    if (tg) tg.addEventListener('change', e => { lab.target = e.target.value; lab.step = 0; render(); });
    app.querySelectorAll('.pb').forEach(b => b.addEventListener('click', () => {
      const act = b.dataset.pb;
      if (act === 'first') setStep(0);
      else if (act === 'prev') setStep(lab.step - 1);
      else if (act === 'next') setStep(lab.step + 1);
      else if (act === 'last') setStep(lab.data.total_steps);
      else { if (!lab.playing && lab.step >= lab.data.total_steps) lab.step = 0; lab.playing = !lab.playing; render(); }
    }));
    app.querySelector('#speed').addEventListener('input', e => { lab.speed = Number(e.target.value); if (lab.playing) start(); });
    const exportBtn = app.querySelector('#lab-export');
    if (exportBtn) exportBtn.addEventListener('click', () => {
      const d = lab.data;
      const blob = new Blob([JSON.stringify({ algorithm: d.algorithm, track: d.track, title: d.title, complexity: d.complexity, pseudocode: d.pseudocode, result: d.result, steps: d.steps, total_steps: d.total_steps }, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `lab_${d.algorithm}_${d.track}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
    });
  }

  /* =========================================================
     5. CHAMPIONSHIP DASHBOARD
     ========================================================= */
  const dash = { sort: 'merge', k: 3 };

  async function dashboard() {
    const c = await api(`/api/championship?sort=${dash.sort}&k=${dash.k}`);
    const lead = c.standings[0];
    const badge = p => `<span class="pb-badge ${p === 1 ? 'p1' : p === 2 ? 'p2' : ''}">${p ? 'P' + p : '-'}</span>`;
    const rounds = c.rounds.length;
    const latest = c.latest_race || { round: 'No races played', track_name: '', results: [] };
    store.season = c;
    const cols = `52px 150px repeat(${rounds}, 1fr) 96px`;
    return `
<div class="screen">
  <section class="dash-main">
    <header class="topbar">
      <div class="tb-left" style="gap:14px;"><a class="back" href="#/">&larr; Back</a><div class="vsep"></div><span class="page-title">Championship Dashboard</span></div>
      <div class="tb-right">
        <div class="presets" role="radiogroup" aria-label="Ranking algorithm">${['merge', 'quick', 'heap'].map(m => `<button class="preset${m === dash.sort ? ' active' : ''}" data-sort="${m}">${m[0].toUpperCase() + m.slice(1)} Sort</button>`).join('')}</div>
      </div>
    </header>
    <div class="banner">
      <div class="atmos" style="top:-40px;right:-40px;width:200px;height:200px;background:radial-gradient(circle, rgba(245,197,24,0.08) 0%, transparent 70%);"></div>
      <div><div class="label">CHAMPIONSHIP LEADER</div><div class="who">${esc(lead.name)}</div></div>
      <div class="stats">
        <div><div class="n c-gold" style="text-shadow:0 0 16px var(--glow-gold);">${lead.points}</div><div class="label">POINTS</div></div>
        <div><div class="n">${lead.wins}</div><div class="label">WINS</div></div>
        <div><div class="n">${lead.podiums}</div><div class="label">PODIUMS</div></div>
      </div>
    </div>
    <div class="season-actions">
      <span role="status">${c.status === 'NOT_STARTED' ? 'Championship not started' : c.status === 'COMPLETED' ? 'Championship complete' : `${c.completed_rounds}/${rounds} rounds completed`}</span>
      <button class="btn-gold" id="season-next">${c.active_race ? 'Resume race' : c.status === 'NOT_STARTED' ? 'Start Championship' : c.status === 'COMPLETED' ? 'New Championship' : 'Plan next round'}</button>
    </div>
    <div class="standings">
      <div class="row-between"><div class="label" style="letter-spacing:2px;">FULL STANDINGS · ${rounds} ROUNDS</div>
        <div class="sort-meta">${c.sort_check.all_agree ? '<span class="c-green">✓ merge, quick and heap sort agree</span>' : '<span class="c-red">✗ sorts disagree</span>'} · ${c.timings[dash.sort].comparisons} comparisons · ${c.timings[dash.sort].ms} ms</div></div>
      <div class="srow head" role="row" style="grid-template-columns:${cols};"><span>POS</span><span>DRIVER</span>${c.rounds.map((_, i) => `<span class="c" title="${esc(c.rounds[i])}">R${i + 1}</span>`).join('')}<span class="r">PTS</span></div>
      ${c.standings.map((r, i) => `<div class="srow${i === 0 ? ' lead' : ''}" role="row" style="grid-template-columns:${cols};"><span class="p">${r.position}</span><span class="drv">${esc(r.name)}</span>${r.races.map(p => `<div class="c">${badge(p)}</div>`).join('')}<span class="pts">${r.points}</span></div>`).join('')}
      <div class="points-sys"><span class="label">POINTS</span><div class="list">${c.points_table.map((v, i) => i === 0 ? `<span><span class="c-gold">P1:</span> ${v}</span>` : i === 1 ? `<span><span class="c-cyan">P2:</span> ${v}</span>` : `<span>P${i + 1}: ${v}</span>`).join('')}</div></div>
      <div class="points-sys topk"><span class="label">TOP-K (size-k heap)</span>
        <div class="presets">${[1, 2, 3, 4].map(k => `<button class="preset${k === dash.k ? ' active' : ''}" data-k="${k}">k=${k}</button>`).join('')}</div>
        <div class="list">${c.top_k.names.map((n, i) => `<span>${i + 1}. ${esc(n)}</span>`).join('')}</div>
        <span class="${c.sort_check.top_k_matches_sort ? 'c-green' : 'c-red'} mono">${c.sort_check.top_k_matches_sort ? '= first k of full sort' : '≠ full sort'}</span></div>
    </div>
  </section>
  <aside class="dash-side">
    <section><div class="label" style="letter-spacing:2px;">LATEST RACE &mdash; ${esc(latest.round)} · ${esc(latest.track_name)}</div>
      <div class="latest">${latest.results.map(r => `<div class="${r.position === 1 ? 'win' : ''}"><span class="n">${r.position}</span><span class="nm">${esc(r.racer)}</span><span class="t">${r.dnf ? 'DNF' : r.position === 1 ? fmtTime(r.time) : `+${r.gap}s`}</span><span class="g ${r.position === 2 ? 'c-cyan' : ''}">+${r.points}</span></div>`).join('')}</div></section>
    <section><div class="label" style="letter-spacing:2px;">CHAMPIONSHIP RECORDS</div>
      <div class="records">
        <div><div class="n c-gold" style="text-shadow:0 0 12px rgba(245,197,24,0.25);">${c.records.fastest_lap != null ? fmtTime(c.records.fastest_lap) : '-'}</div><div class="k">Fastest Lap · ${esc(c.records.fastest_lap_by || '')}</div></div>
        <div><div class="n c-cyan" style="text-shadow:0 0 12px rgba(0,229,255,0.25);">${c.records.most_wins}</div><div class="k">Most Wins · ${esc(c.records.most_wins_by)}</div></div>
        <div><div class="n c-green" style="text-shadow:0 0 12px rgba(45,212,160,0.25);">${c.records.total_points}</div><div class="k">Total Points</div></div>
        <div><div class="n c-red" style="text-shadow:0 0 12px rgba(255,61,87,0.25);">${c.records.events_fired}</div><div class="k">Events Fired</div></div>
      </div></section>
    <section><div class="label" style="letter-spacing:2px;">TIE-BREAKING PRIORITY</div>
      <div class="ties"><span class="g">1. Most Wins</span><span class="c">2. Lowest Position Sum</span><span class="n2">3. Best Fastest Lap</span><span class="r">4. Lower Racer ID</span></div></section>
  </aside>
</div>`;
  }
  function dashboardMount() {
    app.querySelector('#season-next').addEventListener('click', async () => {
      try {
        let season = store.season;
        if (season.active_race) {
          store.raceId = season.active_race;
          location.hash = '#/race'; return;
        }
        if (season.status === 'COMPLETED' && !window.confirm('Start a new championship and clear the completed standings?')) return;
        if (season.status !== 'ACTIVE') season = await api('/api/championship', { action: season.status === 'COMPLETED' ? 'reset' : 'start' });
        await tracks();
        store.raceMode = 'championship'; store.trackId = season.next_track;
        store.blocked = []; store.selectedRoute = null; store.raceId = null; store.explorerMode = 'race';
        location.hash = '#/explorer';
      } catch (err) { alert(err.message); }
    });
    app.querySelectorAll('[data-sort]').forEach(b => b.addEventListener('click', () => { dash.sort = b.dataset.sort; render(); }));
    app.querySelectorAll('[data-k]').forEach(b => b.addEventListener('click', () => { dash.k = Number(b.dataset.k); render(); }));
  }

  /* =========================================================
     Router
     ========================================================= */
  const ROUTES = {
    '/': { view: mainMenu, mount: mainMenuMount, title: 'Main Menu' },
    '/explorer': { view: explorer, mount: explorerMount, title: 'Track Explorer' },
    '/race': { view: racing, mount: racingMount, title: 'Racing' },
    '/lab': { view: labScreen, mount: labMount, title: 'Algorithm Lab' },
    '/dashboard': { view: dashboard, mount: dashboardMount, title: 'Championship Dashboard' },
  };
  const currentPath = () => { const p = (location.hash || '#/').slice(1) || '/'; return ROUTES[p] ? p : '/'; };

  let renderToken = 0;
  async function render() {
    cleanup.forEach(fn => fn());
    cleanup = [];
    const token = ++renderToken;
    const route = ROUTES[currentPath()];
    document.title = `${route.title} - Smart Racing Championship`;
    let html;
    try {
      html = await route.view();
    } catch (err) {
      if (token === renderToken) app.innerHTML = offline(err);
      return;
    }
    if (token !== renderToken) return; // a newer navigation won
    app.innerHTML = html;
    if (route.mount) route.mount();
  }

  window.addEventListener('hashchange', () => { window.scrollTo(0, 0); render(); });
  render();
})();
