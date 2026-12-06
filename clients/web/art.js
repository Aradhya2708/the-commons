// All the pictures, painted in code with Canvas2D. Nothing is downloaded.
//
// Every texture is painted at R pixels per cell and drawn at one cell (TILE world
// units), so the art stays crisp when the camera zooms in. Shapes get a dark
// outline the same way throughout: first every part's outline is stroked thick,
// then every part is filled on top.
//
// To restyle the world, change this file (and sprites.js for which picture means what).

export const R = 64;                       // texture pixels per cell
const INK = '#1f1612';                     // outline colour

// ---- small helpers ---------------------------------------------------------------------

export function rng(...seed) {             // deterministic randomness from numbers/strings
  let h = 1779033703;
  for (const part of seed.join(':')) h = Math.imul(h ^ part.charCodeAt(0), 3432918353), h = (h << 13) | (h >>> 19);
  return () => {
    h = Math.imul(h ^ (h >>> 16), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909);
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}

export function canvas(w, h, paint) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  ctx.lineJoin = ctx.lineCap = 'round';
  paint(ctx);
  return c;
}

export function hex(n) { return '#' + n.toString(16).padStart(6, '0'); }

export function tint(colour, factor) {
  const n = typeof colour === 'string' ? parseInt(colour.slice(1), 16) : colour;
  const c = s => Math.max(0, Math.min(255, Math.round(((n >> s) & 255) * factor)));
  return hex((c(16) << 16) | (c(8) << 8) | c(0));
}

function ellipse(x, y, rx, ry, rotation = 0) {
  const p = new Path2D();
  p.ellipse(x, y, rx, ry, rotation, 0, Math.PI * 2);
  return p;
}

function poly(points) {
  const p = new Path2D();
  points.forEach(([x, y], i) => (i ? p.lineTo(x, y) : p.moveTo(x, y)));
  p.closePath();
  return p;
}

function rect(x, y, w, h, r = 2) {
  const p = new Path2D();
  p.roundRect(x, y, w, h, r);
  return p;
}

function line(points) {
  const p = new Path2D();
  points.forEach(([x, y], i) => (i ? p.lineTo(x, y) : p.moveTo(x, y)));
  return p;
}

// parts: [{path, fill, stroke?: width for open lines}] painted with one shared outline.
function figure(ctx, parts, outline = 3) {
  ctx.strokeStyle = INK;
  for (const part of parts) {
    ctx.lineWidth = part.stroke ? part.stroke + outline : outline;
    ctx.stroke(part.path);
  }
  for (const part of parts) {
    if (part.stroke) { ctx.strokeStyle = part.fill; ctx.lineWidth = part.stroke; ctx.stroke(part.path); ctx.strokeStyle = INK; }
    else { ctx.fillStyle = part.fill; ctx.fill(part.path); }
  }
}

function shadow(ctx, x, y, rx, ry) {
  ctx.fillStyle = 'rgba(0,0,0,0.22)';
  ctx.fill(ellipse(x, y, rx, ry));
}

function vertical(ctx, y0, y1, top, bottom) {
  const g = ctx.createLinearGradient(0, y0, 0, y1);
  g.addColorStop(0, top); g.addColorStop(1, bottom);
  return g;
}

// ---- ground ----------------------------------------------------------------------------
// The whole map is painted as one picture so terrain edges are organic: each cell
// of a terrain is a square plus a few overlapping blobs that spill into neighbours.

export const GROUND_COLOURS = {
  grass: '#5f9343', meadow: '#86ad4f', forest: '#3d6b35', rock: '#8a8c90', water: '#2e74c2', unknown: '#12161d',
};
const LAYER_ORDER = ['meadow', 'forest', 'rock', 'water'];

export function paintGround(ctx, terrain, r) {
  const h = terrain.length, w = terrain[0].length;
  ctx.fillStyle = GROUND_COLOURS.grass;
  ctx.fillRect(0, 0, w * r, h * r);
  speckle(ctx, w, h, r, 'grass');
  for (const type of LAYER_ORDER) {
    const cells = [];
    terrain.forEach((row, y) => row.forEach((t, x) => t === type && cells.push([x, y])));
    if (type === 'water') for (const [x, y] of cells) blob(ctx, x, y, r, '#c9b37e', 0.62, 'sand');   // shores
    for (const [x, y] of cells) blob(ctx, x, y, r, GROUND_COLOURS[type], 0.5, type);
    for (const [x, y] of cells) detail(ctx, x, y, r, type);
  }
  terrain.forEach((row, y) => row.forEach((t, x) => {
    if (t === 'unknown') { ctx.fillStyle = GROUND_COLOURS.unknown; ctx.fillRect(x * r - 1, y * r - 1, r + 2, r + 2); }
  }));
}

function blob(ctx, x, y, r, colour, spill, salt) {
  const random = rng(x, y, salt), cx = x * r + r / 2, cy = y * r + r / 2;
  ctx.fillStyle = colour;
  ctx.fillRect(x * r, y * r, r, r);
  for (let i = 0; i < 5; i++) {
    const a = random() * Math.PI * 2, d = random() * r * 0.32;
    ctx.beginPath();
    ctx.arc(cx + Math.cos(a) * d, cy + Math.sin(a) * d, r * (spill * 0.7 + random() * spill * 0.4), 0, Math.PI * 2);
    ctx.fill();
  }
}

function speckle(ctx, w, h, r, type) {
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) detail(ctx, x, y, r, type);
}

function detail(ctx, x, y, r, type) {
  const random = rng(x, y, type, 'detail'), x0 = x * r, y0 = y * r;
  const at = () => [x0 + random() * r, y0 + random() * r];
  if (type === 'grass') {
    ctx.strokeStyle = 'rgba(30,60,20,0.35)'; ctx.lineWidth = r / 40;
    for (let i = 0; i < 10; i++) { const [px, py] = at(); ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px + r * 0.02, py - r * 0.07); ctx.stroke(); }
    ctx.fillStyle = 'rgba(180,220,120,0.18)';
    for (let i = 0; i < 4; i++) { const [px, py] = at(); ctx.beginPath(); ctx.arc(px, py, r * 0.08, 0, 7); ctx.fill(); }
  } else if (type === 'meadow') {
    for (let i = 0; i < 6; i++) {
      const [px, py] = at();
      ctx.fillStyle = ['#f4f0dc', '#f2d04b', '#c995e0', '#f19a9a'][Math.floor(random() * 4)];
      ctx.beginPath(); ctx.arc(px, py, r * 0.025, 0, 7); ctx.fill();
    }
    ctx.strokeStyle = 'rgba(60,90,30,0.4)'; ctx.lineWidth = r / 45;
    for (let i = 0; i < 8; i++) { const [px, py] = at(); ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px - r * 0.02, py - r * 0.08); ctx.stroke(); }
  } else if (type === 'forest') {
    for (let i = 0; i < 9; i++) {
      const [px, py] = at();
      ctx.fillStyle = random() < 0.5 ? 'rgba(25,45,20,0.45)' : 'rgba(120,95,40,0.35)';
      ctx.beginPath(); ctx.ellipse(px, py, r * 0.05, r * 0.03, random() * 3, 0, 7); ctx.fill();
    }
  } else if (type === 'rock') {
    ctx.strokeStyle = 'rgba(50,50,55,0.5)'; ctx.lineWidth = r / 48;
    for (let i = 0; i < 2; i++) {
      const [px, py] = at(); ctx.beginPath(); ctx.moveTo(px, py);
      ctx.lineTo(px + r * 0.12, py + r * 0.05); ctx.lineTo(px + r * 0.18, py + r * 0.14); ctx.stroke();
    }
    ctx.fillStyle = 'rgba(200,200,205,0.35)';
    for (let i = 0; i < 3; i++) { const [px, py] = at(); ctx.beginPath(); ctx.arc(px, py, r * 0.04, 0, 7); ctx.fill(); }
  } else if (type === 'water') {
    const g = ctx.createRadialGradient(x0 + r / 2, y0 + r / 2, r * 0.1, x0 + r / 2, y0 + r / 2, r * 0.75);
    g.addColorStop(0, 'rgba(10,40,100,0.25)'); g.addColorStop(1, 'rgba(10,40,100,0)');
    ctx.fillStyle = g; ctx.fillRect(x0 - r * 0.2, y0 - r * 0.2, r * 1.4, r * 1.4);
    ctx.strokeStyle = 'rgba(220,240,255,0.45)'; ctx.lineWidth = r / 36;
    for (let i = 0; i < 2; i++) {
      const [px, py] = at(); ctx.beginPath(); ctx.arc(px, py, r * 0.09, Math.PI * 1.15, Math.PI * 1.85); ctx.stroke();
    }
  }
}

// ---- plants and stones (deposits) --------------------------------------------------------

export function paintTree(ctx, variant) {
  const random = rng('tree', variant);
  shadow(ctx, 32, 60, 18, 4);
  if (variant % 3 === 2) {                                   // a conifer
    const parts = [{path: rect(29, 46, 6, 14, 1), fill: '#6b4426'}];
    const greens = ['#24502c', '#2d6235', '#367340'];
    [[44, 22], [33, 18], [22, 14]].forEach(([y, half], i) =>
      parts.push({path: poly([[32, y - 22], [32 + half, y + 6], [32 - half, y + 6]]), fill: greens[i]}));
    figure(ctx, parts);
    ctx.fillStyle = 'rgba(255,255,255,0.12)';
    ctx.fill(poly([[32, 4], [26, 22], [30, 22]]));
    return;
  }
  const trunk = {path: poly([[28, 60], [30, 38], [34, 38], [36, 60]]), fill: '#704a2a'};
  const blobs = [[32, 24, 17], [21, 32, 12], [43, 32, 12], [32, 36, 13]].map(([x, y, s]) =>
    [x + (random() - 0.5) * 4, y + (random() - 0.5) * 4, s + random() * 3]);
  figure(ctx, [trunk, ...blobs.map(([x, y, s]) => ({path: ellipse(x, y, s, s * 0.9), fill: '#3f7d3a'}))]);
  for (const [x, y, s] of blobs) {                           // light from the upper left
    const g = ctx.createRadialGradient(x - s * 0.4, y - s * 0.5, 1, x, y, s);
    g.addColorStop(0, '#79b85a'); g.addColorStop(0.6, '#4a8c40'); g.addColorStop(1, '#2f6230');
    ctx.fillStyle = g; ctx.fill(ellipse(x, y, s - 1, s * 0.9 - 1));
  }
}

export function paintBush(ctx, berries) {
  shadow(ctx, 32, 58, 16, 4);
  const parts = [[24, 46, 10], [40, 46, 10], [32, 40, 12]].map(([x, y, s]) => ({path: ellipse(x, y, s, s * 0.85), fill: '#356b33'}));
  figure(ctx, parts);
  const g = ctx.createRadialGradient(28, 36, 2, 32, 46, 18);
  g.addColorStop(0, '#5f9e4b'); g.addColorStop(1, '#2b5a2b');
  ctx.fillStyle = g;
  for (const p of parts) ctx.fill(p.path);
  const random = rng('berries');
  for (let i = 0; i < berries; i++) {
    const x = 20 + random() * 24, y = 34 + random() * 18;
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(x, y, 3.1, 0, 7); ctx.fill();
    ctx.fillStyle = '#c42b4a'; ctx.beginPath(); ctx.arc(x, y, 2.3, 0, 7); ctx.fill();
    ctx.fillStyle = '#ff9db0'; ctx.beginPath(); ctx.arc(x - 0.8, y - 0.8, 0.8, 0, 7); ctx.fill();
  }
}

export function paintFiber(ctx) {
  const random = rng('fiber');
  shadow(ctx, 32, 58, 14, 3);
  for (let i = 0; i < 14; i++) {
    const x = 20 + random() * 24, lean = (random() - 0.5) * 16, top = 22 + random() * 14;
    const blade = line([[x, 58], [x + lean * 0.5, (58 + top) / 2], [x + lean, top]]);
    ctx.strokeStyle = INK; ctx.lineWidth = 4.2; ctx.stroke(blade);
    ctx.strokeStyle = random() < 0.5 ? '#c8c26a' : '#a4a84e'; ctx.lineWidth = 2.2; ctx.stroke(blade);
  }
}

export function paintStones(ctx) {
  for (const [x, y, s] of [[24, 50, 10], [40, 52, 8], [33, 40, 7]]) {
    shadow(ctx, x, y + s * 0.6, s, s * 0.3);
    figure(ctx, [{path: ellipse(x, y, s, s * 0.7), fill: '#8f9197'}]);
    ctx.fillStyle = '#c3c5ca'; ctx.fill(ellipse(x - s * 0.3, y - s * 0.25, s * 0.45, s * 0.25));
  }
}

export function paintFish(ctx) {
  ctx.strokeStyle = 'rgba(230,245,255,0.7)'; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.ellipse(32, 38, 18, 6, 0, 0, 7); ctx.stroke();
  figure(ctx, [{path: ellipse(30, 34, 10, 4.5), fill: '#c9dbe8'}, {path: poly([[40, 34], [48, 29], [48, 39]]), fill: '#a9bfd0'}], 2.5);
  ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(24, 33, 1.2, 0, 7); ctx.fill();
}

// ---- buildings and objects --------------------------------------------------------------

export function paintHut(ctx, kind) {
  shadow(ctx, 32, 60, 26, 5);
  if (kind === 'storehouse') {                                // a granary on stilts
    const parts = [
      ...[16, 28, 36, 48].map(x => ({path: rect(x - 1.5, 44, 3, 16, 1), fill: '#5d3d22'})),
      {path: rect(10, 26, 44, 20, 2), fill: '#9a6b3d'},
      {path: poly([[6, 28], [32, 8], [58, 28]]), fill: '#b98a45'},
      {path: rect(28, 33, 8, 11, 1), fill: '#3a2616'},
    ];
    figure(ctx, parts);
    ctx.strokeStyle = 'rgba(60,35,15,0.55)'; ctx.lineWidth = 1.2;
    for (let y = 30; y < 46; y += 4) { ctx.beginPath(); ctx.moveTo(11, y); ctx.lineTo(53, y); ctx.stroke(); }
    ctx.strokeStyle = 'rgba(90,60,20,0.6)';
    for (let x = 12; x < 56; x += 5) { ctx.beginPath(); ctx.moveTo(32, 9); ctx.lineTo(x, 27); ctx.stroke(); }
    return;
  }
  const insulated = kind === 'insulated_hut';
  const parts = [
    {path: rect(12, 34, 40, 24, 3), fill: insulated ? '#7f7a72' : '#8a5a33'},
    {path: poly([[4, 38], [32, 6], [60, 38]]), fill: insulated ? '#8c6a4a' : '#d1a756'},
    {path: rect(27, 42, 10, 16, 4), fill: '#2a1a10'},
  ];
  figure(ctx, parts);
  ctx.strokeStyle = insulated ? 'rgba(70,45,25,0.6)' : 'rgba(140,100,40,0.7)'; ctx.lineWidth = 1.3;
  for (let x = 8; x <= 56; x += 4) { ctx.beginPath(); ctx.moveTo(32, 8); ctx.lineTo(x, 37); ctx.stroke(); }
  if (insulated) {                                           // a stone footing and a hide flap
    ctx.fillStyle = '#a7a39b';
    for (let x = 14; x < 50; x += 7) { ctx.beginPath(); ctx.ellipse(x + 2, 55, 3.4, 2.4, 0, 0, 7); ctx.fill(); }
    ctx.fillStyle = '#b08a62'; ctx.fill(rect(27, 42, 6, 12, 3));
  }
}

export function paintWriting(ctx) {
  shadow(ctx, 32, 58, 12, 3);
  figure(ctx, [{path: rect(22, 30, 20, 28, 6), fill: '#9b9a95'}]);
  ctx.strokeStyle = '#4b4a46'; ctx.lineWidth = 1.6;
  for (let y = 37; y < 54; y += 5) { ctx.beginPath(); ctx.moveTo(26, y); ctx.lineTo(38 - (y % 3), y); ctx.stroke(); }
}

export function paintPile(ctx) {
  shadow(ctx, 32, 58, 14, 3);
  figure(ctx, [{path: ellipse(32, 48, 13, 10), fill: '#b48d5c'}, {path: ellipse(32, 38, 4, 3), fill: '#9b774a'}]);
  ctx.strokeStyle = '#6f5332'; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(26, 40); ctx.quadraticCurveTo(32, 44, 38, 40); ctx.stroke();
}

export function paintRemains(ctx) {
  figure(ctx, [{path: ellipse(32, 50, 17, 8), fill: '#6d5a44'}]);
  ctx.fillStyle = '#a8a59d';
  for (const [x, y] of [[22, 48], [30, 45], [39, 47], [44, 52], [27, 54]]) { ctx.beginPath(); ctx.arc(x, y, 2.4, 0, 7); ctx.fill(); }
}

export function paintFire(ctx, frame) {
  const glow = ctx.createRadialGradient(32, 46, 2, 32, 46, 30);
  glow.addColorStop(0, 'rgba(255,170,60,0.45)'); glow.addColorStop(1, 'rgba(255,120,30,0)');
  ctx.fillStyle = glow; ctx.fillRect(0, 0, 64, 64);
  figure(ctx, [{path: rect(18, 50, 28, 6, 3), fill: '#5b3a20'}, {path: rect(22, 46, 22, 5, 3), fill: '#7a4e2a'}], 2.5);
  const sway = [0, 3, -3][frame % 3];
  const flame = (scale, colour) => {
    const p = new Path2D();
    p.moveTo(32 - 11 * scale, 50);
    p.quadraticCurveTo(30 - 14 * scale, 36, 32 + sway * scale, 50 - 30 * scale);
    p.quadraticCurveTo(34 + 14 * scale, 36, 32 + 11 * scale, 50);
    p.closePath();
    ctx.fillStyle = colour; ctx.fill(p);
  };
  flame(1, '#e8461c'); flame(0.7, '#f7a21b'); flame(0.4, '#ffe58a');
}

// ---- animals -----------------------------------------------------------------------------
// Side views facing left. `step` (0 or 1) swings the legs for walking. Tame animals
// wear a red collar. Some deer carry antlers (chosen from the animal's id).

export function paintDeer(ctx, {step = 0, antlers = false, tame = false} = {}) {
  ctx.save();
  ctx.translate(3, 6); ctx.scale(0.9, 0.9);                 // leave headroom for antlers
  shadow(ctx, 34, 60, 18, 3.5);
  const coat = vertical(ctx, 24, 44, '#b47a45', '#8c5a30');
  const swing = step ? 6 : -6;
  // A walking leg: the forward-swinging one bends at the knee and lifts its hoof a little.
  const leg = (x, dx) => ({path: line([[x, 40], [x + dx * 0.6, 50 - (dx < 0 ? 1.5 : 0)], [x + dx, dx < 0 ? 57.5 : 59]]),
                           fill: '#7a4c28', stroke: 3});
  const parts = [
    leg(24, swing), leg(28, -swing), leg(42, -swing), leg(46, swing),
    {path: ellipse(36, 34, 15, 8.5), fill: coat},
    {path: poly([[26, 32], [18, 14], [24, 13], [31, 30]]), fill: '#a8703e'},
    {path: ellipse(16, 15, 7, 4.6, -0.25), fill: '#a8703e'},
    {path: ellipse(22, 9.5, 2.2, 4.2, 0.7), fill: '#a8703e'},                     // ear, behind the antlers
    {path: ellipse(50, 29, 2.6, 3.4, 0.6), fill: '#f4ecdc'},
  ];
  if (antlers) {                                            // two branching beams, swept back
    const bone = '#e3d3ae';
    parts.push({path: line([[18, 10], [17, 2], [21, -4], [27, -6]]), fill: bone, stroke: 2.2},
               {path: line([[17, 4], [12, 0]]), fill: bone, stroke: 1.8},
               {path: line([[19.5, -2], [17, -7]]), fill: bone, stroke: 1.8},
               {path: line([[23, -5], [23, -10]]), fill: bone, stroke: 1.6},
               {path: line([[20, 10], [22, 3], [27, 0], [31, -1]]), fill: tint(bone, 0.85), stroke: 2},
               {path: line([[25, 1], [26, -4]]), fill: tint(bone, 0.85), stroke: 1.6});
  }
  figure(ctx, parts, 2.5);
  ctx.fillStyle = '#ecd8b4'; ctx.fill(ellipse(36, 39, 11, 3.6));            // pale belly
  ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(14, 14, 1.3, 0, 7); ctx.fill();
  ctx.fillStyle = '#2a1a14'; ctx.beginPath(); ctx.arc(9.6, 16.4, 1.6, 0, 7); ctx.fill();   // nose
  ctx.fillStyle = 'rgba(255,240,220,0.5)';
  for (const [x, y] of [[33, 30], [38, 31], [43, 30], [36, 34]]) { ctx.beginPath(); ctx.arc(x, y, 0.9, 0, 7); ctx.fill(); }
  if (tame) collar(ctx, 22, 22);
  ctx.restore();
}

export function paintAurochs(ctx, {step = 0, tame = false} = {}) {
  shadow(ctx, 34, 61, 22, 4);
  const hide = vertical(ctx, 18, 50, '#4a362b', '#241a15');
  const swing = step ? 5 : -5;
  const leg = (x, dx) => ({path: line([[x, 42], [x + dx * 0.6, 51 - (dx < 0 ? 1 : 0)], [x + dx, dx < 0 ? 58 : 59]]),
                           fill: '#2d211b', stroke: 5});
  const horn = '#ece2c8';
  const parts = [
    leg(22, swing), leg(27, -swing), leg(44, -swing), leg(49, swing),
    {path: line([[17, 27], [12, 26.5], [8.5, 24], [8, 19.5]]), fill: tint(horn, 0.78), stroke: 2.6},   // far horn
    {path: ellipse(36, 34, 20, 11), fill: hide},
    {path: ellipse(25, 27, 10, 9), fill: hide},                                    // shoulder hump
    {path: ellipse(12, 33, 8, 6.5, 0.3), fill: '#2f231d'},
    {path: ellipse(17, 26.5, 2.4, 3.6, -0.9), fill: '#2f231d'},                    // ear
    {path: line([[56, 30], [60, 40], [59, 46]]), fill: '#2a1f19', stroke: 2},
    {path: line([[15, 28], [9, 28], [4, 25.5], [2.5, 20.5]]), fill: horn, stroke: 3},   // near horn: forward, then up
  ];
  figure(ctx, parts, 2.5);
  ctx.strokeStyle = '#2a1f19'; ctx.lineWidth = 2.6; ctx.lineCap = 'round';          // dark horn tips
  ctx.beginPath(); ctx.moveTo(2.9, 22.5); ctx.lineTo(2.5, 20.5); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(8.2, 21.5); ctx.lineTo(8, 19.5); ctx.stroke();
  ctx.strokeStyle = '#a8916f'; ctx.lineWidth = 1.8;                               // pale stripe along the back
  ctx.beginPath(); ctx.moveTo(22, 19.5); ctx.quadraticCurveTo(38, 21, 54, 27); ctx.stroke();
  ctx.fillStyle = '#c9b89c'; ctx.fill(ellipse(7, 36, 3.8, 3));                     // pale muzzle
  ctx.fillStyle = '#f0e0c8'; ctx.beginPath(); ctx.arc(11, 31, 1.2, 0, 7); ctx.fill();
  if (tame) collar(ctx, 19, 33);
}

function collar(ctx, x, y) {
  ctx.fillStyle = INK; ctx.fill(ellipse(x, y, 3.6, 5.2, 0.3));
  ctx.fillStyle = '#d23b3b'; ctx.fill(ellipse(x, y, 2.4, 4, 0.3));
  ctx.fillStyle = '#f2c14e'; ctx.beginPath(); ctx.arc(x - 1, y + 4, 1.4, 0, 7); ctx.fill();
}

// ---- people ------------------------------------------------------------------------------
// Front view, feet at the bottom. `look` comes from sprites.personLook: stage, sex,
// build width (4..8), pregnant, stick, beard, skin/hair/clothes colours.

export function paintPerson(ctx, look) {
  const skin = hex(look.skin), hair = hex(look.hair), cloth = hex(look.clothes);
  const dark = tint(cloth, 0.72), light = tint(cloth, 1.2);
  if (look.stage === 'infant') {
    shadow(ctx, 32, 60, 11, 3);
    figure(ctx, [{path: ellipse(32, 46, 10, 13), fill: cloth}, {path: ellipse(32, 30, 8, 8), fill: skin},
                 {path: ellipse(32, 25, 7, 3.5), fill: hair}], 2.5);
    ctx.fillStyle = light; ctx.fill(ellipse(32, 44, 6, 2));
    ctx.fillStyle = INK; for (const x of [29, 35]) { ctx.beginPath(); ctx.arc(x, 31, 1.1, 0, 7); ctx.fill(); }
    return;
  }
  const child = look.stage === 'child';
  const w = (child ? 3 : 4) + look.width * (child ? 1.2 : 1.7);   // half-width of the torso
  const headR = child ? 9 : 7.5, headY = child ? 18 : 13;
  const shoulders = headY + headR + 1, hips = child ? 44 : 41, feet = 60;
  shadow(ctx, 32, 61, w + 4, 3);
  const parts = [];
  // long hair falls behind the shoulders, so it goes first and the body covers it
  if (look.female) parts.push({path: rect(32 - headR - 1.5, headY - 2, headR * 2 + 3, headR * 2.2, 5), fill: hair});
  // legs (trousers) or a dress
  if (look.female && !child) {
    parts.push({path: poly([[32 - w, shoulders + 2], [32 + w, shoulders + 2], [32 + w + 5, 56], [32 - w - 5, 56]]), fill: cloth});
    parts.push({path: rect(26, 55, 4, 5, 1), fill: skin}, {path: rect(34, 55, 4, 5, 1), fill: skin});
  } else {
    parts.push({path: rect(32 - w + 1, hips - 2, w - 1, feet - hips + 1, 2), fill: '#4a3426'},
               {path: rect(33, hips - 2, w - 1, feet - hips + 1, 2), fill: '#4a3426'});
    parts.push({path: rect(32 - w - 0.5, shoulders + 1, w * 2 + 1, hips - shoulders, 4), fill: cloth});
  }
  // arms
  const arm = look.width >= 7 && !child ? 4.5 : 3.5;
  parts.push({path: line([[32 - w, shoulders + 3], [32 - w - 3, hips - 4]]), fill: cloth, stroke: arm},
             {path: line([[32 + w, shoulders + 3], [32 + w + 3, hips - 4]]), fill: cloth, stroke: arm});
  if (look.pregnant) parts.push({path: ellipse(32, shoulders + 13, w + 3, 8), fill: light});
  // long hair behind the head
  parts.push({path: ellipse(32, headY, headR, headR * 1.05), fill: skin});
  parts.push({path: new Path2D(`M ${32 - headR} ${headY - 1} A ${headR} ${headR * 1.05} 0 0 1 ${32 + headR} ${headY - 1} Z`), fill: hair});
  if (look.beard) parts.push({path: new Path2D(`M ${32 - headR + 1.5} ${headY + 2} Q 32 ${headY + headR + 5} ${32 + headR - 1.5} ${headY + 2} Z`), fill: hair});
  if (look.stick) parts.push({path: line([[32 + w + 7, shoulders + 2], [32 + w + 8, feet]]), fill: '#7a5230', stroke: 2.2});
  figure(ctx, parts, 2.5);
  // hands, eyes, belt, clothing light
  ctx.fillStyle = skin;
  for (const x of [32 - w - 3, 32 + w + 3]) { ctx.beginPath(); ctx.arc(x, hips - 3.5, 2, 0, 7); ctx.fill(); }
  ctx.fillStyle = INK;
  for (const x of [32 - headR * 0.38, 32 + headR * 0.38]) { ctx.beginPath(); ctx.arc(x, headY + 1, 1.1, 0, 7); ctx.fill(); }
  if (!(look.female && !child)) { ctx.fillStyle = dark; ctx.fillRect(32 - w, hips - 4, w * 2, 2.2); }
  ctx.fillStyle = 'rgba(255,255,255,0.14)'; ctx.fill(rect(32 - w + 1.5, shoulders + 2, 3, (hips - shoulders) * 0.7, 2));
  ctx.fillStyle = '#2e211a';
  for (const x of [28, 36]) ctx.fill(ellipse(x, feet, 3.2, 1.6));
}

// ---- status badges -------------------------------------------------------------------------

export function paintBadge(ctx, kind) {
  if (kind === 'wounded') {                                   // a red cross on a white dressing
    figure(ctx, [{path: ellipse(16, 16, 11, 11), fill: '#f6f1e6'}], 2.5);
    ctx.fillStyle = '#d43b3b'; ctx.fillRect(13.5, 8, 5, 16); ctx.fillRect(8, 13.5, 16, 5);
  } else if (kind === 'feverish') {                           // a drop of sweat
    const p = new Path2D(); p.moveTo(16, 4); p.quadraticCurveTo(27, 18, 16, 27); p.quadraticCurveTo(5, 18, 16, 4);
    figure(ctx, [{path: p, fill: '#7cc6f2'}], 2.5);
    ctx.fillStyle = 'rgba(255,255,255,0.7)'; ctx.fill(ellipse(13, 17, 2, 3.5));
  }
}

// A worked patch under cultivated plants: dark soil in furrows.
export function paintTilled(ctx) {
  ctx.fillStyle = 'rgba(70,45,25,0.55)';
  ctx.beginPath(); ctx.ellipse(32, 50, 26, 11, 0, 0, 7); ctx.fill();
  ctx.strokeStyle = 'rgba(40,25,12,0.6)'; ctx.lineWidth = 2;
  for (const y of [44, 50, 56]) { ctx.beginPath(); ctx.moveTo(12, y); ctx.quadraticCurveTo(32, y - 2, 52, y); ctx.stroke(); }
}
