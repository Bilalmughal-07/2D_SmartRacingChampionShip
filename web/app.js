/* Smart Racing Championship — web frontend prototype.
   Five screens rendered from the "Pit Wall Lux" artboards with hash routing.
   All data is static mock data matching the design values. */
(function () {
  'use strict';

  const app = document.getElementById('app');
  let cleanup = []; // timers etc. registered by the current screen

  const ICON = {
    back: '<svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M10 3L5 8l5 5"/></svg>',
    chevron: '<svg width="22" height="22" viewBox="0 0 20 20" fill="none" stroke="#939CB3" stroke-width="1.5" aria-hidden="true"><path d="M7 5l6 5-6 5"/></svg>',
    bolt: (fill, op) => `<svg width="22" height="22" viewBox="0 0 18 18" fill="${fill}" ${op ? `opacity="${op}"` : ''} aria-hidden="true"><path d="M10 2l-3 7h4l-3 7 7-9h-5l3-5z"/></svg>`,
  };

  /* SVG glow filter (feGaussianBlur + feMerge), reused by graph views. */
  const glow = (id, sd, extent = 50) =>
    `<filter id="${id}" x="-${extent}%" y="-${extent}%" width="${100 + 2 * extent}%" height="${100 + 2 * extent}%">
       <feGaussianBlur in="SourceGraphic" stdDeviation="${sd}" result="blur"/>
       <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
     </filter>`;

  const MONO = 'Space Mono, monospace';

  /* =========================================================
     1. MAIN MENU
     ========================================================= */
  function mainMenu() {
    const cards = [
      { href: '#/explorer', title: 'Championship', desc: 'Race 4 circuits. Earn points. Win the title.', accent: '#F5C518', bg: 'rgba(245,197,24,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M10 2l2.5 5 5.5 1-4 4 1 5.5L10 14.5 4.5 17.5l1-5.5-4-4 5.5-1z" fill="#F5C518"/></svg>' },
      { href: '#/race', title: 'Quick Race', desc: 'Pick a track. Choose a strategy. Go.', accent: '#00E5FF', bg: 'rgba(0,229,255,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 16l4-6 4 3 4-9" stroke="#00E5FF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>' },
      { href: '#/lab', title: 'Algorithm Lab', desc: 'Step through 12 algorithms. See every move.', accent: '#2DD4A0', bg: 'rgba(45,212,160,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><rect x="3" y="3" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/><rect x="11" y="3" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/><rect x="3" y="11" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/><rect x="11" y="11" width="6" height="6" stroke="#2DD4A0" stroke-width="1.5"/></svg>' },
      { href: '#/dashboard', title: 'Dashboard', desc: 'Standings, records, and race-by-race stats.', accent: '#FF3D57', bg: 'rgba(255,61,87,0.1)',
        icon: '<svg width="24" height="24" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 14h3V6H3v8zm5 2h3V4H8v12zm5-6h3v-6h-3v6z" fill="#FF3D57"/></svg>' },
    ];
    const stats = [
      ['3', 'CIRCUITS', 'c-gold glow-gold'],
      ['12', 'ALGORITHMS', 'c-cyan glow-cyan'],
      ['4', 'RACERS', 'c-green glow-green'],
      ['6', 'EVENT TYPES', 'c-red glow-red'],
    ];
    return `
<div class="screen menu">
  <div class="atmos" style="top:-200px;right:-100px;width:600px;height:600px;background:radial-gradient(circle, rgba(245,197,24,0.06) 0%, transparent 70%);"></div>
  <div class="atmos" style="bottom:-200px;left:-100px;width:500px;height:500px;background:radial-gradient(circle, rgba(0,229,255,0.04) 0%, transparent 70%);"></div>

  <svg viewBox="0 0 400 400" style="position:absolute;right:60px;top:50%;transform:translateY(-50%) rotate(45deg);width:520px;height:520px;opacity:0.03;pointer-events:none;" aria-hidden="true">
    <rect x="20" y="20" width="360" height="360" fill="none" stroke="#F5C518" stroke-width="2"/>
    <rect x="60" y="60" width="280" height="280" fill="none" stroke="#F5C518" stroke-width="1"/>
    <rect x="100" y="100" width="200" height="200" fill="none" stroke="#F5C518" stroke-width="0.5"/>
  </svg>
  <svg viewBox="0 0 500 500" style="position:absolute;right:100px;top:120px;width:400px;height:400px;opacity:0.05;pointer-events:none;" aria-hidden="true">
    <g stroke="#00E5FF" stroke-width="1.5">
      <line x1="250" y1="40" x2="420" y2="120"/><line x1="420" y1="120" x2="460" y2="280"/>
      <line x1="460" y1="280" x2="380" y2="420"/><line x1="380" y1="420" x2="200" y2="460"/>
      <line x1="200" y1="460" x2="80" y2="380"/><line x1="80" y1="380" x2="40" y2="220"/>
      <line x1="40" y1="220" x2="100" y2="100"/><line x1="100" y1="100" x2="250" y2="40"/>
    </g>
    <line x1="250" y1="40" x2="300" y2="250" stroke="#00E5FF" stroke-width="1" stroke-dasharray="6 4"/>
    <line x1="420" y1="120" x2="300" y2="250" stroke="#00E5FF" stroke-width="1" stroke-dasharray="6 4"/>
    <g fill="#00E5FF">
      <circle cx="250" cy="40" r="6"/><circle cx="420" cy="120" r="5"/><circle cx="460" cy="280" r="5"/>
      <circle cx="380" cy="420" r="5"/><circle cx="200" cy="460" r="5"/><circle cx="80" cy="380" r="5"/>
      <circle cx="40" cy="220" r="5"/><circle cx="100" cy="100" r="5"/>
    </g>
    <circle cx="300" cy="250" r="4" fill="#F5C518"/>
  </svg>

  <header class="topbar">
    <div class="logo">
      <div class="logo-mark" aria-hidden="true"></div>
      <div>
        <div class="logo-name">SMART RACING</div>
        <div class="logo-sub">CHAMPIONSHIP v1.0</div>
      </div>
    </div>
    <div class="menu-right">
      <span class="badge-text">DAA &mdash; FAST-NUCES ISB</span>
      <button class="icon-btn" aria-label="Settings">
        <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="#939CB3" stroke-width="1.5" aria-hidden="true"><circle cx="8" cy="8" r="3"/><path d="M8 1v2M8 13v2M1 8h2M13 8h2M3.05 3.05l1.41 1.41M11.54 11.54l1.41 1.41M3.05 12.95l1.41-1.41M11.54 4.46l1.41-1.41"/></svg>
      </button>
    </div>
  </header>

  <section class="hero">
    <div class="stripe"></div>
    <h1>Smart Racing<br><span>Championship</span></h1>
    <p>A graph-based racing game demonstrating 12 algorithms from pathfinding to sorting. Build routes, race opponents, and visualize every step.</p>
  </section>

  <nav class="nav-cards" aria-label="Main navigation">
    ${cards.map(c => `
    <a class="nav-card" href="${c.href}" style="--accent:${c.accent};--accent-bg:${c.bg};">
      <div class="head"><div class="ico">${c.icon}</div>${ICON.chevron}</div>
      <div><h3>${c.title}</h3><p>${c.desc}</p></div>
      <div class="bar"></div>
    </a>`).join('')}
  </nav>

  <div class="stat-strip">
    ${stats.map(([n, k, cls]) => `<div><span class="num ${cls}">${n}</span><span class="label">${k}</span></div>`).join('')}
  </div>
</div>`;
  }

  /* =========================================================
     2. TRACK EXPLORER — Metro Loop, 9 nodes / 13 edges
     ========================================================= */
  function explorer() {
    const ring = [[310, 50, 490, 110], [490, 110, 550, 270], [550, 270, 490, 410], [490, 410, 310, 490],
      [310, 490, 130, 410], [130, 410, 70, 270], [70, 270, 130, 110], [130, 110, 310, 50]];
    const cross = [[490, 110, 310, 270], [130, 110, 310, 270], [310, 270, 490, 410], [310, 270, 130, 410]];
    const optimal = [[310, 50, 130, 110], [130, 110, 310, 270], [310, 270, 490, 410], [490, 410, 310, 490]];
    const line = ([a, b, c, d], attrs) => `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" ${attrs}/>`;
    const cp = (x, y, t) => `<circle cx="${x}" cy="${y}" r="15" fill="#05060A"/><circle cx="${x}" cy="${y}" r="15" fill="rgba(0,229,255,0.15)" stroke="#00E5FF" stroke-width="1.5"/>
      <text x="${x}" y="${y + 4}" text-anchor="middle" fill="#00E5FF" font-family="${MONO}" font-size="11">${t}</text>`;
    const v = (x, y, t) => `<circle cx="${x}" cy="${y}" r="13" fill="#0C0E15" stroke="#939CB3" stroke-width="1.5"/>
      <text x="${x}" y="${y + 4}" text-anchor="middle" fill="#939CB3" font-family="${MONO}" font-size="10">${t}</text>`;
    const arrow = '<svg width="22" height="8" viewBox="0 0 20 8" aria-hidden="true"><line x1="0" y1="4" x2="20" y2="4" stroke="#00E5FF" stroke-width="1.5"/></svg>';

    return `
<div class="screen col explorer">
  <header class="topbar">
    <div class="tb-left">
      <a class="back" href="#/">${ICON.back} Menu</a>
      <div class="vsep"></div>
      <span class="page-title">Track Explorer</span>
    </div>
    <div class="tb-right">
      <button class="select" aria-label="Circuit: Metro Loop">Metro Loop
        <svg width="14" height="14" viewBox="0 0 12 12" fill="none" stroke="#939CB3" stroke-width="1.5" aria-hidden="true"><path d="M3 5l3 3 3-3"/></svg>
      </button>
      <div class="presets" role="radiogroup" aria-label="Strategy preset">
        ${['Balanced', 'Speed', 'Economy', 'Safety'].map((p, i) =>
          `<button class="preset${i === 0 ? ' active' : ''}" role="radio" aria-checked="${i === 0}" data-preset="${p}">${p}</button>`).join('')}
      </div>
    </div>
  </header>

  <div class="main-row">
    <div class="graph-area">
      <div class="atmos" style="width:400px;height:400px;background:radial-gradient(circle, rgba(0,229,255,0.05) 0%, transparent 70%);"></div>
      <svg viewBox="0 0 620 540" role="img" aria-label="Metro Loop circuit graph with 9 nodes and 13 edges">
        <defs>${glow('cyanglow', 4)}${glow('goldglow', 3)}</defs>
        ${ring.map(e => line(e, 'stroke="#565F76" stroke-width="2.5"')).join('')}
        ${line([310, 50, 310, 270], 'stroke="#565F76" stroke-width="2" stroke-dasharray="6 4"')}
        ${cross.map(e => line(e, 'stroke="#565F76" stroke-width="2"')).join('')}
        <g id="optimal">${optimal.map(e => line(e, 'stroke="#00E5FF" stroke-width="3" filter="url(#cyanglow)"')).join('')}</g>
        ${line([70, 270, 130, 410], 'stroke="#FF3D57" stroke-width="2.5" stroke-dasharray="8 6"')}

        <g fill="#00E5FF" font-family="${MONO}" font-size="11" opacity="0.75" text-anchor="middle">
          <text x="200" y="70">15</text><text x="200" y="200">10</text><text x="420" y="350">12</text><text x="420" y="460">8</text>
        </g>

        <rect x="296" y="36" width="28" height="28" fill="#F5C518" transform="rotate(45 310 50)" filter="url(#goldglow)"/>
        <text x="310" y="55" text-anchor="middle" fill="#05060A" font-family="${MONO}" font-size="12" font-weight="700">S</text>

        ${cp(490, 110, 'C1')}${cp(130, 110, 'C2')}${cp(490, 410, 'C3')}

        <circle cx="550" cy="270" r="14" fill="#05060A"/><circle cx="550" cy="270" r="14" fill="rgba(45,212,160,0.15)" stroke="#2DD4A0" stroke-width="1.5"/>
        <text x="550" y="274" text-anchor="middle" fill="#2DD4A0" font-family="${MONO}" font-size="10">FU</text>

        ${v(310, 270, 'V5')}${v(70, 270, 'V6')}${v(130, 410, 'V7')}

        <circle cx="310" cy="490" r="15" fill="#05060A"/><circle cx="310" cy="490" r="15" fill="rgba(245,197,24,0.15)" stroke="#F5C518" stroke-width="1.5"/>
        <text x="310" y="494" text-anchor="middle" fill="#F5C518" font-family="${MONO}" font-size="11">F</text>

        <text x="62" y="352" text-anchor="end" fill="#FF3D57" font-family="${MONO}" font-size="10" font-weight="700" letter-spacing="1">BLOCKED</text>
      </svg>

      <div class="legend">
        <div><span class="lg-diamond"></span>Start/Finish</div>
        <div><span class="lg-dot" style="border-color:#00E5FF;background:rgba(0,229,255,0.15);"></span>Checkpoint</div>
        <div><span class="lg-dot" style="border-color:#2DD4A0;background:rgba(45,212,160,0.15);"></span>Fuel Station</div>
      </div>
      <div class="graph-info">
        <span class="muted">G=(V,E)</span><span style="margin-left:10px;">|V|=9</span><span style="margin-left:8px;">|E|=13</span>
      </div>
    </div>

    <aside class="route-panel" aria-label="Route details">
      <section class="route grow">
        <div class="route-head">
          <div class="tick" style="background:#00E5FF;box-shadow:0 0 8px rgba(0,229,255,0.4);"></div>
          <span class="name">Route A</span>
          <span class="tag cyan">OPTIMAL</span>
        </div>
        <div class="path-chain">
          <span class="c-gold">S</span>${arrow}<span class="c-cyan">C2</span>${arrow}<span>V5</span>${arrow}<span class="c-cyan">C3</span>${arrow}<span class="c-gold">F</span>
        </div>
        <div class="stat-grid">
          <div class="stat-box"><div class="label">DISTANCE</div><div class="v">45<small>km</small></div></div>
          <div class="stat-box"><div class="label">TIME</div><div class="v">38.5<small>s</small></div></div>
          <div class="stat-box"><div class="label">FUEL COST</div><div class="v c-green">23</div></div>
          <div class="stat-box"><div class="label">DIFFICULTY</div><div class="v">3.2<small>/5</small></div></div>
        </div>
        <div class="wcost"><span class="label">WEIGHTED COST</span><span class="v">156.2</span></div>
      </section>

      <section class="route dim" aria-label="Route B, blocked">
        <div class="route-head">
          <div class="tick" style="background:#FF3D57;"></div>
          <span class="name">Route B</span>
          <span class="tag red">BLOCKED</span>
        </div>
        <div class="mono">S &rarr; C1 &rarr; FU &rarr; <span class="c-red" style="text-decoration:line-through;">V6</span> &rarr; &mdash;</div>
      </section>

      <div class="actions">
        <a class="btn-gold" href="#/race">Start Race</a>
        <button class="btn-ghost" id="recalc">Recalculate</button>
      </div>
    </aside>
  </div>
</div>`;
  }

  function explorerMount() {
    app.querySelectorAll('.preset').forEach(btn => btn.addEventListener('click', () => {
      app.querySelectorAll('.preset').forEach(b => {
        const on = b === btn;
        b.classList.toggle('active', on);
        b.setAttribute('aria-checked', String(on));
      });
    }));
    // Recalculate: replay the optimal-route glow so the action has visible feedback.
    const optimal = app.querySelector('#optimal');
    app.querySelector('#recalc').addEventListener('click', () => {
      if (!optimal || typeof optimal.animate !== 'function') return;
      optimal.animate([{ opacity: 0.15 }, { opacity: 1 }], { duration: 500, easing: 'ease-out' });
    });
  }

  /* =========================================================
     3. RACING SCREEN
     ========================================================= */
  function racing() {
    const others = [['2', 'Speedy', '+1.2s'], ['3', 'Eco', '+4.8s'], ['4', 'Safe', '+9.3s']];
    const ring = [[380, 40, 580, 110], [580, 110, 650, 300], [650, 300, 580, 480], [580, 480, 380, 570],
      [380, 570, 180, 480], [110, 300, 180, 110], [180, 110, 380, 40]];
    const car = (x, y, r, n) => `<circle cx="${x}" cy="${y}" r="${r}" fill="#0C0E15" stroke="#939CB3" stroke-width="1.5"/>
      <text x="${x}" y="${y + 4}" text-anchor="middle" fill="#939CB3" font-family="${MONO}" font-size="11">${n}</text>`;

    return `
<div class="screen">
  <aside class="tower" aria-label="Timing tower">
    <div class="race-head">
      <div class="label" style="letter-spacing:2px;margin-bottom:4px;">METRO LOOP</div>
      <div class="lap"><span class="s">LAP</span><span class="big">2</span><span class="s muted">/3</span></div>
    </div>
    <div class="timer" id="race-timer">02:34.5</div>
    <div class="pos me">
      <span class="n">1</span>
      <div class="who"><div class="name">Player</div><div class="sub">CP 7/10</div></div>
      <svg width="16" height="16" viewBox="0 0 14 14" fill="#2DD4A0" aria-label="Gaining"><path d="M7 2l5 10H2z"/></svg>
    </div>
    ${others.map(([n, name, gap]) => `
    <div class="pos"><span class="n">${n}</span><div class="who"><div class="name">${name}</div><div class="sub">${gap}</div></div></div>`).join('')}
    <div class="strategy"><div class="label" style="margin-bottom:6px;">STRATEGY</div><span class="val">Balanced</span></div>
  </aside>

  <section class="track-view" aria-label="Live track view">
    <div class="atmos" style="width:500px;height:500px;background:radial-gradient(circle, rgba(0,229,255,0.03) 0%, transparent 70%);"></div>
    <svg viewBox="0 0 760 620" role="img" aria-label="Live track view showing race positions">
      <defs>${glow('playerglow', 6, 100)}</defs>
      ${ring.map(([a, b, c, d]) => `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="#565F76" stroke-width="6" stroke-linecap="round"/>`).join('')}
      <line x1="180" y1="480" x2="110" y2="300" stroke="#FF3D57" stroke-width="6" stroke-linecap="round" stroke-dasharray="12 8"/>
      <line x1="380" y1="40" x2="380" y2="300" stroke="#565F76" stroke-width="3" stroke-dasharray="8 6"/>
      <line x1="580" y1="110" x2="380" y2="300" stroke="#565F76" stroke-width="3"/>
      <line x1="380" y1="300" x2="580" y2="480" stroke="#565F76" stroke-width="3"/>
      <line x1="380" y1="300" x2="180" y2="480" stroke="#565F76" stroke-width="3"/>

      <text x="106" y="412" text-anchor="middle" fill="#FF3D57" font-family="${MONO}" font-size="11" font-weight="700" letter-spacing="1.5" transform="rotate(-69 106 412)">BLOCKED</text>

      <g fill="#05060A"><circle cx="580" cy="110" r="11"/><circle cx="180" cy="110" r="11"/><circle cx="580" cy="480" r="11"/><circle cx="650" cy="300" r="10"/></g>
      <g fill="rgba(0,229,255,0.1)" stroke="#00E5FF" stroke-width="1.5">
        <circle cx="580" cy="110" r="11"/><circle cx="180" cy="110" r="11"/><circle cx="580" cy="480" r="11"/>
      </g>
      <circle cx="650" cy="300" r="10" fill="rgba(45,212,160,0.1)" stroke="#2DD4A0" stroke-width="1.5"/>
      <text x="670" y="305" fill="#2DD4A0" font-family="${MONO}" font-size="11">FUEL</text>

      <rect x="346" y="274" width="24" height="22" fill="#05060A" stroke="#F5C518" stroke-width="1" stroke-dasharray="3 2"/>
      <text x="358" y="290" text-anchor="middle" fill="#F5C518" font-family="${MONO}" font-size="11" font-weight="700">N</text>

      ${car(540, 150, 14, 2)}${car(440, 260, 13, 3)}${car(560, 440, 13, 4)}

      <rect x="466" y="360" width="24" height="24" fill="#F5C518" transform="rotate(45 478 372)" filter="url(#playerglow)"/>
      <text x="478" y="376" text-anchor="middle" fill="#05060A" font-family="${MONO}" font-size="11" font-weight="700">P</text>

      <rect x="366" y="26" width="28" height="28" fill="#05060A" stroke="#F5C518" stroke-width="1.5" transform="rotate(45 380 40)"/>
      <text x="380" y="44" text-anchor="middle" fill="#F5C518" font-family="${MONO}" font-size="10">S/F</text>
    </svg>

    <div class="events" aria-label="Event feed">
      <div class="event red"><span class="dot"></span>Road blocked: V6&rarr;V7 (oil spill)</div>
      <div class="event green"><span class="dot"></span>Fuel station available at V5</div>
    </div>
  </section>

  <aside class="telemetry" aria-label="Telemetry">
    <div class="tel speed"><div class="v">142</div><div class="label">KM/H</div></div>
    <div class="tel">
      <div class="row-between"><span class="label">FUEL</span><span class="fuel-v">72<small>/100</small></span></div>
      <div class="gauge" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="72" aria-label="Fuel"><div style="width:72%;"></div></div>
      <div class="hint">~3 laps remaining</div>
    </div>
    <div class="tel">
      <div class="label" style="margin-bottom:12px;">NITRO</div>
      <div class="nitro" aria-label="2 of 3 nitro charges">
        <div class="on">${ICON.bolt('#F5C518')}</div><div class="on">${ICON.bolt('#F5C518')}</div><div>${ICON.bolt('#939CB3', 0.3)}</div>
      </div>
    </div>
    <div class="tel">
      <div class="row-between"><span class="label">CHECKPOINTS</span><span class="mono c-cyan" style="font-size:15px;">7/10</span></div>
      <div class="cps" aria-label="7 of 10 checkpoints">${Array.from({ length: 10 }, (_, i) => `<div class="${i < 7 ? 'on' : ''}"></div>`).join('')}</div>
    </div>
    <div class="tel" style="border-bottom:none;">
      <div class="label" style="margin-bottom:8px;">BEST LAP</div>
      <div class="best">01:12.34</div>
    </div>
  </aside>
</div>`;
  }

  function racingMount() {
    // Live race clock, starting from the design's 02:34.5.
    const el = app.querySelector('#race-timer');
    let tenths = (2 * 60 + 34) * 10 + 5;
    const fmt = t => {
      const m = Math.floor(t / 600), s = Math.floor((t % 600) / 10), d = t % 10;
      return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}.${d}`;
    };
    const id = setInterval(() => { tenths += 1; el.textContent = fmt(tenths); }, 100);
    cleanup.push(() => clearInterval(id));
  }

  /* =========================================================
     4. ALGORITHM LAB
     ========================================================= */
  const ALGOS = [
    { cat: 'PATHFINDING', items: [
      { id: 'dijkstra', name: "Dijkstra's", sub: 'Shortest weighted path', title: "Dijkstra's Algorithm", cx: 'Single-source shortest path · O((V+E) log V)',
        about: 'Finds shortest path from source to all vertices using a priority queue. Greedily selects the unvisited vertex with minimum distance.' },
      { id: 'bfs', name: 'BFS', title: 'Breadth-First Search', cx: 'Minimum-edge path · O(V+E)', about: 'Explores the graph level by level with a queue; finds the path with the fewest edges, not the lowest weighted cost.' },
      { id: 'dfs', name: 'DFS', title: 'Depth-First Search', cx: 'Traversal, cycles & dead ends · O(V+E)', about: 'Goes as deep as possible along each branch before backtracking; used for cycle, component and dead-end analysis.' },
      { id: 'astar', name: 'A* Search', title: 'A* Search', cx: 'Heuristic-guided shortest path · O((V+E) log V) worst case', about: 'Like Dijkstra, but orders the queue by g(n) + h(n) using an admissible straight-line heuristic.' },
    ] },
    { cat: 'OPTIMIZATION', items: [
      { id: 'dp', name: 'DP (Knapsack)', title: '0/1 Knapsack (DP)', cx: 'Pickup selection under a budget · O(mB)', about: 'Builds a table of best benefit for every item prefix and budget, then traces back the chosen pickups.' },
      { id: 'greedy', name: 'Greedy', title: 'Greedy Selection', cx: 'Benefit-to-cost heuristic · O(m log m)', about: 'Takes items in order of benefit/cost while they fit. Fast, feasible, but not guaranteed optimal.' },
      { id: 'backtracking', name: 'Backtracking', title: 'Backtracking', cx: 'Constraint-based placement · exponential worst case', about: 'Places checkpoints and services one by one, undoing choices that violate track constraints.' },
    ] },
    { cat: 'MST', items: [
      { id: 'prim', name: "Prim's", title: "Prim's Algorithm", cx: 'Minimum spanning tree · O(E log V)', about: 'Grows a tree from one vertex, always adding the cheapest edge that reaches a new vertex.' },
      { id: 'kruskal', name: "Kruskal's", title: "Kruskal's Algorithm", cx: 'Minimum spanning tree · O(E log E)', about: 'Sorts edges by weight and adds each one unless union-find shows it would form a cycle.' },
    ] },
    { cat: 'SORTING', items: [
      { id: 'merge', name: 'Merge Sort', title: 'Merge Sort', cx: 'Stable ranking · O(n log n)', about: 'Splits the standings in halves, sorts each and merges them with the championship comparator.' },
      { id: 'quick', name: 'Quick Sort', title: 'Quick Sort', cx: 'Pivot partitioning · O(n log n) average', about: 'Partitions records around a pivot and recursively sorts each side.' },
      { id: 'heap', name: 'Heap Sort', title: 'Heap Sort', cx: 'In-place heap ranking · O(n log n)', about: 'Builds a binary heap of the standings and repeatedly extracts the best record.' },
    ] },
  ];
  const labState = { algo: 'dijkstra', step: 8, total: 23, playing: false, speed: 50 };

  function labGraph(active) {
    // Edges: [x1,y1,x2,y2, weight, labelX, labelY, kind] kind: '', 'path', 'explore'
    const edges = [
      [100, 80, 260, 60, 12, 180, 58, ''], [260, 60, 440, 80, 8, 350, 58, ''],
      [100, 80, 180, 230, 7, 126, 160, 'path'], [180, 230, 340, 240, 5, 260, 222, 'path'],
      [340, 240, 440, 80, 9, 404, 152, 'explore'], [260, 60, 340, 240, 15, 312, 142, ''],
      [340, 240, 500, 240, 6, 420, 256, ''], [440, 80, 580, 160, 10, 518, 110, ''],
      [500, 240, 580, 160, 3, 552, 208, ''], [180, 230, 200, 390, 11, 172, 316, ''],
      [340, 240, 380, 390, 4, 374, 316, ''], [200, 390, 380, 390, 13, 290, 408, ''],
    ];
    const visited = [[100, 80, 'S', 'd:0', true], [180, 230, 'V2', 'd:7', true], [340, 240, 'V4', 'd:12', true],
      [260, 60, 'V1', 'd:12', true], [440, 80, 'V3', 'd:20', false]];
    const unvisited = [[500, 240, 'V5'], [580, 160, 'V6'], [200, 390, 'V7'], [380, 390, 'V8']];
    const showState = active === 'dijkstra';

    const edgeSvg = edges.map(([a, b, c, d, w, lx, ly, kind]) => {
      const k = showState ? kind : '';
      const stroke = k === 'path' ? '#00E5FF' : k === 'explore' ? '#F5C518' : '#565F76';
      const extra = k === 'path' ? 'filter="url(#cyanglow2)"' : k === 'explore' ? 'stroke-dasharray="8 4" filter="url(#goldglow2)"' : '';
      const lc = k === 'path' ? '#00E5FF' : k === 'explore' ? '#F5C518' : '#939CB3';
      return `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${stroke}" stroke-width="3" ${extra}/>
        <text x="${lx}" y="${ly}" stroke="#05060A" stroke-width="4" paint-order="stroke" fill="${lc}" font-family="${MONO}" font-size="11" text-anchor="middle">${w}</text>`;
    }).join('');

    const visitedSvg = visited.map(([x, y, n, d, glowOn]) => showState
      ? `<circle cx="${x}" cy="${y}" r="20" fill="#05060A"/><circle cx="${x}" cy="${y}" r="20" fill="rgba(0,229,255,0.12)" stroke="#00E5FF" stroke-width="2" ${glowOn ? 'filter="url(#cyanglow2)"' : ''}/>
         <text x="${x}" y="${y + 5}" text-anchor="middle" fill="#00E5FF" font-family="${MONO}" font-size="13" font-weight="700">${n}</text>
         <text x="${x}" y="${y + 34}" text-anchor="middle" stroke="#05060A" stroke-width="4" paint-order="stroke" fill="#00E5FF" font-family="${MONO}" font-size="11">${d}</text>`
      : `<circle cx="${x}" cy="${y}" r="18" fill="#05060A" stroke="#939CB3" stroke-width="1.5"/>
         <text x="${x}" y="${y + 5}" text-anchor="middle" fill="#939CB3" font-family="${MONO}" font-size="13">${n}</text>`).join('');

    const unvisitedSvg = unvisited.map(([x, y, n]) => `
      <circle cx="${x}" cy="${y}" r="18" fill="#05060A" stroke="#939CB3" stroke-width="1.5"/>
      <text x="${x}" y="${y + 5}" text-anchor="middle" fill="#939CB3" font-family="${MONO}" font-size="13">${n}</text>
      ${showState ? `<text x="${x}" y="${y + 32}" text-anchor="middle" stroke="#05060A" stroke-width="4" paint-order="stroke" fill="#939CB3" font-family="${MONO}" font-size="11">d:&infin;</text>` : ''}`).join('');

    return `<svg viewBox="0 0 680 480" role="img" aria-label="${showState ? 'Graph mid-Dijkstra execution' : 'Track graph'}">
      <defs>${glow('cyanglow2', 4)}${glow('goldglow2', 5)}</defs>
      ${edgeSvg}${visitedSvg}${unvisitedSvg}
    </svg>`;
  }

  function lab() {
    const all = ALGOS.flatMap(g => g.items);
    const a = all.find(x => x.id === labState.algo) || all[0];
    const isDij = a.id === 'dijkstra';
    const inf = '&infin;';
    const dist = [['S', '0', 1], ['V1', '12', 1], ['V2', '7', 1], ['V3', '20', 1], ['V4', '12', 1],
      ['V5', inf, 0], ['V6', inf, 0], ['V7', inf, 0], ['V8', inf, 0]];

    return `
<div class="screen">
  <nav class="algo-list" aria-label="Algorithms">
    <div class="head">
      <a class="back" href="#/">&larr; Back</a>
      <span class="page-title">Algorithm Lab</span>
    </div>
    ${ALGOS.map(g => `
      <div class="cat label">${g.cat}</div>
      ${g.items.map(it => `
        <button class="algo${it.id === a.id ? ' active' : ''}" data-algo="${it.id}" aria-pressed="${it.id === a.id}">
          <div class="t">${it.name}</div>${it.sub && it.id === a.id ? `<div class="d">${it.sub}</div>` : ''}
        </button>`).join('')}`).join('')}
  </nav>

  <section class="lab-center">
    <div class="lab-top">
      <div>
        <div class="t">${a.title}</div>
        <div class="d">${a.cx}</div>
      </div>
      <div class="controls">
        <div class="playback" role="group" aria-label="Playback">
          <button class="pb" data-pb="first" aria-label="First step">&#9664;&#9664;</button>
          <button class="pb" data-pb="prev" aria-label="Step back">&#9664;</button>
          <button class="pb play" data-pb="play" aria-label="${labState.playing ? 'Pause' : 'Play'}">
            ${labState.playing
              ? '<svg width="16" height="16" viewBox="0 0 14 14" fill="#05060A" aria-hidden="true"><rect x="2" y="1" width="3.5" height="12"/><rect x="8.5" y="1" width="3.5" height="12"/></svg>'
              : '<svg width="16" height="16" viewBox="0 0 14 14" fill="#05060A" aria-hidden="true"><polygon points="3,1 12,7 3,13"/></svg>'}
          </button>
          <button class="pb" data-pb="next" aria-label="Step forward">&#9654;</button>
          <button class="pb" data-pb="last" aria-label="Last step">&#9654;&#9654;</button>
        </div>
        <div class="step">Step <b id="step-n">${labState.step}</b>/${labState.total}</div>
        <label class="speed-ctl">Speed <input type="range" min="0" max="100" value="${labState.speed}" id="speed" aria-label="Playback speed"></label>
      </div>
    </div>

    <div class="lab-graph">
      <div class="atmos" style="width:400px;height:400px;background:radial-gradient(circle, rgba(0,229,255,0.04) 0%, transparent 70%);"></div>
      ${labGraph(a.id)}
      <div class="op">
        <div class="label">CURRENT OPERATION</div>
        <div class="txt">${isDij
          ? 'Relaxing edge <span class="c-gold">V4 &rarr; V3</span> &middot; cost = 12 + 9 = <span class="c-gold">21</span> &gt; 20 <span class="c-red">(no update)</span>'
          : `<span class="muted">Step-through trace for ${a.name} is not in this prototype&rsquo;s mock data.</span>`}</div>
      </div>
    </div>
  </section>

  <aside class="ds" aria-label="Data structures">
    <section>
      <div class="label">ABOUT</div>
      <div class="about">${a.about}</div>
    </section>
    ${isDij ? `
    <section>
      <div class="label c-gold">PRIORITY QUEUE (min-heap)</div>
      <div class="pq">
        <div class="top"><span>V3</span><span>20</span></div>
        ${['V5', 'V6', 'V7', 'V8'].map(v => `<div><span>${v}</span><span>${inf}</span></div>`).join('')}
      </div>
    </section>
    <section>
      <div class="label c-cyan">VISITED</div>
      <div class="chips">${['S', 'V2', 'V1', 'V4', 'V3'].map(v => `<span class="chip">${v}</span>`).join('')}</div>
    </section>
    <section>
      <div class="label">DISTANCE TABLE</div>
      <div class="dist">${dist.map(([v, d, on]) => `<div class="${on ? 'v' : ''}"><span>${v}</span><span>${d}</span></div>`).join('')}</div>
    </section>
    <section>
      <div class="label">COUNTERS</div>
      <div class="counters">
        <div><div class="n c-gold" style="text-shadow:0 0 12px rgba(245,197,24,0.25);">15</div><div class="k">Relaxed</div></div>
        <div><div class="n c-cyan" style="text-shadow:0 0 12px rgba(0,229,255,0.25);">8</div><div class="k">Heap Ops</div></div>
        <div><div class="n c-green" style="text-shadow:0 0 12px rgba(45,212,160,0.25);">5<small>/9</small></div><div class="k">Explored</div></div>
      </div>
    </section>` : ''}
  </aside>
</div>`;
  }

  function labMount() {
    const rerender = () => { stopPlay(); render(); };
    app.querySelectorAll('.algo').forEach(b => b.addEventListener('click', () => {
      labState.algo = b.dataset.algo;
      labState.step = b.dataset.algo === 'dijkstra' ? 8 : 0;
      labState.playing = false;
      rerender();
    }));

    const stepEl = app.querySelector('#step-n');
    const setStep = n => { labState.step = Math.max(0, Math.min(labState.total, n)); stepEl.textContent = labState.step; };
    let timer = null;
    function stopPlay() { if (timer) { clearInterval(timer); timer = null; } }
    function startPlay() {
      stopPlay();
      const interval = 1100 - labState.speed * 9; // speed 0 → 1.1 s, 100 → 0.2 s per step
      timer = setInterval(() => {
        if (labState.step >= labState.total) { labState.playing = false; stopPlay(); render(); return; }
        setStep(labState.step + 1);
      }, interval);
    }
    cleanup.push(stopPlay);
    if (labState.playing) startPlay();

    app.querySelectorAll('.pb').forEach(b => b.addEventListener('click', () => {
      const act = b.dataset.pb;
      if (act === 'first') setStep(0);
      else if (act === 'prev') setStep(labState.step - 1);
      else if (act === 'next') setStep(labState.step + 1);
      else if (act === 'last') setStep(labState.total);
      else if (act === 'play') {
        if (!labState.playing && labState.step >= labState.total) setStep(0);
        labState.playing = !labState.playing;
        render();
      }
    }));
    app.querySelector('#speed').addEventListener('input', e => {
      labState.speed = Number(e.target.value);
      if (labState.playing) startPlay();
    });
  }

  /* =========================================================
     5. CHAMPIONSHIP DASHBOARD
     ========================================================= */
  function dashboard() {
    const rows = [
      ['1', 'Player', ['P1', 'P2', 'P1', 'P2'], '68', true],
      ['2', 'Speedy', ['P2', 'P1', 'P3', 'P1'], '65'],
      ['3', 'Eco', ['P3', 'P3', 'P2', 'P3'], '45'],
      ['4', 'Safe', ['P4', 'P4', 'P4', 'P4'], '32'],
    ];
    const badge = p => `<span class="pb-badge ${p === 'P1' ? 'p1' : p === 'P2' ? 'p2' : ''}">${p}</span>`;
    const latest = [
      ['1', 'Speedy', '03:42.1', '+25', 'win'],
      ['2', 'Player', '+1.2s', '+18', 'c-cyan'],
      ['3', 'Eco', '+4.8s', '+15', ''],
      ['4', 'Safe', '+12.3s', '+12', ''],
    ];
    const points = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];

    return `
<div class="screen">
  <section class="dash-main">
    <header class="topbar">
      <div class="tb-left" style="gap:14px;">
        <a class="back" href="#/">&larr; Back</a>
        <div class="vsep"></div>
        <span class="page-title">Championship Dashboard</span>
      </div>
      <div class="season">Season 2024 &middot; Metro Circuit Series</div>
    </header>

    <div class="banner">
      <div class="atmos" style="top:-40px;right:-40px;width:200px;height:200px;background:radial-gradient(circle, rgba(245,197,24,0.08) 0%, transparent 70%);"></div>
      <div>
        <div class="label">CHAMPIONSHIP LEADER</div>
        <div class="who">Player</div>
      </div>
      <div class="stats">
        <div><div class="n c-gold" style="text-shadow:0 0 16px var(--glow-gold);">68</div><div class="label">POINTS</div></div>
        <div><div class="n">2</div><div class="label">WINS</div></div>
        <div><div class="n">3</div><div class="label">PODIUMS</div></div>
      </div>
    </div>

    <div class="standings">
      <div class="label" style="letter-spacing:2px;">FULL STANDINGS</div>
      <div class="srow head" role="row">
        <span>POS</span><span>DRIVER</span><span class="c">R1</span><span class="c">R2</span><span class="c">R3</span><span class="c">R4</span><span class="r">PTS</span>
      </div>
      ${rows.map(([p, name, races, pts, lead]) => `
      <div class="srow${lead ? ' lead' : ''}" role="row">
        <span class="p">${p}</span><span class="drv">${name}</span>
        ${races.map(r => `<div class="c">${badge(r)}</div>`).join('')}
        <span class="pts">${pts}</span>
      </div>`).join('')}

      <div class="points-sys">
        <span class="label">POINTS</span>
        <div class="list">
          ${points.map((v, i) => i === 0 ? `<span><span class="c-gold">P1:</span> ${v}</span>`
            : i === 1 ? `<span><span class="c-cyan">P2:</span> ${v}</span>`
            : `<span>P${i + 1}: ${v}</span>`).join('')}
        </div>
      </div>
    </div>
  </section>

  <aside class="dash-side">
    <section>
      <div class="label" style="letter-spacing:2px;">LATEST RACE &mdash; R4</div>
      <div class="latest">
        ${latest.map(([n, name, t, g, cls]) => `
        <div class="${cls === 'win' ? 'win' : ''}">
          <span class="n">${n}</span><span class="nm">${name}</span><span class="t">${t}</span><span class="g ${cls === 'c-cyan' ? 'c-cyan' : ''}">${g}</span>
        </div>`).join('')}
      </div>
    </section>
    <section>
      <div class="label" style="letter-spacing:2px;">CHAMPIONSHIP RECORDS</div>
      <div class="records">
        <div><div class="n c-gold" style="text-shadow:0 0 12px rgba(245,197,24,0.25);">01:08.44</div><div class="k">Fastest Lap</div></div>
        <div><div class="n c-cyan" style="text-shadow:0 0 12px rgba(0,229,255,0.25);">2</div><div class="k">Most Wins</div></div>
        <div><div class="n c-green" style="text-shadow:0 0 12px rgba(45,212,160,0.25);">210</div><div class="k">Total Points</div></div>
        <div><div class="n c-red" style="text-shadow:0 0 12px rgba(255,61,87,0.25);">14</div><div class="k">Events Fired</div></div>
      </div>
    </section>
    <section>
      <div class="label" style="letter-spacing:2px;">TIE-BREAKING PRIORITY</div>
      <div class="ties">
        <span class="g" title="Higher number of race wins">1. Most Wins</span><span class="c" title="Lower sum of finishing positions">2. Lowest Position Sum</span><span class="n2" title="Lower best fastest-lap time">3. Best Fastest Lap</span><span class="r" title="Lower racer ID">4. Lower Racer ID</span>
      </div>
    </section>
  </aside>
</div>`;
  }

  /* =========================================================
     Router
     ========================================================= */
  const ROUTES = {
    '/': { view: mainMenu, title: 'Main Menu' },
    '/explorer': { view: explorer, mount: explorerMount, title: 'Track Explorer' },
    '/race': { view: racing, mount: racingMount, title: 'Racing' },
    '/lab': { view: lab, mount: labMount, title: 'Algorithm Lab' },
    '/dashboard': { view: dashboard, title: 'Championship Dashboard' },
  };

  function currentPath() {
    const p = (location.hash || '#/').slice(1) || '/';
    return ROUTES[p] ? p : '/';
  }

  let lastPath = null;
  function render() {
    cleanup.forEach(fn => fn());
    cleanup = [];
    const path = currentPath();
    const route = ROUTES[path];
    app.innerHTML = route.view();
    document.title = `${route.title} — Smart Racing Championship`;
    if (route.mount) route.mount();
    if (path !== lastPath) {
      window.scrollTo(0, 0);
      lastPath = path;
    }
  }

  window.addEventListener('hashchange', render);
  render();
})();
