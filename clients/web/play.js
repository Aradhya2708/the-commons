// Play mode: you are one person in the world, and you know only what they sense.
//
// Everything here goes through the agent's own credential and the same API any
// programmed brain uses (POST actions). This page is just a brain with a human
// in it. What it remembers (the map it has seen, the names you give to faces)
// is kept in this browser, never in the engine: memory is the player's business.
//
// Controls: arrow keys / WASD step; click the map for what you can do there;
// type in the box to speak or write.
import {$, el, toast, showMenu, bars, rows, goodsText, field, options} from './ui.js';

const STEP_KEYS = {ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0],
                   w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0]};

export class Player {
  constructor({engine, scene, me, config, onSaveAgent, onSignOut}) {
    Object.assign(this, {engine, scene, me, config, onSaveAgent, onSignOut});
    this.frame = null;
    this.target = null;                  // a cell to walk to, one step at a time
    this.selection = null;               // {id, cell}
    this.names = load(`commons-names-${me}`, {});
    this.onKey = event => this.key(event);
    document.addEventListener('keydown', this.onKey);
    $('#say-form').onsubmit = event => { event.preventDefault(); this.speak(); };
  }

  stop() {
    document.removeEventListener('keydown', this.onKey);
    this.scene.showTarget(null);
  }

  // ---- what the scene and the log ask of us -------------------------------------------

  label(agent) {
    if (agent.id === this.me) return agent.name || 'you';
    return this.names[agent.face] || '';
  }

  nameOf(handle) {
    if (!handle) return 'a voice';
    if (handle === this.me) return 'you';
    return this.names[handle] || `someone (${handle.slice(0, 4)})`;
  }

  describe(event) {
    const d = event.data || {};
    if (event.kind === 'action.completed' && event.actor === this.me) {
      if (d.status !== 'succeeded') return ['muted', `Your ${d.type} ${d.status}${d.reason ? `: ${d.reason}` : ''}`];
      if (d.type === 'read') return ['', `You read: “${d.result?.text ?? ''}”`];
      if (d.type === 'say') return ['', `You ${d.result?.volume === 'shout' ? 'shout' : d.result?.volume === 'whisper' ? 'whisper' : 'say'}: “${d.result?.text ?? ''}”`];
      if (d.type === 'write') return ['', `You write: “${d.result?.text ?? ''}”`];
      if (d.type === 'move' || d.type === 'look') return null;
      return ['', `You ${d.type}${d.result?.resource ? ` ${d.result.amount ?? ''} ${d.result.resource}` : ''}`];
    }
    if (event.kind === 'action.completed') return ['muted', `${this.nameOf(event.actor)} ${d.type}`];
    if (event.kind === 'birth') return ['birth', event.actor === this.me ? 'You gave birth' : `${this.nameOf(event.actor)} gave birth`];
    if (event.kind === 'death') return ['death', event.actor === this.me ? `You died (${d.cause})` : `${this.nameOf(event.actor)} died`];
    if (event.kind === 'predator.attack') return ['death', `A ${d.species} attacked ${this.nameOf(event.actor)}`];
    if (event.kind === 'illness.started') return ['muted', 'You have a fever. Physical work is harder.'];
    if (event.kind === 'illness.recovered') return ['', 'Your fever has passed.'];
    if (event.kind === 'pregnancy.noticed') return ['birth', 'You are pregnant'];
    return null;
  }

  heard(sound) {
    return [sound.source ? '' : 'voice', `${this.nameOf(sound.source)}${sound.volume === 'shout' ? ' shouts' : sound.volume === 'whisper' ? ' whispers' : ''}: “${sound.text}”`];
  }

  // ---- each frame -----------------------------------------------------------------------

  update(frame) {
    this.frame = frame;
    this.self = frame.agents.find(a => a.id === this.me);
    if (this.self && !this.centred && this.scene.map) { this.scene.focus(this.self, 3); this.centred = true; }
    else if (this.self) this.scene.keepInView(this.self);
    this.renderMe();
    this.walk();
  }

  busy() {
    return this.frame?.tasks?.length > 0;
  }

  // say: 'all' (success and errors), 'errors', or 'nothing'
  async act(command, say = 'all') {
    try {
      const {result} = await this.engine.post('actions', command);
      if (say === 'all') toast(`${command.type}: under way, done at tick ${result.finishes_tick}`, 'ok');
      return true;
    } catch (error) {
      if (say !== 'nothing') toast(error.message);
      return false;
    }
  }

  key(event) {
    if (event.target.closest('input, textarea, select') || event.ctrlKey || event.metaKey) return;
    const step = STEP_KEYS[event.key] || STEP_KEYS[event.key.toLowerCase?.()];
    if (!step) return;
    event.preventDefault();
    this.setTarget(null);
    this.act({type: 'move', dx: step[0], dy: step[1]}, 'errors');
  }

  setTarget(cell) {
    this.target = cell;
    this.scene.showTarget(cell);
  }

  // Walk towards the target one step whenever idle. A convenience of this page,
  // not a power of the body: it only ever sends ordinary move actions.
  async walk() {
    const me = this.self, goal = this.target;
    if (!goal || !me || !me.alive || me.asleep || this.busy() || this.walking) return;
    if (me.x === goal.x && me.y === goal.y) { this.setTarget(null); return; }
    const dx = Math.sign(goal.x - me.x), dy = Math.sign(goal.y - me.y);
    const steps = Math.abs(goal.x - me.x) >= Math.abs(goal.y - me.y)
      ? [[dx, 0], [0, dy]] : [[0, dy], [dx, 0]];
    this.walking = true;
    let moved = false;
    for (const [sx, sy] of steps) {
      if (!sx && !sy) continue;
      if (await this.act({type: 'move', dx: sx, dy: sy}, 'nothing')) { moved = true; break; }
    }
    this.walking = false;
    if (!moved) { toast('The way is blocked.'); this.setTarget(null); }
  }

  speak() {
    const text = $('#say-text').value.trim(), how = $('#say-volume').value;
    if (!text) return;
    const command = how === 'write' ? {type: 'write', text} : {type: 'say', text, volume: how};
    this.act(command).then(ok => { if (ok) $('#say-text').value = ''; });
  }

  // ---- your own body ----------------------------------------------------------------------

  renderMe() {
    const me = this.self, box = $('#me');
    if (!me) { box.replaceChildren(el('h2', {}, 'You'), el('p', {class: 'muted'}, 'Not in sight of your own senses.')); return; }
    if (!me.alive) {
      box.replaceChildren(el('h2', {}, me.name || 'You'), el('p', {class: 'death'}, 'You have died.'),
        el('button', {type: 'button', onclick: () => this.onSignOut()}, 'Play someone else'));
      return;
    }
    const task = this.frame.tasks[0];
    const doing = me.asleep ? 'asleep' : task ? `${task.type} (done in ${task.finishes_tick - this.frame.t} ticks)` : 'idle';
    const carrying = this.frame.agents.find(a => a.carried_by === this.me);
    box.replaceChildren(
      el('h2', {}, me.name || 'You'),
      el('dl', {}, rows([
        ['body', `${me.sex}, ${Math.floor(me.age)} y, ${me.height_cm} cm, ${me.build}`],
        ['doing', doing],
        me.fever && ['health', 'fever'],
        ['at', `${me.x}, ${me.y}`],
        ['load', `${round(me.carrying.load)} / ${round(me.carrying.capacity)}`],
        me.pregnancy && ['', `pregnant, due in ${Math.round((me.pregnancy.due_tick - this.frame.t) / this.config.time.ticks_per_day)} days`],
        carrying && ['', `carrying ${this.label(carrying) || 'a child'}`],
      ]), bars(me.needs)),
      el('h3', {}, 'Carried'),
      this.inventory(me),
      el('h3', {}, 'Here'),
      el('div', {class: 'buttons'},
        this.button('Sleep', {type: 'sleep', ticks: this.config.action_rules.sleep.duration}),
        this.button('Look around', {type: 'look'}),
        me.inventory.wood && this.button('Light fire (1 wood)', {type: 'fire', amount: 1}),
        carrying && this.button('Put down', {type: 'put_down'}),
        ...Object.entries(this.config.buildings).filter(([, r]) => !r.upgrades_from)
          .map(([kind, r]) => this.button(`Build ${kind}`, {type: 'build', building: kind}, goodsText(r.materials)))),
      el('h3', {}, 'Make'),
      el('div', {class: 'buttons'}, ...Object.entries(this.config.tools)
        .map(([tool, t]) => {
          const skills = Object.entries(t.minimum_skills || {});
          const locked = skills.some(([skill, level]) => me.skills[skill] < level);
          const requirements = skills.map(([skill, level]) => `${skill} ${level}`).join(', ');
          const success = Object.keys(t.boosts || {}).map(skill => `better ${skill} odds`);
          const speed = Object.keys(t.speed || {}).map(skill => `faster ${skill}`);
          const hint = [goodsText(t.materials), requirements, ...success, ...speed].filter(Boolean).join(' · ');
          return this.button(tool.replaceAll('_', ' '), {type: 'craft', tool}, hint, locked);
        })),
      el('details', {}, el('summary', {}, 'Skills'),
        el('dl', {}, rows(Object.entries(me.skills).map(([k, v]) => [k, round(v)])))),
    );
  }

  inventory(me) {
    const goods = Object.entries(me.inventory);
    if (!goods.length) return el('p', {class: 'muted'}, 'nothing');
    return el('ul', {class: 'goods'}, goods.map(([resource, amount]) => {
      const need = this.config.resources[resource]?.need;
      return el('li', {}, `${resource} ${amount}`,
        need && this.button(need === 'water' ? 'drink' : 'eat', {type: 'consume', resource, amount: 1}),
        this.button('drop', {type: 'drop', resources: {[resource]: amount}}));
    }));
  }

  button(label, command, hint, locked = false) {
    return el('button', {type: 'button', title: hint, disabled: locked, onclick: () => this.act(command)}, label);
  }

  // ---- clicking the map -------------------------------------------------------------------

  onClick(id, cell, screen) {
    this.selection = {id, cell};
    const me = this.self, f = this.frame;
    if (!me || !f) return;
    const reach = Math.abs(cell.x - me.x) + Math.abs(cell.y - me.y);
    const here = (x, y) => x === cell.x && y === cell.y;
    const near = reach <= 1, items = [];
    const other = id && id !== this.me ? f.agents.find(a => a.id === id) : null;
    if (other) {
      items.push([`Look at ${this.label(other) || 'this person'}`, () => this.renderSelected()]);
      if (other.alive && near) {
        if (other.stage === 'infant') {
          items.push(['Carry', () => this.act({type: 'carry', child: other.id})]);
          items.push(['Nurse', () => this.act({type: 'nurse', child: other.id})]);
        } else {
          items.push(['Strike', () => this.act({type: 'strike', target: other.id})]);
          if (other.stage === 'adult') items.push(['Intimacy', () => this.act({type: 'intimacy', partner: other.id})]);
        }
      }
      items.push(null);
    }
    if (!(me.x === cell.x && me.y === cell.y) && this.scene.known?.[cell.y]?.[cell.x] !== 'water') {
      items.push(['Walk here', () => this.setTarget(cell)]);
    }
    if (near) {
      for (const [x, y, resource, amount] of f.deposits) if (here(x, y)) {
        const n = Math.min(this.config.gather_limit, amount);
        items.push([`Gather ${resource} ×${n}`, () => this.act({type: 'gather', resource, amount: n, x, y})]);
      }
      for (const [animal, species, x, y] of f.animals) if (here(x, y)) {
        const dangerous = this.config.wildlife[species]?.predator;
        items.push([`Hunt the ${species}${dangerous ? ' (predator)' : ''}`, () => this.act({type: 'hunt', animal})]);
      }
      for (const [x, y, goods] of f.piles) if (here(x, y)) for (const [resource, amount] of Object.entries(goods)) {
        items.push([`Pick up ${resource} ×${amount}`, () => this.act({type: 'pick_up', x, y, resources: {[resource]: amount}})]);
      }
      for (const [x, y, writing] of f.writings) if (here(x, y)) {
        items.push(['Read the writing', () => this.act({type: 'read', writing})]);
      }
      for (const [structure, kind, x, y, complete] of f.structures) if (here(x, y)) {
        if (!complete) items.push([`Work on the ${kind}`, () => this.act({type: 'work', structure})]);
        for (const [next, recipe] of Object.entries(this.config.buildings)) {
          if (complete && recipe.upgrades_from === kind) {
            items.push([`Upgrade to ${next}`, () => this.act({type: 'upgrade', structure, building: next}), goodsText(recipe.materials)]);
          }
        }
      }
    } else if (items.length === 0 || (items.length === 1 && !other)) {
      items.push(['(too far to do more: walk closer)', () => {}]);
    }
    this.renderSelected();
    showMenu(screen, other ? (this.label(other) || 'Someone') : `Cell ${cell.x}, ${cell.y}`, items);
  }

  // ---- the selected person -----------------------------------------------------------------

  renderSelected() {
    const box = $('#selected'), f = this.frame, sel = this.selection;
    const other = sel?.id && sel.id !== this.me && f?.agents.find(a => a.id === sel.id);
    if (!other) {
      box.className = 'muted';
      box.textContent = sel ? `Cell ${sel.cell.x}, ${sel.cell.y}` : 'Click someone or somewhere on the map.';
      return;
    }
    box.className = '';
    const me = this.self, near = me && Math.abs(other.x - me.x) + Math.abs(other.y - me.y) <= this.config.exchange_radius;
    const nickname = el('input', {value: this.names[other.face] || '', placeholder: 'a name for this face', maxlength: 40});
    const give = el('select', {}, options(Object.keys(me?.inventory || {})));
    const giveAmount = el('input', {type: 'number', min: 1, value: 1, class: 'narrow'});
    const take = el('select', {}, options(Object.keys(this.config.resources)));
    const takeAmount = el('input', {type: 'number', min: 1, value: 1, class: 'narrow'});
    const childName = el('input', {placeholder: 'their name', maxlength: 80});
    box.replaceChildren(
      el('dl', {}, rows([
        ['looks', `${other.sex}, about ${other.age} y, ${other.height_cm} cm, ${other.build}`],
        ['state', !other.alive ? 'dead' : other.asleep ? 'asleep' : 'awake'],
        other.pregnant && ['', 'visibly pregnant'],
        ['face', other.face.slice(0, 12)],
      ])),
      el('form', {class: 'row', onsubmit: e => { e.preventDefault(); this.rename(other.face, nickname.value); }},
        nickname, el('button', {}, 'Remember')),
      other.alive && near && other.stage !== 'infant' && el('div', {class: 'row'},
        give, giveAmount, el('button', {type: 'button', onclick: () => give.value &&
          this.act({type: 'transfer', to: other.id, resources: {[give.value]: Number(giveAmount.value)}})}, 'Give')),
      other.alive && near && other.stage !== 'infant' && el('div', {class: 'row'},
        take, takeAmount, el('button', {type: 'button', onclick: () =>
          this.act({type: 'take', target: other.id, resources: {[take.value]: Number(takeAmount.value)}})}, 'Take')),
      other.alive && other.stage === 'infant' && el('div', {class: 'row'},
        childName, el('button', {type: 'button', onclick: () => this.claim(other, childName.value)}, 'Raise as a player')),
    );
  }

  rename(face, name) {
    if (name.trim()) this.names[face] = name.trim();
    else delete this.names[face];
    localStorage.setItem(`commons-names-${this.me}`, JSON.stringify(this.names));
    toast(name.trim() ? `You will know this face as ${name.trim()}.` : 'Forgotten.', 'ok');
  }

  // An unclaimed baby next to you can become a new player's person (maybe yours).
  async claim(child, name) {
    try {
      const result = await this.engine.post('agents/claim', {child: child.id, name: name || 'Child'});
      this.onSaveAgent({name: result.agent.name, token: result.token, id: result.agent.id});
      toast(`Claimed. ${result.agent.name} is saved under "I have an agent".`, 'ok');
    } catch (error) {
      toast(error.message);
    }
  }
}

function round(n) {
  return Math.round(n * 10) / 10;
}

function load(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
