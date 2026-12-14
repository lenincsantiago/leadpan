'use strict';
/* Peneira de vendas: quantos leads chegaram a cada etapa. sieveModel e pura (testada com node); drawSieve desenha no DOM. */
const SIEVE_LOST='Perdido';

// Etapa de um lead = posicao em `stages` (sem 'Perdido'); perdidos e etapas desconhecidas ficam de fora.
function sieveModel(leads,stages){
  const list=stages.filter(s=>s!==SIEVE_LOST);
  const count=list.map(()=>0);
  for(const l of leads||[]){
    const i=list.indexOf(l&&l.status);
    if(i>=0)count[i]++;
  }
  const reached=list.map((_,i)=>count.slice(i).reduce((a,b)=>a+b,0));
  const first=reached[0]||0;
  return list.map((stage,i)=>({
    stage,
    count:count[i],
    reached:reached[i],
    widthPct:first?Math.round(reached[i]/first*100):0,
    passPct:i===0?(first?100:0):(reached[i-1]?Math.round(reached[i]/reached[i-1]*100):0)
  }));
}

// Uma linha por etapa: nome, barra (a unica cor de dado da tela), quantos chegaram e quantos passaram.
function drawSieve(el,model,label){
  el.innerHTML='<ol class="sieve" aria-label="'+label.title+'">'+model.map((m,i)=>
    '<li class="sieve-row"><span class="sieve-stage">'+label.stage(m.stage)+'</span>'
    +'<span class="sieve-track"><span class="sieve-bar" style="--w:'+m.widthPct+'%;--i:'+i+'"></span></span>'
    +'<span class="sieve-count num">'+m.reached+'</span>'
    +'<span class="sieve-pass num">'+(i===0?'':label.pass(m.passPct))+'</span></li>').join('')+'</ol>';
}

if(typeof module!=='undefined')module.exports={sieveModel};
