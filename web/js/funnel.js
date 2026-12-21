'use strict';
/* Funil de vendas: regras puras (testadas com node). O funil vem do servidor: {version, stages:[{key, name:{pt-BR,en-US}, kind}]}.
   kind: work (etapa de trabalho), won (ganho), lost (perdido), nurture (nutricao). Chave de etapa nao muda ao renomear. */

// Etapas antigas (Fases 1 a 5) e a chave que cada uma ganhou. Igual a LEGACY_STAGES em leadpan/funnel.py (teste confere).
const LEGACY_STAGES={'Novo':'suspect','Contato inicial':'prospecting','Conversa iniciada':'qualification','Fazendo protótipo':'negotiation','Proposta enviada':'negotiation','Negociação':'negotiation','Fechado':'won','Perdido':'lost'};
const FUNNEL_MAX_WORK=8, FUNNEL_MIN_WORK=3;

const fnStages=f=>(f&&Array.isArray(f.stages)?f.stages:[]);
const fnNorm=s=>String(s==null?'':s).normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9]/g,'');
const fnCopy=f=>JSON.parse(JSON.stringify(f));
const fnIsWork=s=>s.kind==='work';

function stageByKey(f,key){return fnStages(f).find(s=>s.key===key)||null}
function stageName(f,key,lang){const s=stageByKey(f,key);return s?(s.name[lang]||s.name['pt-BR']||key):key}
function kindOf(f,key){const s=stageByKey(f,key);return s?s.kind:null}
// Etapa desconhecida conta como aberta: o lead nunca some da lista por causa de um nome estranho.
function isOpenKey(f,key){const k=kindOf(f,key);return k!=='won'&&k!=='lost'}
function firstKey(f){const s=fnStages(f)[0];return s?s.key:''}
function lastWorkKey(f){const w=fnStages(f).filter(fnIsWork);return w.length?w[w.length-1].key:''}
function kindKey(f,kind){const s=fnStages(f).find(x=>x.kind===kind);return s?s.key:''}
const wonKey=f=>kindKey(f,'won'), lostKey=f=>kindKey(f,'lost');
function nextWorkKey(f,key){
  const list=fnStages(f),i=list.findIndex(s=>s.key===key);
  return i>=0&&list[i].kind==='work'&&list[i+1]&&list[i+1].kind==='work'?list[i+1].key:null;
}

// Etapa de destino de uma sugestao de tarefa (advance, first, lost, nurture) a partir da etapa atual; null se nao cabe
// (ultima etapa, funil sem Nutricao, lead ja ganho ou perdido, ja na etapa).
function suggestStageKey(f,stage,cur){
  const kind=kindOf(f,cur);
  let k=null;
  if(stage==='advance')k=nextWorkKey(f,cur);
  else if(stage==='first')k=kind==='nurture'?firstKey(f):null;
  else if(stage==='lost')k=kind==='won'||kind==='lost'?null:lostKey(f);
  else if(stage==='nurture')k=kind==='work'?kindKey(f,'nurture'):null;
  return k&&k!==cur?k:null;
}

// Texto (chave, etapa antiga, nome em qualquer idioma, sem acento ou caixa) -> chave do funil; senao null.
function resolveStage(f,text){
  if(typeof text!=='string'||!text.trim())return null;
  const raw=text.trim(),n=fnNorm(raw),list=fnStages(f);
  const has=k=>list.some(s=>s.key===k);
  if(has(raw))return raw;
  if(Object.prototype.hasOwnProperty.call(LEGACY_STAGES,raw)&&has(LEGACY_STAGES[raw]))return LEGACY_STAGES[raw];
  const byKey=list.find(s=>fnNorm(s.key)===n);
  if(byKey)return byKey.key;
  for(const old of Object.keys(LEGACY_STAGES))if(fnNorm(old)===n&&has(LEGACY_STAGES[old]))return LEGACY_STAGES[old];
  const byName=list.find(s=>Object.values(s.name||{}).some(v=>fnNorm(v)===n));
  return byName?byName.key:null;
}
const coerceStatus=(f,text)=>resolveStage(f,text)||firstKey(f);
const sieveKeys=f=>fnStages(f).filter(s=>s.kind==='work'||s.kind==='won').map(s=>s.key);

// Para onde vai um lead cuja etapa sera removida: a etapa de trabalho anterior que continua, senao a seguinte, senao a primeira que sobra.
function neighborKey(f,keepKeys,key){
  const list=fnStages(f),i=list.findIndex(s=>s.key===key),keep=new Set(keepKeys);
  const ok=j=>list[j]&&keep.has(list[j].key)&&list[j].kind==='work';
  for(let j=i-1;j>=0;j--)if(ok(j))return list[j].key;
  for(let j=i+1;j<list.length;j++)if(ok(j))return list[j].key;
  const first=list.find(s=>keep.has(s.key));
  return first?first.key:'';
}

// ----- edicao (sempre devolve copia; nao mexe no que recebeu) -----
// `avoid`: chaves que nao podem voltar (as do funil salvo), mesmo que o rascunho ja as tenha removido.
function addStage(f,name,avoid){
  const g=fnCopy(f),list=g.stages,used=new Set([...(avoid||[]),...list.map(s=>s.key)]);
  if(list.filter(fnIsWork).length>=FUNNEL_MAX_WORK)return g;
  let n=1;while(used.has('etapa_'+n))n++;
  let at=list.length;
  for(let i=0;i<list.length;i++)if(!fnIsWork(list[i])){at=i;break}
  list.splice(at,0,{key:'etapa_'+n,name:{'pt-BR':name,'en-US':name},kind:'work'});
  return g;
}
function removeStage(f,key){
  const g=fnCopy(f),list=g.stages,i=list.findIndex(s=>s.key===key);
  if(i<0||!fnIsWork(list[i])||list.filter(fnIsWork).length<=FUNNEL_MIN_WORK)return g;
  list.splice(i,1);
  return g;
}
function moveStage(f,key,delta){
  const g=fnCopy(f),list=g.stages,i=list.findIndex(s=>s.key===key),j=i+delta;
  if(i<0||!fnIsWork(list[i])||j<0||j>=list.length||!fnIsWork(list[j]))return g;
  const [s]=list.splice(i,1);
  list.splice(j,0,s);
  return g;
}
function renameStage(f,key,lang,name){
  const g=fnCopy(f),s=g.stages.find(x=>x.key===key);
  if(s)s.name[lang]=name;
  return g;
}
// Tarefa que nasce com o lead ao entrar na etapa. So etapas de trabalho; null remove.
function setEntryTask(f,key,entry){
  const g=fnCopy(f),s=g.stages.find(x=>x.key===key);
  if(!s||s.kind!=='work')return g;
  if(entry)s.entryTask={type:entry.type,days:entry.days};else delete s.entryTask;
  return g;
}

if(typeof module!=='undefined')module.exports={suggestStageKey,setEntryTask,LEGACY_STAGES,stageByKey,stageName,kindOf,isOpenKey,firstKey,lastWorkKey,wonKey,lostKey,nextWorkKey,resolveStage,coerceStatus,sieveKeys,neighborKey,addStage,removeStage,moveStage,renameStage};
