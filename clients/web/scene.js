// Draws frames. Knows nothing about where they come from (source.js) or the
// page around it (main.js). Each frame replaces the last; things that persist
// between frames (an agent, a tree) keep their sprite and glide to the new spot.
//
// A player's frame carries `visible` (what its agent sees now). Then the scene
// draws fog: black where the player has never looked, dimmed where it only
// remembers. The memory of terrain lives here and in the page, never in the engine.
/* global Phaser */
import {TILE, SHEETS, DEPOSITS, OBJECTS, ANIMALS, ACTION_ICONS, hash, pick, faceColour, personLook, personScale}
  from './sprites.js';
import * as art from './art.js';

const DEPTH = {ground: 0, season: 0.5, deposit: 1, object: 2, body: 10, night: 500, fog: 550, label: 600, bubble: 1000};
const FOG = {never: 0.94, remembered: 0.5};
const BUBBLE_MS = 3500;
const centre = cell => cell * TILE + TILE / 2;
const UNIT = TILE / art.R;                 // painted textures are R pixels per cell
const SIZE = {wood: 1.35, fish: 0.75, fiber: 0.85, stone: 0.85};       // relative to a cell
const SEASON_TINT = {winter: [0xe6efff, 0.28], autumn: [0xd98a2b, 0.10], summer: [0xfff2b0, 0.05]};

export class WorldScene extends Phaser.Scene {
  constructor(callbacks) {
    super('world');
    this.callbacks = callbacks;            // {onSelect(id, cell, screen), label(agent), onReveal(known)}
    this.layers = {deposits: new Map(), animals: new Map(), fires: new Map(), structures: new Map(),
                   piles: new Map(), writings: new Map(), agents: new Map()};
    this.selected = null;
    this.glideMs = 300;
  }

  preload() {
    for (const [key, url] of Object.entries(SHEETS)) this.load.spritesheet(key, url, {frameWidth: TILE, frameHeight: TILE});
  }

  create() {
    this.makeTextures();
    this.night = this.add.rectangle(0, 0, 10, 10, 0x0a1440, 0.45).setOrigin(0).setDepth(DEPTH.night).setVisible(false);
    this.highlight = this.add.rectangle(0, 0, TILE + 2, TILE + 2).setStrokeStyle(1, 0xffffff).setDepth(DEPTH.label).setVisible(false);
    this.cursor = this.add.rectangle(0, 0, TILE, TILE).setStrokeStyle(1, 0xf2c14e).setDepth(DEPTH.label).setVisible(false);
    this.target = this.add.rectangle(0, 0, TILE - 4, TILE - 4).setStrokeStyle(1, 0x6cc68a).setDepth(DEPTH.label).setVisible(false);
    this.fog = this.add.graphics().setDepth(DEPTH.fog);
    this.cameraControls();
    this.ready = true;
    if (this.pendingMap) this.setMap(this.pendingMap);
    if (this.pendingFrame) this.render(this.pendingFrame, {jump: true});
  }

  // ---- painted textures (art.js) ---------------------------------------------------

  paint(key, paint, size = art.R) {
    if (!this.textures.exists(key)) this.textures.addCanvas(key, art.canvas(size, size, paint));
    return key;
  }

  makeTextures() {
    for (let v = 0; v < 6; v++) this.paint(`tree${v}`, ctx => art.paintTree(ctx, v));
    this.paint('bush', ctx => art.paintBush(ctx, 9));
    this.paint('fiber', art.paintFiber);
    this.paint('stones', art.paintStones);
    this.paint('fish', art.paintFish);
    this.paint('tilled', art.paintTilled);
    for (const kind of ['hut', 'insulated_hut', 'storehouse']) this.paint(kind, ctx => art.paintHut(ctx, kind));
    this.paint('writing', art.paintWriting);
    this.paint('pile', art.paintPile);
    this.paint('remains', art.paintRemains);
    for (let f = 0; f < 3; f++) this.paint(`fire${f}`, ctx => art.paintFire(ctx, f));
    for (const kind of ['wounded', 'feverish']) this.paint(`badge:${kind}`, ctx => art.paintBadge(ctx, kind), 32);
    this.anims.create({key: 'fire', frames: [{key: 'fire0'}, {key: 'fire1'}, {key: 'fire2'}], frameRate: 6, repeat: -1});
  }

  // Animals: one texture per (species, walking step, antlers, tame).
  animalTexture(species, step, id, tame) {
    const kind = (ANIMALS[species] || ANIMALS.default).art;
    const antlers = kind === 'deer' && hash(id) % 2 === 0;
    const key = `animal:${kind}:${step}:${antlers ? 'a' : ''}:${tame ? 't' : ''}`;
    return this.paint(key, ctx => (kind === 'aurochs' ? art.paintAurochs(ctx, {step, tame}) : art.paintDeer(ctx, {step, antlers, tame})));
  }

  // People are painted on demand, one texture per distinct look (sprites.js).
  personTexture(agent) {
    const look = personLook(agent);
    return this.paint(look.key, ctx => art.paintPerson(ctx, look));
  }

  // ---- camera -----------------------------------------------------------------------

  cameraControls() {
    const cam = this.cameras.main;
    cam.setBackgroundColor('#1b1f2a');
    this.input.on('wheel', (pointer, objects, dx, dy) => {
      const zoom = Phaser.Math.Clamp(cam.zoom * (dy > 0 ? 0.85 : 1.18), 0.5, 8);
      const before = cam.getWorldPoint(pointer.x, pointer.y);
      cam.setZoom(zoom);
      const after = cam.getWorldPoint(pointer.x, pointer.y);
      cam.scrollX += before.x - after.x;
      cam.scrollY += before.y - after.y;
    });
    this.input.on('pointerdown', p => { this.drag = {x: p.x, y: p.y, sx: cam.scrollX, sy: cam.scrollY, moved: false}; });
    this.input.on('pointermove', p => {
      if (!this.drag || !p.isDown) return;
      const dx = p.x - this.drag.x, dy = p.y - this.drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) this.drag.moved = true;
      cam.scrollX = this.drag.sx - dx / cam.zoom;
      cam.scrollY = this.drag.sy - dy / cam.zoom;
    });
    this.input.on('pointerup', p => {
      if (this.drag && !this.drag.moved) this.clickAt(cam.getWorldPoint(p.x, p.y), {x: p.event.clientX, y: p.event.clientY});
      this.drag = null;
    });
    this.scale.on('resize', () => this.fit());
  }

  fit() {
    if (!this.map) return;
    if (this.followed) { this.focus(this.followed, this.followZoom); return; }
    const cam = this.cameras.main, w = this.map.width * TILE, h = this.map.height * TILE;
    cam.setZoom(Math.max(0.5, Math.min(this.scale.width / w, this.scale.height / h) * 0.95));
    cam.centerOn(w / 2, h / 2);
  }

  clickAt(point, screen) {
    const x = Math.floor(point.x / TILE), y = Math.floor(point.y / TILE);
    if (!this.map || x < 0 || y < 0 || x >= this.map.width || y >= this.map.height) return;
    let found = null;
    for (const [id, view] of this.layers.agents) {
      if (view.agent.x === x && view.agent.y === y && view.container.visible) found = id;
    }
    this.select(found);
    this.cursor.setPosition(centre(x), centre(y)).setVisible(true);
    this.callbacks.onSelect?.(found, {x, y}, screen);
  }

  showTarget(cell) {
    this.target.setVisible(Boolean(cell));
    if (cell) this.target.setPosition(centre(cell.x), centre(cell.y));
  }

  select(id) {
    this.selected = id;
    this.placeHighlight();
  }

  placeHighlight() {
    const view = this.selected && this.layers.agents.get(this.selected);
    this.highlight.setVisible(Boolean(view && view.container.visible));
    if (view) this.highlight.setPosition(view.container.x, view.container.y);
  }

  // Centre on a cell and keep following it (play mode); fit() then refits to it.
  focus(cell, zoom) {
    this.followed = cell;
    this.followZoom = zoom;
    this.cameras.main.setZoom(zoom).centerOn(centre(cell.x), centre(cell.y));
  }

  // Pan when a cell gets near the edge of the view (unless the user is dragging).
  keepInView(cell) {
    this.followed = cell;
    const view = this.cameras.main.worldView, x = centre(cell.x), y = centre(cell.y);
    const mx = view.width * 0.2, my = view.height * 0.2;
    if (this.drag || this.cameras.main.panEffect.isRunning) return;
    if (x < view.x + mx || x > view.right - mx || y < view.y + my || y > view.bottom - my) {
      this.cameras.main.pan(x, y, 500, 'Sine.easeInOut');
    }
  }

  follow(id) {
    const view = this.layers.agents.get(id);
    if (view) this.cameras.main.pan(view.container.x, view.container.y, 400, 'Sine.easeInOut');
  }

  // ---- map and frames ---------------------------------------------------------------

  setMap(map) {
    if (!this.ready) { this.pendingMap = map; return; }
    this.map = map;
    this.followed = null;
    this.glideMs = Math.min(400, map.tick_seconds * 800);
    this.known = map.terrain.map(row => [...row]);     // for players: 'unknown' until seen
    this.ground?.destroy();
    if (this.textures.exists('ground')) this.textures.remove('ground');
    this.groundTexture = this.textures.createCanvas('ground', map.width * art.R, map.height * art.R);
    this.paintGround();
    this.ground = this.add.image(0, 0, 'ground').setOrigin(0).setScale(UNIT).setDepth(DEPTH.ground);
    this.seasonTint?.destroy();
    this.seasonTint = this.add.rectangle(0, 0, map.width * TILE, map.height * TILE, 0xffffff, 0)
      .setOrigin(0).setDepth(DEPTH.season);
    this.fog.clear();
    this.night.setSize(map.width * TILE, map.height * TILE);
    this.fit();
  }

  // The ground is one painted picture of everything known, so edges blend.
  paintGround() {
    const ctx = this.groundTexture.getContext();
    art.paintGround(ctx, this.known, art.R);
    this.groundTexture.refresh();
    this.groundDirty = false;
  }

  showSeason(season) {
    const [colour, alpha] = SEASON_TINT[season] || [0xffffff, 0];
    this.seasonTint.setFillStyle(colour, alpha);
  }

  render(frame, {jump = false} = {}) {
    if (!this.ready || !this.map) { this.pendingFrame = frame; return; }
    this.frame = frame;
    this.paceGlide();
    this.night.setVisible(frame.night);
    this.showSeason(frame.season);
    if (frame.visible) this.updateFog(frame.visible);
    this.sync('deposits', frame.deposits.filter(d => DEPOSITS[d[2]]), d => `${d[0]},${d[1]},${d[2]}`,
      (d, key) => this.makeDeposit(d, key),
      (view, d) => { view.plant.setAlpha(view.plant.faint * (0.45 + 0.55 * Math.min(1, d[3] / 20))); view.soil.setVisible(Boolean(d[4])); });
    this.sync('structures', frame.structures, s => s[0],
      s => this.add.image(centre(s[2]), centre(s[3]) + TILE / 2, OBJECTS[s[1]] || OBJECTS.hut).setScale(UNIT * 1.15)
             .setOrigin(0.5, 0.92).setDepth(DEPTH.object + s[3] / 100),
      (img, s) => img.setAlpha(s[4] ? 1 : 0.5));
    this.sync('fires', frame.fires, f => `${f[0]},${f[1]}`,
      f => this.add.sprite(centre(f[0]), centre(f[1]), 'fire0').setScale(UNIT).play('fire').setDepth(DEPTH.object + 0.5));
    this.sync('piles', frame.piles, p => `${p[0]},${p[1]}`,
      p => this.add.image(centre(p[0]) + 4, centre(p[1]) + 3, OBJECTS.pile).setScale(UNIT * 0.6).setDepth(DEPTH.object));
    this.sync('writings', frame.writings, w => `${w[0]},${w[1]}`,
      w => this.add.image(centre(w[0]) - 4, centre(w[1]) - 3, OBJECTS.writing).setScale(UNIT * 0.7).setDepth(DEPTH.object));
    this.sync('animals', frame.animals, a => a[0],
      a => this.add.image(centre(a[2]), centre(a[3]), this.animalTexture(a[1], 0, a[0], a[4]))
             .setScale(UNIT * (ANIMALS[a[1]] || ANIMALS.default).scale),
      (img, a) => this.moveAnimal(img, a, jump));
    this.syncAgents(frame.agents, jump);
    for (const s of frame.speech) this.bubble(s);
    this.placeHighlight();
  }

  makeDeposit(d, key) {
    const x = centre(d[0]), y = centre(d[1]);
    const soil = this.add.image(x, y, 'tilled').setScale(UNIT).setDepth(DEPTH.deposit - 0.01).setVisible(false);
    const tall = d[2] === 'wood', h = hash(key), size = SIZE[d[2]] || 1;
    const jx = tall ? 0 : ((h % 7) - 3) * 0.8, jy = tall ? 0 : (((h >> 3) % 5) - 2) * 0.8;   // break up the grid
    const plant = this.add.image(x + jx, y + TILE / 2 + jy, pick(DEPOSITS[d[2]], key)).setOrigin(0.5, 1)
      .setScale(UNIT * size).setFlipX(Boolean((h >> 6) & 1))
      .setDepth(tall ? DEPTH.body + d[1] / 100 - 0.002 : DEPTH.deposit);
    plant.faint = d[2] === 'fish' ? 0.6 : 1;
    return {plant, soil, destroy() { plant.destroy(); soil.destroy(); }};
  }

  // Animals face the way they walk and step their legs while moving.
  moveAnimal(img, a, jump) {
    const x = centre(a[2]), y = centre(a[3]);
    const moving = img.x !== x || img.y !== y;
    if (x !== img.x) img.setFlipX(x > img.x);            // the art faces left
    img.step = moving ? 1 - (img.step || 0) : 0;
    img.setTexture(this.animalTexture(a[1], img.step, a[0], a[4]));
    this.glide(img, x, y, jump, DEPTH.body + a[3] / 100);
  }

  // Reveal newly seen terrain, then shade what is not in sight right now.
  updateFog(visible) {
    let revealed = false;
    this.fog.clear();
    visible.forEach((row, y) => row.forEach((cell, x) => {
      if (cell !== 'unknown' && this.known[y][x] !== cell) {
        this.known[y][x] = cell;
        revealed = true;
      }
      if (cell === 'unknown') {
        this.fog.fillStyle(0x05070c, this.known[y][x] === 'unknown' ? FOG.never : FOG.remembered);
        this.fog.fillRect(x * TILE, y * TILE, TILE, TILE);
      }
    }));
    if (revealed) {
      this.callbacks.onReveal?.(this.known);
      if (!this.groundDirty) { this.groundDirty = true; this.time.delayedCall(400, () => this.paintGround()); }
    }
  }

  // Keep one display object per key: create new ones, update all, destroy the gone.
  sync(layer, items, keyOf, create, update) {
    const views = this.layers[layer], seen = new Set();
    for (const item of items) {
      const key = keyOf(item);
      seen.add(key);
      if (!views.has(key)) views.set(key, create(item, key));
      update?.(views.get(key), item);
    }
    for (const [key, view] of views) if (!seen.has(key)) { view.destroy(); views.delete(key); }
  }

  // Glide for most of the gap between frames, so fast clocks don't pile up tweens.
  paceGlide() {
    const now = performance.now();
    if (this.lastFrameAt) this.glideMs = Math.min(400, 0.8 * (now - this.lastFrameAt));
    this.lastFrameAt = now;
  }

  glide(object, x, y, jump, depth) {
    object.setDepth(depth);
    if (object.x === x && object.y === y) return;
    this.tweens.killTweensOf(object);
    if (jump || this.glideMs < 30) { object.setPosition(x, y); return; }
    this.tweens.add({targets: object, x, y, duration: this.glideMs, ease: 'Sine.easeInOut'});
  }

  // ---- agents -----------------------------------------------------------------------

  syncAgents(agents, jump) {
    const views = this.layers.agents, seen = new Set(), byId = new Map(agents.map(a => [a.id, a]));
    for (const agent of agents) {
      seen.add(agent.id);
      if (!views.has(agent.id)) views.set(agent.id, this.makeAgent(agent));
      const view = views.get(agent.id);
      view.agent = agent;
      const label = (this.callbacks.label ? this.callbacks.label(agent) : agent.name) || '';
      if (view.name.text !== label) view.name.setText(label);
      const carrier = agent.carried_by && byId.get(agent.carried_by);
      view.container.setVisible(!carrier);
      this.dressAgent(view, agent, agents);
      this.glide(view.container, centre(agent.x), centre(agent.y), jump, DEPTH.body + agent.y / 100 + 0.001);
    }
    for (const [id, view] of views) if (!seen.has(id)) { view.container.destroy(); views.delete(id); }
  }

  makeAgent(agent) {
    const colour = faceColour(agent.face);
    const ring = this.add.ellipse(0, 6.5, 12, 4.5, colour, 0.75);
    const body = this.add.image(0, 0, this.personTexture(agent));
    const name = this.add.text(0, -12, agent.name || '·', {fontFamily: 'monospace', fontSize: '24px', color: '#ffffff',
      stroke: '#000000', strokeThickness: 5}).setOrigin(0.5, 1).setScale(0.3);
    name.setColor('#' + colour.toString(16).padStart(6, '0'));
    const icon = this.add.image(7, -7, 'town', 130).setScale(0.5).setVisible(false);
    const zzz = this.add.text(5, -10, 'z', {fontFamily: 'monospace', fontSize: '24px', color: '#cfe3ff',
      stroke: '#000', strokeThickness: 4}).setScale(0.25).setVisible(false);
    const baby = this.add.ellipse(-6, 2, 5, 5, 0xffd9b0).setStrokeStyle(1, 0x7a4a2a).setVisible(false);
    const wounded = this.add.image(-6, -8, 'badge:wounded').setScale(0.2).setVisible(false);
    const feverish = this.add.image(-6, -3, 'badge:feverish').setScale(0.2).setVisible(false);
    const container = this.add.container(centre(agent.x), centre(agent.y), [ring, body, baby, wounded, feverish, icon, zzz, name]);
    return {container, ring, body, name, icon, zzz, baby, wounded, feverish, agent};
  }

  dressAgent(view, agent, agents) {
    const dead = !agent.alive;
    const scale = personScale(agent) * UNIT * 1.1;
    if (dead) view.body.setTexture(OBJECTS.remains).setScale(UNIT).setAngle(0).setOrigin(0.5).setY(0);
    else if (agent.asleep) view.body.setTexture(this.personTexture(agent)).setScale(scale).setAngle(90).setOrigin(0.5).setY(2);
    else view.body.setTexture(this.personTexture(agent)).setScale(scale).setAngle(0).setOrigin(0.5, 1).setY(TILE / 2);   // standing on the ground
    view.wounded.setVisible(!dead && Boolean(agent.wounded));
    view.feverish.setVisible(!dead && Boolean(agent.feverish));
    view.ring.setVisible(!dead);
    view.body.setAlpha(dead ? 0.8 : 1);
    view.name.setAlpha(dead ? 0.5 : 1);
    view.zzz.setVisible(agent.asleep);
    view.baby.setVisible(agents.some(a => a.carried_by === agent.id && a.alive));
    const glyph = !dead && !agent.asleep && agent.action && ACTION_ICONS[agent.action];
    view.icon.setVisible(Boolean(glyph));
    if (glyph) {
      if (glyph[0] === 'generated') view.icon.setTexture(glyph[1]).setScale(UNIT * 0.5);
      else view.icon.setTexture(glyph[0], glyph[1]).setScale(0.5);
    }
  }

  bubble(sound) {
    const view = this.layers.agents.get(sound.source);
    const x = view ? view.container.x : centre(sound.x), y = (view ? view.container.y : centre(sound.y)) - 16;
    const size = {whisper: 20, speak: 24, shout: 30}[sound.volume] || 24;
    const bodiless = !sound.source;              // a voice with no speaker in sight (or god)
    const words = sound.text.length > 60 ? sound.text.slice(0, 57) + '…' : sound.text;
    const text = this.add.text(x, y, sound.volume === 'shout' ? words.toUpperCase() : words, {
      fontFamily: 'monospace', fontSize: `${size}px`, color: sound.volume === 'whisper' ? '#555' : '#111',
      backgroundColor: bodiless ? '#f6e3a1' : '#fffbe8', padding: {x: 8, y: 4}, wordWrap: {width: 520},
      fontStyle: bodiless ? 'italic' : 'normal',
    }).setOrigin(0.5, 1).setScale(0.25).setDepth(DEPTH.bubble);
    this.tweens.add({targets: text, y: y - 6, alpha: 0, delay: BUBBLE_MS * 0.7, duration: BUBBLE_MS * 0.3,
      onComplete: () => text.destroy()});
  }
}
