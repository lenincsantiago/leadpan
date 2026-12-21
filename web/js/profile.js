'use strict';
/* Motor do perfil de prospecção: pontuação, mensagens, proposta e busca a partir de um perfil (dados).
   Funções puras, sem DOM (testadas com node). O servidor já validou o perfil; aqui nada é executado. */
const PF_LANGS=['pt-BR','en-US'];
const PF_KINDS=['first','offer','follow_up','last','proposal'];
const PF_MODELS=['once','recurring'];

const pfNorm=s=>String(s==null?'':s).normalize('NFD').replace(/[̀-ͯ]/g,'').toLocaleLowerCase('pt-BR').replace(/\s+/g,' ').trim();
const pfNum=v=>{const n=Number(v);return Number.isFinite(n)?n:0};

// Sinais de dados (peso vem do perfil) + sinais do funil (iguais para todo perfil).
function scoreLead(profile,lead,env){
  if(!env||!env.isOpen)return 0;
  const l=lead||{},w=(profile&&profile.signals)||{};
  let n=0;
  if(l.siteStatus==='SEM_SITE')n+=pfNum(w.noWebsite);
  if(l.siteStatus==='SITE_RUIM')n+=pfNum(w.poorSite);
  const rating=pfNum(l.googleRating);
  if(rating>0&&rating<4)n+=pfNum(w.lowRating);
  if(pfNum(l.googleReviews)>=100)n+=pfNum(w.manyReviews);
  if(String(l.email||'').trim())n+=pfNum(w.hasEmail);
  if(l.temperature==='QUENTE')n+=25;else if(l.temperature==='MORNO')n+=12;
  if(l.followUpDate&&l.followUpDate<=env.today)n+=15;
  if((env.inProposal||[]).includes(l.status))n+=15;
  if((l.history||[]).some(h=>h&&h.type==='Resposta recebida'))n+=10;
  if(pfNum(l.value)>=1500)n+=8;
  return Math.min(100,n);
}

// Primeiro tipo do catálogo cuja lista `match` (nos dois idiomas) aparece na categoria do lead.
function pickType(catalog,niche){
  const k=pfNorm(niche);
  if(!k)return null;
  return (catalog||[]).find(t=>PF_LANGS.some(lang=>((t.match||{})[lang]||[]).some(w=>{const x=pfNorm(w);return x&&k.includes(x)})))||null;
}

const saleModelOf=(lead,profile)=>PF_MODELS.includes(lead&&lead.saleModel)?lead.saleModel:(profile&&PF_MODELS.includes(profile.sells)?profile.sells:'once');

// Uma passada só: o que entra no lugar de um marcador nunca é expandido de novo.
function pfFill(text,values){
  return String(text).replace(/\{([^{}]*)\}/g,(m,name)=>Object.prototype.hasOwnProperty.call(values,name)?String(values[name]):m)
    .replace(/[ \t]{2,}/g,' ').replace(/[ \t]+([,.!?])/g,'$1').replace(/,\s*([.!?])/g,'$1').replace(/[ \t]+\n/g,'\n').trim();
}

function pfVariant(variants,facts){
  const list=variants||[];
  return list.find(v=>!v.when||Object.keys(v.when).every(k=>v.when[k]===facts[k]))||list[list.length-1]||{text:''};
}

function pfPraise(profile,lead,ctx,lang){
  const rating=pfNum(lead.googleRating);
  if(!(rating>=4))return '';
  const reviews=pfNum(lead.googleReviews),p=(profile.praise||{})[lang]||{};
  const shown=ctx.rating!=null?ctx.rating:String(lead.googleRating);
  return pfFill(reviews?p.withReviews:p.noReviews,{rating:shown,reviews:String(reviews)});
}

function pfRender(profile,catalog,variants,lead,ctx){
  const l=lead||{},c=ctx||{},lang=PF_LANGS.includes(c.lang)?c.lang:profile.messageLang;
  const type=pickType(catalog,l.niche);
  const v=pfVariant(variants[lang]||variants['pt-BR'],{site:l.siteStatus==='SEM_SITE'?'none':'has',formal:!!(type&&type.formal),sells:saleModelOf(l,profile)});
  return pfFill(v.text,{
    n:c.n||'',me:profile.me||'',business:profile.business||'',city:profile.city||'',
    pain:type?(type.pain||{})[lang]||'':(profile.defaultPain||{})[lang]||'',
    praise:pfPraise(profile,l,c,lang),value:c.value||'',monthly:c.monthly||'',deadline:c.deadline||''
  });
}

function renderMessage(profile,catalog,kind,lead,ctx){
  const m=profile.messages||{};
  return pfRender(profile,catalog,m[kind]||m.first,lead,ctx);
}
const renderProposal=(profile,catalog,lead,ctx)=>pfRender(profile,catalog,profile.proposal,lead,ctx);

function searchKeyword(catalog,typeId,lang){
  const t=(catalog||[]).find(x=>x.id===typeId);
  return t&&t.search&&t.search[lang]?t.search[lang]:'';
}

// Perfil ativo = cópia do perfil pronto + respostas da primeira abertura. Não altera o `preset`.
function buildProfile(preset,answers){
  const p=JSON.parse(JSON.stringify(preset)),a=answers||{};
  const text=v=>String(v==null?'':v).replace(/[{}]/g,'').replace(/\s+/g,' ').trim().slice(0,120);
  p.me=text(a.me);p.business=text(a.business);p.city=text(a.city);
  if(PF_MODELS.includes(a.sells))p.sells=a.sells;
  const goal=String(a.goalPerMonth==null?'':a.goalPerMonth).trim();
  p.goalPerMonth=/^\d{1,6}$/.test(goal)?Math.min(100000,Number(goal)):0;
  if(PF_LANGS.includes(a.messageLang))p.messageLang=a.messageLang;
  p.baseId=preset.id;p.baseVersion=preset.version;
  return p;
}

// Lead antigo cujo pacote diz "assinatura"/"subscription" vira mensal, uma vez. Devolve quantos mudaram.
function migrateSaleModel(leads){
  let n=0;
  for(const l of leads||[]){
    if(!l.saleModel&&/assinatura|subscription/.test(pfNorm(l.packageName))){l.saleModel='recurring';n++}
  }
  return n;
}

// Valores que entram nas mensagens e na proposta, formatados no IDIOMA DAS MENSAGENS (não no da interface).
const PF_TEXT={
  'pt-BR':{company:'sua empresa',noValue:'[defina o valor]',noMonthly:'[defina a mensalidade]',perMonth:'{amount} por mês',noDeadline:'[defina o prazo]',deadline:'até {days} dias úteis',currency:'BRL'},
  'en-US':{company:'your company',noValue:'[set the amount]',noMonthly:'[set the monthly fee]',perMonth:'{amount} per month',noDeadline:'[set the deadline]',deadline:'within {days} business days',currency:'USD'}
};
function messageContext(lang,o){
  const L=PF_LANGS.includes(lang)?lang:'pt-BR',x=PF_TEXT[L],a=o||{};
  const money=v=>v.toLocaleString(L,{style:'currency',currency:x.currency,maximumFractionDigits:2});
  const value=pfNum(a.value),monthly=pfNum(a.monthly),days=pfNum(a.days),rating=pfNum(a.rating);
  return{
    lang:L,n:String(a.name==null?'':a.name).trim()||x.company,
    value:value>0?money(value):x.noValue,
    monthly:monthly>0?x.perMonth.replace('{amount}',()=>money(monthly)):x.noMonthly,
    deadline:days>0?x.deadline.replace('{days}',()=>String(days)):x.noDeadline,
    rating:rating>=1&&rating<=5?rating.toLocaleString(L,{minimumFractionDigits:1,maximumFractionDigits:1}):''
  };
}

// Tipos de cliente marcados no perfil, com o nome no idioma (ids que não existem mais no catálogo ficam de fora).
function typeOptions(profile,catalog,lang){
  const byId=new Map((catalog||[]).map(t=>[t.id,t]));
  return ((profile&&profile.clientTypes)||[]).filter(id=>byId.has(id)).map(id=>{const t=byId.get(id);return {id,name:(t.name&&(t.name[lang]||t.name['pt-BR']))||id}});
}

// Quantos leads foram fechados no mês ("YYYY-MM").
const closedThisMonth=(leads,month,wonKey)=>(leads||[]).filter(l=>wonKey&&l.status===wonKey&&String(l.closedDate||'').startsWith(month)).length;

// Erro do servidor ("messages.last.pt-BR[0].text: motivo") -> qual texto e o motivo, para mostrar em linguagem simples.
function parseProfileError(detail){
  const d=String(detail==null?'':detail);
  let m=/^messages\.(\w+)\.[\w-]+\[\d+\]\.text: (.*)$/.exec(d);
  if(m)return {where:m[1],why:m[2]};
  m=/^proposal\.[\w-]+\[\d+\]\.text: (.*)$/.exec(d);
  if(m)return {where:'proposal',why:m[1]};
  return {where:'',why:d};
}

// "Restaurar perfil pronto": volta ao texto, pesos e campos do preset e mantém as respostas pessoais.
function restoreProfile(preset,current){
  const c=current||{};
  return buildProfile(preset,{me:c.me,business:c.business,city:c.city,sells:preset.sells,goalPerMonth:c.goalPerMonth,messageLang:c.messageLang});
}

// Confere um passo do assistente da primeira abertura. Devolve o nome do campo com problema ou ''.
function onboardingProblem(step,v){
  const a=v||{};
  if(step===1&&!String(a.me==null?'':a.me).trim())return 'name';
  if(step===4){
    const g=String(a.goalPerMonth==null?'':a.goalPerMonth).trim();
    if(g&&!(/^\d{1,6}$/.test(g)&&Number(g)<=100000))return 'goal';
  }
  if(step===5){
    const c=String(a.city==null?'':a.city);
    if(c.length>120||/[{}]/.test(c))return 'city';
  }
  return '';
}

if(typeof module!=='undefined')module.exports={messageContext,typeOptions,closedThisMonth,parseProfileError,restoreProfile,onboardingProblem,migrateSaleModel,scoreLead,pickType,renderMessage,renderProposal,searchKeyword,saleModelOf,buildProfile,PF_KINDS};
