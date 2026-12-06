// God mode: the researcher's hand on the world, over the live true view.
//
// Every power is one call to POST research/god (commons/god.py) and is recorded
// as a god.* event that agents never read; they only meet the consequences.
// Pick a tool, then click the map. With "Look" picked, clicking selects.
import {$, el, toast, field, options, goodsText} from './ui.js';

const TOOLS = {
  look:    {label: 'Look', hint: 'Click someone to select them.'},
  admit:   {label: 'Admit a person', hint: 'Click free land to put a new person there.'},
  speak:   {label: 'Speak', hint: 'Click where the voice comes from. Whoever is in earshot hears it, with no speaker.'},
  pile:    {label: 'Goods', hint: 'Click land: goods appear on the ground.'},
  deposit: {label: 'Nature', hint: 'Click a cell: more of a natural resource grows there.'},
  animal:  {label: 'Animal', hint: 'Click land: an animal appears.'},
  fire:    {label: 'Fire', hint: 'Click land: a fire starts burning.'},
  move:    {label: 'Move selected', hint: 'Select someone with Look, then click where they should be.'},
};

export class God {
  constructor({engine, scene, config, onSaveAgent, onSelect}) {
    Object.assign(this, {engine, scene, config, onSaveAgent, onSelect});
    this.tool = 'look';
    this.selected = null;
    this.armed = null;                   // two-step confirmation for smite
    this.build();
    this.refreshStatus();
  }

  stop() {}

  async power(command) {
    try {
      const {done} = await this.engine.post('research/god', command);
      toast(command.power === 'speak' ? `Spoken. ${done.listeners} heard it (hearing can fail).` : `${command.power}: done`, 'ok');
      return done;
    } catch (error) {
      toast(error.message);
      return null;
    }
  }

  // ---- the tool panel ------------------------------------------------------------------

  build() {
    const resources = Object.keys(this.config.resources);
    const natural = ['water', 'fish', 'berries', 'wood', 'fiber', 'stone'].filter(r => resources.includes(r));
    this.inputs = {
      name: el('input', {placeholder: 'name', maxlength: 80, value: 'Newcomer'}),
      sex: el('select', {}, options(['', 'female', 'male'])),
      age: el('input', {type: 'number', min: 0, max: 100, placeholder: 'age', class: 'narrow'}),
      text: el('input', {placeholder: 'words', maxlength: 500}),
      volume: el('select', {}, options(['whisper', 'speak', 'shout'], 'shout')),
      resource: el('select', {}, options(resources, 'berries')),
      natural: el('select', {}, options(natural, 'berries')),
      amount: el('input', {type: 'number', min: 1, value: 5, class: 'narrow'}),
      species: el('select', {}, options(Object.keys(this.config.wildlife))),
      fuel: el('input', {type: 'number', min: 1, value: 256, class: 'narrow'}),
      seconds: el('input', {type: 'number', min: 0.05, max: 3600, step: 'any', class: 'narrow'}),
      code: el('input', {placeholder: 'join code (6+ chars)', autocomplete: 'off'}),
    };
    const i = this.inputs;
    this.params = {
      admit: [field('Name', i.name), field('Sex', i.sex), field('Age', i.age)],
      speak: [field('Words', i.text), field('Volume', i.volume)],
      pile: [field('Resource', i.resource), field('Amount', i.amount)],
      deposit: [field('Resource', i.natural), field('Amount', i.amount)],
      animal: [field('Species', i.species)],
      fire: [field('Fuel (ticks)', i.fuel)],
    };
    this.clockLine = el('span', {class: 'muted'});
    this.pauseButton = el('button', {type: 'button', onclick: () => this.setClock({paused: !this.clock?.paused})}, 'Pause');
    this.admissionLine = el('span', {class: 'muted'});
    this.toolBox = el('div', {class: 'tools'});
    this.paramBox = el('div', {class: 'params'});
    this.output = el('div', {class: 'output'});
    $('#god-tools').replaceChildren(
      el('h2', {}, 'God'),
      el('div', {class: 'row'}, this.pauseButton,
        el('button', {type: 'button', onclick: () => this.step()}, 'Step'),
        i.seconds, el('button', {type: 'button', onclick: () => this.setClock({tick_seconds: Number(i.seconds.value)})}, 's/tick')),
      this.clockLine,
      el('div', {class: 'row'}, i.code,
        el('button', {type: 'button', onclick: () => this.admission(i.code.value)}, 'Open'),
        el('button', {type: 'button', onclick: () => this.admission(null)}, 'Close')),
      this.admissionLine,
      this.toolBox, this.paramBox, this.output,
    );
    this.renderTools();
  }

  renderTools() {
    this.toolBox.replaceChildren(...Object.entries(TOOLS).map(([key, tool]) =>
      el('button', {type: 'button', class: key === this.tool ? 'active' : '', title: tool.hint,
        onclick: () => { this.tool = key; this.renderTools(); }}, tool.label)));
    this.paramBox.replaceChildren(el('p', {class: 'muted small'}, TOOLS[this.tool].hint), ...(this.params[this.tool] || []));
  }

  async refreshStatus() {
    try {
      const world = await new this.engine.constructor(this.engine.base, '').get('world');
      this.showClock(world.clock);
      const {open} = await this.engine.get('research/admission');
      this.admissionLine.textContent = open ? 'Joining is open (share the code).' : 'Joining is closed.';
    } catch (error) {
      toast(error.message);
    }
  }

  showClock(clock) {
    this.clock = clock;
    this.pauseButton.textContent = clock.paused ? 'Resume' : 'Pause';
    this.inputs.seconds.value = clock.tick_seconds;
    this.clockLine.textContent = clock.paused ? 'Time is stopped.' : `Time runs: ${clock.tick_seconds} s per tick.`;
  }

  async setClock(change) {
    try {
      this.showClock(await this.engine.post('clock', change));
    } catch (error) {
      toast(error.message);
    }
  }

  async step() {
    try {
      await this.engine.post('clock/step', {step: 1});
    } catch (error) {
      toast(error.message);
    }
  }

  async admission(code) {
    try {
      const {open} = await this.engine.post('research/admission', {code});
      this.admissionLine.textContent = open ? 'Joining is open (share the code).' : 'Joining is closed.';
    } catch (error) {
      toast(error.message);
    }
  }

  // ---- clicking the map ------------------------------------------------------------------

  async onClick(id, cell) {
    const {x, y} = cell, i = this.inputs;
    switch (this.tool) {
      case 'look': this.selected = id; this.onSelect(id); return;
      case 'speak':
        if (!i.text.value.trim()) { toast('Type the words first.'); return; }
        return this.power({power: 'speak', x, y, text: i.text.value, volume: i.volume.value});
      case 'pile': return this.power({power: 'pile', x, y, resources: {[i.resource.value]: Number(i.amount.value)}});
      case 'deposit': return this.power({power: 'deposit', x, y, resource: i.natural.value, amount: Number(i.amount.value)});
      case 'animal': return this.power({power: 'animal', x, y, species: i.species.value});
      case 'fire': return this.power({power: 'fire', x, y, fuel: Number(i.fuel.value)});
      case 'move':
        if (!this.selected) { toast('Select someone with Look first.'); return; }
        return this.power({power: 'move', agent: this.selected, x, y});
      case 'admit': return this.admit(x, y);
    }
  }

  async admit(x, y) {
    const i = this.inputs, body = {name: i.name.value || 'Newcomer', x, y};
    if (i.sex.value) body.sex = i.sex.value;
    if (i.age.value) body.age = Number(i.age.value);
    try {
      const result = await this.engine.post('agents', body);
      const saved = {name: result.agent.name, token: result.token, id: result.agent.id};
      this.onSaveAgent(saved);
      this.output.replaceChildren(el('p', {class: 'small'},
        `${saved.name} is in the world. Their credential is saved in this browser under "I have an agent"; `,
        el('button', {type: 'button', onclick: () => navigator.clipboard?.writeText(saved.token)
          .then(() => toast('Copied.', 'ok'))}, 'copy credential'),
        ' to give it to a player or a program.'));
    } catch (error) {
      toast(error.message);
    }
  }

  // Extra controls under the selected person (main.js draws the rest).
  selectedControls(agent) {
    if (!agent || !agent.alive) return [];
    const i = this.inputs;
    const smiteLabel = this.armed === agent.id ? 'Really strike them down?' : 'Strike down';
    return [
      el('div', {class: 'buttons'},
        el('button', {type: 'button', onclick: () => this.power({power: 'restore', agent: agent.id,
          needs: Object.fromEntries(Object.keys(agent.needs).map(n => [n, 100]))})}, 'Restore'),
        el('button', {type: 'button', title: `Give ${i.amount.value} ${i.resource.value} (set in Goods)`,
          onclick: () => this.power({power: 'give', agent: agent.id, resources: {[i.resource.value]: Number(i.amount.value)}})},
          `Give ${goodsText({[i.resource.value]: Number(i.amount.value)})}`),
        el('button', {type: 'button', class: 'danger', onclick: () => {
          if (this.armed !== agent.id) { this.armed = agent.id; this.onSelect(agent.id); return; }
          this.armed = null;
          this.power({power: 'smite', agent: agent.id});
        }}, smiteLabel)),
    ];
  }
}
