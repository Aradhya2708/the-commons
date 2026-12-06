// The page: sign in, switch modes, keep the side panel and log in step with frames.
//
//   researcher  Watch (live, true world), Replay (recorded past), God (Watch + powers: god.js)
//   player      Play (one person's senses only: play.js)
//   spectator   Watch the public feed (no token; the host chooses the delay and whether names show)
//
// Rendering is in scene.js, talking to the engine in source.js. Nothing here
// knows a rule of the world: what is possible is whatever the engine accepts.
/* global Phaser */
import {Engine, Live, Replay, Delayed} from './source.js';
import {WorldScene} from './scene.js';
import {Player} from './play.js';
import {God} from './god.js';
import {$, el, toast, swatch, bars, rows, goodsText, hideMenu} from './ui.js';

const PANEL_REFRESH_MS = 250;
const MAX_EVENTS = 200;
const RESEARCHER_KEY = 'commons-researcher-token';   // per tab (sessionStorage)
const AGENTS_KEY = 'commons-agents';                 // kept in this browser (localStorage)

const view = {base: null, engine: null, role: null, me: null, map: null, config: null, scene: null,
              source: null, mode: null, frame: null, selected: null, names: new Map(),
              lastPanel: 0, lastEventTick: -1, player: null, god: null,
              talk: {agent: null, partner: null, version: null}};
window.commonsViewer = view;            // for poking at from the browser's developer console

// ---- engine and credentials -------------------------------------------------------------

async function engineAddress() {
  const fromQuery = new URLSearchParams(location.search).get('engine');
  if (fromQuery) return fromQuery;
  try { return (await (await fetch('engine.json')).json()).engine || location.origin; }   // '' = this same site
  catch { return 'http://127.0.0.1:8000'; }
}

function savedAgents() {
  try { return JSON.parse(localStorage.getItem(AGENTS_KEY)) || []; } catch { return []; }
}

function saveAgent(agent) {
  const list = savedAgents().filter(a => a.id !== agent.id);
  list.unshift(agent);
  localStorage.setItem(AGENTS_KEY, JSON.stringify(list.slice(0, 50)));
}

function forgetAgent(id) {
  localStorage.setItem(AGENTS_KEY, JSON.stringify(savedAgents().filter(a => a.id !== id)));
}

// ---- signing in -------------------------------------------------------------------------

async function asResearcher(token) {
  const engine = new Engine(view.base, token);
  const map = await engine.get('research/map');          // also checks the token
  const {config} = await new Engine(view.base, '').get('world');
  sessionStorage.setItem(RESEARCHER_KEY, token);
  start({engine, role: 'researcher', me: null, map, config});
  await loadPublicView();
  setMode('live');
}

// ---- what public visitors see (a researcher power; only serve.py offers it) ------------

function showPublicView(settings) {
  const watch = $('#public-watch');
  const value = settings.spectate ? String(settings.delay) : 'off';
  if (![...watch.options].some(o => o.value === value)) watch.add(new Option(`${settings.delay} ticks behind`, value));
  watch.value = value;
  $('#public-names').checked = settings.names;
  $('#public-note').textContent = !settings.spectate ? 'The Watch button is refused to visitors.'
    : settings.delay === 0 ? 'Visitors see the whole world as it happens. Players can use it as a map.'
    : 'Visitors see the whole world, this far in the past.';
}

async function loadPublicView() {
  const section = $('#public-view');
  try {
    showPublicView(await view.engine.get('public/settings'));
    section.dataset.modes = 'live replay god';
  } catch {
    section.dataset.modes = '';                            // run.py has no public view
  }
}

async function changePublicView(change) {
  try { showPublicView(await view.engine.post('public/settings', change)); toast("Updated what visitors see.", 'ok'); }
  catch (error) { toast(`Could not change it: ${error.message}`); loadPublicView(); }
}

$('#public-watch').addEventListener('change', event => {
  const value = event.target.value;
  changePublicView(value === 'off' ? {spectate: false} : {spectate: true, delay: Number(value)});
});
$('#public-names').addEventListener('change', event => changePublicView({names: event.target.checked}));

async function asPlayer(token) {
  const engine = new Engine(view.base, token);
  const world = await engine.get('world');                // also checks the credential
  const me = Object.values(world.agents).find(a => a.skills);
  if (!me) throw new Error('That credential does not belong to anyone in this world.');
  saveAgent({id: me.id, name: me.name, token});
  const c = world.config, known = memory(me.id) || Array.from({length: c.height}, () => Array(c.width).fill('unknown'));
  start({engine, role: 'player', me: me.id, config: c,
         map: {width: c.width, height: c.height, terrain: known, ticks_per_day: c.time.ticks_per_day,
               days_per_year: c.time.days_per_year, tick_seconds: world.clock.tick_seconds}});
  setMode('play');
}

async function asSpectator() {
  const engine = new Engine(view.base, '');
  const map = await engine.get('public/map');            // refused if the host turned spectating off
  const {config} = await engine.get('world');
  start({engine, role: 'spectator', me: null, map, config});
  setMode('spectate');
}

function start({engine, role, me, map, config}) {
  Object.assign(view, {engine, role, me, map, config});
  if (!view.scene) {
    view.scene = new WorldScene({onSelect: onMapClick, label: agent => labelOf(agent), onReveal: remember});
    new Phaser.Game({type: Phaser.AUTO, parent: 'game', pixelArt: false, antialias: true, backgroundColor: '#1b1f2a',
                     scale: {mode: Phaser.Scale.RESIZE, width: '100%', height: '100%'}, scene: view.scene});
  }
  view.scene.setMap(map);
  for (const button of document.querySelectorAll('[data-mode]')) {
    const only = {player: 'play', spectator: 'spectate'}[role];
    button.hidden = only ? button.dataset.mode !== only : ['play', 'spectate'].includes(button.dataset.mode);
  }
  $('#connect').close();
  readClock();
}

function signOut() {
  view.source?.stop();
  view.player?.stop();
  view.source = view.player = view.god = null;
  sessionStorage.removeItem(RESEARCHER_KEY);
  $('#status').textContent = 'not connected';
  openDialog();
}

// A player's memory of the map, per person, in this browser.
function memory(id) {
  try { return JSON.parse(localStorage.getItem(`commons-memory-${id}`)); } catch { return null; }
}

let rememberTimer;
function remember(known) {
  if (view.role !== 'player') return;
  clearTimeout(rememberTimer);
  rememberTimer = setTimeout(() => localStorage.setItem(`commons-memory-${view.me}`, JSON.stringify(known)), 1000);
}

// ---- the sign-in dialog -----------------------------------------------------------------

function openDialog(message = '') {
  $('#engine-url').textContent = view.base;
  $('#connect-error').textContent = message;
  renderSavedAgents();
  if (!$('#connect').open) {
    showTab(sessionStorage.getItem(RESEARCHER_KEY) ? 'researcher' : savedAgents().length ? 'player' : 'join');
    $('#connect').showModal();
  }
}

function showTab(tab) {
  for (const b of document.querySelectorAll('[data-tab]')) b.classList.toggle('active', b.dataset.tab === tab);
  for (const f of document.querySelectorAll('[data-panel]')) f.hidden = f.dataset.panel !== tab;
}

function renderSavedAgents() {
  const agents = savedAgents();
  $('#saved-agents').replaceChildren(...(agents.length ? [el('p', {}, 'People you have played here:')] : []),
    ...agents.map(a => el('div', {class: 'row'},
      el('button', {type: 'button', onclick: () => attempt(() => asPlayer(a.token))}, a.name || a.id.slice(0, 8)),
      el('button', {type: 'button', class: 'quiet', title: 'Forget this credential',
        onclick: () => { forgetAgent(a.id); renderSavedAgents(); }}, '×'))));
}

async function attempt(action) {
  try {
    await action();
  } catch (error) {
    openDialog(error.message);
  }
}

for (const b of document.querySelectorAll('[data-tab]')) b.addEventListener('click', () => showTab(b.dataset.tab));

$('#researcher-form').addEventListener('submit', event => {
  event.preventDefault();
  attempt(() => asResearcher(event.target.token.value.trim()));
});

$('#player-form').addEventListener('submit', event => {
  event.preventDefault();
  attempt(() => asPlayer(event.target.token.value.trim()));
});

$('#join-form').addEventListener('submit', event => {
  event.preventDefault();
  const form = new FormData(event.target), body = {code: form.get('code'), name: form.get('name')};
  if (form.get('sex')) body.sex = form.get('sex');
  if (form.get('age')) body.age = Number(form.get('age'));
  attempt(async () => {
    const result = await new Engine(view.base, '').post('join', body);
    await asPlayer(result.token);
  });
});

$('#sign-out').addEventListener('click', signOut);
$('#just-watch').addEventListener('click', () => attempt(asSpectator));

// ---- modes ------------------------------------------------------------------------------

function setMode(mode) {
  view.mode = mode;
  view.source?.stop();
  view.player?.stop();
  view.player = view.god = null;
  hideMenu();
  for (const b of document.querySelectorAll('[data-mode]')) b.classList.toggle('active', b.dataset.mode === mode);
  for (const s of document.querySelectorAll('[data-modes]')) s.hidden = !s.dataset.modes.split(' ').includes(mode);
  $('#timeline').hidden = mode !== 'replay';
  $('#events').replaceChildren();
  $('#events-title').textContent = mode === 'play' ? 'What you notice' : 'Happenings';
  view.lastEventTick = -1;
  view.selected = null;
  openTalk(null);
  const status = text => { $('#status').textContent = text; if (text === 'credential refused') signOut(); };
  if (mode === 'play') {
    view.player = new Player({engine: view.engine, scene: view.scene, me: view.me, config: view.config,
                              onSaveAgent: saveAgent, onSignOut: signOut});
    view.source = new Live(view.engine, onFrame, status, 'stream');
  } else if (mode === 'spectate') {
    view.source = new Delayed(view.engine, onFrame, status, view.map.tick_seconds || 1);
  } else if (mode === 'replay') {
    view.source = new Replay(view.engine, onFrame, status);
  } else {
    if (mode === 'god') view.god = new God({engine: view.engine, scene: view.scene, config: view.config,
                                            onSaveAgent: saveAgent, onSelect: id => select(id, false)});
    view.source = new Live(view.engine, onFrame, status);
  }
  view.source.start().then(() => { if (mode === 'replay') setupTimeline(); })
    .catch(error => { $('#status').textContent = error.message; });
}

for (const b of document.querySelectorAll('[data-mode]')) b.addEventListener('click', () => view.engine && setMode(b.dataset.mode));
$('#toggle-panel').addEventListener('click', () => {
  $('#panel').classList.toggle('hidden');
  window.dispatchEvent(new Event('resize'));
});

function onMapClick(id, cell, screen) {
  if (view.mode === 'play') return view.player?.onClick(id, cell, screen);
  if (view.mode === 'god' && view.god.tool !== 'look') return view.god.onClick(id, cell);
  select(id, false);
}

// ---- how fast time runs ------------------------------------------------------------------
// Changing the clock is a researcher power. A researcher uses their own token; a
// player is asked for the researcher token once (kept for this tab only).

const SPEEDS = [0.25, 0.5, 1, 1.5, 2, 3, 4, 5, 8, 10];        // seconds per tick
const CLOCK_KEY = 'commons-clock-token';

function showSpeed(clock) {
  if (!clock) return;
  const seconds = clock.tick_seconds, slider = $('#tick-speed');
  let nearest = 0;
  SPEEDS.forEach((s, i) => { if (Math.abs(s - seconds) < Math.abs(SPEEDS[nearest] - seconds)) nearest = i; });
  slider.value = String(SPEEDS.length - 1 - nearest);       // right is faster
  $('#tick-speed-text').textContent = clock.paused ? 'paused' : `${seconds} s/tick`;
}

async function readClock() {
  if (!view.base) return;
  try { showSpeed((await new Engine(view.base, '').get('world')).clock); } catch { /* shown on next try */ }
}

function clockEngine() {
  if (view.role === 'researcher') return view.engine;
  let token = sessionStorage.getItem(CLOCK_KEY);
  if (!token) {
    token = (prompt('Changing the speed of time needs the researcher token (printed by python run.py):') || '').trim();
    if (!token) return null;
  }
  return new Engine(view.base, token);
}

$('#tick-speed').addEventListener('input', event => {
  $('#tick-speed-text').textContent = `${SPEEDS[SPEEDS.length - 1 - Number(event.target.value)]} s/tick`;
});
$('#tick-speed').addEventListener('change', async event => {
  const seconds = SPEEDS[SPEEDS.length - 1 - Number(event.target.value)], engine = clockEngine();
  if (!engine) return readClock();
  try {
    const clock = await engine.post('clock', {tick_seconds: seconds});
    if (view.role !== 'researcher') sessionStorage.setItem(CLOCK_KEY, engine.token);
    showSpeed(clock);
    view.god?.showClock(clock);
    toast(`Time now runs at ${seconds} s per tick.`, 'ok');
  } catch (error) {
    if (view.role !== 'researcher') sessionStorage.removeItem(CLOCK_KEY);
    toast(`Could not change the speed: ${error.message}`);
    readClock();
  }
});
setInterval(readClock, 5000);

// ---- replay timeline --------------------------------------------------------------------

function setupTimeline() {
  const replay = view.source, scrub = $('#scrub');
  scrub.min = replay.first;
  scrub.max = replay.last;
  scrub.value = replay.tick;
  $('#speed').value = String(replay.speed);
}

$('#play').addEventListener('click', () => {
  const replay = view.source;
  if (!(replay instanceof Replay)) return;
  replay.playing = !replay.playing;
  $('#play').textContent = replay.playing ? '❚❚' : '▶';
  replay.show();
});
$('#speed').addEventListener('change', event => { if (view.source instanceof Replay) view.source.speed = Number(event.target.value); });
$('#scrub').addEventListener('input', event => {
  if (view.source instanceof Replay) {
    $('#events').replaceChildren();
    view.lastEventTick = -1;
    view.source.seek(Number(event.target.value));
  }
});

// ---- frames -----------------------------------------------------------------------------

function onFrame(frame, options = {}) {
  view.frame = frame;
  for (const a of frame.agents) if (a.name) view.names.set(a.id, a.name);
  view.scene.render(frame, options);
  $('#clock').textContent = clockText(frame);
  if (frame.t > view.lastEventTick) {
    for (const event of frame.events) logEvent(frame.t, describe(event));
    if (view.player) for (const sound of frame.speech) logEvent(frame.t, view.player.heard(sound));
    view.lastEventTick = frame.t;
  }
  if (view.source instanceof Replay) {
    $('#scrub').max = view.source.last;
    $('#scrub').value = frame.t;
    $('#position').textContent = `tick ${frame.t} / ${view.source.last}`;
  }
  const now = performance.now();
  if (now - view.lastPanel > PANEL_REFRESH_MS || options.jump) {
    view.lastPanel = now;
    if (view.player) {
      view.player.update(frame);
    } else {
      renderPeople(frame);
      renderSelected(frame);
    }
  } else if (view.player) {
    view.player.walk();
  }
}

function clockText(frame) {
  const {ticks_per_day: perDay, days_per_year: perYear} = view.map;
  const day = Math.floor(frame.t / perDay), hours = (frame.t % perDay) / perDay * 24;
  const time = `${String(Math.floor(hours)).padStart(2, '0')}:${String(Math.floor(hours % 1 * 60)).padStart(2, '0')}`;
  return `Year ${Math.floor(day / perYear) + 1} · Day ${day % perYear + 1} · ${time} ${frame.night ? '☾' : '☀'} ${frame.temperature}° · tick ${frame.t}`;
}

function labelOf(agent) {
  if (view.player) return view.player.label(agent);
  return agent.name ?? '';                                 // spectators get names only if the host shares them
}

const nameOf = id => (view.names.get(id) ?? (view.role === 'spectator' && id ? `person ${String(id).slice(0, 4)}`
                                                                              : id ? '(unnamed)' : 'someone'));

function describe(event) {
  if (view.player) return view.player.describe(event);
  const who = nameOf(event.actor), d = event.data || {};
  if (event.kind.startsWith('god.')) {
    const target = d.agent ? ` ${nameOf(d.agent)}` : d.x !== undefined ? ` at ${d.x},${d.y}` : '';
    return ['god', `god: ${event.kind.slice(4)}${target}${d.text ? ` “${d.text}”` : ''}`];
  }
  switch (event.kind) {
    case 'birth': return ['birth', `${who} gave birth`];
    case 'death': return ['death', `${who} died (${d.cause})`];
    case 'predator.attack': return ['death', `A ${d.species} attacked ${who}`];
    case 'illness.started': return ['muted', `${who} developed a fever`];
    case 'illness.recovered': return ['', `${who} recovered from a fever`];
    case 'pregnancy.noticed': return ['', `${who} noticed a pregnancy`];
    case 'agent.joined': return ['', `${d.name ?? who} arrived`];
    case 'agent.claimed': return ['', `${d.name ?? who} was taken in by a player`];
    case 'action.completed':
      if (['move', 'look'].includes(d.type) && d.status === 'succeeded') return null;
      if (d.status === 'succeeded') return ['', `${who} ${d.type}${d.type === 'say' ? `: “${d.result?.text ?? ''}”` : ''}`];
      return ['muted', `${who} ${d.type} ${d.status}${d.reason ? ` – ${d.reason}` : ''}`];
    default: return ['muted', `${who} ${event.kind}`];
  }
}

function logEvent(tick, entry) {
  if (!entry) return;
  const [kind, text] = entry;
  $('#events').prepend(el('li', {class: kind}, el('span', {class: 't'}, String(tick)), text));
  while ($('#events').children.length > MAX_EVENTS) $('#events').lastChild.remove();
}

// ---- side panel (watching and god) -------------------------------------------------------

function renderPeople(frame) {
  $('#people').replaceChildren(...frame.agents.map(a => el('li', {
    class: [!a.alive && 'dead', a.id === view.selected && 'selected'].filter(Boolean).join(' '),
    onclick: () => select(a.id, true),
  }, swatch(a.face), `${a.name ?? '(unnamed)'} · ${a.sex[0]}${Math.floor(a.age)}`,
     el('span', {class: 'doing'}, !a.alive ? 'dead' : a.asleep ? 'asleep' : a.action || ''))));
  $('#population').textContent = frame.agents.filter(a => a.alive).length;
}

function select(id, follow) {
  view.selected = id;
  view.scene.select(id);
  if (view.god) view.god.selected = id;
  if (follow && id) view.scene.follow(id);
  if (view.frame && !view.player) { renderPeople(view.frame); renderSelected(view.frame); }
  if (!view.player && id !== view.talk.agent) openTalk(id);
}

function renderSelected(frame) {
  const box = $('#selected'), a = frame.agents.find(x => x.id === view.selected);
  if (!a) { box.className = 'muted'; box.textContent = 'Click someone on the map or in the list.'; return; }
  box.className = '';
  box.replaceChildren(
    el('dl', {}, rows([
      ['name', a.name ?? '(unnamed)'], ['body', `${a.sex}, ${a.age} y, ${a.height_cm} cm, ${a.build}`],
      ['state', !a.alive ? 'dead' : a.asleep ? 'asleep' : a.action ? `doing: ${a.action}` : 'idle'],
      ['at', `${a.x}, ${a.y}`], ['carries', goodsText(a.inventory)],
      a.pregnant && ['', 'pregnant'], a.carried_by && ['', `carried by ${nameOf(a.carried_by)}`],
    ]), bars(a.needs)),
    ...(view.god ? view.god.selectedControls(a) : []));
}

// ---- the selected person's conversations (watching, replay, god, spectating) ------------
// Speech bubbles vanish after a tick; the engine rebuilds what was said from its history
// (research/conversations, or the delayed, face-only public/conversations for spectators).
// First: everyone they talked with, most recent first. Click one: the whole conversation.

const TALK_REFRESH_MS = 5000;
const NOBODY = 'nobody';                    // words said within no one's hearing

function openTalk(agent, partner = null) {
  view.talk = {agent, partner, version: null};
  $('#talk-count').textContent = '';
  const box = $('#talk');
  box.className = 'muted';
  box.textContent = agent ? 'Listening back…' : 'Click someone to see who they have talked with.';
  if (agent) loadTalk();
}

async function loadTalk() {
  const {agent, partner, version} = view.talk;
  if (!agent || view.player || !view.engine || $('#talk-section').hidden) return;
  const fresh = version === null;
  if (!fresh && (document.hidden || (!partner && $('#talk').matches(':hover')))) return;   // unseen, or don't reorder under the pointer
  const base = view.role === 'spectator' ? 'public/conversations' : 'research/conversations';
  const query = [`agent=${encodeURIComponent(agent)}`, partner && `with=${encodeURIComponent(partner)}`,
                 !fresh && `version=${encodeURIComponent(version)}`].filter(Boolean).join('&');
  let data;
  try {
    data = await view.engine.get(`${base}?${query}`);
  } catch (error) {
    if (view.talk.agent === agent && view.talk.partner === partner && fresh) {
      $('#talk').className = 'muted';
      $('#talk').textContent = `Could not read conversations: ${error.message}`;
    }
    return;
  }
  if (view.talk.agent !== agent || view.talk.partner !== partner || data.unchanged) return;   // moved on, or nothing new
  view.talk.version = data.version;
  if (partner) renderThread(data, fresh); else renderPartners(data);
}
setInterval(loadTalk, TALK_REFRESH_MS);

const faceOf = id => view.frame?.agents.find(a => a.id === id)?.face ?? id;
const talkName = (id, names = {}) => id === NOBODY ? 'no one' : names[id] ?? nameOf(id);

function renderPartners(data) {
  const box = $('#talk'), names = {[data.agent]: data.name};
  $('#talk-count').textContent = data.lines ? String(data.lines) : '';
  if (!data.partners.length) {
    box.className = 'muted';
    box.textContent = `${talkName(data.agent, names)} has not talked with anyone yet.`;
    return;
  }
  box.className = '';
  box.replaceChildren(el('ul', {}, data.partners.map(p => {
    const known = {...names, [p.id]: p.name}, nobody = p.id === NOBODY;
    return el('li', {class: `partner${nobody ? ' nobody' : ''}`, title: 'Show the whole conversation',
                     onclick: () => openTalk(data.agent, p.id)},
      nobody ? el('span', {class: 'swatch'}) : swatch(faceOf(p.id)),
      el('span', {class: 'who'}, nobody ? 'said to no one' : talkName(p.id, known)),
      el('span', {class: 'count', title: `${p.said} said, ${p.heard} heard; last at tick ${p.last_tick}`},
         `${p.lines} line${p.lines === 1 ? '' : 's'} ›`),
      el('span', {class: 'last'}, `${talkName(p.last.speaker, known)}: “${p.last.text}”`));
  })));
}

function renderThread(data, fresh) {
  const box = $('#talk'), names = data.names || {};
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  $('#talk-count').textContent = String(data.total);
  const title = data.with === NOBODY ? `${talkName(data.agent, names)}, to no one`
                                     : `${talkName(data.agent, names)} ↔ ${talkName(data.with, names)}`;
  box.className = '';
  box.replaceChildren(
    el('div', {class: 'talk-head'},
      el('button', {type: 'button', title: 'Everyone they talked with', onclick: () => openTalk(data.agent)}, '← all'),
      el('span', {class: 'who'}, title)),
    data.total > data.lines.length && el('p', {class: 'talk-note'},
      `Showing the last ${data.lines.length} of ${data.total} lines.`),
    ...data.lines.map(line => {
      const others = line.heard_by.filter(id => id !== data.agent && id !== data.with);
      return el('div', {class: `line${line.speaker === data.agent ? ' mine' : ''}`},
        el('div', {class: 'meta'},
          el('span', {}, talkName(line.speaker, names)),
          el('span', {}, `tick ${line.tick}`),
          line.volume !== 'speak' && el('span', {class: 'vol'}, line.volume),
          others.length > 0 && el('span', {title: 'Others who heard it'},
                                  `+ ${others.map(id => talkName(id, names)).join(', ')}`)),
        el('div', {class: 'text'}, line.text));
    }));
  if (fresh || atBottom) box.scrollTop = box.scrollHeight;
}

// ---- go ---------------------------------------------------------------------------------

for (const s of document.querySelectorAll('[data-modes]')) s.hidden = true;
view.base = await engineAddress();
const researcherToken = sessionStorage.getItem(RESEARCHER_KEY);
if (researcherToken) attempt(() => asResearcher(researcherToken));
else if (new URLSearchParams(location.search).has('watch')) attempt(asSpectator);
else { openDialog(); if (location.hash === '#join') showTab('join'); }
