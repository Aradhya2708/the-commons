import {request} from './api.js';

const $ = selector => document.querySelector(selector);
let admin = '', active = '', state = null, busy = false;
let keys = {};
try { keys = JSON.parse(sessionStorage.getItem('commons.v3.agents') || '{}'); } catch { keys = {}; }
function saveKeys() { sessionStorage.setItem('commons.v3.agents', JSON.stringify(keys)); }
function notice(text, error=false) { $('#notice').textContent=text; $('#notice').classList.toggle('error',error); }
function options(select, values) {
  const old=select.value;
  if (JSON.stringify([...select.options].map(o=>[o.value,o.text])) === JSON.stringify(values)) return;
  select.replaceChildren(...values.map(([id,name])=>new Option(name,id)));
  if(values.some(([id])=>id===old)) select.value=old;
}
function view() {
  window.commonsView = active ? {token:keys[active].token,researcher:false} : {token:admin,researcher:Boolean(admin)};
  document.querySelector('.legend span:last-child').textContent = `${active ? 'Uncertain agent perception' : admin ? 'Researcher perspective' : 'Connect to observe'} · updates every second`;
}
async function synchronize() {
  view();
  const selection=active, token=active ? keys[active].token : admin;
  const result=await request(!active && admin ? 'research/world' : 'world',token);
  if(selection===active) { state=result; paint(); }
}
async function run(action) {
  if(busy) return;
  busy=true; paint();
  try { const result=await action(); $('#api-result').textContent=JSON.stringify(result,null,2); notice(result.result?.finishes_tick ? `Started ${result.result.command.type}; completes at tick ${result.result.finishes_tick}.` : 'Request completed.'); await synchronize(); }
  catch(error) { notice(error.message,true); }
  finally { busy=false; paint(); }
}
function command(body) {
  return run(()=>{if(!active) throw new Error('Select an agent first.'); return request('actions',keys[active].token,body);});
}
function form(id, handler) {
  $(id).addEventListener('submit',event=>{event.preventDefault();handler(Object.fromEntries(new FormData(event.currentTarget)));});
}
function download(filename,data) {
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function paint() {
  $('#set-clock').disabled=!admin || busy;$('#create-agent').disabled=!admin || busy;
  const dead=state?.agents[active]?.alive===false;
  const working=Boolean(state?.agents[active]?.busy);
  for(const id of ['#action-controls','#social-controls','#survival-controls']) $(id).disabled=!active || busy || dead || working;
  $('#active-agent').disabled=busy;
  options($('#active-agent'),[['','Observer / researcher'],...Object.entries(keys).map(([id,a])=>[id,a.name])]);
  $('#active-agent').value=active;
  if(!state) return;
  $('#clock-detail').textContent=`${state.clock.running?'Running':'Stopped'} · ${state.clock.tick_seconds}s/tick · ${state.config.time.ticks_per_day} ticks/day · ${(state.clock.tick_seconds*state.config.time.ticks_per_day/60).toFixed(1)} real minutes/day${state.clock.error ? ' · '+state.clock.error : ''}`;
  if(document.activeElement!==$('#tick-seconds') && !$('#tick-seconds').dataset.editing) $('#tick-seconds').value=state.clock.tick_seconds;
  $('#spawn-x').max=state.config.width-1;$('#spawn-y').max=state.config.height-1;
  for(const select of document.querySelectorAll('.resources')) options(select,Object.keys(state.config.resources).map(r=>[r,r]));
  const a=state.agents[active];
  const near=(b,r=1)=>a && Math.abs(a.x-b.x)+Math.abs(a.y-b.y)<=r;
  // Others are keyed by face. The console may label faces of agents it controls; agents themselves cannot.
  const recipients=Object.entries(state.agents).filter(([k,b])=>k!==active&&b.alive&&near(b,state.config.exchange_radius));
  const mine=face=>Object.keys(keys).find(id=>keys[id].face===face);
  for(const select of document.querySelectorAll('.recipients')) options(select,recipients.map(([k,b])=>[k,window.commonsDescribe(b,k)]));
  const adjacent=Object.entries(state.agents).filter(([k,b])=>k!==active&&near(b,1));
  for(const select of document.querySelectorAll('.nearby-agents')) options(select,adjacent.map(([k,b])=>[k,window.commonsDescribe(b,k)+(b.alive?'':' (dead)')]));
  options($('#piles'),Object.values(state.piles||{}).filter(p=>near(p)).map(p=>[`${p.x},${p.y}`,`${p.x},${p.y}: ${Object.entries(p.goods).map(([r,n])=>n+' '+r).join(', ')}`]));
  options($('#tools'),Object.keys(state.config.tools).map(t=>[t,t.replaceAll('_',' ')]));
  $('#tool-detail').textContent=Object.entries(state.config.tools).map(([t,r])=>`${t}: ${JSON.stringify(r.materials)}${r.boosts?' · boosts '+JSON.stringify(r.boosts):''}${r.carrying_bonus?' · +'+r.carrying_bonus+' carrying':''}`).join('\n');
  options($('#edibles'),Object.entries(state.config.resources).filter(([,r])=>r.need).map(([name])=>[name,name]));
  options($('#deposits'),state.deposits.filter(d=>near(d)&&d.amount>0).map(d=>[`${d.x},${d.y},${d.resource}`,`${d.resource} (${d.amount}) at ${d.x},${d.y}`]));
  options($('#animals'),Object.values(state.animals).filter(b=>near(b)).map(b=>[b.id,`${b.species} at ${b.x},${b.y}`]));
  options($('#writings'),Object.values(state.writings).filter(b=>near(b)).map(b=>[b.id,`Writing at ${b.x},${b.y} · tick ${b.tick}`]));
  for(const select of document.querySelectorAll('.buildings')) options(select,Object.keys(state.config.buildings).map(k=>[k,k.replaceAll('_',' ')]));
  for(const select of document.querySelectorAll('.structures')) options(select,Object.values(state.structures).filter(b=>near(b)).map(b=>[b.id,`${b.kind} (${b.labor}/${state.config.buildings[b.kind].labor} labor) at ${b.x},${b.y}`]));
  $('#recipe-detail').textContent=Object.entries(state.config.buildings).map(([name,r])=>`${name}: ${JSON.stringify(r.materials)}\n${r.labor} labor · warmth +${r.warmth}`).join('\n\n');
  $('#gather-form input[name="amount"]').max=state.config.gather_limit;
  const task=a?.busy ? state.tasks[a.busy] : null;
  const value=n=>typeof n==='number'?n.toFixed(1):'?';
  $('#agent-detail').textContent=a ? `${a.name} · (${a.x}, ${a.y}) · ${a.alive?'Alive':'Dead'}\n${a.sex}, ${Math.floor(a.age)} years, ${a.build}, ${a.height_cm} cm, face ${a.face?.slice(0,8)}\nHealth ${value(a.health)} · Food ${value(a.food)} · Water ${value(a.water)} · Warmth ${value(a.warmth)} · Energy ${value(a.energy)} · Bonding ${value(a.bonding)}\n${a.pregnancy?`Pregnant · due tick ${a.pregnancy.due_tick}\n`:''}Carrying ${value(a.carrying?.load)} / ${value(a.carrying?.capacity)}\n${task ? `${task.command.type}: ${Math.max(0,task.finishes_tick-state.tick)} ticks remaining` : 'Idle · one action at a time'}\nInventory: ${JSON.stringify(a.inventory || {})}` : 'Select an agent you control.';
  $('#skill-detail').textContent=a?.skills ? Object.entries(a.skills).map(([name,level])=>{const r=state.config.skills[name];const chance=r.minimum_success+(r.maximum_success-r.minimum_success)*level/100;return `${name}: ${level.toFixed(2)} · ${(chance*100).toFixed(1)}% base success`;}).join('\n')+`\nVision radius: ${state.perception?.radius ?? '?'} · distance reduces detection` : 'Select an agent to inspect its skills.';
  $('#duration-detail').textContent=Object.entries(state.config.action_rules).map(([name,r])=>`${name}: ${r.duration} tick(s)${r.skill?' · '+r.skill+' check':''}`).join('\n');
}
form('#connect-form',()=>run(async()=>{
  const token=$('#admin-token').value;const result=await request('research/world',token);
  admin=token;$('#admin-token').value='';return {connected:true,tick:result.tick};
}));
$('#disconnect').addEventListener('click',()=>{if(busy)return;admin='';active='';state=null;view();paint();notice('Disconnected. Public observation mode.');});
$('#tick-seconds').addEventListener('input',()=>{$('#tick-seconds').dataset.editing='true';});
form('#clock-form',data=>run(async()=>{const result=await request('clock',admin,{tick_seconds:Number(data.seconds)});delete $('#tick-seconds').dataset.editing;return result;}));
$('#look').addEventListener('click',()=>command({type:'look'}));
form('#create-form',data=>run(async()=>{
  const skills={};for(const [field,name] of [['perception','perception'],['gathering','gathering'],['hunting','hunting'],['building_skill','building']]) if(data[field]!=='') skills[name]=Number(data[field]);
  const body={};if(data.sex)body.sex=data.sex;if(data.build)body.build=data.build;if(data.age!=='')body.age=Number(data.age);if(data.height_cm!=='')body.height_cm=Number(data.height_cm);
  const result=await request('agents',admin,{name:data.name,x:Number(data.x),y:Number(data.y),skills,...body});
  keys[result.agent.id]={name:result.agent.name,token:result.token,face:result.agent.face};saveKeys();active=result.agent.id;
  return {agent:result.agent,credential:'Saved in this tab. Use Download agent credentials to keep a copy.'};
}));
form('#import-form',data=>run(async()=>{
  const result=await request('world',data.token);
  const a=Object.values(result.agents).find(a=>Object.hasOwn(a,'inventory'));
  if(!a)throw new Error('No agent found for this credential.');
  keys[a.id]={name:a.name,token:data.token,face:a.face};saveKeys();active=a.id;$('#import-form').reset();return {connected:a.name};
}));
$('#active-agent').addEventListener('change',()=>{active=$('#active-agent').value;state=null;$('#read-result').textContent='Written contents appear here after reading.';run(async()=>({selected:active || 'observer'}));});
for(const button of document.querySelectorAll('[data-move]')) button.addEventListener('click',()=>{const [dx,dy]=button.dataset.move.split(',').map(Number);command({type:'move',dx,dy});});
form('#gather-form',d=>{const [x,y,resource]=d.deposit.split(',');command({type:'gather',resource,x:Number(x),y:Number(y),amount:Number(d.amount)});});
form('#transfer-form',d=>command({type:'transfer',to:d.to,resources:{[d.resource]:Number(d.amount)}}));
form('#message-form',d=>command(d.medium==='say'?{type:'say',text:d.text,volume:d.volume}:{type:'write',text:d.text}));
form('#consume-form',d=>command({type:'consume',resource:d.resource,amount:Number(d.amount)}));
form('#fire-form',d=>command({type:'fire',amount:Number(d.amount)}));
form('#hunt-form',d=>command({type:'hunt',animal:d.animal}));
form('#build-form',d=>command({type:'build',building:d.building}));
form('#work-form',d=>command({type:'work',structure:d.structure}));
form('#upgrade-form',d=>command({type:'upgrade',structure:d.structure,building:d.building}));
form('#read-form',d=>command({type:'read',writing:d.writing}));
form('#drop-form',d=>command({type:'drop',resources:{[d.resource]:Number(d.amount)}}));
form('#pickup-form',d=>{const [x,y]=d.pile.split(',').map(Number);command({type:'pick_up',x,y,resources:{[d.resource]:Number(d.amount)}});});
form('#take-form',d=>command({type:'take',target:d.target,resources:{[d.resource]:Number(d.amount)}}));
form('#strike-form',d=>command({type:'strike',target:d.target}));
form('#intimacy-form',d=>command({type:'intimacy',partner:d.partner}));
$('#carry-form').addEventListener('submit',event=>{event.preventDefault();command({type:event.submitter.value,child:new FormData(event.currentTarget).get('child')});});
$('#put-down').addEventListener('click',()=>command({type:'put_down'}));
form('#claim-form',d=>run(async()=>{if(!active)throw new Error('Select the agent holding the child.');const result=await request('agents/claim',keys[active].token,{child:d.child,name:d.name});keys[result.agent.id]={name:result.agent.name,token:result.token,face:result.agent.face};saveKeys();return {claimed:result.agent.name,credential:'Saved in this tab.'};}));
form('#sleep-form',d=>command({type:'sleep',ticks:Number(d.ticks)}));
form('#craft-form',d=>command({type:'craft',tool:d.tool}));
$('#export-keys').addEventListener('click',()=>download('commons-agent-credentials.json',keys));
$('#world').addEventListener('click',event=>{
  if(!state)return;
  const box=event.currentTarget.getBoundingClientRect();
  const x=Math.min(state.config.width-1,Math.floor((event.clientX-box.left)/box.width*state.config.width));
  const y=Math.min(state.config.height-1,Math.floor((event.clientY-box.top)/box.height*state.config.height));
  $('#spawn-x').value=x;$('#spawn-y').value=y;
  $('#cell-detail').textContent=JSON.stringify({x,y,terrain:state.terrain[y][x],resources:state.deposits.filter(d=>d.x===x&&d.y===y),agents:Object.values(state.agents).filter(a=>a.x===x&&a.y===y).map(a=>a.name),structures:Object.values(state.structures).filter(s=>s.x===x&&s.y===y)},null,2);
  const candidate=[...$('#deposits').options].find(o=>o.value.startsWith(`${x},${y},`));
  if(candidate) $('#deposits').value=candidate.value;
});
window.addEventListener('commons:world',event=>{state=event.detail;paint();});
window.addEventListener('commons:events',event=>{for(const e of event.detail){if(active&&e.type==='sound.heard'){notice(`Heard (${e.data.dx}, ${e.data.dy}): “${e.data.text}”`);continue;}if(e.actor!==active || e.type!=='action.completed')continue;notice(`${e.data.type}: ${e.data.status}${e.data.reason?' · '+e.data.reason:''}`,e.data.status!=='succeeded');if(e.data.type==='read'&&e.data.result)$('#read-result').textContent=e.data.result.text;}});
view();paint();
