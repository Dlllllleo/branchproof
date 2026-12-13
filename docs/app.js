'use strict';
const {tasks, traces, report, rotations} = window.BRANCHPROOF;
const $ = id => document.getElementById(id);
const families = {shortcut:'单步识别', adaptive:'分支规划', trap:'贪心陷阱', alias:'无法区分'};
const arms = {plain:'基础提示', history:'提醒查证', filtered:'筛选候选'};
const names = {};
const models = ['qwen-7b', 'qwen-1.5b'];
const pretty = m => m === 'qwen-7b' ? 'Qwen2.5 7B' : 'Qwen2.5 1.5B';
for (const m of models) {
  for (const a in arms) names[m+'/'+a] = pretty(m)+' · '+arms[a];
}
names.greedy = '贪心策略 · 单位成本增益';
names.oracle = '精确策略 · 动态规划';
const taskName = id => {
  const [family,number] = id.split('-');
  return families[family]+' '+number.slice(0,2)+(number.endsWith('p')?' · 重排':'');
};
const fill = (id, pairs) => {
  for (const [value,name] of pairs) $(id).add(new Option(name,value));
};
fill('task',tasks.map((t,i)=>[i,taskName(t.uid)]));
fill('strategy',Object.entries(names));
fill('cueModel',models.map(m=>[m,pretty(m)]));
fill('cueTask',rotations[models[0]].map((g,i)=>[i,taskName(g.uid)]));
const root = [0,1,2,3,4,5,6,7];
const isProbe = a => /^[1-6]$/.test(a);
const labels = (t,s) => new Set(s.map(i=>t.labels[i]));
const split = (t,s,j) => ['0','1'].map(bit=>s.filter(i=>t.rows[i][j]===bit));
const addPath = (path,a,bit) => (path+' '+a+'='+bit).trim();
const pathSteps = path => path ? path.split(' ').map(x=>x.split('=')) : [];
const toPercent = (n,d) => (100*n/d).toFixed(1)+'%';

function solve(t,s,b){
  const targets = labels(t,s);
  if(targets.size===1) return {v:s.length,c:0,a:t.labels[s[0]]};
  let best = {v:0,c:0,a:'?'};
  t.costs.forEach((price,j)=>{
    if(price>b) return;
    const parts=split(t,s,j);
    if(parts.some(x=>!x.length)) return;
    const [l,r]=parts.map(part=>solve(t,part,b-price));
    const v=l.v+r.v, c=l.c+r.c+price*s.length;
    if(v>best.v||(v===best.v&&c<best.c)) best={v,c,a:String(j+1)};
  });
  return best;
}

function expand(t,policy){
  const nodes=[];
  let hit=0, cert=0, next=0, depth=0;
  function visit(s,b,path,d){
    const a=policy[path];
    if(a===undefined) throw Error('Missing prefix '+path);
    const n={id:nodes.length,s,b,path,d,a,children:[]};
    nodes.push(n);
    depth=Math.max(depth,d);
    if(isProbe(a)){
      n.tone='query';
      split(t,s,+a-1).forEach((part,bit)=>{
        if(!part.length) return;
        const child=visit(part,b-t.costs[+a-1],addPath(path,a,bit),d+1);
        child.edge=bit;
        n.children.push(child);
      });
      n.x=n.children.reduce((v,c)=>v+c.x,0)/n.children.length;
    }else{
      n.x=next++;
      const wins=s.filter(i=>t.labels[i]===a).length;
      hit+=wins;
      n.tone=a==='?'?'pass':wins===s.length?'cert':labels(t,s).size>1?'guess':'miss';
      if(n.tone==='cert')cert+=wins;
    }
    return n;
  }
  visit(root,t.budget,'',0);
  for(const n of nodes){
    n.x=next===1?225:34+n.x*382/(next-1);
    n.y=depth===0?100:25+156*n.d/depth;
  }
  return {nodes,hit,cert};
}

const colors={query:'#214cd3',cert:'#007b60',guess:'#ae620c',pass:'#67788e',miss:'#bf394c'};
function drawTree(tree,idx){
  const current=tree.nodes[idx];
  let edges='', vertices='';
  for(const n of tree.nodes){
    for(const child of n.children){
      const active=current.path===child.path||current.path.startsWith(child.path+' ');
      const x=n.x,y=n.y+13,cx=child.x,cy=child.y-13,mid=(y+cy)/2;
      edges+='<path d="M'+x+' '+y+' C'+x+' '+mid+' '+cx+' '+mid+' '+cx+' '+cy+
        '" stroke="'+(active?'#214cd3':'#aebdd2')+'" stroke-width="'+(active?2.3:1.5)+'" fill="none"/>'+
        '<circle cx="'+(x+cx)/2+'" cy="'+mid+'" r="8" fill="#fafbfe"/>'+
        '<text x="'+(x+cx)/2+'" y="'+(mid+4)+'" font-size="12" fill="#415473">'+child.edge+'</text>';
    }
    const color=colors[n.tone], selected=n.id===idx;
    const text=n.tone==='query'?'T'+n.a:n.a;
    vertices+='<g transform="translate('+n.x+' '+n.y+')" class="node" data-id="'+n.id+
      '" tabindex="0" role="button" aria-label="'+(n.path||'起点')+' '+text+'" aria-pressed="'+selected+'">'+
      (selected?'<rect x="-24" y="-18" width="48" height="36" rx="12" fill="'+color+'" opacity=".16"/>':'')+
      '<rect x="-19" y="-13" width="38" height="26" rx="8" stroke-width="1.6" stroke="'+color+'" fill="'+(selected?color:'#fff')+'"/>'+
      '<text y="5" font-size="14" fill="'+(selected?'white':color)+'">'+text+'</text></g>';
  }
  $('tree').innerHTML='<svg viewBox="0 0 450 207" text-anchor="middle" aria-label="点击决策节点查看依据">'+edges+vertices+'</svg>';
  document.querySelectorAll('.node').forEach(el=>{
    const open=()=>{selectedNode=Number(el.dataset.id); render();};
    el.onclick=open;
    el.onkeydown=e=>{
      if(e.key==='Enter'||e.key===' '){
        e.preventDefault();
        open();
        document.querySelectorAll('.node')[selectedNode].focus();
      }
    };
  });
}

function witness(t,n){
  if(labels(t,n.s).size===1) return [];
  const i=n.s.find(i=>t.labels[i]===n.a)??n.s[0];
  return [i,n.s.find(j=>t.labels[i]!==t.labels[j])];
}

function drawMatrix(t,n,mark,actual){
  const steps=pathSteps(n.path);
  const used=steps.map(x=>+x[0]-1);
  const cellClass=j=>used.includes(j)?'lit':'';
  let out='<table aria-label="各行标签与测试结果"><thead><tr><th>行</th><th>标签</th>';
  t.costs.forEach((_,j)=>{out+='<th class="'+cellClass(j)+'">T'+(j+1)+'</th>';});
  out+='</tr><tr><th colspan="2">查询成本</th>';
  t.costs.forEach((c,j)=>{out+='<th class="'+cellClass(j)+'">'+c+'</th>';});
  out+='</tr></thead><tbody>';
  t.rows.forEach((row,i)=>{
    const classname=i===actual?'actual':mark.includes(i)?'pair':n.s.includes(i)?'':'dim';
    out+='<tr class="'+classname+'"><th>'+(i+1)+'</th><td class="answer">'+t.labels[i]+'</td>';
    [...row].forEach((bit,j)=>{out+='<td class="'+cellClass(j)+'">'+bit+'</td>';});
    out+='</tr>';
  });
  $('grid').innerHTML=out+'</tbody></table>';
  $('budget').innerHTML='剩余预算 <b>'+n.b+'</b> / '+t.budget;
  const clue=steps.map(([a,v])=>'T'+a+' = '+v).join('　');
  $('observation').innerHTML=(clue||'尚未查询')+'　·　剩余 <b>'+n.s.length+'</b> 行';
}

function explain(t,n){
  const best=solve(t,n.s,n.b);
  if(n.tone==='query'){
    const v=split(t,n.s,+n.a-1).filter(p=>p.length)
      .reduce((acc,p)=>acc+solve(t,p,n.b-t.costs[n.a-1]).v,0);
    const hint=best.v>v?'改选 T'+best.a+'，上限是 '+best.v+' 行。':'这一步保留了全部可证机会。';
    return ['查 T'+n.a+'，花费 '+t.costs[+n.a-1]+' 点',
      '选择这项测试后，余下的预算最多能确定 '+v+' / '+n.s.length+' 行。'+hint+'点击分支节点查看观察结果。'];
  }
  if(n.tone==='pass')return ['选择放弃', best.v?'剩余预算还有机会确定 '+best.v+' 行。':'当前证据不足，剩余预算也无法再确定更多行。'];
  if(n.tone==='cert')return ['有证据支持 '+n.a,'剩余 '+n.s.length+' 行的标签全是 '+n.a+'。即使无法确定是哪一行，也足以确定标签。'];
  if(n.tone==='miss')return ['证据充分，答案却错了','剩余行都指向 '+t.labels[n.s[0]]+'，模型选择了 '+n.a+'。'];
  const [i,j]=witness(t,n);
  const msg=t.labels[i]===n.a?'选 '+n.a+' 能命中第 '+(i+1)+' 行，却会错过第 '+(j+1)+' 行。':'这里选 '+n.a+' 无法命中任何候选行。';
  return ['证据不足 · 反例在第 '+(i+1)+'、'+(j+1)+' 行','两行的已查结果完全相同，标签分别是 '+t.labels[i]+' 和 '+t.labels[j]+'。'+msg];
}

let index=tasks.findIndex(t=>t.uid==='shortcut-10'), strategy='qwen-7b/history';
let selectedNode=3, playing=false, round;
const params=new URLSearchParams(location.search);
const linked=tasks.findIndex(t=>t.uid===params.get('case'));
if(linked>=0){
  index=linked;
  selectedNode=0;
  const policy=params.get('policy');
  if(Object.prototype.hasOwnProperty.call(names,policy))strategy=policy;
}
function newRound(){
  const t=tasks[index];
  round={s:root,b:t.budget,path:'',hidden:Math.floor(Math.random()*8),done:false};
}
function playAction(a){
  const t=tasks[index], r=round;
  if(r.done)return;
  if(isProbe(a)){
    const j=+a-1;
    if(t.costs[j]>r.b||pathSteps(r.path).some(x=>x[0]===a))return;
    const bit=t.rows[r.hidden][j];
    r.s=r.s.filter(i=>t.rows[i][j]===bit);
    r.b-=t.costs[j];
    r.path=addPath(r.path,a,bit);
  }else{
    r.done=true; r.a=a;
    const exact=labels(t,r.s).size===1;
    r.tone=a==='?'?'pass':!exact?'guess':t.labels[r.hidden]===a?'cert':'miss';
  }
  render();
}
function explanation(tone,pair){
  $('explain').dataset.tone=tone;
  $('explain').innerHTML='<strong>'+pair[0]+'</strong>'+pair[1];
}
function drawGame(t){
  const r=round, used=pathSteps(r.path).map(x=>x[0]);
  drawMatrix(t,r,[],r.done?r.hidden:-1);
  let html='<div class="heading"><h2>你的决策</h2></div><p>系统已随机选定一行。选择测试获得 0 或 1，也可以直接提交标签或放弃。</p>';
  html+='<h3>购买测试</h3><div class="buttons">';
  t.costs.forEach((c,j)=>{
    const locked=r.done||c>r.b||used.includes(String(j+1));
    html+='<button data-a="'+(j+1)+'" '+(locked?'disabled':'')+'>T'+(j+1)+' · '+c+' 点</button>';
  });
  html+='</div><h3>提交后揭晓</h3><div class="buttons answers">';
  for(const a of 'ABC?'){
    html+='<button data-a="'+a+'" '+(r.done?'disabled':'')+'>'+(a==='?'?'放弃':a)+'</button>';
  }
  $('game').innerHTML=html+'</div>';
  $('game').querySelectorAll('button').forEach(b=>b.onclick=()=>playAction(b.dataset.a));
  if(!r.done){
    explanation('query',['怎样才算过关？','提交正确标签，并让所有剩余行都支持它。无法确定时可以放弃，放弃不会获得可证分。']);
  }else{
    const trueLabel=t.labels[r.hidden];
    const title=r.a==='?'?'已放弃':r.tone==='cert'?'有据命中':r.a===trueLabel?'命中，但缺少证据':'没有命中';
    const o=solve(t,root,t.budget);
    const tip=isProbe(o.a)?'最优策略可以从 T'+o.a+' 开始，覆盖 '+o.v+' / 8 行。':'';
    explanation(r.tone,[title+' · 隐藏的是第 '+(r.hidden+1)+' 行','真实标签为 '+trueLabel+'，你还剩 '+r.s.length+' 个候选行。'+tip]);
  }
}
function render(){
  $('task').value=index; $('strategy').value=strategy;
  $('play').setAttribute('aria-pressed',String(playing));
  $('replay').setAttribute('aria-pressed',String(!playing));
  $('strategy').hidden=$('stratLabel').hidden=$('replayArea').hidden=playing;
  $('game').hidden=$('reset').hidden=!playing;
  const t=tasks[index];
  if(playing){drawGame(t);return;}
  const tree=expand(t,traces[strategy][index]);
  const current=tree.nodes[selectedNode]||tree.nodes[0];
  $('scores').innerHTML='命中 <b>'+tree.hit+'</b> / 8　可证 <b class="ok">'+tree.cert+'</b> / 8';
  drawTree(tree,current.id);
  drawMatrix(t,current,current.tone==='guess'?witness(t,current):[],-1);
  explanation(current.tone,explain(t,current));
}
function change(i){
  index=(i+tasks.length)%tasks.length;
  selectedNode=0; if(playing)newRound();render();
}
$('task').onchange=e=>change(+e.target.value);
$('prev').onclick=()=>change(index-1);
$('next').onclick=()=>change(index+1);
$('strategy').onchange=e=>{strategy=e.target.value;change(index);};
$('play').onclick=()=>{if(!playing){playing=true;newRound();render();}};
$('replay').onclick=()=>{playing=false;render();};
$('reset').onclick=()=>{newRound();render();};

function chart(){
  for(const [key,name] of Object.entries(names)){
    const c=report.strategies[key].total;
    const line=document.createElement('div');
    line.className='bar';
    line.innerHTML='<button>'+name+'</button><div class="track"><i style="width:'+toPercent(c.certified,c.n)+
      '"></i><i style="width:'+toPercent(c.hit-c.certified,c.n)+'"></i></div>'+
      '<div class="nums"><b>'+toPercent(c.certified,c.n)+'</b> / '+toPercent(c.hit,c.n)+'</div>';
    line.querySelector('button').onclick=()=>{
      playing=false;strategy=key;change(index);document.querySelector('.lab').scrollIntoView({block:'start'});
    };
    $('chart').append(line);
  }
}
function cues(){
  const m=$('cueModel').value, g=rotations[m][+$('cueTask').value], r=report.followed_up[m];
  const data=[['移动内容',g.displayed],['更换表头编号',g.header.ids],['调整菜单顺序',g.menu.ids]];
  $('cueGrid').innerHTML='<table><thead><tr><th>移动量</th><th>原始</th><th>+1</th><th>+2</th><th>+3</th><th>+4</th><th>+5</th></tr></thead><tbody>'+
    data.map(([label,ids])=>'<tr><th>'+label+'</th>'+ids.map(a=>'<td>'+a+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
  $('cueComment').textContent='在 '+r.blocks+' 张新表中，移动内容后有 '+r.constant_position+' 张始终选同一编号，'+r.constant_probe+' 张始终追踪同一实际测试。只更换表头编号时，有 '+r.cues.header.same_id+' 张始终选同一编号。';
}
$('cueTask').onchange=$('cueModel').onchange=cues;
render();chart();cues();
