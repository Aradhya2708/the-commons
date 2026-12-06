const canvas = document.querySelector('#world');
const ctx = canvas.getContext('2d');
let cursor = 0;
let engine = null;                     // the engine's address, from /engine.json (python -m clients console)
fetch('/engine.json').then(r => r.json()).then(c => { engine = c.engine; });
const feed = [];
const palette = ['#acd48b', '#d8ae79', '#8ebdcd', '#c39cd1', '#d1cc89'];
function color(name) { let n = 0; for (const c of name) n = (n * 31 + c.charCodeAt(0)) >>> 0; return palette[n % palette.length]; }
function entry(parent, text, detail) {
  const row = document.createElement('div'); row.className = 'entry';
  const title = document.createElement('div'); title.textContent = text; row.append(title);
  if (detail) { const small = document.createElement('small'); small.textContent = detail; row.append(small); }
  parent.append(row);
}
// Agents see others only as bodies; a name appears only for agents you are viewing as yourself or as researcher.
function describe(a, key) {
  if (a.name) return a.name;
  const status = [a.asleep && 'asleep', a.pregnant && 'pregnant', a.carried_by && 'carried', a.alive === false && 'dead'].filter(Boolean).join(', ');
  return `${a.sex}, ~${Math.floor(a.age)}y, ${a.build}, ${a.height_cm}cm, face ${(a.face||key||'').slice(0,6)}${status ? ' · ' + status : ''}`;
}
window.commonsDescribe = describe;
function empty(parent, text) { const p = document.createElement('p'); p.className = 'empty'; p.textContent = text; parent.append(p); }
function render(state) {
  window.dispatchEvent(new CustomEvent('commons:world', {detail: state}));
  const size = 32;
  canvas.width = state.config.width * size; canvas.height = state.config.height * size;
  ctx.fillStyle = '#202e24'; ctx.fillRect(0, 0, canvas.width, canvas.height);
  const terrainColors={grass:'#344a30',forest:'#203e2c',water:'#27576b',meadow:'#62613a',rock:'#535d58',unknown:'#101914'};
  for(let y=0;y<state.terrain.length;y++) for(let x=0;x<state.terrain[y].length;x++) {
    const habitat=state.terrain[y][x];ctx.fillStyle=terrainColors[habitat];ctx.fillRect(x*size,y*size,size,size);
    if(habitat==='forest'){ctx.fillStyle='#172d1f';ctx.fillRect(x*size+14,y*size+16,5,13);ctx.fillStyle='#47734a';ctx.fillRect(x*size+7,y*size+5,20,15);}
    if(habitat==='water'){ctx.fillStyle='#438097';ctx.fillRect(x*size+6,y*size+18,16,2);}
  }
  ctx.strokeStyle = '#2b3a2d'; ctx.lineWidth = 1;
  for (let x=0;x<=canvas.width;x+=size) { ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,canvas.height);ctx.stroke(); }
  for (let y=0;y<=canvas.height;y+=size) { ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(canvas.width,y);ctx.stroke(); }
  for (const d of state.deposits) {
    const x=d.x*size, y=d.y*size;
    ctx.globalAlpha = d.amount ? 1 : .2; ctx.fillStyle=color(d.resource);
    ctx.fillRect(x+3,y+3,5,5);
    ctx.globalAlpha=1;ctx.fillStyle='#0d1712';ctx.fillRect(x+5,y+26,22,3);
    ctx.fillStyle=color(d.resource);ctx.fillRect(x+5,y+26,22*d.amount/Math.max(1,state.config.resources[d.resource].capacity),3);
  }
  for(const s of Object.values(state.structures)) {
    const x=s.x*size,y=s.y*size;ctx.globalAlpha=s.complete?1:.45;
    ctx.fillStyle=s.kind==='hut'?'#b88d5c':'#c8b999';ctx.fillRect(x+5,y+12,22,17);
    ctx.fillStyle='#6b4631';ctx.beginPath();ctx.moveTo(x+2,y+13);ctx.lineTo(x+16,y+2);ctx.lineTo(x+30,y+13);ctx.fill();ctx.fillStyle='#22291e';ctx.fillRect(x+13,y+20,6,9);ctx.globalAlpha=1;
  }
  for(const p of Object.values(state.piles||{})){ctx.fillStyle='#9c7b52';ctx.fillRect(p.x*size+20,p.y*size+4,9,7);}
  for(const n of Object.values(state.writings)){ctx.fillStyle='#eee0ad';ctx.fillRect(n.x*size+2,n.y*size+15,7,10);}
  for(const f of Object.values(state.fires)){if(f.fuel>0){ctx.fillStyle='#ed9b43';ctx.fillRect(f.x*size+20,f.y*size+19,8,10);}}
  for(const a of Object.values(state.animals)){ctx.fillStyle='#c2a178';ctx.fillRect(a.x*size+7,a.y*size+13,15,8);ctx.fillRect(a.x*size+20,a.y*size+9,6,7);}
  for (const a of Object.values(state.agents)) {
    const x=a.x*size+12, y=a.y*size+6;
    ctx.globalAlpha=a.alive?1:.3;
    ctx.fillStyle=color(a.id);ctx.fillRect(x,y,8,8);ctx.fillRect(x-2,y+9,12,10);ctx.fillRect(x-2,y+19,4,5);ctx.fillRect(x+6,y+19,4,5);
    ctx.globalAlpha=1;
  }
  document.querySelector('#tick').textContent=`Day ${Math.floor(state.tick/state.config.time.ticks_per_day)+1} · Tick ${state.tick} · ${state.weather.night?'Night':'Day'} · ${state.weather.temperature}°`;
  document.querySelector('#population').textContent=Object.keys(state.agents).length;
  const agents=document.querySelector('#agents');agents.replaceChildren();
  for(const [k,a] of Object.entries(state.agents)) entry(agents,describe(a,k),`Position ${a.x}, ${a.y}`);
  if(!Object.keys(state.agents).length) empty(agents,'No agents visible. Connect as researcher for the full world.');
  const events=document.querySelector('#events');events.replaceChildren();
  for(const e of [...feed].reverse()) {
    if(e.type==='sound.heard'){
      const voice=e.data.source ? ((state.agents[e.data.source] ? describe(state.agents[e.data.source],e.data.source) : `face ${e.data.source.slice(0,6)}`)) : 'an unseen voice';
      entry(events,`Heard ${voice} · ${e.data.distance} tile(s) away (${e.data.dx}, ${e.data.dy})`,`Tick ${e.tick} · “${e.data.text}”`);
      continue;
    }
    const who=state.agents[e.actor] ? describe(state.agents[e.actor],e.actor) : e.actor ? `face ${e.actor.slice(0,6)}` : 'World';
    const description=e.type==='action.completed' ? `${e.data.type} · ${e.data.status} · ${e.data.result?.text || e.data.reason || JSON.stringify(e.data.result || {})}` : e.type==='world.created' ? 'Physical world initialized' : JSON.stringify(e.data);
    entry(events,`${who} · ${e.type}`,`Tick ${e.tick} · ${description}`);
  }
}
async function refresh() {
  try {
    const view = window.commonsView || {token: '', researcher: false};
    const signature = `${view.researcher}:${view.token}`;
    if (refresh.signature !== signature) { cursor = 0; feed.length = 0; refresh.signature = signature; }
    if (!engine) return;
    const prefix = `${engine}/api/v1${view.researcher ? '/research' : ''}`;
    const options = {headers: view.token ? {Authorization: `Bearer ${view.token}`} : {}};
    const responses=await Promise.all([fetch(`${prefix}/world`,options),fetch(`${prefix}/events?after=${cursor}`,options)]);
    if(responses.some(r=>!r.ok)) throw new Error('API unavailable');
    const [state,history]=await Promise.all(responses.map(r=>r.json()));
    if ((window.commonsView?.token || '') !== view.token || Boolean(window.commonsView?.researcher) !== view.researcher) return;
    for(const e of history.events) { cursor=Math.max(cursor,e.seq);feed.push(e); }
    window.dispatchEvent(new CustomEvent('commons:events',{detail:history.events}));
    if(feed.length>80) feed.splice(0,feed.length-80);
    render(state);document.querySelector('#connection').textContent='● Connected';
  } catch { document.querySelector('#connection').textContent='Disconnected · retrying'; }
  finally { setTimeout(refresh,1000); }
}
refresh();
