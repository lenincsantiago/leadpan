'use strict';
/* Tela Buscar: pedido de busca e estados. Funcoes puras (testadas com node). */
const SEARCH_COUNTRY={pt:'br',en:'us'};
const SEARCH_RUNNING=['queued','engine','searching'];
const SEARCH_TONE={done:'good',partial:'warn',failed:'bad'};

const squash=s=>String(s==null?'':s).trim().replace(/\s+/g,' ');
function toNumber(v,int){
  const s=squash(v).replace(',','.');
  if(!/^\d+(\.\d+)?$/.test(s))return null;
  const n=Number(s);
  return int?(Number.isInteger(n)?n:null):n;
}

// Corpo do POST /api/searches a partir dos campos do formulario (texto). Campos vazios ou invalidos ficam de fora.
function buildSearchBody(f){
  const lang=f.lang==='en'?'en':'pt';
  const body={text:squash(f.text),city:squash(f.city)};
  if(f.onlyNoWebsite)body.onlyNoWebsite=true;
  if(f.hasPhone)body.hasPhone=true;
  const rating=toNumber(f.minRating,false),reviews=toNumber(f.minReviews,true),limit=toNumber(f.limit,true);
  if(rating!==null)body.minRating=rating;
  if(reviews!==null)body.minReviews=reviews;
  if(limit!==null)body.limit=limit;
  body.lang=lang;body.country=SEARCH_COUNTRY[lang];
  return body;
}

// running: ainda trabalhando (a tela continua perguntando); tone: cor da pilula.
function stateInfo(state){
  const s=state||'';
  return {state:s,running:SEARCH_RUNNING.includes(s),tone:SEARCH_TONE[s]||'neutral'};
}

// Link vindo do Google so vale se for http(s) simples; qualquer outra coisa (javascript:, data:...) nao vira link.
function safeUrl(u){
  const s=String(u==null?'':u).trim();
  return /^https?:\/\/[^\s\u0000-\u001f]+$/i.test(s)&&s.length<=2000?s:'';
}

// "#/achados?search=3" -> {search: 3}; qualquer outra coisa -> {search: null}.
function findingsQuery(hash){
  const m=/[?&]search=(\d+)(?:&|$)/.exec(String(hash||''));
  return {search:m?Number(m[1]):null};
}

if(typeof module!=='undefined')module.exports={buildSearchBody,stateInfo,safeUrl,findingsQuery};
