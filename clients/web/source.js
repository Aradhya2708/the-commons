// Talking to the engine. Frames come from one of two sources, same output:
// each calls onFrame(frame) with one frame at a time.
//   Live    follows a stream (server-sent events read with fetch, so the token
//           travels in a header, never in a URL): the true world for a researcher
//           ('research/stream'), or one agent's senses for a player ('stream').
//   Replay  pages through recorded frames and plays them at a chosen speed.

export class Engine {
  constructor(base, token) {
    this.base = base;
    this.token = token;
  }

  async get(path) {
    return this.call(path);
  }

  async post(path, data) {
    return this.call(path, {method: 'POST', body: JSON.stringify(data),
                            headers: {...this.headers(), 'Content-Type': 'application/json'}});
  }

  async call(path, options = {headers: this.headers()}) {
    let response;
    try {
      response = await fetch(`${this.base}/api/v1/${path}`, options);
    } catch {
      throw new Error('Cannot reach the engine. Is it running?');
    }
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
    return body;
  }

  headers() {
    return this.token ? {Authorization: `Bearer ${this.token}`} : {};
  }

  map() { return this.get('research/map'); }
  frames(from, count) { return this.get(`research/frames?from=${from}&count=${count}`); }
}

export class Live {
  constructor(engine, onFrame, onStatus, path = 'research/stream') {
    Object.assign(this, {engine, onFrame, onStatus, path, stopped: false});
  }

  async start() {
    while (!this.stopped) {
      this.controller = new AbortController();
      try {
        const response = await fetch(`${this.engine.base}/api/v1/${this.path}`,
          {headers: this.engine.headers(), signal: this.controller.signal});
        if (response.status === 401) { this.onStatus('credential refused'); return; }
        if (!response.ok) throw new Error((await response.json()).error || `HTTP ${response.status}`);
        this.onStatus('live');
        await this.read(response.body.getReader());
      } catch (error) {
        if (this.stopped) return;
        this.onStatus(`reconnecting (${error.message})`);
        await new Promise(resolve => setTimeout(resolve, 2000));
      }
    }
  }

  async read(reader) {
    const decoder = new TextDecoder();
    let buffer = '';
    for (;;) {
      const {value, done} = await reader.read();
      if (done) throw new Error('stream ended');
      buffer += decoder.decode(value, {stream: true});
      let end;
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const message = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (message.startsWith('data: ')) this.onFrame(JSON.parse(message.slice(6)));
      }
    }
  }

  stop() {
    this.stopped = true;
    this.controller?.abort();
  }
}

export class Replay {
  static PAGE = 512;

  constructor(engine, onFrame, onStatus) {
    Object.assign(this, {engine, onFrame, onStatus});
    this.cache = new Map();          // tick -> frame
    this.loading = new Set();        // page starts being fetched
    this.tick = 0;
    this.speed = 8;                  // ticks per second
    this.playing = false;
    this.first = 0;
    this.last = 0;
  }

  async start() {
    await this.refreshRange();
    this.tick = this.first;
    await this.seek(this.first);
    this.timer = setInterval(() => this.step(), 50);
  }

  async refreshRange() {
    const head = await this.engine.frames(0, 1);
    if (head.first === null) throw new Error('No recorded frames (was the engine started with --no-record?)');
    this.first = head.first;
    this.last = head.last;
  }

  async load(tick) {
    const page = this.first + Math.floor((tick - this.first) / Replay.PAGE) * Replay.PAGE;
    if (this.cache.has(page) || this.loading.has(page)) return;
    this.loading.add(page);
    try {
      const result = await this.engine.frames(page, Replay.PAGE);
      this.last = result.last;
      for (const frame of result.frames) this.cache.set(frame.t, frame);
    } finally {
      this.loading.delete(page);
    }
    if (this.cache.size > Replay.PAGE * 8) this.evict();
  }

  evict() {
    for (const t of this.cache.keys()) if (Math.abs(t - this.tick) > Replay.PAGE * 3) this.cache.delete(t);
  }

  async seek(tick) {
    this.tick = Math.max(this.first, Math.min(this.last, Math.round(tick)));
    await this.load(this.tick);
    this.show();
  }

  show() {
    const frame = this.cache.get(this.tick);
    if (frame) this.onFrame(frame, {jump: true});
    this.onStatus(this.playing ? `playing ×${this.speed}` : 'paused');
  }

  step() {
    if (!this.playing) return;
    this.carry = (this.carry || 0) + this.speed * 0.05;
    const advance = Math.floor(this.carry);
    if (!advance) return;
    this.carry -= advance;
    const target = Math.min(this.last, this.tick + advance);
    if (!this.cache.has(target)) {                 // not fetched yet: wait for it
      this.load(target);
      if (target >= this.last) this.refreshRange();
      return;
    }
    this.tick = target;
    this.onFrame(this.cache.get(target), {jump: advance > 4});
    this.load(target + Replay.PAGE / 2);            // read ahead
    if (this.tick >= this.last) this.refreshRange();
  }

  stop() {
    clearInterval(this.timer);
  }
}

// The public spectator feed: recorded true frames, delayed by the host (serve.py)
// so watching cannot help anyone playing. Plays them at the world's own pace.
export class Delayed {
  constructor(engine, onFrame, onStatus, tickSeconds = 1) {
    Object.assign(this, {engine, onFrame, onStatus, tickSeconds});
    this.queue = [];
    this.cursor = null;
  }

  async start() {
    const head = await this.engine.get('public/frames?from=999999999&count=1');
    this.cursor = Math.max(0, head.newest - 2);
    this.delay = head.delay;
    await this.fetch();
    this.poller = setInterval(() => this.fetch().catch(e => this.onStatus(`reconnecting (${e.message})`)), 2000);
    this.player = setInterval(() => this.play(), 100);
  }

  async fetch() {
    const batch = await this.engine.get(`public/frames?from=${this.cursor}&count=128`);
    for (const frame of batch.frames) this.queue.push(frame);
    if (batch.frames.length) this.cursor = batch.frames[batch.frames.length - 1].t + 1;
    this.delay = batch.delay ?? this.delay;                 // the researcher may change it while we watch
    const hours = Math.round((this.delay || 0) / 1024 * 24);
    this.onStatus(this.delay === 0 ? 'watching live' : hours >= 1 ? `watching, ${hours} in-world hours behind`
      : 'watching, a little behind');
  }

  play() {
    if (!this.queue.length) return;
    const now = performance.now();
    if (this.queue.length > 64) {                         // fell behind: jump close to the newest
      this.queue.splice(0, this.queue.length - 8);
      this.onFrame(this.queue.shift(), {jump: true});
      this.last = now;
    } else if (!this.last || now - this.last >= (this.queue.length > 2 ? 250 : this.tickSeconds * 1000)) {   // catch up quickly
      this.onFrame(this.queue.shift());
      this.last = now;
    }
  }

  stop() {
    clearInterval(this.poller);
    clearInterval(this.player);
  }
}
