'use strict';
/* Movimento do Leadpan (arquetipo Corporate): curto, firme, so transform e opacity.
   staggerDelay, easeOutCubic e countUpValue sao puras (testadas com node); o resto toca no DOM e respeita prefers-reduced-motion. */
const MOTION_STEP=40, MOTION_CAP=400, MOTION_REVEAL_MAX=8;

function staggerDelay(index,step=MOTION_STEP,cap=MOTION_CAP){return Math.min(Math.max(0,index)*step,cap)}
function easeOutCubic(t){const x=Math.min(1,Math.max(0,t));return 1-Math.pow(1-x,3)}
function countUpValue(from,to,progress){return Math.round(from+(to-from)*easeOutCubic(progress))}

const motionSeen=new Set();           // o que ja animou nesta sessao (so anima na primeira vez)
const motionCounts=new WeakMap();     // ultimo valor de cada indicador
const motionVisible=el=>!!el&&el.getClientRects().length>0;   // telas escondidas nao gastam a animacao
function prefersReduced(){return typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches}

// Entrada em sequencia dos primeiros itens de uma lista, uma vez por chave.
function reveal(key,nodes){
  if(motionSeen.has(key)||prefersReduced())return;
  const list=[...nodes].slice(0,MOTION_REVEAL_MAX);
  if(!list.length||!motionVisible(list[0]))return;
  motionSeen.add(key);
  list.forEach((n,i)=>{n.style.setProperty('--i',i);n.classList.add('reveal')});
}

// Indicador conta ate o valor na primeira vez; depois so troca o numero.
function countUp(el,to,duration=600){
  if(!motionVisible(el)){el.textContent=to;return}
  const prev=motionCounts.get(el);
  motionCounts.set(el,to);
  if(prev!==undefined||prefersReduced()||!(to>0)){el.textContent=to;return}
  const t0=performance.now();
  const step=now=>{
    const p=Math.min(1,(now-t0)/duration);
    el.textContent=countUpValue(0,to,p);
    if(p<1&&motionCounts.get(el)===to)requestAnimationFrame(step);else el.textContent=motionCounts.get(el);
  };
  requestAnimationFrame(step);
}

// A tela que acabou de aparecer sobe 8px com fade.
function viewEnter(route){
  if(prefersReduced())return;
  for(const el of document.querySelectorAll('[data-view]')){
    if(el.hidden||el.tagName==='H1'||el.tagName==='P'||el.classList.contains('tabs'))continue;
    el.classList.remove('view-enter');void el.offsetWidth;el.classList.add('view-enter');
  }
}

// Cartao do Kanban assenta depois de soltar.
function settle(el){
  if(!el||prefersReduced())return;
  el.classList.remove('settle');void el.offsetWidth;el.classList.add('settle');
}

// A pepita brilha uma unica vez por sessao.
function glintOnce(el){
  if(!el||motionSeen.has('glint')||prefersReduced())return;
  motionSeen.add('glint');
  el.classList.add('glint');
}

if(typeof module!=='undefined')module.exports={motionVisible,staggerDelay,easeOutCubic,countUpValue,prefersReduced,reveal,countUp,viewEnter,settle,glintOnce};
