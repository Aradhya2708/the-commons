// Landing page: fill in this world's address and join code, show whether it is
// alive, and draw a small picture of it from the public (delayed) spectator feed.

const origin = location.origin;
const $ = id => document.getElementById(id);

import * as art from './art.js';
import {personLook} from './sprites.js';

// Little paintings reused for every cell of the preview (painted once).
const PICTURES = {};
function picture(key, paint) { return PICTURES[key] ||= art.canvas(art.R, art.R, paint); }
const TREES = [0, 1, 2, 3].map(v => () => picture(`tree${v}`, c => art.paintTree(c, v)));
const DEPOSIT = {
  berries: () => picture('bush', c => art.paintBush(c, 7)), fiber: () => picture('fiber', art.paintFiber),
  stone: () => picture('stones', art.paintStones), fish: () => picture('fish', art.paintFish),
};

function hue(text) {
  let h = 2166136261;
  for (const ch of String(text)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return (h >>> 0) % 360;
}

async function json(path) {
  const response = await fetch(path, {cache: 'no-store'});
  if (!response.ok) throw new Error(path);
  return response.json();
}

function prompts(site) {
  const code = site.join_code ? ` The join code is ${site.join_code}.` : '';
  $('prompt-join').textContent =
    `Read ${origin}/agent.md and follow it to put a character of mine into The Commons at ${origin}.${code} ` +
    `Ask me what kind of person the character should be, then keep it running.`;
  const repo = site.repo && !site.repo.startsWith('<') ? site.repo : 'the repository linked from ' + origin;
  $('prompt-own').textContent =
    `Read ${origin}/agent.md (section 4) and set up my own private world of The Commons on this computer from ${repo}. ` +
    `Start it, open it in my browser, and tell me the researcher token.`;
  for (const id of ['origin-1', 'origin-2']) $(id).textContent = id === 'origin-1' ? `"${origin}"` : origin;
  if (site.join_code) {
    $('code-1').textContent = `"${site.join_code}"`;
    $('code-2').textContent = site.join_code;
    $('join-code').hidden = false;
    $('join-code-value').textContent = site.join_code;
  }
  $('title').textContent = site.title;
  if (site.repo && !site.repo.startsWith('<')) $('repo-link').href = site.repo;
}

async function status() {
  try {
    const world = await json('/api/v1/world');
    const t = world.config.time, day = Math.floor(world.tick / t.ticks_per_day) + 1;
    const year = Math.floor((day - 1) / t.days_per_year) + 1;
    const season = world.weather.season ? ` · ${world.weather.season}` : '';
    const time = world.weather.night ? 'night' : 'daytime';
    $('status').innerHTML = `<span class="dot"></span>Live · year ${year}, day ${(day - 1) % t.days_per_year + 1}${season} · ${time} · ${world.weather.temperature}°`;
    $('status').classList.add('live');
  } catch {
    $('status').innerHTML = '<span class="dot"></span>The world is not answering right now';
  }
}

// ---- preview ---------------------------------------------------------------------------

const canvas = $('preview'), ctx = canvas.getContext('2d');
let map = null, cursor = null;

let ground = null;
function draw(frame) {
  const cell = Math.floor(Math.min(512 / map.width, 352 / map.height));
  canvas.width = map.width * cell; canvas.height = map.height * cell;
  ground ||= art.canvas(map.width * cell * 2, map.height * cell * 2, c => art.paintGround(c, map.terrain, cell * 2));
  ctx.drawImage(ground, 0, 0, canvas.width, canvas.height);
  if (!frame) return;
  const put = (image, x, y, size = 1, dy = 0) =>
    ctx.drawImage(image, (x + 0.5 - size / 2) * cell, (y + 1 - size + dy) * cell, size * cell, size * cell);
  for (const [x, y, resource] of frame.deposits) {
    if (resource === 'wood') put(TREES[(x * 7 + y * 3) % 4](), x, y, 1.3);
    else if (DEPOSIT[resource]) put(DEPOSIT[resource](), x, y, resource === 'fish' ? 0.7 : 0.85);
  }
  for (const [, kind] of frame.structures) picture(kind, c => art.paintHut(c, kind));
  for (const [, kind, x, y, complete] of frame.structures) {
    ctx.globalAlpha = complete ? 1 : 0.5; put(PICTURES[kind], x, y, 1.15); ctx.globalAlpha = 1;
  }
  for (const [x, y, fuel] of frame.fires) if (fuel > 0) put(picture('fire', c => art.paintFire(c, 0)), x, y);
  for (const [, species, x, y, tame] of frame.animals) {
    const deer = species !== 'aurochs';
    put(picture(`${species}${tame ? 't' : ''}`, c => (deer ? art.paintDeer(c, {tame}) : art.paintAurochs(c, {tame}))), x, y, deer ? 1 : 1.3);
  }
  for (const a of frame.agents) {
    if (!a.alive || a.carried_by) continue;
    const look = personLook(a);
    ctx.fillStyle = `hsl(${hue(a.face)} 75% 62% / 0.8)`;
    ctx.beginPath(); ctx.ellipse((a.x + 0.5) * cell, (a.y + 0.92) * cell, cell * 0.38, cell * 0.14, 0, 0, Math.PI * 2); ctx.fill();
    put(picture(look.key, c => art.paintPerson(c, look)), a.x, a.y, 1.1);
  }
  if (frame.season === 'winter') { ctx.fillStyle = '#e6efff40'; ctx.fillRect(0, 0, canvas.width, canvas.height); }
  if (frame.night) { ctx.fillStyle = '#0a1440aa'; ctx.fillRect(0, 0, canvas.width, canvas.height); }
}

async function preview() {
  try {
    map = await json('/api/v1/public/map');
    const first = await json('/api/v1/public/frames?from=999999999&count=1');
    cursor = Math.max(0, first.newest);
    const hours = map.delay / map.ticks_per_day * 24;
    const ago = hours >= 1 ? `${Math.round(hours)} in-world hours` : `${Math.max(1, Math.round(hours * 60))} in-world minutes`;
    $('preview-caption').textContent = map.delay === 0 ? 'The world right now, from the public spectator feed.'
      : `The world as it was ${ago} ago, from the public spectator feed.`;
    await step();
    setInterval(step, 2000);
  } catch {
    $('preview-caption').textContent = 'Public spectating is off in this world. Open the world to join or play.';
    canvas.style.opacity = 0.4;
  }
}

async function step() {
  const batch = await json(`/api/v1/public/frames?from=${cursor}&count=8`);
  const last = batch.frames[batch.frames.length - 1];
  if (last) { cursor = last.t + 1; draw(last); }
  else if (cursor === 0 || !map.drawn) { draw(null); }
  map.drawn = true;
}

// ---- copy buttons ----------------------------------------------------------------------

for (const button of document.querySelectorAll('.copy')) {
  button.addEventListener('click', async () => {
    await navigator.clipboard.writeText($(button.dataset.copy).textContent);
    button.textContent = 'Copied'; button.classList.add('done');
    setTimeout(() => { button.textContent = 'Copy'; button.classList.remove('done'); }, 1600);
  });
}

json('/site.json').then(prompts).catch(() => prompts({title: 'The Commons', join_code: null}));
status(); setInterval(status, 10000);
preview();
