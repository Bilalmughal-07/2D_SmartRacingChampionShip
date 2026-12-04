/* Smart Racing Championship - game renderer for the Racing screen.
   Everything is procedural (no third-party art or audio): scenery, roads,
   cars, effects and the music/engine/sound effects are generated in code.
   The race itself still runs in the Python engine; this file only draws
   and plays the state it receives. Exposes window.RaceGame. */
(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const MONO = 'Space Mono, monospace';
  const TEAM = {
    1: { body: '#F5C518', trim: '#1a1406', stripe: '#05060A', name: 'Player' },
    2: { body: '#00B8D9', trim: '#00313a', stripe: '#E6FBFF', name: 'Navigator' },
    3: { body: '#FF3D57', trim: '#3a0710', stripe: '#FFE3E8', name: 'Shortcut' },
    4: { body: '#2DD4A0', trim: '#06301f', stripe: '#E8FFF7', name: 'Distance' },
  };
  const THEMES = {
    emerald: { ground: '#1f3d27', stripeA: '#23452c', stripeB: '#1c3824', speck: '#2c5a37' },
    canyon: { ground: '#6e4a2a', stripeA: '#76502e', stripeB: '#684527', speck: '#8a6238' },
    metro: { ground: '#1d2027', stripeA: '#20232b', stripeB: '#1b1e25', speck: '#2a2e38' },
  };
  const ROAD_W = 24;

  /* ------------------------------------------------------------ helpers -- */
  function rng(seedText) {
    let h = 2166136261;
    for (const ch of String(seedText)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); }
    let a = h >>> 0;
    return () => {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const el = (tag, attrs = {}, parent) => {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (parent) parent.appendChild(node);
    return node;
  };
  function segDist(px, py, ax, ay, bx, by) {
    const dx = bx - ax, dy = by - ay;
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy || 1)));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }
  const deg = r => (r * 180) / Math.PI;

  /* ============================================================ AUDIO ==== */
  class GameAudio {
    constructor() {
      this.ctx = null;
      this.muted = false;
      try { this.muted = localStorage.getItem('src-muted') === '1'; } catch (e) { /* ignore */ }
    }
    init() {
      if (this.ctx) { if (this.ctx.state === 'suspended') this.ctx.resume(); return; }
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = this.ctx = new AC();
      this.master = ctx.createGain(); this.master.gain.value = this.muted ? 0 : 0.9; this.master.connect(ctx.destination);
      this.music = ctx.createGain(); this.music.gain.value = 0.16; this.music.connect(this.master);
      this.sfx = ctx.createGain(); this.sfx.gain.value = 0.5; this.sfx.connect(this.master);
      // white-noise buffer for drums / whooshes
      const len = ctx.sampleRate;
      this.noise = ctx.createBuffer(1, len, ctx.sampleRate);
      const data = this.noise.getChannelData(0);
      for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
      // engine: two detuned oscillators through a low-pass filter
      this.engGain = ctx.createGain(); this.engGain.gain.value = 0;
      this.engFilter = ctx.createBiquadFilter(); this.engFilter.type = 'lowpass'; this.engFilter.frequency.value = 500;
      this.eng1 = ctx.createOscillator(); this.eng1.type = 'sawtooth'; this.eng1.frequency.value = 50;
      this.eng2 = ctx.createOscillator(); this.eng2.type = 'square'; this.eng2.frequency.value = 25.4;
      const e2g = ctx.createGain(); e2g.gain.value = 0.5;
      this.eng1.connect(this.engFilter); this.eng2.connect(e2g); e2g.connect(this.engFilter);
      this.engFilter.connect(this.engGain); this.engGain.connect(this.master);
      this.eng1.start(); this.eng2.start();
    }
    setMuted(m) {
      this.muted = m;
      try { localStorage.setItem('src-muted', m ? '1' : '0'); } catch (e) { /* ignore */ }
      if (this.ctx) this.master.gain.setTargetAtTime(m ? 0 : 0.9, this.ctx.currentTime, 0.05);
    }
    engine(kmh, boosting, running) {
      if (!this.ctx) return;
      const t = this.ctx.currentTime;
      const f = 42 + kmh * 0.75 + (boosting ? 28 : 0);
      this.eng1.frequency.setTargetAtTime(f, t, 0.12);
      this.eng2.frequency.setTargetAtTime(f / 2 + 0.7, t, 0.12);
      this.engFilter.frequency.setTargetAtTime(380 + kmh * 7 + (boosting ? 900 : 0), t, 0.15);
      this.engGain.gain.setTargetAtTime(running ? 0.035 + Math.min(kmh, 250) / 250 * 0.05 : 0.0, t, 0.2);
    }
    tone(freq, dur, type = 'sine', vol = 0.3, when = 0, slideTo = null, dest = null) {
      if (!this.ctx) return;
      const t = this.ctx.currentTime + when;
      const o = this.ctx.createOscillator(), g = this.ctx.createGain();
      o.type = type; o.frequency.setValueAtTime(freq, t);
      if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t + dur);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol, t + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g); g.connect(dest || this.sfx);
      o.start(t); o.stop(t + dur + 0.05);
    }
    noiseHit(dur, vol, filterType, freq, when = 0, dest = null, q = 1) {
      if (!this.ctx) return;
      const t = this.ctx.currentTime + when;
      const src = this.ctx.createBufferSource(); src.buffer = this.noise;
      const f = this.ctx.createBiquadFilter(); f.type = filterType; f.frequency.value = freq; f.Q.value = q;
      const g = this.ctx.createGain();
      g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      src.connect(f); f.connect(g); g.connect(dest || this.sfx);
      src.start(t, Math.random() * 0.5); src.stop(t + dur + 0.05);
    }
    countdownBeep(go) { this.tone(go ? 880 : 440, go ? 0.6 : 0.25, 'square', 0.18); }
    checkpoint() { this.tone(988, 0.12, 'sine', 0.25); this.tone(1480, 0.22, 'sine', 0.22, 0.08); }
    nitro() {
      this.noiseHit(0.9, 0.5, 'bandpass', 900, 0, null, 0.7);
      this.tone(180, 0.8, 'sawtooth', 0.08, 0, 620);
    }
    refuel() { this.noiseHit(1.4, 0.25, 'lowpass', 700); this.tone(330, 0.15, 'sine', 0.15, 0.1); this.tone(440, 0.2, 'sine', 0.15, 0.25); }
    alert() { this.tone(660, 0.14, 'square', 0.12); this.tone(495, 0.2, 'square', 0.12, 0.16); }
    good() { this.tone(660, 0.1, 'triangle', 0.18); this.tone(990, 0.18, 'triangle', 0.18, 0.09); }
    finish(win) {
      const notes = win ? [523, 659, 784, 1047, 1319] : [523, 659, 784];
      notes.forEach((n, i) => this.tone(n, 0.35, 'square', 0.12, i * 0.13));
    }
    dnf() { [440, 370, 311, 262].forEach((n, i) => this.tone(n, 0.3, 'sawtooth', 0.1, i * 0.18)); }

    /* Original procedural synthwave loop: A minor, Am–F–C–G, 124 BPM. */
    startMusic() {
      if (!this.ctx || this.musicTimer) return;
      const bpm = 124, step = 60 / bpm / 4; // 16th note
      const chords = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]];
      const bassRoots = [45, 41, 48, 43];
      const midi = n => 440 * Math.pow(2, (n - 69) / 12);
      let next = this.ctx.currentTime + 0.1, index = 0;
      const schedule = () => {
        while (next < this.ctx.currentTime + 0.15) {
          const s = index % 16, bar = Math.floor(index / 16) % 4, when = next - this.ctx.currentTime;
          const chord = chords[bar], root = bassRoots[bar];
          if (s % 4 === 0) { // kick
            const t = next, o = this.ctx.createOscillator(), g = this.ctx.createGain();
            o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(42, t + 0.18);
            g.gain.setValueAtTime(0.9, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.25);
            o.connect(g); g.connect(this.music); o.start(t); o.stop(t + 0.3);
          }
          if (s === 4 || s === 12) this.noiseHit(0.18, 0.35, 'bandpass', 1800, when, this.music, 0.8); // snare
          if (s % 2 === 0) this.noiseHit(0.04, 0.12, 'highpass', 7000, when, this.music); // hi-hat
          if (s % 2 === 0) { // driving bass (octave bounce)
            const n = root + (s % 4 === 2 ? 12 : 0);
            this.tone(midi(n), step * 1.8, 'sawtooth', 0.22, when, null, this.music);
          }
          const arp = [0, 1, 2, 1, 0, 2, 1, 2][s % 8]; // lead arpeggio
          this.tone(midi(chord[arp] + 12 + (bar % 2 ? 12 : 0)), step * 0.9, 'square', 0.05, when, null, this.music);
          if (s === 0) chord.forEach(n => this.tone(midi(n), step * 15, 'triangle', 0.05, when, null, this.music)); // pad
          next += step; index++;
        }
      };
      this.musicTimer = setInterval(schedule, 25);
      schedule();
    }
    stopMusic() { clearInterval(this.musicTimer); this.musicTimer = null; }
    shutdown() { this.stopMusic(); if (this.ctx) { this.engine(0, false, false); } }
  }

  /* =========================================================== SCENE ==== */
  function buildScene(svg, track) {
    const theme = THEMES[track.theme] || THEMES.emerald;
    const R = rng(track.id);
    const vById = Object.fromEntries(track.vertices.map(v => [v.id, v]));
    const xs = track.vertices.map(v => v.x), ys = track.vertices.map(v => v.y);
    const box = { x0: Math.min(...xs) - 140, y0: Math.min(...ys) - 140, x1: Math.max(...xs) + 140, y1: Math.max(...ys) + 140 };
    const segs = track.edges.map(e => [vById[e.from], vById[e.to], e]).filter(([a, b]) => a && b);
    const start = vById[track.start];

    const defs = el('defs', {}, svg);
    defs.innerHTML = `
      <pattern id="mow" patternUnits="userSpaceOnUse" width="80" height="80" patternTransform="rotate(32)">
        <rect width="40" height="80" fill="${theme.stripeA}"/><rect x="40" width="40" height="80" fill="${theme.stripeB}"/></pattern>
      <pattern id="checker" patternUnits="userSpaceOnUse" width="6" height="6">
        <rect width="6" height="6" fill="#f2f2f2"/><rect width="3" height="3" fill="#111"/><rect x="3" y="3" width="3" height="3" fill="#111"/></pattern>
      <pattern id="hazard" patternUnits="userSpaceOnUse" width="8" height="8" patternTransform="rotate(45)">
        <rect width="8" height="8" fill="#f2f2f2"/><rect width="4" height="8" fill="#e11d2a"/></pattern>
      <radialGradient id="vignette" cx="50%" cy="50%" r="75%"><stop offset="60%" stop-color="#000" stop-opacity="0"/><stop offset="100%" stop-color="#000" stop-opacity="0.55"/></radialGradient>
      <radialGradient id="oil" cx="40%" cy="40%" r="60%"><stop offset="0%" stop-color="#5b4bff" stop-opacity="0.55"/><stop offset="35%" stop-color="#0b0b10"/><stop offset="100%" stop-color="#050507"/></radialGradient>
      <linearGradient id="flame" x1="1" y1="0" x2="0" y2="0"><stop offset="0%" stop-color="#ffffff"/><stop offset="30%" stop-color="#7fe7ff"/><stop offset="70%" stop-color="#ff8a00"/><stop offset="100%" stop-color="#ff3d00" stop-opacity="0"/></linearGradient>
      <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.2"/></filter>
      <filter id="glowF" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>`;

    const world = el('g', { class: 'world-root' }, svg);
    // Ground
    el('rect', { x: box.x0 - 600, y: box.y0 - 600, width: box.x1 - box.x0 + 1200, height: box.y1 - box.y0 + 1200, fill: theme.ground }, world);
    el('rect', { x: box.x0 - 600, y: box.y0 - 600, width: box.x1 - box.x0 + 1200, height: box.y1 - box.y0 + 1200, fill: 'url(#mow)', opacity: 0.9 }, world);
    const specks = el('g', { opacity: 0.55 }, world);
    for (let i = 0; i < 700; i++) {
      el('circle', { cx: box.x0 + R() * (box.x1 - box.x0), cy: box.y0 + R() * (box.y1 - box.y0), r: 0.6 + R() * 1.6, fill: theme.speck }, specks);
    }

    // Scenery placement away from roads
    const clear = (x, y, margin) => segs.every(([a, b]) => segDist(x, y, a.x, a.y, b.x, b.y) > ROAD_W / 2 + margin)
      && track.vertices.every(v => Math.hypot(v.x - x, v.y - y) > margin + 16);
    const scenery = el('g', {}, world);
    const place = (count, margin, draw) => {
      let made = 0;
      for (let tries = 0; tries < count * 12 && made < count; tries++) {
        const x = box.x0 + R() * (box.x1 - box.x0), y = box.y0 + R() * (box.y1 - box.y0);
        if (clear(x, y, margin)) { draw(x, y); made++; }
      }
    };
    if (track.theme === 'metro') {
      place(70, 40, (x, y) => {
        const w = 26 + R() * 40, h = 26 + R() * 40, shade = 42 + Math.floor(R() * 28);
        const g = el('g', {}, scenery);
        el('rect', { x: x - w / 2 + 6, y: y - h / 2 + 7, width: w, height: h, fill: '#000', opacity: 0.35 }, g);
        el('rect', { x: x - w / 2, y: y - h / 2, width: w, height: h, fill: `rgb(${shade},${shade + 3},${shade + 10})`, stroke: '#0c0e13', 'stroke-width': 1 }, g);
        el('rect', { x: x - w / 2 + 4, y: y - h / 2 + 4, width: w - 8, height: h - 8, fill: 'none', stroke: 'rgba(255,255,255,0.06)' }, g);
        for (let i = 0; i < 6; i++) if (R() < 0.6) el('rect', { x: x - w / 2 + 5 + R() * (w - 12), y: y - h / 2 + 5 + R() * (h - 12), width: 2.5, height: 2.5, fill: '#FFDA44', opacity: 0.35 + R() * 0.5 }, g);
      });
      place(40, 20, (x, y) => { // street trees / parks
        el('circle', { cx: x + 2, cy: y + 3, r: 7, fill: '#000', opacity: 0.3 }, scenery);
        el('circle', { cx: x, cy: y, r: 6 + R() * 3, fill: '#2f5d3a' }, scenery);
      });
    } else if (track.theme === 'canyon') {
      place(80, 20, (x, y) => {
        const s = 6 + R() * 14, g = el('g', { transform: `translate(${x},${y}) rotate(${R() * 360})` }, scenery);
        el('polygon', { points: `${-s},${s * 0.3} ${-s * 0.4},${-s} ${s * 0.6},${-s * 0.7} ${s},${s * 0.4} ${0},${s}`, fill: '#000', opacity: 0.3, transform: 'translate(4,5)' }, g);
        el('polygon', { points: `${-s},${s * 0.3} ${-s * 0.4},${-s} ${s * 0.6},${-s * 0.7} ${s},${s * 0.4} ${0},${s}`, fill: '#8a6440' }, g);
        el('polygon', { points: `${-s * 0.4},${-s} ${s * 0.6},${-s * 0.7} ${s * 0.1},${-s * 0.1}`, fill: '#b08456', opacity: 0.8 }, g);
      });
      place(60, 14, (x, y) => {
        el('circle', { cx: x + 2, cy: y + 2, r: 5, fill: '#000', opacity: 0.25 }, scenery);
        el('circle', { cx: x, cy: y, r: 3 + R() * 3, fill: '#5c6b2e' }, scenery);
      });
    } else {
      place(150, 18, (x, y) => {
        const r = 7 + R() * 9, g = el('g', {}, scenery);
        el('circle', { cx: x + r * 0.45, cy: y + r * 0.55, r, fill: '#000', opacity: 0.32 }, g);
        el('circle', { cx: x, cy: y, r, fill: '#2b6a37' }, g);
        el('circle', { cx: x - r * 0.3, cy: y - r * 0.3, r: r * 0.6, fill: '#3c8a49' }, g);
        el('circle', { cx: x - r * 0.4, cy: y - r * 0.45, r: r * 0.25, fill: '#58a865', opacity: 0.8 }, g);
      });
    }

    // Grandstands near the start line
    if (start) {
      const g = el('g', {}, world);
      [[-1, 1], [1, -1]].forEach(([sx, sy], i) => {
        const x = start.x + sx * 58, y = start.y + sy * 44 - 10;
        if (!clear(x, y, 18)) return;
        el('rect', { x: x - 34, y: y - 10, width: 68, height: 20, fill: '#11151d', stroke: '#2b3242' }, g);
        for (let row = 0; row < 3; row++) {
          for (let c = 0; c < 16; c++) {
            const colors = ['#F5C518', '#00E5FF', '#FF3D57', '#F0F1F4', '#2DD4A0'];
            el('rect', { x: x - 32 + c * 4.1, y: y - 8 + row * 6, width: 3, height: 4, fill: colors[(c * 7 + row * 3 + i) % 5], opacity: 0.85 }, g);
          }
        }
      });
    }

    // Roads: drawn in passes so junctions merge cleanly.
    const roads = el('g', { class: 'roads' }, world);
    const main = segs.filter(([, , e]) => !e.shortcut), short = segs.filter(([, , e]) => e.shortcut);
    const line = (a, b, attrs, parent = roads) => el('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, 'stroke-linecap': 'round', ...attrs }, parent);
    main.forEach(([a, b]) => line(a, b, { stroke: '#000', 'stroke-width': ROAD_W + 12, opacity: 0.35, filter: 'url(#soft)' }));
    main.forEach(([a, b]) => line(a, b, { stroke: '#f1f1f1', 'stroke-width': ROAD_W + 7 }));
    main.forEach(([a, b]) => line(a, b, { stroke: '#d62839', 'stroke-width': ROAD_W + 7, 'stroke-dasharray': '7 7', 'stroke-linecap': 'butt' }));
    short.forEach(([a, b]) => line(a, b, { stroke: '#000', 'stroke-width': ROAD_W - 2, opacity: 0.3, filter: 'url(#soft)' }));
    short.forEach(([a, b]) => line(a, b, { stroke: '#a68a64', 'stroke-width': ROAD_W - 6 }));
    short.forEach(([a, b]) => line(a, b, { stroke: '#8c7150', 'stroke-width': ROAD_W - 12, 'stroke-dasharray': '2 5' }));
    main.forEach(([a, b]) => line(a, b, { stroke: '#e9ecef', 'stroke-width': ROAD_W + 1 }));
    main.forEach(([a, b]) => line(a, b, { stroke: '#383d47', 'stroke-width': ROAD_W - 1 }));
    main.forEach(([a, b]) => line(a, b, { stroke: '#2f343d', 'stroke-width': ROAD_W - 9, opacity: 0.6 }));
    main.forEach(([a, b]) => line(a, b, { stroke: '#d9dde3', 'stroke-width': 1.3, 'stroke-dasharray': '10 12', 'stroke-linecap': 'butt', opacity: 0.75 }));

    // Static obstacles: traffic cones
    const props = el('g', {}, world);
    segs.forEach(([a, b, e]) => {
      if (!(e.obstacle > 0)) return;
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, ang = Math.atan2(b.y - a.y, b.x - a.x);
      const g = el('g', { transform: `translate(${mx},${my}) rotate(${deg(ang)})` }, props);
      [[-6, -5], [0, -6], [6, -5]].forEach(([dx, dy]) => {
        el('circle', { cx: dx + 1, cy: dy + 1, r: 3.2, fill: '#000', opacity: 0.35 }, g);
        el('circle', { cx: dx, cy: dy, r: 3, fill: '#ff7a1a' }, g);
        el('circle', { cx: dx, cy: dy, r: 1.3, fill: '#fff' }, g);
      });
      el('title', {}, g).textContent = `Obstacle on road E${e.id}`;
    });

    // Start / finish line (perpendicular to the first road out of the start)
    if (start) {
      const firstEdge = segs.find(([a, b]) => a.id === start.id || b.id === start.id);
      let ang = 0;
      if (firstEdge) { const other = firstEdge[0].id === start.id ? firstEdge[1] : firstEdge[0]; ang = Math.atan2(other.y - start.y, other.x - start.x); }
      const g = el('g', { transform: `translate(${start.x},${start.y}) rotate(${deg(ang)})` }, world);
      el('rect', { x: -4, y: -ROAD_W / 2 - 3, width: 8, height: ROAD_W + 6, fill: 'url(#checker)' }, g);
      for (let i = 1; i <= 4; i++) el('rect', { x: 6 + i * 9, y: (i % 2 ? -7 : 2), width: 7, height: 5, fill: 'none', stroke: '#fff', 'stroke-width': 0.8, opacity: 0.6 }, g);
      el('text', { x: 0, y: -ROAD_W / 2 - 8, 'text-anchor': 'middle', fill: '#fff', 'font-family': MONO, 'font-size': 7, 'font-weight': 700, transform: `rotate(${-deg(ang)})` }, g).textContent = 'START / FINISH';
    }

    // Dynamic layers
    const closures = el('g', {}, world);
    const hazards = el('g', {}, world);
    const features = el('g', {}, world);
    const nodeEls = {};
    for (const v of track.vertices) {
      if (v.type === 'Checkpoint') {
        const g = el('g', { class: 'cp', transform: `translate(${v.x},${v.y})` }, features);
        el('circle', { r: ROAD_W / 2 + 2, fill: 'none', stroke: '#00E5FF', 'stroke-width': 2, opacity: 0.75, class: 'cp-ring' }, g);
        el('circle', { r: ROAD_W / 2 + 2, fill: 'rgba(0,229,255,0.08)' }, g);
        const badge = el('g', { transform: `translate(${ROAD_W / 2 + 10},${-ROAD_W / 2 - 8})` }, g);
        el('rect', { x: -10, y: -7, width: 20, height: 14, fill: '#05060A', stroke: '#00E5FF', 'stroke-width': 1 }, badge);
        el('text', { y: 3.5, 'text-anchor': 'middle', fill: '#00E5FF', 'font-family': MONO, 'font-size': 8.5, 'font-weight': 700 }, badge).textContent = `${v.order}`;
        nodeEls[v.id] = g;
      } else if (v.type === 'FuelStation') {
        const g = el('g', { transform: `translate(${v.x},${v.y})` }, features);
        el('rect', { x: -14 + 3, y: -26 + 4, width: 28, height: 16, fill: '#000', opacity: 0.35 }, g);
        el('rect', { x: -14, y: -26, width: 28, height: 16, fill: '#0f2d24', stroke: '#2DD4A0', 'stroke-width': 1.2, class: 'pit-roof' }, g);
        el('text', { y: -15, 'text-anchor': 'middle', fill: '#2DD4A0', 'font-family': MONO, 'font-size': 7, 'font-weight': 700 }, g).textContent = 'FUEL';
        [-6, 6].forEach(dx => { el('rect', { x: dx - 2.5, y: -9, width: 5, height: 7, fill: '#e6e6e6' }, g); el('rect', { x: dx - 1.5, y: -8, width: 3, height: 2, fill: '#2DD4A0' }, g); });
        nodeEls[v.id] = g;
      } else if (v.type === 'NitroPickup') {
        const g = el('g', { class: 'nitro-pick', transform: `translate(${v.x},${v.y})` }, features);
        el('circle', { r: 9, fill: '#7c3aed', opacity: 0.35, filter: 'url(#glowF)' }, g);
        el('polygon', { points: '0,-8 7,-4 7,4 0,8 -7,4 -7,-4', fill: '#120a2a', stroke: '#a78bfa', 'stroke-width': 1.5 }, g);
        el('path', { d: 'M1.5 -5 L-2.5 0.5 L0 0.5 L-1.5 5 L3 -1 L0.5 -1 Z', fill: '#F5C518' }, g);
        nodeEls[v.id] = g;
      } else if (v.type === 'DeadEnd') {
        const g = el('g', { transform: `translate(${v.x},${v.y})` }, features);
        el('rect', { x: -12, y: -4, width: 24, height: 8, fill: 'url(#hazard)', stroke: '#111', 'stroke-width': 0.8 }, g);
        el('text', { y: -9, 'text-anchor': 'middle', fill: '#FF3D57', 'font-family': MONO, 'font-size': 6.5, 'font-weight': 700 }, g).textContent = 'NO EXIT';
      }
    }
    const cars = el('g', { class: 'cars' }, world);
    el('rect', { class: 'vignette', x: box.x0 - 600, y: box.y0 - 600, width: box.x1 - box.x0 + 1200, height: box.y1 - box.y0 + 1200, fill: 'url(#vignette)', 'pointer-events': 'none' }, svg);
    return { box, segs, vById, closures, hazards, nodeEls, cars };
  }

  function carSprite(parent, racer) {
    const t = TEAM[racer.id] || TEAM[2];
    const g = el('g', { class: 'car' + (racer.human ? ' player' : '') }, parent);
    const body = el('g', {}, g);
    el('ellipse', { cx: 1.5, cy: 2.5, rx: 13, ry: 7, fill: '#000', opacity: 0.4, filter: 'url(#soft)' }, body);
    const flame = el('g', { class: 'flame', opacity: 0 }, body);
    el('polygon', { points: '-11,-2.5 -26,0 -11,2.5', fill: 'url(#flame)' }, flame);
    el('polygon', { points: '-11,-4 -19,-2.5 -11,-1', fill: 'url(#flame)', opacity: 0.8 }, flame);
    el('polygon', { points: '-11,4 -19,2.5 -11,1', fill: 'url(#flame)', opacity: 0.8 }, flame);
    [[-7, -6.2], [5, -6.2], [-7, 4.2], [5, 4.2]].forEach(([x, y]) => el('rect', { x, y, width: 5, height: 2.2, rx: 0.6, fill: '#0b0b0b' }, body));
    el('path', { d: 'M-11 -3.6 L-9 -5 L7 -5 Q11.5 -4.5 12 -1.5 L12 1.5 Q11.5 4.5 7 5 L-9 5 L-11 3.6 Z', fill: t.body, stroke: t.trim, 'stroke-width': 0.6 }, body);
    el('rect', { x: -9, y: -1, width: 21, height: 2, fill: t.stripe, opacity: 0.85 }, body);
    el('path', { d: 'M1.5 -3.6 L6 -3 Q7.6 -1.5 7.6 0 Q7.6 1.5 6 3 L1.5 3.6 Z', fill: '#0d1a26', opacity: 0.92 }, body);
    el('path', { d: 'M2.4 -2.6 L5.6 -2.2', stroke: '#7fd8ff', 'stroke-width': 0.6, opacity: 0.7 }, body);
    el('rect', { x: -12.5, y: -5.4, width: 2.4, height: 10.8, fill: t.trim }, body);
    el('circle', { cx: -3.5, cy: 0, r: 2.4, fill: '#05060A' }, body);
    el('text', { x: -3.5, y: 1.5, 'text-anchor': 'middle', fill: t.body, 'font-family': MONO, 'font-size': 3.6, 'font-weight': 700 }, body).textContent = racer.human ? 'P' : String(racer.id);
    if (racer.human) el('circle', { r: 17, fill: 'none', stroke: '#F5C518', 'stroke-width': 1, opacity: 0.45, class: 'halo' }, g);
    return { g, flame };
  }

  /* ======================================================== CONTROLLER == */
  class RaceGame {
    constructor(root, track, audio) {
      this.root = root;
      this.track = track;
      this.audio = audio;
      this.svg = root.querySelector('svg.world');
      this.mini = root.querySelector('svg.minimap');
      this.scene = buildScene(this.svg, track);
      this.cars = {};
      this.camera = { x: 0, y: 0, w: 400, mode: 'follow', ready: false };
      this.prevState = null;
      this.raf = null;
      this.lastPoll = 0;
      this.pollInterval = 100;
      this.buildMinimap();
      this.loop = this.loop.bind(this);
      this.raf = requestAnimationFrame(this.loop);
      this.onResize = () => this.applyCamera(true);
      window.addEventListener('resize', this.onResize);
    }

    buildMinimap() {
      const { box, segs } = this.scene;
      const pad = 100;
      this.mini.setAttribute('viewBox', `${box.x0 + pad} ${box.y0 + pad} ${box.x1 - box.x0 - 2 * pad} ${box.y1 - box.y0 - 2 * pad}`);
      const g = el('g', {}, this.mini);
      segs.forEach(([a, b, e]) => el('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: e.shortcut ? '#6b5a42' : '#8a93a8', 'stroke-width': e.shortcut ? 5 : 8, 'stroke-linecap': 'round', opacity: e.shortcut ? 0.6 : 0.9 }, g));
      this.miniDots = el('g', {}, this.mini);
    }

    toggleCamera() { this.camera.mode = this.camera.mode === 'follow' ? 'full' : 'follow'; return this.camera.mode; }

    applyCamera(snap) {
      const { box } = this.scene;
      const rect = this.svg.getBoundingClientRect();
      const aspect = rect.height ? rect.width / rect.height : 1.6;
      const me = this.cars[1] || Object.values(this.cars)[0];
      let cx, cy, w;
      if (this.camera.mode === 'full' || !me) {
        const pad = 110;
        const bw = box.x1 - box.x0 - 2 * pad, bh = box.y1 - box.y0 - 2 * pad;
        w = Math.max(bw, bh * aspect) * 1.02;
        cx = (box.x0 + box.x1) / 2; cy = (box.y0 + box.y1) / 2;
      } else {
        w = 480; cx = me.x + Math.cos(me.heading) * 50; cy = me.y + Math.sin(me.heading) * 50;
      }
      const k = snap || !this.camera.ready ? 1 : 0.08;
      this.camera.x += (cx - this.camera.x) * k;
      this.camera.y += (cy - this.camera.y) * k;
      this.camera.w += (w - this.camera.w) * k;
      this.camera.ready = true;
      const h = this.camera.w / aspect;
      this.svg.setAttribute('viewBox', `${this.camera.x - this.camera.w / 2} ${this.camera.y - h / 2} ${this.camera.w} ${h}`);
    }

    /* Called with every engine state. */
    update(st) {
      const now = performance.now();
      this.pollInterval = Math.max(60, Math.min(250, now - this.lastPoll || 100));
      this.lastPoll = now;
      for (const r of st.racers) {
        let c = this.cars[r.id];
        if (!c) {
          const sprite = carSprite(this.scene.cars, r);
          c = this.cars[r.id] = { ...sprite, x: r.x, y: r.y, fromX: r.x, fromY: r.y, toX: r.x, toY: r.y, t0: now, heading: 0, human: r.human };
          this.headingFromRoute(c);
          c.dot = el('circle', { r: r.human ? 14 : 11, fill: (TEAM[r.id] || TEAM[2]).body, stroke: '#05060A', 'stroke-width': 3 }, this.miniDots);
        }
        c.fromX = c.x; c.fromY = c.y; c.toX = r.x; c.toY = r.y; c.t0 = now;
        const dx = r.x - c.fromX, dy = r.y - c.fromY;
        if (Math.hypot(dx, dy) > 0.6) c.targetHeading = Math.atan2(dy, dx);
        c.flame.setAttribute('opacity', r.nitro_active ? 1 : r.sprint_active ? 0.45 : 0);
        c.g.classList.toggle('boost', !!r.nitro_active);
        c.g.classList.toggle('out', !!r.dnf);
      }
      // closures and hazards
      const { segs, closures, hazards, nodeEls } = this.scene;
      const key = JSON.stringify([st.edges, st.hazards, st.stations]);
      if (key !== this.lastKey) {
        this.lastKey = key;
        closures.innerHTML = ''; hazards.innerHTML = '';
        segs.forEach(([a, b, e]) => {
          const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, ang = deg(Math.atan2(b.y - a.y, b.x - a.x));
          if (st.edges[e.id] === 'Blocked') {
            el('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: '#7a1020', 'stroke-width': ROAD_W - 2, opacity: 0.45, 'stroke-linecap': 'round' }, closures);
            const g = el('g', { transform: `translate(${mx},${my}) rotate(${ang + 90})` }, closures);
            el('rect', { x: -ROAD_W / 2 - 2, y: -3, width: ROAD_W + 4, height: 6, fill: 'url(#hazard)', stroke: '#111', 'stroke-width': 0.8 }, g);
            el('text', { y: -7, 'text-anchor': 'middle', fill: '#FF3D57', 'font-family': MONO, 'font-size': 6.5, 'font-weight': 700, transform: `rotate(${-(ang + 90)})` }, g).textContent = 'ROAD CLOSED';
          }
          for (const kind of (st.hazards && st.hazards[e.id]) || []) {
            if (kind === 'oil') {
              el('ellipse', { cx: mx + 3, cy: my - 2, rx: 11, ry: 6.5, fill: 'url(#oil)', transform: `rotate(${ang + 20} ${mx} ${my})`, opacity: 0.95 }, hazards);
              el('ellipse', { cx: mx - 6, cy: my + 4, rx: 5, ry: 3, fill: 'url(#oil)', opacity: 0.9 }, hazards);
            } else {
              const g = el('g', { transform: `translate(${mx + 16},${my - 16})` }, hazards);
              el('circle', { r: 7.5, fill: '#fff', stroke: '#e11d2a', 'stroke-width': 2 }, g);
              el('text', { y: 2.6, 'text-anchor': 'middle', fill: '#111', 'font-family': MONO, 'font-size': 6.5, 'font-weight': 700 }, g).textContent = '60';
            }
          }
        });
        for (const [id, on] of Object.entries(st.stations || {})) {
          if (nodeEls[id]) nodeEls[id].classList.toggle('inactive', !on);
        }
      }
      // Highlight the player's next checkpoint
      const me = st.racers.find(r => r.human);
      if (me) {
        const nextId = this.track.checkpoints[me.checkpoint] ?? null;
        for (const [id, g] of Object.entries(nodeEls)) g.classList.toggle('next', Number(id) === nextId && !me.finished);
      }
      this.prevState = st;
    }

    headingFromRoute(c) {
      const start = this.scene.vById[this.track.start];
      const first = this.scene.segs.find(([a, b]) => a.id === start.id || b.id === start.id);
      if (first) { const o = first[0].id === start.id ? first[1] : first[0]; c.heading = c.targetHeading = Math.atan2(o.y - start.y, o.x - start.x); }
    }

    loop(now) {
      const order = Object.keys(this.cars);
      order.forEach((id, i) => {
        const c = this.cars[id];
        const a = Math.min(1, (now - c.t0) / this.pollInterval);
        c.x = c.fromX + (c.toX - c.fromX) * a;
        c.y = c.fromY + (c.toY - c.fromY) * a;
        if (c.targetHeading != null) {
          let d = c.targetHeading - c.heading;
          while (d > Math.PI) d -= 2 * Math.PI;
          while (d < -Math.PI) d += 2 * Math.PI;
          c.heading += d * 0.25;
        }
        // small lateral offset so cars sharing a spot sit side by side
        const off = (i - (order.length - 1) / 2) * 3.2;
        const ox = -Math.sin(c.heading) * off, oy = Math.cos(c.heading) * off;
        c.g.setAttribute('transform', `translate(${c.x + ox},${c.y + oy}) rotate(${deg(c.heading)})`);
        c.dot.setAttribute('cx', c.x); c.dot.setAttribute('cy', c.y);
      });
      this.applyCamera(false);
      this.raf = requestAnimationFrame(this.loop);
    }

    destroy() {
      cancelAnimationFrame(this.raf);
      window.removeEventListener('resize', this.onResize);
    }
  }

  /* Speedometer gauge (SVG arc, 0–260 km/h). */
  function gaugeSVG() {
    const r = 62, cx = 75, cy = 75, a0 = 135, a1 = 405;
    const pt = a => [cx + r * Math.cos((a * Math.PI) / 180), cy + r * Math.sin((a * Math.PI) / 180)];
    const [sx, sy] = pt(a0), [ex, ey] = pt(a1);
    let ticks = '';
    for (let i = 0; i <= 13; i++) {
      const a = a0 + (a1 - a0) * (i / 13), [x1, y1] = pt(a);
      const inner = [cx + (r - (i % 2 ? 6 : 10)) * Math.cos((a * Math.PI) / 180), cy + (r - (i % 2 ? 6 : 10)) * Math.sin((a * Math.PI) / 180)];
      ticks += `<line x1="${x1}" y1="${y1}" x2="${inner[0]}" y2="${inner[1]}" stroke="${i >= 11 ? '#FF3D57' : '#939CB3'}" stroke-width="${i % 2 ? 1 : 2}"/>`;
    }
    return `<svg viewBox="0 0 150 150" class="gauge-svg" aria-hidden="true">
      <path d="M${sx} ${sy} A${r} ${r} 0 1 1 ${ex} ${ey}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="9"/>
      <path class="gauge-fill" d="M${sx} ${sy} A${r} ${r} 0 1 1 ${ex} ${ey}" fill="none" stroke="url(#gaugeGrad)" stroke-width="9" pathLength="100" stroke-dasharray="0 100"/>
      <defs><linearGradient id="gaugeGrad" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#00E5FF"/><stop offset="0.65" stop-color="#F5C518"/><stop offset="1" stop-color="#FF3D57"/></linearGradient></defs>
      ${ticks}
      <g class="needle" style="transform-origin:75px 75px"><line x1="75" y1="75" x2="${75 + r - 22}" y2="75" stroke="#F0F1F4" stroke-width="2.5" stroke-linecap="round"/></g>
      <circle cx="75" cy="75" r="6" fill="#05060A" stroke="#F0F1F4" stroke-width="2"/>
    </svg>`;
  }

  window.RaceGame = { RaceGame, GameAudio, TEAM, gaugeSVG };
})();
