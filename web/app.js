'use strict';

/* ================= Constantes e estado ================= */
const STAGES=['Novo','Contato inicial','Conversa iniciada','Fazendo protótipo','Proposta enviada','Negociação','Fechado','Perdido'];
const CLOSED=['Fechado','Perdido'];
const IN_PROPOSAL=['Fazendo protótipo','Proposta enviada','Negociação'];
const SITE_STATUSES=['SEM_SITE','SITE_RUIM','TEM_SITE'];
const TEMPERATURES=['FRIO','MORNO','QUENTE'];
const WEEK_MS=7*24*60*60*1000;

const $=id=>document.getElementById(id);
let leads=[], editingId=null, currentPage=1, pageSize=50, view='list';
let toastTimer=null, modalTrigger=null, pendingImport=null, draggedLeadId=null, dialogCancel=null;
const selectedIds=new Set();

// armazenamento
let storageCorrupt=false, storageUnavailable=false, rawLocalBackup=null;
// sincronizacao com a API local do Leadpan
let saveQueue=Promise.resolve(), settings={}, dbRev=null, loaded=false;

/* ================= Utilitários ================= */
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const str=v=>v==null||typeof v==='object'?'':String(v);
const num=v=>Number(String(v||0).replace(',','.'))||0;
const loc=()=>I18N.lang;
const tk=s=>s; // marca textos que so serao traduzidos na hora de mostrar (t(variavel))
const money=v=>num(v).toLocaleString(loc(),{style:'currency',currency:loc()==='en-US'?'USD':'BRL',maximumFractionDigits:2});
const normKey=s=>String(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLocaleLowerCase('pt-BR').replace(/[^a-z0-9]/g,'');
const fmtDate=d=>{const p=String(d).split('-');return p.length===3&&loc()==='en-US'?p[1]+'/'+p[2]+'/'+p[0]:p.reverse().join('/')};
const today=()=>new Intl.DateTimeFormat('en-CA').format(new Date());
const newId=()=>'lead_'+Date.now()+'_'+Math.random().toString(36).slice(2,8);
const isOpen=l=>!CLOSED.includes(l.status);
const overdue=l=>!!(l.followUpDate&&l.followUpDate<today()&&isOpen(l));
const byName=(a,b)=>a.name.localeCompare(b.name,loc());

const siteLabel=s=>({SEM_SITE:t('Não tem site'),SITE_RUIM:t('Site ruim'),TEM_SITE:t('Tem site')}[s]||s||t('Não informado'));
const siteClass=s=>({SEM_SITE:'no',SITE_RUIM:'bad',TEM_SITE:'good'}[s]||'');
const tempLabel=s=>({FRIO:t('Frio'),MORNO:t('Morno'),QUENTE:t('Quente')}[s]||s);
const tempClass=s=>({FRIO:'cold',MORNO:'warm',QUENTE:'hot'}[s]||'');

function ratingText(l){
  const n=Number(l.googleRating);
  return Number.isFinite(n)&&n>=1&&n<=5?n.toLocaleString(loc(),{minimumFractionDigits:1,maximumFractionDigits:1}):'';
}
function reviewsText(l){const c=Number(l.googleReviews)||0;return c?c.toLocaleString(loc())+' '+t('avaliações'):''}

// Pergunta/confirmação dentro da página. O confirm() e o prompt() do navegador podem ser
// bloqueados (e o prompt mostra senha em texto aberto), então o CRM usa a própria janela.
// Devolve: true/null (confirmação), objeto com os campos (perguntas) ou o `value` do botão escolhido.
function askDialog({title,message='',fields=[],ok='OK',danger=false,buttons,validate}){
  return new Promise(resolve=>{
    const overlay=$('dialogOverlay'),previous=document.activeElement;
    $('dialogTitle').textContent=title;
    $('dialogMsg').textContent=message;$('dialogMsg').hidden=!message;
    $('dialogError').textContent='';
    $('dialogFields').innerHTML=fields.map(f=>{
      const id='dlg-'+f.id;
      const control=f.type==='select'
        ?`<select id="${id}">${f.options.map(o=>`<option value="${esc(o)}">${esc(t(o))}</option>`).join('')}</select>`
        :`<input id="${id}" type="${f.type||'text'}" value="${esc(f.value||'')}" autocomplete="${f.autocomplete||'off'}">`;
      return `<div class="field"><label for="${id}">${esc(f.label)}</label>${control}</div>`;
    }).join('');
    const list=buttons||[{label:t('Cancelar'),value:null},{label:ok,value:true,cls:danger?'danger-solid':'primary'}];
    $('dialogActions').innerHTML=list.map((b,i)=>`<button type="button" data-dlg="${i}" class="${b.cls==='danger'?'danger-solid':b.cls||''}">${esc(b.label)}</button>`).join('');

    const close=result=>{
      overlay.classList.remove('show');
      overlay.removeEventListener('click',onClick);overlay.removeEventListener('keydown',onKey);
      dialogCancel=null;resolve(result);
      if(previous&&previous.isConnected)previous.focus();
    };
    const choose=i=>{
      const b=list[i];
      if(b.value===null)return close(null);
      if(!fields.length)return close(b.value);
      const values=Object.fromEntries(fields.map(f=>[f.id,$('dlg-'+f.id).value]));
      const error=validate?validate(values):'';
      if(error){$('dialogError').textContent=error;return}
      close(values);
    };
    const onClick=e=>{
      const btn=e.target.closest('[data-dlg]');
      if(btn)choose(Number(btn.dataset.dlg));
      else if(e.target===overlay)close(null);
    };
    const onKey=e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT'){e.preventDefault();choose(list.findIndex(b=>b.value!==null))}};
    overlay.addEventListener('click',onClick);overlay.addEventListener('keydown',onKey);
    dialogCancel=()=>close(null);
    overlay.classList.add('show');
    // confirmação destrutiva abre com o foco em "Cancelar"; perguntas abrem no primeiro campo
    ($('dialogFields').querySelector('input,select')||$('dialogActions').querySelector('button')).focus();
  });
}
const askConfirm=(message,opts={})=>askDialog({message,...opts}).then(r=>r===true);

async function api(method,path,body,extraHeaders){
  const headers={...(body===undefined?{}:{'Content-Type':'application/json'}),...(extraHeaders||{})};
  const r=await fetch(path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});
  if(!r.ok){
    const e=new Error(method+' '+path+' '+r.status);e.status=r.status;e.detail='';
    try{e.detail=(await r.json()).error||''}catch(_){}
    throw e;
  }
  const rev=r.headers.get('X-Rev');
  if(rev!==null)dbRev=rev;
  return r.json();
}
const getSetting=k=>settings[k];
function setSetting(k,v){
  settings[k]=String(v);
  api('PUT','/api/settings',{[k]:String(v)}).catch(()=>{storageUnavailable=true;syncStorageWarning()});
}

function download(blob,filename){
  const url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;a.download=filename;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

function notify(msg){
  const t=$('toast');t.textContent=msg;t.classList.add('show');
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.classList.remove('show'),2800);
}

/* ================= CSV ================= */
// Lê CSV (vírgula, ponto e vírgula ou tab) e devolve uma lista de objetos {coluna: valor}.
function parseCSV(text){
  text=String(text||'').replace(/^﻿/,'');
  const first=text.split(/\r?\n/,1)[0]||'';
  const counts={',':0,';':0,'\t':0};
  let quote=false;
  for(let i=0;i<first.length;i++){
    const c=first[i];
    if(c==='"'&&first[i+1]==='"'){i++;continue}
    if(c==='"'){quote=!quote;continue}
    if(!quote&&c in counts)counts[c]++;
  }
  const best=Object.entries(counts).sort((a,b)=>b[1]-a[1])[0];
  const delimiter=best[1]?best[0]:',';

  const rows=[];let row=[],cell='',quoted=false;
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(quoted){
      if(c==='"'&&text[i+1]==='"'){cell+='"';i++}
      else if(c==='"')quoted=false;
      else cell+=c;
    }else if(c==='"')quoted=true;
    else if(c===delimiter){row.push(cell);cell=''}
    else if(c==='\n'){row.push(cell);rows.push(row);row=[];cell=''}
    else if(c!=='\r')cell+=c;
  }
  if(cell.length||row.length){row.push(cell);rows.push(row)}
  if(!rows.length)return [];

  const headers=rows.shift().map(x=>x.trim());
  // remove o apóstrofo que a exportação coloca antes de =, +, - ou @ (proteção contra fórmulas do Excel)
  const clean=v=>(v||'').trim().replace(/^'(?=[\u0000- ]*[=+\-@])/,'');
  return rows.filter(r=>r.some(x=>x.trim())).map(r=>Object.fromEntries(headers.map((h,i)=>[h,clean(r[i])])));
}

function csvSafe(v){
  let s=String(v??'');
  if(/^[\u0000- ]*[=+\-@]/.test(s))s="'"+s;
  return /[",\r\n]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s;
}

/* ================= Normalização de um lead ================= */
function moneyValue(value,fallback='0'){
  if(value==null||String(value).trim()==='')return fallback;
  let s=String(value).replace(/[R$\s ]/g,'');
  if(s.includes(',')&&s.includes('.'))s=s.lastIndexOf(',')>s.lastIndexOf('.')?s.replace(/\./g,'').replace(',','.'):s.replace(/,/g,'');
  else if(s.includes(','))s=s.replace(',','.');
  const n=Number(s);
  return Number.isFinite(n)&&n>=0?String(n):fallback;
}

function parseHistory(value){
  if(Array.isArray(value))return value;
  if(typeof value==='string'&&value.trim()){
    try{const parsed=JSON.parse(value);return Array.isArray(parsed)?parsed:[]}catch(e){return []}
  }
  return [];
}

function ratingFromNotes(notes){
  const patterns=[
    /\bnota\s*:?\s*([0-5](?:[.,]\d)?)/i,
    /(?:nota(?:\s+(?:do|no))?\s+google|google(?:\s+maps)?|nota)\s*[:\-]?\s*([1-5](?:[.,]\d)?)/i,
    /\b([1-5](?:[.,]\d)?)\s*(?:\/\s*5|estrelas?|★)/i
  ];
  for(const re of patterns){
    const m=notes.match(re),n=m?Number(m[1].replace(',','.')):NaN;
    if(n>=1&&n<=5)return n;
  }
  return '';
}

// Aceita AAAA-MM-DD ou DD/MM/AAAA e devolve AAAA-MM-DD (ou vazio se a data não existir).
function isoDate(v){
  const s=String(v||'').trim();
  let m=s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if(!m){const b=s.match(/^(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})$/);if(b)m=[0,b[3],b[2].padStart(2,'0'),b[1].padStart(2,'0')]}
  if(!m)return '';
  const iso=`${m[1]}-${m[2]}-${m[3]}`,d=new Date(iso+'T12:00:00Z');
  return !isNaN(d)&&d.toISOString().slice(0,10)===iso?iso:'';
}

// Aceita lead de qualquer origem (CSV, JSON antigo, formulário) e devolve sempre o mesmo formato.
function normalize(raw){
  const src=raw&&typeof raw==='object'&&!Array.isArray(raw)?raw:{};
  const pick=(...keys)=>{for(const k of keys){const v=src[k];if(v!=null&&v!=='')return str(v)}return ''};

  let siteStatus=pick('siteStatus','site_status','status_site').toUpperCase();
  if(!SITE_STATUSES.includes(siteStatus))siteStatus=pick('site','website','url')?'TEM_SITE':'SEM_SITE';
  let temperature=pick('temperature','temperatura').toUpperCase();
  if(!TEMPERATURES.includes(temperature))temperature='FRIO';

  const notes=pick('notes','observacoes','observações');

  let rating=Number(pick('googleRating','google_rating','notaGoogle','nota_google','googleStars','google_stars').replace(',','.'));
  if(!(rating>=1&&rating<=5))rating=ratingFromNotes(notes);

  let reviews=pick('googleReviews','google_reviews','avaliacoesGoogle','avaliacoes_google','reviews','numreviews');
  if(!reviews){const m=notes.match(/([\d.,]+)\s*avalia(?:ções|coes)/i);if(m)reviews=m[1]}

  const rawTags=src.tags;
  const tags=(Array.isArray(rawTags)?rawTags:typeof rawTags==='string'?rawTags.split(/[;,]/):[]).map(t=>str(t).trim()).filter(Boolean);

  const history=parseHistory(src.history).filter(h=>h&&typeof h==='object')
    .map(h=>({type:str(h.type)||'Contato',text:str(h.text),date:str(h.date)}));

  return{
    id:pick('id')||newId(),
    name:pick('name','nome','empresa','company')||t('Empresa sem nome'),
    niche:pick('niche','categoria','category'),
    bairro:pick('bairro','regiao','region'),
    siteStatus,temperature,
    followUpDate:isoDate(pick('followUpDate','follow_up_date','followup','retorno')),
    phone:pick('phone','telefone','whatsapp'),
    email:pick('email','e-mail'),
    website:pick('website','site','url'),
    value:moneyValue(pick('value','valor','valor_estimado')),
    status:pick('status','etapa','stage')||'Novo',
    mapsUrl:pick('mapsUrl','maps_url','google_maps','maps'),
    notes,
    extra:pick('extra','contato_extra'),
    siteCost:moneyValue(pick('siteCost','site_cost','custo')),
    monthlyRevenue:moneyValue(pick('monthlyRevenue','monthly_revenue','manutencao_mensal')),
    history,
    nextAction:pick('nextAction','next_action'),
    tags,
    proposalValue:moneyValue(pick('proposalValue','proposal_value'),''),
    proposalDate:isoDate(pick('proposalDate','proposal_date')),
    packageName:pick('packageName','package','pacote'),
    lossReason:pick('lossReason','loss_reason'),
    saleModel:['once','recurring'].includes(pick('saleModel','sale_model'))?pick('saleModel','sale_model'):'',
    closedDate:isoDate(pick('closedDate','closed_date')),
    googleRating:rating,
    googleReviews:reviews?Math.max(0,parseInt(reviews.replace(/\D/g,''),10)||0):'',
    placeId:pick('placeId'),cid:pick('cid')   // chaves do achado que originou o lead (evitam repetir na proxima busca)
  };
}

// Garante que dois leads nunca tenham o mesmo id.
function withUniqueIds(list){
  const seen=new Set();
  return list.map(l=>{
    if(!l.id||seen.has(String(l.id)))l.id=newId();
    seen.add(String(l.id));
    return l;
  });
}

// Valida e normaliza uma lista vinda de backup JSON.
function validRows(input){
  if(!Array.isArray(input)||input.length>50000)throw new Error(t('Lista inválida ou grande demais'));
  return withUniqueIds(input.map(raw=>{
    if(!raw||typeof raw!=='object'||Array.isArray(raw))throw new Error(t('Registro inválido'));
    if(raw.name==null||!String(raw.name).trim())throw new Error(t('Lead sem nome'));
    return normalize(raw);
  }));
}

/* ================= Armazenamento ================= */
async function load(){
  try{
    settings=await api('GET','/api/settings');
    const parsed=await api('GET','/api/leads');
    leads=withUniqueIds(parsed.map(normalize));
    loaded=true;
  }catch(e){storageUnavailable=true;leads=[]}
}

// Envia a lista inteira ao banco, numa transacao so. O banco recusa (409) se outra aba mudou a base antes.
async function saveRemote(){
  if(!loaded){storageUnavailable=true;notify(t('Não foi possível salvar no Leadpan local. Exporte um backup completo.'));return false}
  const snapshot=leads.slice();
  const task=saveQueue.then(()=>api('PUT','/api/leads?replace=1',snapshot,{'X-Rev':dbRev}));
  saveQueue=task.catch(()=>{});
  try{await task;storageUnavailable=false;return true}
  catch(e){
    if(e.status===409){
      loaded=false;
      notify(t('Outra aba ou janela alterou os dados. Vou recarregar a página; refaça sua última alteração.'));
      setTimeout(()=>location.reload(),2500);
      return false;
    }
    storageUnavailable=true;notify(t('Não foi possível salvar no Leadpan local. Exporte um backup completo.'));return false;
  }
}

// Grava a base. Devolve true se gravou. Em caso de falha já avisa o usuário.
async function save(){
  let ok;
  if(storageCorrupt){notify(t('Base local inválida: restaure um backup antes de salvar.'));ok=false}
  else ok=await saveRemote();
  syncStorageWarning();
  return ok;
}

// Grava e só mostra a mensagem de sucesso se realmente gravou.
async function commit(message){
  const ok=await save();
  if(ok)notify(message);
  return ok;
}

function syncStorageWarning(){
  const box=$('storageWarning');
  if(storageCorrupt){
    box.hidden=false;
    box.innerHTML='<strong>'+t('Não salvei nem substituí sua base.')+'</strong>'+t('Os dados lidos parecem inválidos. Use “Restaurar backup” e selecione um backup JSON válido. Evite criar ou editar leads até restaurar.');
  }else if(storageUnavailable){
    box.hidden=false;
    box.innerHTML='<strong>'+t('O Leadpan não conseguiu salvar seus dados.')+'</strong>'+t('Você pode continuar trabalhando, mas as alterações podem se perder ao fechar a página. Confira se o Leadpan ainda está rodando e exporte um backup.');
  }else{
    box.hidden=true;box.textContent='';
  }
}

function backupAlert(){
  const t=Number(getSetting('lastBackup')||0);
  $('backupAlert').hidden=!!t&&Date.now()-t<=WEEK_MS;
}

/* ================= Prioridade, filtros e ordenação ================= */
function score(l){
  return profile?scoreLead(profile,l,{today:today(),isOpen:isOpen(l),inProposal:IN_PROPOSAL}):0;
}

function compareLeads(mode){
  return(a,b)=>{
    if(mode==='name')return byName(a,b);
    if(mode==='follow'){
      if(overdue(a)!==overdue(b))return overdue(a)?-1:1;
      return(a.followUpDate||'9999').localeCompare(b.followUpDate||'9999')||byName(a,b);
    }
    if(mode==='priority'){
      if(overdue(a)!==overdue(b))return overdue(a)?-1:1;
      return score(b)-score(a)||byName(a,b);
    }
    // google: maior nota primeiro, depois mais avaliações; sem nota por último
    const av=a.googleRating===''?NaN:Number(a.googleRating),bv=b.googleRating===''?NaN:Number(b.googleRating);
    const ah=Number.isFinite(av),bh=Number.isFinite(bv);
    if(ah!==bh)return ah?-1:1;
    if(ah&&av!==bv)return bv-av;
    if(ah){const ac=Number(a.googleReviews)||0,bc=Number(b.googleReviews)||0;if(ac!==bc)return bc-ac}
    return byName(a,b);
  };
}

function filtered(){
  const q=$('search').value.trim().toLocaleLowerCase('pt-BR'),site=$('siteFilter').value,temp=$('tempFilter').value,
    stage=$('stageFilter').value,follow=$('followFilter').value,tag=$('tagFilter').value;
  return leads.filter(l=>
    (!q||[l.name,l.niche,l.bairro,l.phone,l.email,l.notes,l.extra,...(l.tags||[])].join(' ').toLocaleLowerCase('pt-BR').includes(q))&&
    (!site||l.siteStatus===site)&&(!temp||l.temperature===temp)&&(!stage||l.status===stage)&&
    (!follow||(follow==='overdue'?overdue(l):!!l.followUpDate))&&(!tag||(l.tags||[]).includes(tag))
  ).sort(compareLeads($('ratingSort').value||'google'));
}

function refreshTags(){
  const el=$('tagFilter'),v=el.value,all=[...new Set(leads.flatMap(l=>l.tags||[]))].sort((a,b)=>a.localeCompare(b,loc()));
  el.innerHTML='<option value="">'+t('Todas as tags')+'</option>'+all.map(t=>`<option value="${esc(t)}">${esc(t)}</option>`).join('');
  if(all.includes(v))el.value=v;
}

// Etapas importadas que não existem no funil padrão aparecem como opções extras.
function syncStageOptions(){
  for(const id of ['stageFilter','status']){
    const select=$(id),current=select.value;
    select.querySelectorAll('option[data-custom-stage]').forEach(o=>o.remove());
    for(const stage of new Set(leads.map(l=>l.status).filter(s=>s&&!STAGES.includes(s)))){
      const option=document.createElement('option');
      option.value=stage;option.textContent=t('{stage} (importada)',{stage});option.dataset.customStage='1';
      select.appendChild(option);
    }
    if([...select.options].some(o=>o.value===current))select.value=current;
  }
}

/* ================= Links externos ================= */
// Perfil ativo e catálogo de tipos de cliente (vêm do servidor; a lógica está em js/profile.js).
let profile=null, catalog=[], presets=[];
const messageCtx=l=>messageContext(profile.messageLang,{name:l.name||$('name').value,rating:l.googleRating});

const KIND_LABEL={first:tk('Abertura'),offer:tk('Proposta'),follow_up:tk('Follow-up'),last:tk('Última tentativa'),proposal:tk('Pós-proposta')};
function template(l,kind){return profile?renderMessage(profile,catalog,kind,l,messageCtx(l)):''}

// ----- Follow-up automático: depois de cada mensagem, agenda o próximo passo -----
const NEXT_ACTION={first:tk('Fazer follow-up'),offer:tk('Fazer follow-up'),follow_up:tk('Última tentativa'),last:'',proposal:tk('Fazer follow-up')};
const nextStep=kind=>({days:profile?profile.cadence[kind]:0,action:NEXT_ACTION[kind]});
const addDays=(date,n)=>{const d=new Date(date+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};

// Qual mensagem faz sentido agora para este lead.
function autoKind(l){
  if(l.proposalDate||['Proposta enviada','Negociação'].includes(l.status))return 'proposal';
  const h=l.history||[],lastReply=h.map(x=>x.type).lastIndexOf('Resposta recebida');
  const sent=h.slice(lastReply+1).filter(x=>x.type==='WhatsApp enviado').length;
  if(lastReply>=0&&sent===0)return 'offer';
  return sent===0?'first':sent===1?'follow_up':'last';
}

async function contactDone(l,kind){
  l.history.push({type:'WhatsApp enviado',text:t('Mensagem: {kind}',{kind:t(KIND_LABEL[kind])}),date:new Date().toISOString()});
  if(l.status==='Novo')l.status='Contato inicial';
  const step=nextStep(kind);
  l.followUpDate=step.days?addDays(today(),step.days):'';
  l.nextAction=step.action;
  render();
  await commit(step.days?t('Contato registrado. Próximo retorno em {date}: {action}.',{date:fmtDate(l.followUpDate),action:t(step.action)}):t('Contato registrado. Sequência encerrada.'));
}

// Atualiza no formulário aberto só os campos que o follow-up mexeu.
function syncFormSchedule(l){
  for(const k of ['status','followUpDate','nextAction','proposalDate'])$(k).value=l[k]??'';
  renderHistory(l);
}

// ----- Proposta -----
function buildProposal(l){
  if(!profile)return '';
  const form={...l,siteStatus:$('siteStatus').value,saleModel:$('saleModel').value,niche:$('niche').value||l.niche};
  const model=saleModelOf(form,profile);
  const value=num($('proposalValue').value)||num($('value').value);
  const monthly=num($('monthlyRevenue').value)||(model==='recurring'?num($('proposalValue').value):0);
  return renderProposal(profile,catalog,form,messageContext(profile.messageLang,{name:l.name||$('name').value,value,monthly,days:Number($('proposalDays').value),rating:l.googleRating}));
}
async function proposalDone(l){
  const pkg=$('packageName').value.trim()||'Site';
  l.history.push({type:'Proposta enviada',text:pkg,date:new Date().toISOString()});
  if(!CLOSED.includes(l.status))l.status='Proposta enviada';
  if(!l.proposalDate)l.proposalDate=today();
  l.followUpDate=addDays(today(),nextStep('proposal').days);
  l.nextAction=nextStep('proposal').action;
  render();
  await commit(t('Proposta registrada. Próximo retorno em {date}.',{date:fmtDate(l.followUpDate)}));
}

// Codigo de pais do WhatsApp: gravado no primeiro uso (55 em pt-BR, 1 em en-US) e so muda se o usuario editar.
const defaultCountry=()=>loc()==='en-US'?'1':'55';
const waCountry=()=>(getSetting('defaultCountryCode')||'55').replace(/\D/g,'')||'55';
function whatsappUrl(phone,text){
  const p=waNumber(phone,waCountry());
  return p?'https://wa.me/'+p+'?text='+encodeURIComponent(text):'';
}
function mapsUrl(l){
  if(l.mapsUrl&&/^https?:\/\//i.test(l.mapsUrl))return l.mapsUrl;
  return 'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent([l.name,l.bairro].filter(Boolean).join(' '));
}
const openExternal=url=>window.open(url,'_blank','noopener,noreferrer');

/* ================= Renderização ================= */
function actionsHtml(l,cls){
  const id=esc(l.id),wa=canWhatsapp(l.phone,waCountry());
  return `<div class="${cls}"><button data-act="details" data-id="${id}">${t('Detalhes')}</button><button class="${cls==='row-actions'?'icon-btn':''}" data-act="maps" data-id="${id}" title="${t('Abrir no Google Maps')}"${cls==='row-actions'?` aria-label="${t('Abrir no Google Maps')}"`:''}>${cls==='row-actions'?'<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M12 21s-6-5.6-6-10a6 6 0 0112 0c0 4.4-6 10-6 10z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="12" cy="11" r="2" fill="currentColor"/></svg>':'Maps ↗'}</button>${wa?`<button class="subtle${cls==='row-actions'?' icon-btn':''}" data-act="wa" data-id="${id}" title="${t('Abrir WhatsApp: {kind}',{kind:t(KIND_LABEL[autoKind(l)])})}"${cls==='row-actions'?` aria-label="${t('Abrir WhatsApp: {kind}',{kind:t(KIND_LABEL[autoKind(l)])})}"`:''}>${cls==='row-actions'?'<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M4 20l1.4-4.2A8 8 0 1112 20a8 8 0 01-3.8-1z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>':'WhatsApp ↗'}</button>`:''}<button class="delete-one${cls==='row-actions'?' icon-btn':''}" data-act="delete" data-id="${id}" title="${t('Excluir este lead')}" aria-label="${t('Excluir este lead')}">${cls==='row-actions'?'<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>':t('Excluir')}</button></div>`;
}
function ratingHtml(l){
  return `<strong>${esc(ratingText(l)||t('Sem avaliação'))}</strong>`+(reviewsText(l)?`<div class="sub">${esc(reviewsText(l))}</div>`:'');
}
function checkboxHtml(l){
  return `<input class="lead-select" type="checkbox" data-select-id="${esc(l.id)}" ${selectedIds.has(String(l.id))?'checked':''} aria-label="${esc(t('Selecionar {name}',{name:l.name}))}">`;
}
// Pepita: marca de ouro nos leads de prioridade alta.
function nuggetHtml(l){
  return score(l)>=nuggetMin()?`<svg class="nugget" viewBox="0 0 12 12" role="img" aria-label="${esc(t('Pepita: prioridade alta'))}"><path d="M6 1l4 3-1.2 6H3.2L2 4z" fill="currentColor"/></svg>`:'';
}
function identityHtml(l,withPhone=true){
  return `<div class="company" title="${esc(l.name)}">${nuggetHtml(l)}${esc(l.name)}</div>${withPhone?`<div class="sub truncate">${esc(l.niche)}${l.bairro?' · '+esc(l.bairro):''}</div><div class="sub mono">${esc(l.phone)}</div>`:''}`;
}

function rowHtml(l){
  const late=overdue(l);
  const follow=l.followUpDate?`<span class="${late?'late':''}">${esc(fmtDate(l.followUpDate))}${late?' · '+t('vencido'):''}</span>`:'<span class="sub">'+t('Não agendado')+'</span>';
  return `<tr><td class="select-cell">${checkboxHtml(l)}</td><td>${identityHtml(l,false)}<div class="sub truncate"><span class="mono">${esc(l.phone||'—')}</span> · ${esc(l.niche)}${l.bairro?' · '+esc(l.bairro):''}</div></td><td>${ratingHtml(l)}</td><td class="site-only"><span class="pill ${siteClass(l.siteStatus)}">${esc(siteLabel(l.siteStatus))}</span></td><td><span class="pill ${tempClass(l.temperature)}">${esc(tempLabel(l.temperature))}</span></td><td><span class="pill">${esc(t(l.status))}</span></td><td class="wrapok">${follow}</td><td class="num r">${score(l)}</td><td class="num r">${money(l.value)}</td><td>${actionsHtml(l,'row-actions')}</td></tr>`;
}

function cardHtml(l){
  return `<article class="mobile-card"><div class="mc-select">${checkboxHtml(l)}<span class="sub">${t('Selecionar lead')}</span></div><div class="mc-top"><div>${identityHtml(l)}</div><span class="pill ${tempClass(l.temperature)}">${esc(tempLabel(l.temperature))}</span><span class="priority-score">${score(l)}/100</span></div><div class="google-rating-mobile sub">Google: ${ratingHtml(l)}</div><div class="mc-pills"><span class="pill site-only ${siteClass(l.siteStatus)}">${esc(siteLabel(l.siteStatus))}</span><span class="pill">${esc(t(l.status))}</span>${overdue(l)?'<span class="pill hot">'+t('Retorno vencido')+'</span>':''}</div><div class="sub" style="margin-top:8px">${t('Retorno')}: ${l.followUpDate?esc(fmtDate(l.followUpDate)):t('não agendado')} · ${money(l.value)}</div>${actionsHtml(l,'mc-actions')}</article>`;
}

function syncSelection(pageList){
  const all=pageList.length>0&&pageList.every(l=>selectedIds.has(String(l.id)));
  const some=pageList.some(l=>selectedIds.has(String(l.id)));
  for(const id of ['selectAll','selectAllTable']){$(id).checked=all;$(id).indeterminate=!all&&some}
  $('selectedCount').textContent=selectedIds.size===1?t('1 selecionado'):t('{n} selecionados',{n:selectedIds.size});
  $('deleteSelected').disabled=selectedIds.size===0;
}

function syncTabs(){
  const cur=tabFor({follow:$('followFilter').value,site:$('siteFilter').value,temp:$('tempFilter').value});
  for(const b of document.querySelectorAll('.tab[data-tab]')){
    const on=b.dataset.tab===cur;
    b.setAttribute('aria-selected',String(on));
    b.tabIndex=on||(!cur&&b.dataset.tab==='todos')?0:-1;
  }
}
for(const b of document.querySelectorAll('.tab[data-tab]')){
  b.onclick=()=>{
    const f=filtersFor(b.dataset.tab);
    $('followFilter').value=f.follow;$('siteFilter').value=f.site;$('tempFilter').value=f.temp;
    currentPage=1;render();
  };
  b.onkeydown=e=>{
    const tabs=[...document.querySelectorAll('.tab[data-tab]')],i=tabs.indexOf(b);
    const go=e.key==='ArrowRight'?tabs[(i+1)%tabs.length]:e.key==='ArrowLeft'?tabs[(i-1+tabs.length)%tabs.length]:null;
    if(go){e.preventDefault();go.focus();go.click()}
  };
}

function render(){
  applyFields();
  syncTabs();
  syncStageOptions();
  refreshTags();
  const list=filtered(),pages=Math.max(1,Math.ceil(list.length/pageSize));
  currentPage=Math.min(Math.max(1,currentPage),pages);
  const start=(currentPage-1)*pageSize,pageList=list.slice(start,start+pageSize);

  countUp($('totalStat'),leads.length);
  countUp($('noSiteStat'),leads.filter(l=>l.siteStatus==='SEM_SITE').length);
  countUp($('hotStat'),leads.filter(l=>l.temperature==='QUENTE'&&isOpen(l)).length);
  countUp($('followStat'),leads.filter(overdue).length);
  renderDashboard();
  if(view==='kanban')renderKanban(list);

  $('countLabel').textContent=t('Exibindo {from}–{to} de {total} leads filtrados',{from:list.length?start+1:0,to:Math.min(start+pageSize,list.length),total:list.length});
  $('countLabelBottom').textContent=t('Base completa: {n} leads',{n:leads.length});
  $('pageInfo').textContent=t('Página {page} de {pages}',{page:currentPage,pages});
  $('prevPage').disabled=currentPage<=1;
  $('nextPage').disabled=currentPage>=pages;

  const listHtml=view!=='kanban';   // no funil a tabela fica escondida: nao gasta tempo montando
  $('tbody').innerHTML=listHtml?pageList.map(rowHtml).join(''):'';
  $('mobileCards').innerHTML=listHtml?pageList.map(cardHtml).join(''):'';
  $('empty').hidden=list.length!==0;
  $('empty').textContent=leads.length?t('Nenhum lead encontrado com esses filtros.'):t('Nenhum lead ainda. Importe um CSV ou crie o primeiro lead.');
  const showList=view==='list'&&list.length>0;
  $('tableWrap').hidden=!showList;
  $('mobileCards').hidden=!showList;

  syncSelection(pageList);
  backupAlert();
  syncStorageWarning();
  // movimento: so na primeira vez que cada lista aparece
  if(view==='kanban')reveal('kanban',document.querySelectorAll('.kanban-card'));
  else reveal('leads',document.querySelectorAll('#tbody tr, .mobile-card'));
  reveal('today',document.querySelectorAll('#todayList .dash-item'));
  glintOnce([...document.querySelectorAll('.nugget')].find(motionVisible));
}

const nuggetMin=()=>profile?profile.nuggetMin:60; // pontuacao a partir da qual o lead e uma "pepita"
const getGoal=()=>Number(getSetting('goal'))||0;
function dayOf(iso){const d=new Date(iso);return isNaN(d)?'':new Intl.DateTimeFormat('en-CA').format(d)}

function renderDashboard(){
  const date=today(),open=leads.filter(isOpen);
  const due=open.filter(l=>l.followUpDate&&l.followUpDate<=date).sort((a,b)=>a.followUpDate.localeCompare(b.followUpDate));
  const hot=open.filter(l=>l.temperature==='QUENTE'&&!l.followUpDate);
  const fresh=open.filter(l=>(!showSite()||l.siteStatus!=='TEM_SITE')&&!(l.history||[]).length&&!l.followUpDate&&!hot.includes(l))
    .sort((a,b)=>score(b)-score(a)||compareLeads('google')(a,b)).slice(0,5);
  const todo=[...due,...hot].slice(0,8);
  const contactsToday=leads.reduce((s,l)=>s+(l.history||[]).filter(h=>dayOf(h.date)===date).length,0);

  const row=(l,sub)=>`<div class="dash-item"><div><strong>${esc(l.name)}</strong><div class="mini-stat">${sub}</div></div><button data-dash-id="${esc(l.id)}">${t('Abrir')}</button></div>`;
  $('todaySummary').textContent=t('{due} retorno(s) para hoje ou atrasados · {hot} lead(s) quente(s) sem próxima ação · {contacts} contato(s) registrado(s) hoje.',{due:due.length,hot:hot.length,contacts:contactsToday});
  $('todayList').innerHTML=(todo.length
    ?todo.map(l=>row(l,(l.followUpDate?t('Retorno')+': '+esc(fmtDate(l.followUpDate))+' · ':'')+esc(t(l.nextAction||'Definir próxima ação'))+(overdue(l)?' · '+t('ATRASADO'):''))).join('')
    :'<div class="dash-empty">'+t('Nenhum retorno atrasado. Abordar um lead novo é o próximo passo.')+'</div>')
    +'<div class="dash-sub">'+(showSite()?t('Próximos para abordar (sem site e sem contato)'):t('Próximos para abordar (sem contato)'))+'</div>'
    +(fresh.length?fresh.map(l=>row(l,[showSite()?esc(siteLabel(l.siteStatus)):'',ratingText(l)?'Google '+esc(ratingText(l)):'',t('Prioridade {n}/100',{n:score(l)})].filter(Boolean).join(' · '))).join(''):'<div class="dash-empty">'+t('Todos os leads já foram contatados.')+'</div>');

  const sum=(list,key)=>list.reduce((s,l)=>s+num(l[key]),0);
  const pct=(a,b)=>b?Math.round(a/b*100):0;
  const closed=leads.filter(l=>l.status==='Fechado'),lost=leads.filter(l=>l.status==='Perdido');
  const proposals=leads.filter(l=>IN_PROPOSAL.includes(l.status));
  const month=date.slice(0,7),monthRevenue=sum(closed.filter(l=>(l.closedDate||'').startsWith(month)),'value'),goal=getGoal();
  const loss={};
  lost.forEach(l=>{const k=t(l.lossReason||tk('Sem motivo informado'));loss[k]=(loss[k]||0)+1});

  const item=(label,value)=>`<div class="dash-item"><span>${esc(label)}</span><strong>${value}</strong></div>`;
  let html='<div class="dash-sub" style="margin-top:0">'+t('Meta do mês')+'</div>'
    +`<label class="dash-item"><span>${t('Meta de vendas')} (${loc()==='en-US'?'$':'R$'})</span><input id="goalInput" type="number" min="0" step="100" value="${goal||''}" placeholder="${t('Ex.: 3000')}" style="width:120px"></label>`
    +item(t('Fechado neste mês'),goal?t('{done} de {goal} ({pct}%)',{done:money(monthRevenue),goal:money(goal),pct:pct(monthRevenue,goal)}):money(monthRevenue))
    +(goal?`<div class="goal-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.min(100,pct(monthRevenue,goal))}" aria-label="${t('Progresso da meta do mês')}"><span style="width:${Math.min(100,pct(monthRevenue,goal))}%"></span></div>`:'')
    +'<div class="dash-sub">'+t('Valores')+'</div>'
    +item(t('Propostas / negociações'),proposals.length)
    +item(t('Valor em aberto estimado'),money(sum(proposals,'value')))
    +item(t('Vendas fechadas (valor estimado)'),money(sum(closed,'value')))
    +(fieldOn('siteCost')?item(t('Custo estimado das vendas fechadas'),money(sum(closed,'siteCost'))):'')
    +(fieldOn('monthlyRevenue')?item(t('Manutenção mensal prevista'),money(sum(closed,'monthlyRevenue'))+t('/mês')):'')
    +item(t('Ticket médio fechado'),money(closed.length?sum(closed,'value')/closed.length:0))
    +item(t('Perdidos registrados'),lost.length)
    ;
  if(Object.keys(loss).length)html+=item(t('Motivos de perda'),Object.entries(loss).map(([k,v])=>esc(k)+': '+v).join(' · '));
  $('salesSummary').innerHTML=html;
  const clientsGoal=profile?profile.goalPerMonth:0;
  $('clientsGoalCard').hidden=!(clientsGoal>0);
  if(clientsGoal>0){
    const done=closedThisMonth(leads,month),p=Math.min(100,pct(done,clientsGoal));
    $('clientsGoalBody').innerHTML=item(t('Clientes fechados no mês'),t('{done} de {goal}',{done,goal:clientsGoal}))
      +`<div class="goal-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${p}" aria-label="${t('Progresso da meta de clientes')}"><span style="width:${p}%"></span></div>`;
  }
  renderSieve();
}

let sieveShown=false;
function renderSieve(){
  const box=$('sieve');
  if(!leads.length){box.innerHTML='<div class="dash-empty">'+t('Nenhum lead ainda. Importe um CSV ou crie o primeiro lead.')+'</div>';return}
  drawSieve(box,sieveModel(leads,STAGES),{title:t('Peneira de vendas'),stage:s=>esc(t(s)),pass:p=>t('{pct}% passam',{pct:p})});
  if(!sieveShown&&motionVisible(box)&&!prefersReduced()){box.firstChild.classList.add('animate');sieveShown=true}
}

document.addEventListener('change',e=>{
  if(e.target.id!=='goalInput')return;
  setSetting('goal',Math.max(0,Number(e.target.value)||0));
  renderDashboard();
  notify(t('Meta salva.'));
});

function renderKanban(list){
  list=list||filtered();
  const stages=[...STAGES,...new Set(list.map(l=>l.status).filter(s=>s&&!STAGES.includes(s)))];
  $('kanbanBoard').innerHTML=stages.map(stage=>{
    const group=list.filter(l=>l.status===stage),total=group.reduce((s,l)=>s+num(l.value),0);
    const cards=group.map(l=>{
      const id=esc(l.id),name=esc(l.name),due=overdue(l);
      const rating=ratingText(l)?ratingText(l)+(reviewsText(l)?' · '+reviewsText(l):''):t('Sem nota registrada');
      return `<article class="kanban-card" tabindex="0" role="group" aria-label="${t('Lead {name}',{name})}" draggable="true" data-card-id="${id}"><div class="k-title"><strong>${nuggetHtml(l)}${name}</strong></div><div class="k-sub">${esc(l.niche||t('Sem categoria'))}${l.bairro?' · '+esc(l.bairro):''}</div><div class="k-pills"><span class="pill site-only ${siteClass(l.siteStatus)}">${esc(siteLabel(l.siteStatus))}</span><span class="pill ${tempClass(l.temperature)}">${esc(tempLabel(l.temperature))}</span></div><div class="k-rating">Google: <b>${esc(rating)}</b></div><div class="k-next ${due?'is-due':''}">${esc(t(l.nextAction||'Definir próxima ação'))} · ${l.followUpDate?esc(fmtDate(l.followUpDate)):t('Sem data')}${due?' · '+t('VENCIDO'):''}</div><div class="k-value">${money(l.value)}</div><label class="sr-only" for="stage-${id}">${t('Mover {name} para outra etapa',{name})}</label><select id="stage-${id}" class="kanban-stage-select" data-stage-select="${id}">${stages.map(s=>`<option value="${esc(s)}"${s===stage?' selected':''}>${esc(t(s))}</option>`).join('')}</select></article>`;
    }).join('');
    return `<section class="kanban-col" data-stage="${esc(stage)}"><header class="kanban-head"><h3>${esc(t(stage))}</h3><span class="kanban-count">${group.length}</span></header><div class="kanban-total">${t('{amount} em oportunidades',{amount:money(total)})}</div>${cards||'<div class="kanban-empty">'+t('Nenhum lead nesta etapa.')+'</div>'}</section>`;
  }).join('');
}

function setView(next){
  view=next;
  const kanban=view==='kanban';
  $('kanbanBoard').hidden=!kanban;
  $('bulkBar').hidden=kanban;
  render();
  if(kanban)$('kanbanBoard').scrollLeft=0;
}

/* ================= Janela de detalhes do lead ================= */
const FORM_TEXT_FIELDS=['name','niche','bairro','phone','email','website','siteStatus','temperature','status','followUpDate','value','siteCost','monthlyRevenue','mapsUrl','extra','notes','nextAction','proposalValue','proposalDate','packageName','lossReason','googleRating','googleReviews','saleModel'];

function openModal(id){
  modalTrigger=document.activeElement;
  editingId=id?String(id):null;
  const l=(id&&leads.find(x=>String(x.id)===String(id)))||{siteStatus:'SEM_SITE',temperature:'FRIO',status:'Novo',value:'400'};
  $('leadForm').reset();
  for(const k of FORM_TEXT_FIELDS)$(k).value=l[k]??'';
  $('saleModel').value=l.saleModel||(profile?profile.sells:'once');
  $('tags').value=(l.tags||[]).join(', ');
  $('modalTitle').textContent=id?t('Detalhes da empresa'):t('Novo lead');
  $('deleteBtn').style.visibility=id?'visible':'hidden';
  renderHistory(l);
  $('messageTemplate').value=id?autoKind(l):'first';
  $('proposalPreview').hidden=true;$('proposalPreview').value='';
  $('overlay').classList.add('show');
  $('name').focus();
}

function closeModal(){
  const wasOpen=$('overlay').classList.contains('show');
  const leadId=editingId,scrollY=window.scrollY;
  $('overlay').classList.remove('show');
  editingId=null;
  // Devolve o foco ao botão de onde a janela abriu, sem rolar a página. A lista é redesenhada
  // ao salvar, então o botão antigo some: procura o mesmo lead de novo e mantém a rolagem.
  if(wasOpen)setTimeout(()=>{
    let target=modalTrigger&&modalTrigger.isConnected?modalTrigger:null;
    if(!target&&leadId)target=[...document.querySelectorAll('[data-act=details],[data-card-id]')].find(x=>String(x.dataset.id||x.dataset.cardId)===leadId&&x.getClientRects().length);
    if(target)target.focus({preventScroll:true});
    window.scrollTo(0,scrollY);
  },0);
}

function renderHistory(l){
  const arr=Array.isArray(l.history)?l.history:[];
  $('historyList').innerHTML=arr.length
    ?arr.slice().reverse().map(h=>`<div class="history-item"><strong>${esc(t(h.type||tk('Contato')))}</strong> <small>${esc(new Date(h.date).toLocaleString(loc()))}</small><div>${esc(h.text||'')}</div></div>`).join('')
    :'<span class="dash-empty">'+t('Ainda não há contatos registrados.')+'</span>';
}

// Guarda a data em que o lead virou Fechado (usada na meta do mês).
function stampClosed(l){if(l.status==='Fechado'&&!l.closedDate)l.closedDate=today()}

$('leadForm').addEventListener('submit',async e=>{
  e.preventDefault();
  const fields={};
  for(const k of FORM_TEXT_FIELDS)fields[k]=$(k).value.trim();
  fields.tags=$('tags').value;
  if(!fields.name)return notify(t('Informe o nome da empresa.'));
  const index=editingId?leads.findIndex(x=>String(x.id)===editingId):-1;
  if(index>=0){
    leads[index]=normalize({...leads[index],...fields,id:leads[index].id});
    stampClosed(leads[index]);
  }else{
    const created=normalize({...fields,id:newId(),history:[]});
    stampClosed(created);
    leads.unshift(created);
  }
  closeModal();
  render();
  await commit(t('Lead salvo neste computador.'));
});

$('deleteBtn').addEventListener('click',async()=>{
  if(!editingId)return;
  if(!await askConfirm(t('Este lead será excluído permanentemente.'),{title:t('Excluir lead'),ok:t('Excluir'),danger:true}))return;
  const id=editingId;
  closeModal();
  await deleteLeads([id],t('Lead excluído.'));
});

$('addHistoryBtn').addEventListener('click',async()=>{
  if(!editingId)return notify(t('Salve o lead antes de registrar contatos.'));
  const text=$('historyText').value.trim();
  if(!text)return notify(t('Descreva brevemente o contato.'));
  const l=leads.find(x=>String(x.id)===editingId);
  if(!l)return;
  l.history.push({type:$('historyType').value,text,date:new Date().toISOString()});
  $('historyText').value='';
  renderHistory(l);
  renderDashboard();
  await commit(t('Contato registrado no histórico.'));
});

$('copyTemplateBtn').onclick=async()=>{
  const text=template(leads.find(x=>String(x.id)===editingId)||{},$('messageTemplate').value);
  try{await navigator.clipboard.writeText(text)}
  catch(e){const t=document.createElement('textarea');t.value=text;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove()}
  notify(t('Mensagem copiada.'));
};
$('sendTemplateBtn').onclick=async()=>{
  const kind=$('messageTemplate').value,l=leads.find(x=>String(x.id)===editingId);
  const url=whatsappUrl($('phone').value,template(l||{},kind));
  if(!url)return notify(t('Informe o telefone.'));
  openExternal(url);
  if(l){await contactDone(l,kind);syncFormSchedule(l)}
};

function proposalText(){
  const box=$('proposalPreview');
  if(box.hidden||!box.value.trim()){box.value=buildProposal(leads.find(x=>String(x.id)===editingId)||{});box.hidden=false}
  return box.value;
}
$('genProposalBtn').onclick=()=>{const box=$('proposalPreview');box.value=buildProposal(leads.find(x=>String(x.id)===editingId)||{});box.hidden=false;box.focus()};
$('copyProposalBtn').onclick=async()=>{
  const text=proposalText();
  try{await navigator.clipboard.writeText(text)}
  catch(e){const t=document.createElement('textarea');t.value=text;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove()}
  notify(t('Proposta copiada.'));
};
$('sendProposalBtn').onclick=async()=>{
  const text=proposalText(),l=leads.find(x=>String(x.id)===editingId);
  if(/\[(defina|set) /.test(text))return notify(t('Complete os campos entre colchetes (valor, mensalidade ou prazo) antes de enviar.'));
  const url=whatsappUrl($('phone').value,text);
  if(!url)return notify(t('Informe o telefone.'));
  openExternal(url);
  if(l){await proposalDone(l);syncFormSchedule(l)}
};

$('closeModal').onclick=closeModal;
$('cancelBtn').onclick=closeModal;
$('overlay').addEventListener('click',e=>{if(e.target===$('overlay'))closeModal()});

/* ================= Lista: filtros, páginas, seleção, ações ================= */
async function deleteLeads(ids,message){
  const set=new Set(ids.map(String));
  leads=leads.filter(l=>!set.has(String(l.id)));
  set.forEach(id=>selectedIds.delete(id));
  render();
  await commit(message);
}

for(const id of ['search','siteFilter','tempFilter','stageFilter','followFilter','tagFilter','ratingSort']){
  if(id==='search'){let timer;$(id).addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{currentPage=1;render()},120)})}
  else $(id).addEventListener('change',()=>{currentPage=1;render()});
}
$('search').addEventListener('input',()=>{$('clearSearch').hidden=!$('search').value});
$('clearSearch').onclick=()=>{$('search').value='';$('search').dispatchEvent(new Event('input'));$('search').focus()};

function scrollToLeadsTop(){$('bulkBar').scrollIntoView({behavior:'smooth',block:'start'})}
$('prevPage').onclick=()=>{if(currentPage>1){currentPage--;render();scrollToLeadsTop()}};
$('nextPage').onclick=()=>{if(currentPage<Math.ceil(filtered().length/pageSize)){currentPage++;render();scrollToLeadsTop()}};
$('pageSize').onchange=()=>{pageSize=Number($('pageSize').value)||50;currentPage=1;render()};

function togglePageSelection(checked){
  filtered().slice((currentPage-1)*pageSize,currentPage*pageSize).forEach(l=>checked?selectedIds.add(String(l.id)):selectedIds.delete(String(l.id)));
  render();
}
$('selectAll').onchange=e=>togglePageSelection(e.target.checked);
$('selectAllTable').onchange=e=>togglePageSelection(e.target.checked);
$('selectAllResults').onclick=()=>{const list=filtered();list.forEach(l=>selectedIds.add(String(l.id)));render();notify(t('{n} resultado(s) selecionado(s).',{n:list.length}))};
document.body.addEventListener('change',e=>{
  const cb=e.target.closest('input[data-select-id]');
  if(!cb)return;
  const id=String(cb.dataset.selectId);
  cb.checked?selectedIds.add(id):selectedIds.delete(id);
  render();
  const again=[...document.querySelectorAll('input[data-select-id]')].find(x=>x.dataset.selectId===id&&x.getClientRects().length);
  if(again)again.focus();
});

$('deleteSelected').onclick=async()=>{
  const ids=[...selectedIds].filter(id=>leads.some(l=>String(l.id)===id));
  if(!ids.length){selectedIds.clear();render();return}
  if(!await askConfirm(t('{n} lead(s) serão excluídos permanentemente. Esta ação não pode ser desfeita. Exporte um backup antes se houver dúvida.',{n:ids.length}),{title:t('Excluir selecionados'),ok:t('Excluir {n}',{n:ids.length}),danger:true}))return;
  await deleteLeads(ids,t('{n} lead(s) excluído(s).',{n:ids.length}));
};

$('bulkNextAction').onclick=async()=>{
  if(!selectedIds.size)return notify(t('Selecione os leads primeiro.'));
  const choices=[...$('nextAction').options].map(o=>o.value).filter(Boolean);
  const answer=await askDialog({title:t('Definir próxima ação'),message:t('Vale para {n} lead(s) selecionado(s).',{n:selectedIds.size}),ok:t('Aplicar'),
    fields:[{id:'action',label:t('Próxima ação'),type:'select',options:choices},{id:'date',label:t('Data do retorno'),type:'date',value:today()}],
    validate:v=>/^\d{4}-\d{2}-\d{2}$/.test(v.date)&&!isNaN(Date.parse(v.date))?'':t('Escolha uma data válida.')});
  if(!answer)return;
  const action=answer.action,date=answer.date;
  let count=0;
  leads.forEach(l=>{if(selectedIds.has(String(l.id))){l.nextAction=action;l.followUpDate=date;count++}});
  render();
  await commit(t('Ação atualizada para {n} lead(s).',{n:count}));
};

// Cliques em botões das linhas, painel "hoje" e cartões do Kanban
document.addEventListener('click',async e=>{
  const b=e.target.closest('button[data-act]');
  if(b){
    const l=leads.find(x=>String(x.id)===String(b.dataset.id));
    if(!l)return;
    if(b.dataset.act==='details')openModal(l.id);
    else if(b.dataset.act==='maps')openExternal(mapsUrl(l));
    else if(b.dataset.act==='wa'){const kind=autoKind(l),url=whatsappUrl(l.phone,template(l,kind));if(url){openExternal(url);await contactDone(l,kind)}}
    else if(b.dataset.act==='delete'){if(await askConfirm(t('O lead "{name}" será excluído permanentemente.',{name:l.name}),{title:t('Excluir lead'),ok:t('Excluir'),danger:true}))await deleteLeads([l.id],t('Lead excluído.'))}
    return;
  }
  const dash=e.target.closest('[data-dash-id]');
  if(dash)return openModal(dash.dataset.dashId);
  if(e.target.closest('.kanban-stage-select'))return;
  const card=e.target.closest('[data-card-id]');
  if(card)openModal(card.dataset.cardId);
  if(e.target.closest('#downloadRawLocal')){
    download(new Blob([rawLocalBackup||''],{type:'text/plain;charset=utf-8'}),'web-leads-dados-locais-para-recuperacao.txt');
    notify(t('Cópia bruta baixada. Ela pode conter dados pessoais.'));
  }
});

/* ================= Kanban ================= */

async function moveLead(id,stage){
  const lead=leads.find(l=>String(l.id)===String(id));
  if(!lead||!stage||lead.status===stage)return;
  lead.status=stage;
  stampClosed(lead);
  render();
  settle(document.querySelector('.kanban-card[data-card-id="'+CSS.escape(String(id))+'"]'));
  $('kanbanLive').textContent=t('{name} movido para {stage}.',{name:lead.name,stage:t(stage)});
  await commit(t('Lead movido para: {stage}.',{stage:t(stage)}));
}
const board=$('kanbanBoard');
board.addEventListener('dragstart',e=>{
  const card=e.target.closest('[data-card-id]');
  if(!card)return;
  draggedLeadId=String(card.dataset.cardId);
  setTimeout(()=>card.classList.add('dragging'),0);
  e.dataTransfer?.setData('text/plain',draggedLeadId);
  if(e.dataTransfer)e.dataTransfer.effectAllowed='move';
});
board.addEventListener('dragend',()=>board.querySelectorAll('.dragging').forEach(x=>x.classList.remove('dragging')));
board.addEventListener('dragover',e=>{const col=e.target.closest('.kanban-col');if(col){e.preventDefault();col.classList.add('drag-over')}});
board.addEventListener('dragleave',e=>{const col=e.target.closest('.kanban-col');if(col&&!col.contains(e.relatedTarget))col.classList.remove('drag-over')});
board.addEventListener('drop',e=>{
  const col=e.target.closest('.kanban-col');
  board.querySelectorAll('.drag-over').forEach(x=>x.classList.remove('drag-over'));
  if(!col)return;
  e.preventDefault();
  moveLead(draggedLeadId||e.dataTransfer?.getData('text/plain'),col.dataset.stage);
  draggedLeadId=null;
});
board.addEventListener('change',e=>{
  const select=e.target.closest('[data-stage-select]');
  if(select)moveLead(select.dataset.stageSelect,select.value);
});
board.addEventListener('keydown',e=>{
  if(e.target.matches('.kanban-card')&&(e.key==='Enter'||e.key===' ')){e.preventDefault();openModal(e.target.dataset.cardId)}
});

/* ================= Exportar e restaurar ================= */
const EXPORT_KEYS=['id','name','niche','bairro','siteStatus','temperature','followUpDate','nextAction','googleRating','googleReviews','tags','phone','email','website','value','proposalValue','proposalDate','packageName','lossReason','saleModel','closedDate','siteCost','monthlyRevenue','status','mapsUrl','extra','notes','history'];

function guardCorrupt(){
  if(!storageCorrupt)return false;
  notify(t('Não exportei uma base vazia: restaure primeiro um backup JSON válido.'));
  return true;
}

$('exportBtn').onclick=()=>{
  if(guardCorrupt())return;
  const cell=(l,k)=>csvSafe(k==='tags'?l.tags.join('; '):k==='history'?JSON.stringify(l.history):l[k]);
  const csv=[EXPORT_KEYS.join(','),...leads.map(l=>EXPORT_KEYS.map(k=>cell(l,k)).join(','))].join('\r\n');
  download(new Blob(['﻿'+csv],{type:'text/csv;charset=utf-8;'}),'web-leads-backup.csv');
  notify(t('CSV exportado. Para restaurar tudo, use o backup JSON completo.'));
};

$('backupBtn').onclick=()=>{
  if(guardCorrupt())return;
  const payload={app:'Web Leads CRM Local',version:3,exportedAt:new Date().toISOString(),leads};
  download(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}),'web-leads-backup-completo.json');
  setSetting('lastBackup',Date.now());
  backupAlert();syncStorageWarning();
  notify(t('Backup JSON completo exportado. O arquivo não é criptografado.'));
};
$('remindBackup').onclick=()=>$('backupBtn').click();

$('restoreBtn').onclick=()=>$('backupFile').click();
$('backupFile').addEventListener('change',async e=>{
  const file=e.target.files&&e.target.files[0];
  if(!file)return;
  const wasCorrupt=storageCorrupt,rawCopy=rawLocalBackup;
  try{
    if(file.size>25*1024*1024)throw new Error(t('O arquivo excede 25 MB'));
    const obj=JSON.parse(await file.text()),rows=Array.isArray(obj)?obj:obj&&obj.leads;
    if(!Array.isArray(rows))throw new Error(t('Formato inválido'));
    const clean=validRows(rows);
    if(!await askConfirm(t('Restaurar {n} leads? Isso substitui a base atual.',{n:clean.length}),{title:t('Restaurar backup'),ok:t('Restaurar'),danger:true}))return;
    const previous=leads;
    leads=clean;storageCorrupt=false;selectedIds.clear();currentPage=1;
    if(!await save()){leads=previous;storageCorrupt=wasCorrupt;rawLocalBackup=rawCopy;render();return}
    rawLocalBackup=null;
    render();
    notify(t('Backup restaurado: {n} leads.',{n:leads.length}));
  }catch(err){
    notify(t('Backup inválido ou corrompido: {reason}. Nenhum dado foi substituído.',{reason:err.message||t('formato não reconhecido')}));
  }finally{e.target.value=''}
});

/* ================= Importar CSV ================= */
// [campo do lead, nome na tela, nomes de coluna aceitos (sem acento/maiúscula)]
const IMPORT_TARGETS=[
  ['name',tk('Empresa'),['name','nome','empresa','company']],
  ['phone',tk('Telefone'),['phone','telefone','whatsapp']],
  ['niche',tk('Categoria'),['niche','categoria','category']],
  ['bairro',tk('Bairro'),['bairro','regiao','region']],
  ['email',tk('E-mail'),['email']],
  ['website',tk('Site'),['website','site','url']],
  ['siteStatus',tk('Status do site'),['sitestatus','statussite']],
  ['temperature',tk('Temperatura'),['temperature','temperatura']],
  ['status',tk('Etapa'),['status','etapa','stage']],
  ['followUpDate',tk('Data do retorno'),['followupdate','followup','retorno']],
  ['nextAction',tk('Próxima ação'),['nextaction','proximaacao']],
  ['value',tk('Valor estimado'),['value','valor','valorestimado']],
  ['proposalValue',tk('Valor da proposta'),['proposalvalue','valorproposta']],
  ['googleRating',tk('Nota Google'),['googlerating','notagoogle','notadogoogle','avaliacaogoogle','avaliacaodogoogle','googlestars']],
  ['googleReviews',tk('Avaliações Google'),['googlereviews','avaliacoesgoogle','avaliacoesdogoogle','reviews','numreviews']],
  ['tags',tk('Tags'),['tags','etiquetas']],
  ['mapsUrl',tk('Google Maps'),['mapsurl','maps','googlemaps']],
  ['notes',tk('Observações'),['notes','observacoes']],
  ['siteCost',tk('Custo estimado'),['sitecost','custosite','custo','custoestimado']],
  ['monthlyRevenue',tk('Manutenção mensal'),['monthlyrevenue','manutencaomensal','receitamensal']],
  ['extra',tk('Outro contato'),['extra','contatoextra','outrocontato']],
  ['history',tk('Histórico de contatos'),['history','historico','historicodecontatos']],
  ['closedDate',tk('Data de fechamento'),['closeddate','datafechamento']]
];
const mapSelect=key=>$('columnMapping').querySelector(`[data-map="${key}"]`);

// Colunas do CSV que o usuário ligou a campos do lead.
function csvFieldMapping(){
  const headers=Object.keys(pendingImport?.[0]||{});
  return IMPORT_TARGETS.map(([key])=>{const s=mapSelect(key);return{key,header:s&&s.value!==''?headers[Number(s.value)]:null}}).filter(m=>m.header!=null);
}
function mapRow(source,mapped){
  const o={};
  for(const m of mapped)o[m.key]=source[m.header];
  const idHeader=Object.keys(source).find(h=>normKey(h)==='id');
  if(idHeader)o.id=source[idHeader];
  return normalize(o);
}
const sameContact=(a,b)=>normKey(a.name)===normKey(b.name)&&(phoneDigits(a.phone)===phoneDigits(b.phone)||!phoneDigits(a.phone)||!phoneDigits(b.phone));

function reviewCSV(text){
  const rows=parseCSV(text),headers=Object.keys(rows[0]||{});
  if(!headers.length)return notify(t('CSV vazio ou sem cabeçalho reconhecível.'));
  pendingImport=rows;
  const options=headers.map((h,i)=>`<option value="${i}">${esc(h)}</option>`).join('');
  $('columnMapping').innerHTML=IMPORT_TARGETS.map(([k,label])=>`<label>${esc(t(label))}<select data-map="${k}"><option value="">${t('— ignorar —')}</option>${options}</select></label>`).join('');
  for(const[k,,aliases]of IMPORT_TARGETS){const i=headers.findIndex(h=>aliases.includes(normKey(h)));if(i>=0)mapSelect(k).value=String(i)}
  if(!mapSelect('name').value)mapSelect('name').value='0';
  const mapped=csvFieldMapping(),preview=rows.map(r=>mapRow(r,mapped));
  const dups=preview.filter(l=>leads.some(x=>sameContact(x,l))).length;
  $('importStats').textContent=t('{rows} registro(s) · {dups} possível(is) duplicado(s). Colunas mapeadas: {cols}.',{rows:rows.length,dups,cols:mapped.length});
  $('importSample').innerHTML=preview.slice(0,8).map(l=>`<div class="history-item"><b>${esc(l.name)}</b> · ${esc(l.phone)}</div>`).join('');
  $('importReview').classList.add('show');
}
function closeImportReview(){$('importReview').classList.remove('show');pendingImport=null}

$('importBtn').onclick=()=>$('csvFile').click();
$('newBtn').onclick=()=>openModal();
$('csvFile').addEventListener('change',e=>{
  const f=e.target.files&&e.target.files[0];
  if(!f)return;
  if(f.size>25*1024*1024){e.target.value='';return notify(t('O CSV excede 25 MB.'))}
  f.text().then(reviewCSV).catch(()=>notify(t('Não foi possível ler o CSV.')));
  e.target.value='';
});
$('closeImportReview').onclick=closeImportReview;
$('cancelImport').onclick=closeImportReview;

$('confirmImport').onclick=async()=>{
  if(storageCorrupt)return notify(t('Restaure primeiro um backup JSON válido; a base local atual não será sobrescrita.'));
  if(!pendingImport)return;
  const mapped=csvFieldMapping();
  if(!mapped.some(m=>m.key==='name'))return notify(t('Mapeie a coluna Empresa.'));
  const rows=pendingImport.map(source=>({source,lead:mapRow(source,mapped)})).filter(r=>r.lead.name.trim());
  const mode=$('duplicatePolicy').value,previous=leads,next=leads.map(l=>({...l}));
  let added=0,updated=0,skipped=0;

  rows.forEach(({source,lead},i)=>{
    const byId=next.findIndex(old=>String(old.id)===String(lead.id));
    const index=byId>=0?byId:next.findIndex(old=>sameContact(old,lead));
    if(index>=0&&mode==='skip'){skipped++;return}
    if(index>=0&&mode==='update'){
      // só campos preenchidos no CSV substituem os atuais
      const patch={};
      for(const m of mapped){
        const value=source[m.header];
        if(value==null||String(value).trim()==='')continue;
        if(m.key==='history'){const parsed=parseHistory(value);if(parsed.length)patch.history=parsed}
        else patch[m.key]=value;
      }
      next[index]=normalize({...next[index],...patch,id:next[index].id});
      updated++;return;
    }
    const candidate=next.some(x=>String(x.id)===String(lead.id))?{...lead,id:newId()}:lead;
    next.unshift(candidate);added++;
  });

  leads=next;
  if(!await save()){leads=previous;render();return}
  closeImportReview();
  currentPage=1;
  render();
  notify(t('Importação: {added} novos, {updated} atualizados, {skipped} duplicados ignorados. Campos vazios foram preservados ao atualizar.',{added,updated,skipped}));
};

/* ================= Teclado: Esc fecha janelas, Tab fica dentro delas ================= */
document.addEventListener('keydown',e=>{
  const dialog=['dialogOverlay','overlay','importReview','onboarding'].map($).find(d=>d.classList.contains('show'));
  if(e.key==='Escape'){
    if(dialogCancel){dialogCancel();return}
    if($('overlay').classList.contains('show'))closeModal();
    else if($('importReview').classList.contains('show'))closeImportReview();
    return;
  }
  if(e.key!=='Tab'||!dialog)return;
  const items=[...dialog.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])')].filter(x=>x.getClientRects().length);
  if(!items.length)return;
  const first=items[0],last=items[items.length-1];
  if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
  else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
});

/* ================= Idioma e pais ================= */
function syncCountryInput(){$('countryCode').value=waCountry();$('countryCode').placeholder='55'}
$('langSelect').onchange=async e=>{
  await setLang(e.target.value);
  setSetting('lang',I18N.lang);
  syncCountryInput();
  refreshTitle();
  render();
  if(parseRoute(location.hash)==='config'){renderInfo();renderKit()}
  if(parseRoute(location.hash)==='buscar')renderSearches();
  if(parseRoute(location.hash)==='achados')renderFindings();
  refreshFindingsBadge();
  // o painel do lead e montado por JS ao abrir: refaz os textos dele se estiver aberto
  if($('overlay').classList.contains('show')){
    $('modalTitle').textContent=editingId?t('Detalhes da empresa'):t('Novo lead');
    renderHistory(leads.find(x=>String(x.id)===editingId)||{});
  }
};
$('countryCode').onchange=e=>{
  const v=e.target.value.replace(/\D/g,'');
  setSetting('defaultCountryCode',v||'55');
  syncCountryInput();
  render();
};

/* ================= Configuracoes: onde ficam os dados ================= */
async function renderInfo(){
  const box=$('dbInfo');
  try{
    const i=await api('GET','/api/info');
    const row=(k,v)=>'<div><dt>'+esc(k)+'</dt><dd>'+v+'</dd></div>';
    box.innerHTML=row(t('Banco de dados'),'<span class="mono">'+esc(i.dbPath)+'</span>')
      +row(t('Leads no banco'),'<span class="num">'+i.leads+'</span>')
      +row(t('Última cópia automática'),i.lastBackup?'<span class="mono">'+esc(i.lastBackup)+'</span>':esc(t('Nenhuma cópia ainda')))
      +row(t('Pasta das cópias'),'<span class="mono">'+esc(i.backupsDir)+'</span>');
  }catch(e){box.innerHTML='<div class="dash-empty">'+t('Não foi possível ler as informações do Leadpan.')+'</div>'}
}

/* ================= Kit do scraper e contador de achados ================= */
async function renderKit(){
  $('kitPath').value=getSetting('kitPath')||'';
  try{
    const k=await api('GET','/api/kit');
    const own=(getSetting('kitPath')||'').trim();
    $('kitStatus').textContent=!k.found?t('Kit não encontrado. Instale o google-maps-scraper-kit e informe a pasta aqui.')
      :own&&own!==k.path?t('A pasta informada não tem o kit. Usando {path}.',{path:k.path}):t('Kit encontrado em {path}.',{path:k.path});
  }catch(e){$('kitStatus').textContent=t('Não foi possível ler as informações do Leadpan.')}
}
$('kitPath').addEventListener('change',()=>{setSetting('kitPath',$('kitPath').value.trim());setTimeout(renderKit,300)});

// Numero de achados novos no menu.
function setFindingsCount(n){
  $('findingsBadge').textContent=n>99?'99+':String(n);
  $('findingsBadge').hidden=!n;
  $('findingsCardText').innerHTML=n
    ?'<span class="num big">'+n+'</span> '+esc(n===1?t('achado esperando sua decisão.'):t('achados esperando sua decisão.'))+' <a href="#/achados">'+esc(t('Ver achados'))+'</a>'
    :esc(t('Nenhum achado novo.'))+' <a href="#/buscar">'+esc(t('Fazer uma busca'))+'</a>';
}
async function refreshFindingsBadge(){
  try{setFindingsCount((await api('GET','/api/findings?status=novo&limit=1')).counts.novo)}
  catch(e){$('findingsBadge').hidden=true}
}

/* ================= Tela Buscar ================= */
const STATE_LABEL={queued:tk('Na fila'),engine:tk('Ligando o motor'),searching:tk('Buscando'),done:tk('Concluída'),partial:tk('Incompleta'),failed:tk('Falhou'),cancelled:tk('Cancelada')};
const TONE_CLASS={good:'good',warn:'warm',bad:'no',neutral:''};
// mensagens fixas que o servidor grava em portugues (traduzidas na hora de mostrar)
const SERVER_MESSAGES=[tk('Busca cancelada.'),tk('Busca incompleta: o Google pode ter limitado o acesso. Os achados foram guardados.'),tk('Kit do scraper não encontrado. Informe a pasta dele em Configurações.'),tk('busca interrompida (o Leadpan foi fechado)')];
let searches=[],searchTimer=null;
const statePill=s=>`<span class="pill ${TONE_CLASS[stateInfo(s).tone]}">${esc(t(STATE_LABEL[s]||s))}</span>`;
const searchWhen=s=>new Date(s.startedAt).toLocaleString(loc(),{dateStyle:'short',timeStyle:'short'});

function renderSearches(){
  const cur=searches[0],box=$('searchCurrent');
  box.dataset.cur=cur?cur.id+':'+cur.state:'';
  if(!cur){box.innerHTML='<h2>'+t('Busca atual')+'</h2><div class="dash-empty">'+t('Nenhuma busca ainda. Preencha o formulário e clique em Buscar.')+'</div>';}
  else{
    const run=stateInfo(cur.state).running;
    const line=run?cur.progress:cur.state==='done'?t('{added} novos de {found} encontrados',{added:cur.added,found:cur.found}):t(cur.message||'');
    box.innerHTML='<h2>'+t('Busca atual')+'</h2><div class="dash-item"><div><strong>'+esc(cur.text)+'</strong><div class="mini-stat">'+esc(cur.city)+' · '+esc(searchWhen(cur))+'</div></div>'+statePill(cur.state)+'</div>'
      +'<p class="progress-line">'+esc(line)+'</p>'
      +(run?'<button type="button" id="cancelSearch" data-cancel="'+cur.id+'">'+t('Cancelar busca')+'</button>':cur.state==='done'||cur.state==='partial'?'<a class="btn-link" href="#/achados?search='+cur.id+'">'+t('Ver achados')+'</a>':'');
  }
  $('searchBtn').disabled=!!cur&&stateInfo(cur.state).running;
  $('searchHistory').innerHTML=searches.length?searches.slice(0,10).map(s=>'<div class="dash-item"><div><strong>'+esc(s.text)+'</strong><div class="mini-stat">'+esc(s.city)+' · '+esc(searchWhen(s))+' · '+t('{added} novos de {found} encontrados',{added:s.added,found:s.found})+'</div></div><div class="row-actions">'+statePill(s.state)+(s.added?'<a class="btn-link" href="#/achados?search='+s.id+'">'+t('Ver achados')+'</a>':'')+'</div></div>').join(''):'<div class="dash-empty">'+t('Nenhuma busca ainda. Preencha o formulário e clique em Buscar.')+'</div>';
}

// Enquanto a busca roda, so a linha de andamento muda: refazer o cartao inteiro tirava o foco do botao Cancelar.
function patchSearchProgress(s){
  const box=$('searchCurrent'),line=box.querySelector('.progress-line'),pill=box.querySelector('.pill');
  const [id,old]=(box.dataset.cur||':').split(':');
  if(!line||!pill||id!==String(s.id)||!stateInfo(old).running||!stateInfo(s.state).running)return false;
  if(old!==s.state){pill.outerHTML=statePill(s.state);box.dataset.cur=s.id+':'+s.state}
  line.textContent=s.progress;
  return true;
}
function schedulePoll(id){clearTimeout(searchTimer);searchTimer=setTimeout(()=>pollSearch(id),2000)}
async function pollSearch(id){
  if(parseRoute(location.hash)!=='buscar')return;       // fora da tela, para; ao voltar, loadSearches retoma
  try{
    const s=await api('GET','/api/searches/'+id);
    const i=searches.findIndex(x=>x.id===id);
    if(i>=0)searches[i]=s;else searches.unshift(s);
    if(!(stateInfo(s.state).running&&patchSearchProgress(s)))renderSearches();
    if(stateInfo(s.state).running)schedulePoll(id);else{refreshFindingsBadge();loadSearches()}
  }catch(e){schedulePoll(id)}
}
async function loadSearches(){
  clearTimeout(searchTimer);
  try{searches=await api('GET','/api/searches')}catch(e){searches=[]}
  renderSearches();
  if(searches[0]&&stateInfo(searches[0].state).running)schedulePoll(searches[0].id);
}

// A tela Buscar vem preenchida pelo perfil (cidade, tipo de cliente e filtros); só refaz quando o perfil muda.
let searchStamp='';
function prefillSearch(){
  const field=$('searchTypeField');
  if(!profile){field.hidden=true;return}
  const opts=typeOptions(profile,catalog,loc()),current=$('searchType').value;
  field.hidden=!opts.length;
  $('searchType').innerHTML=opts.map(o=>`<option value="${esc(o.id)}">${esc(o.name)}</option>`).join('')+`<option value="">${esc(t('Outro (escrever abaixo)'))}</option>`;
  const stamp=JSON.stringify([profile.id,profile.city,profile.searchDefaults,profile.clientTypes,loc()]);
  if(stamp===searchStamp){$('searchType').value=opts.some(o=>o.id===current)||current===''?current:(opts[0]||{id:''}).id;return}
  searchStamp=stamp;
  const d=profile.searchDefaults;
  if(profile.city)$('searchCity').value=profile.city;
  $('searchNoSite').checked=d.noWebsite;$('searchHasPhone').checked=d.hasPhone;
  $('searchMinRating').value=d.minRating==null?'':String(d.minRating).replace('.',',');
  $('searchMinReviews').value=d.minReviews==null?'':String(d.minReviews);
  if(opts.length){$('searchType').value=opts[0].id;$('searchText').value=searchKeyword(catalog,opts[0].id,loc())}
}
$('searchType').addEventListener('change',e=>{if(e.target.value)$('searchText').value=searchKeyword(catalog,e.target.value,loc())});

$('searchForm').addEventListener('submit',async e=>{
  e.preventDefault();
  const err=$('searchError');err.textContent='';
  const body=buildSearchBody({text:$('searchText').value,city:$('searchCity').value,onlyNoWebsite:$('searchNoSite').checked,hasPhone:$('searchHasPhone').checked,
    minRating:$('searchMinRating').value,minReviews:$('searchMinReviews').value,limit:$('searchLimit').value,lang:I18N.lang==='en-US'?'en':'pt'});
  if(body.text.length<2||body.city.length<2){err.textContent=t('Preencha o que procurar e a cidade.');return}
  try{
    await api('POST','/api/searches',body);
    await loadSearches();
  }catch(x){
    if(x.status===503)err.innerHTML=esc(t('O kit do scraper não foi encontrado.'))+' <a href="#/config">'+esc(t('Abrir Configurações'))+'</a>';
    else if(x.status===409)err.textContent=t('Já existe uma busca em andamento. Espere terminar ou cancele.');
    else if(x.status===400)err.textContent=t('Confira os campos da busca.')+' '+x.detail;
    else err.textContent=t('Não foi possível iniciar a busca.');
  }
});
$('searchCurrent').addEventListener('click',async e=>{
  const b=e.target.closest('[data-cancel]');
  if(!b)return;
  b.disabled=true;
  try{await api('POST','/api/searches/'+b.dataset.cancel+'/cancel',{})}catch(x){}
  loadSearches();
});

/* ================= Tela Achados ================= */
const F_PAGE=50;
let fTab='novo',fPage=0,fSearch=null,fItems=[],fTotal=0,fCounts={novo:0,aprovado:0,descartado:0},fSel=new Set();
const F_EMPTY={novo:tk('Nenhum achado novo. Faça uma busca.'),aprovado:tk('Nenhum achado aprovado ainda.'),descartado:tk('Nenhum achado descartado.')};
const pinIcon='<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M12 21s-6-5.6-6-10a6 6 0 0112 0c0 4.4-6 10-6 10z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="12" cy="11" r="2" fill="currentColor"/></svg>';
const fRating=d=>d.rating===''||d.rating==null?'—':Number(d.rating).toLocaleString(loc(),{minimumFractionDigits:1,maximumFractionDigits:1})+(d.reviews!==''&&d.reviews!=null?' · '+d.reviews+' '+t('avaliações'):'');
const fMaps=d=>{const u=safeUrl(d.mapsUrl);return u?`<a class="icon-link" href="${esc(u)}" target="_blank" rel="noopener noreferrer" title="${esc(t('Abrir no Google Maps'))}" aria-label="${esc(t('Abrir no Google Maps'))}">${pinIcon}</a>`:''};
const fCheck=it=>`<input type="checkbox" class="lead-select" data-fsel="${it.id}" ${fSel.has(it.id)?'checked':''} aria-label="${esc(t('Selecionar {name}',{name:it.data.name}))}">`;
const fIdentity=d=>`<div class="company" title="${esc(d.name)}">${esc(d.name)}</div><div class="sub truncate">${esc(d.category||'')}</div>`;
const fRow=it=>{const d=it.data;return `<tr><td class="select-cell">${fCheck(it)}</td><td>${fIdentity(d)}</td><td class="mono">${esc(d.phone||'—')}</td><td class="truncate">${d.website?esc(d.website):'<span class="sub">'+esc(t('Não tem site'))+'</span>'}</td><td class="num">${esc(fRating(d))}</td><td class="truncate" title="${esc(d.address||'')}">${esc((d.address||'').replace(/\s+/g,' '))}</td><td>${fMaps(d)}</td></tr>`};
const fCard=it=>{const d=it.data;return `<article class="mobile-card"><div class="mc-select">${fCheck(it)}<span class="sub">${esc(t('Selecionar lead'))}</span></div><div class="mc-top"><div>${fIdentity(d)}<div class="sub mono">${esc(d.phone||'—')}</div></div>${fMaps(d)}</div><div class="sub">${esc(fRating(d))}</div><div class="sub truncate">${esc((d.address||'').replace(/\s+/g,' '))}</div><div class="mc-pills"><span class="pill ${d.website?'good':'no'}">${esc(d.website?t('Tem site'):t('Não tem site'))}</span></div></article>`};

// So atualiza o contador e a caixa "todos": refazer a tabela a cada clique perderia o foco do teclado.
function syncFindingsSelection(){
  $('findingsSelected').textContent=fSel.size===1?t('1 selecionado'):t('{n} selecionados',{n:fSel.size});
  const all=fItems.length>0&&fItems.every(i=>fSel.has(i.id));
  $('findingsSelectAll').checked=all;$('findingsSelectAll').indeterminate=!all&&fItems.some(i=>fSel.has(i.id));
}
function renderFindings(){
  for(const el of document.querySelectorAll('[data-fcount]'))el.textContent='('+fCounts[el.dataset.fcount]+')';
  for(const b of document.querySelectorAll('[data-ftab]')){const on=b.dataset.ftab===fTab;b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1}
  $('findingsFilter').hidden=!fSearch;
  if(fSearch)$('findingsFilter').innerHTML=esc(t('Mostrando só os achados da busca {n}.',{n:fSearch}))+' <a href="#/achados">'+esc(t('Ver todos'))+'</a>';
  $('findingsBody').innerHTML=fItems.map(fRow).join('');
  $('findingsCards').innerHTML=fItems.map(fCard).join('');
  $('findingsEmpty').hidden=fItems.length>0;
  $('findingsEmpty').innerHTML=esc(t(F_EMPTY[fTab]))+(fTab==='novo'?' <a href="#/buscar">'+esc(t('Buscar'))+'</a>':'');
  $('findingsTableWrap').hidden=!fItems.length;$('findingsCards').hidden=!fItems.length;
  const pages=Math.max(1,Math.ceil(fTotal/F_PAGE));
  $('findingsCount').textContent=t('{n} achados',{n:fTotal});
  $('findingsPage').textContent=t('Página {page} de {pages}',{page:fPage+1,pages});
  $('findingsPrev').disabled=fPage<=0;$('findingsNext').disabled=fPage+1>=pages;
  $('findingsApprove').hidden=fTab==='aprovado';$('findingsDiscard').hidden=fTab!=='novo';$('findingsRestore').hidden=fTab!=='descartado';
  syncFindingsSelection();
  reveal('achados',document.querySelectorAll('#findingsBody tr, #findingsCards .mobile-card'));
}
async function loadFindings(){
  try{
    const r=await api('GET','/api/findings?status='+fTab+'&limit='+F_PAGE+'&offset='+fPage*F_PAGE+(fSearch?'&search='+fSearch:''));
    fItems=r.items;fTotal=r.total;fCounts=r.counts;
    setFindingsCount(fCounts.novo);
  }catch(e){fItems=[];fTotal=0}
  renderFindings();
}
function enterFindings(){fSearch=findingsQuery(location.hash).search;fPage=0;fSel.clear();loadFindings()}
async function findingsAct(kind){
  const ids=[...fSel];
  if(!ids.length)return notify(t('Selecione os achados primeiro.'));
  try{
    const r=await api('POST','/api/findings/'+kind,{ids});
    if(kind==='approve'){await load();render();notify(t('{n} achado(s) aprovado(s). Veja em Leads.',{n:r.approved}))}
    else notify(kind==='discard'?t('{n} achado(s) descartado(s).',{n:r.changed}):t('{n} achado(s) restaurado(s).',{n:r.changed}));
  }catch(e){notify(t('Não foi possível concluir a ação.'))}
  fSel.clear();await loadFindings();
}
for(const b of document.querySelectorAll('[data-ftab]')){
  b.onclick=()=>{fTab=b.dataset.ftab;fPage=0;fSel.clear();loadFindings()};
  b.onkeydown=e=>{
    const tabs=[...document.querySelectorAll('[data-ftab]')],i=tabs.indexOf(b);
    const go=e.key==='ArrowRight'?tabs[(i+1)%tabs.length]:e.key==='ArrowLeft'?tabs[(i-1+tabs.length)%tabs.length]:null;
    if(go){e.preventDefault();go.click();go.focus()}
  };
}
$('findingsApprove').onclick=()=>findingsAct('approve');
$('findingsDiscard').onclick=()=>findingsAct('discard');
$('findingsRestore').onclick=()=>findingsAct('restore');
$('findingsPrev').onclick=()=>{if(fPage>0){fPage--;loadFindings()}};
$('findingsNext').onclick=()=>{fPage++;loadFindings()};
$('findingsSelectAll').onchange=e=>{
  for(const i of fItems)e.target.checked?fSel.add(i.id):fSel.delete(i.id);
  for(const c of document.querySelectorAll('[data-fsel]'))c.checked=fSel.has(Number(c.dataset.fsel));
  syncFindingsSelection();
};
document.addEventListener('change',e=>{
  const c=e.target.closest&&e.target.closest('[data-fsel]');
  if(!c)return;
  const id=Number(c.dataset.fsel);
  c.checked?fSel.add(id):fSel.delete(id);
  syncFindingsSelection();
});

/* ================= Telas (menu e rotas) ================= */
document.querySelector('.skip').addEventListener('click',()=>setTimeout(()=>$('viewTitle').focus(),0));
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&$('side').classList.contains('open')){
    $('side').classList.remove('open');$('menuBtn').setAttribute('aria-expanded','false');$('menuBtn').focus();
  }
});
$('menuBtn').onclick=()=>{
  const open=$('side').classList.toggle('open');
  $('menuBtn').setAttribute('aria-expanded',String(open));
};
// Digitar na busca do topo leva para a lista de leads.
$('search').addEventListener('input',()=>{
  const r=parseRoute(location.hash);
  if($('search').value&&r!=='leads'&&r!=='funil')location.hash='#/leads';
});

/* ================= Perfil ================= */
let needsOnboarding=false;
async function loadProfile(){
  try{
    const [lists,active]=await Promise.all([api('GET','/api/profiles'),api('GET','/api/profile')]);
    presets=lists.presets;catalog=lists.catalog;profile=active.profile;
    needsOnboarding=!profile&&presets.length>0;
  }catch(e){profile=null}
}

const fieldOn=k=>!profile||profile.fields[k]!==false;
const showSite=()=>fieldOn('siteStatus');
// O perfil liga e desliga campos; o dado continua no lead mesmo escondido.
function applyFields(){
  for(const k of ['siteStatus','siteCost','packageName','monthlyRevenue']){const w=$(k).closest('.field');if(w)w.hidden=!fieldOn(k)}
  const card=$('noSiteStat').closest('.stat');if(card)card.hidden=!fieldOn('noSiteCard');
  document.body.classList.toggle('hide-site',!showSite());
  if(!showSite()&&$('siteFilter').value)$('siteFilter').value=''; // um filtro escondido não pode continuar valendo
}

/* ================= Tela Perfil (Configurações) ================= */
const PF_SIGNALS=['noWebsite','poorSite','lowRating','manyReviews','hasEmail'];
const PF_CADENCE=['first','offer','follow_up','last','proposal'];
const PF_FIELDS=['siteStatus','siteCost','packageName','monthlyRevenue','noSiteCard'];
let pfDirty=false;
function renderProfileCard(force){
  if(pfDirty&&!force)return; // edições ainda não salvas não são jogadas fora ao navegar
  $('profileCard').hidden=!profile;
  if(!profile)return;
  $('pfName').value=profile.me;$('pfBusiness').value=profile.business;$('pfCity').value=profile.city;
  $('pfGoal').value=profile.goalPerMonth||'';$('pfSells').value=profile.sells;$('pfMessageLang').value=profile.messageLang;
  $('pfNugget').value=profile.nuggetMin;
  $('pfTypes').innerHTML=catalog.map(ty=>`<label class="check"><input type="checkbox" value="${esc(ty.id)}"${profile.clientTypes.includes(ty.id)?' checked':''}><span>${esc(presetText(ty,'name'))}</span></label>`).join('');
  for(const k of PF_SIGNALS)$('pfSignal-'+k).value=profile.signals[k];
  for(const k of PF_CADENCE)$('pfCadence-'+k).value=profile.cadence[k];
  for(const k of PF_FIELDS)$('pfField-'+k).checked=profile.fields[k]!==false;
  $('pfError').textContent='';
  pfDirty=false;
  pfDraft.clear();
  $('pfTextLang').value=profile.messageLang;
  renderProfileTexts();
}

// Textos do perfil: montados com textContent/value (nunca como HTML). Edições ficam num rascunho até salvar.
const pfDraft=new Map();
const WHEN_TEXT={site:{none:tk('lead sem site'),has:tk('lead com site')},sells:{once:tk('venda única'),recurring:tk('venda mensal')}};
function whenText(when,hasMore){
  const w=when||{},parts=[];
  if(w.site)parts.push(t(WHEN_TEXT.site[w.site]));
  if(w.formal)parts.push(t('tipo formal (ex.: advogados)'));
  if(w.sells)parts.push(t(WHEN_TEXT.sells[w.sells]));
  return parts.length?t('Quando: {cond}',{cond:parts.join(' + ')}):(hasMore?t('Nos demais casos'):t('Texto'));
}
function profileErrorText(err){
  const e=parseProfileError(err&&err.detail);
  if(!e.why)return t('Não foi possível salvar o perfil.');
  if(e.where==='proposal')return t('Erro no texto da proposta: {why}',{why:e.why});
  if(e.where)return t('Erro na mensagem "{where}": {why}',{where:t(KIND_LABEL[e.where]),why:e.why});
  return e.why;
}
function renderProfileTexts(){
  const box=$('pfMessages'),lang=$('pfTextLang').value;
  box.textContent='';
  if(!profile)return;
  const groups=[...PF_CADENCE.map(k=>({id:'m.'+k,label:t(KIND_LABEL[k]),list:profile.messages[k][lang]})),{id:'p',label:t('Texto da proposta'),list:profile.proposal[lang]}];
  for(const g of groups){
    const sec=document.createElement('div');sec.className='pf-msg';
    const h=document.createElement('h4');h.textContent=g.label;sec.append(h);
    g.list.forEach((variant,i)=>{
      const wrap=document.createElement('div');wrap.className='field';
      const id='pfText-'+g.id.replace('.','-')+'-'+i,key=lang+'|'+g.id+'|'+i;
      const lab=document.createElement('label');lab.htmlFor=id;lab.textContent=whenText(variant.when,g.list.length>1);
      const ta=document.createElement('textarea');ta.id=id;ta.maxLength=4000;ta.rows=4;
      ta.value=pfDraft.has(key)?pfDraft.get(key):variant.text;
      ta.dataset.key=key;
      wrap.append(lab,ta);sec.append(wrap);
    });
    box.append(sec);
  }
}
$('profileForm').addEventListener('input',()=>{pfDirty=true});
$('profileForm').addEventListener('change',()=>{pfDirty=true});
$('pfMessages').addEventListener('input',e=>{if(e.target.dataset.key)pfDraft.set(e.target.dataset.key,e.target.value)});
$('pfTextLang').addEventListener('change',renderProfileTexts);
function applyDraft(next){
  for(const [key,text] of pfDraft){
    const [lang,group,i]=key.split('|');
    const list=group==='p'?next.proposal[lang]:next.messages[group.slice(2)][lang];
    if(list&&list[Number(i)])list[Number(i)].text=text;
  }
}
$('profileForm').addEventListener('submit',async e=>{
  e.preventDefault();
  if(!profile)return;
  if(!$('profileForm').checkValidity()){$('pfError').textContent=t('Confira os números: use valores inteiros dentro dos limites.');return}
  const next=JSON.parse(JSON.stringify(profile));
  next.me=$('pfName').value.trim();next.business=$('pfBusiness').value.trim();next.city=$('pfCity').value.trim();
  next.goalPerMonth=Number($('pfGoal').value||0);next.sells=$('pfSells').value;next.messageLang=$('pfMessageLang').value;
  next.nuggetMin=Number($('pfNugget').value);
  next.clientTypes=[...$('pfTypes').querySelectorAll('input:checked')].map(i=>i.value);
  for(const k of PF_SIGNALS)next.signals[k]=Number($('pfSignal-'+k).value);
  for(const k of PF_CADENCE)next.cadence[k]=Number($('pfCadence-'+k).value);
  for(const k of PF_FIELDS)next.fields[k]=$('pfField-'+k).checked;
  applyDraft(next);
  $('pfSave').disabled=true;
  try{
    profile=(await api('PUT','/api/profile',next)).profile;
    pfDraft.clear();pfDirty=false;
    render();
    notify(t('Perfil salvo.'));
  }catch(err){
    $('pfError').textContent=profileErrorText(err);
  }finally{$('pfSave').disabled=false}
});

$('pfRestore').onclick=async()=>{
  const preset=profile&&presets.find(p=>p.id===profile.baseId);
  if(!preset)return notify(t('O perfil pronto de origem não foi encontrado.'));
  if(!await askConfirm(t('A cópia atual do perfil será substituída pelo perfil pronto "{name}". Seus dados pessoais ficam e os leads não mudam.',{name:presetText(preset,'name')}),{title:t('Restaurar perfil pronto'),ok:t('Restaurar')}))return;
  try{
    profile=(await api('PUT','/api/profile',restoreProfile(preset,profile))).profile;
    renderProfileCard(true);render();
    notify(t('Perfil restaurado.'));
  }catch(err){$('pfError').textContent=profileErrorText(err)}
};
$('pfRedo').onclick=()=>{if(profile)openOnboarding({me:profile.me,business:profile.business,sells:profile.sells,goalPerMonth:profile.goalPerMonth,city:profile.city,presetId:profile.baseId})};

/* ================= Assistente da primeira abertura ================= */
const OB_STEPS=5;
let obStep=1, obMode='first';
const presetText=(p,key)=>(p[key]&&(p[key][loc()]||p[key]['pt-BR']))||'';
function renderObPresets(selected){
  $('obPreset').innerHTML=presets.map(p=>`<label class="ob-preset"><input type="radio" name="obPresetRadio" value="${esc(p.id)}"${p.id===selected?' checked':''}><span><strong>${esc(presetText(p,'name'))}</strong><small>${esc(presetText(p,'description'))}</small></span></label>`).join('');
}
const obPresetId=()=>{const r=document.querySelector('input[name=obPresetRadio]:checked');return r?r.value:''};
function obValues(){
  return{me:$('obName').value,business:$('obBusiness').value,sells:$('obSells').value,goalPerMonth:$('obGoal').value,city:$('obCity').value,messageLang:obMode==='redo'&&profile?profile.messageLang:I18N.lang};
}
function showObStep(n){
  obStep=n;
  document.querySelectorAll('[data-onboarding-step]').forEach(s=>{s.hidden=Number(s.dataset.onboardingStep)!==n});
  $('obCount').textContent=t('Passo {n} de {total}',{n,total:OB_STEPS});
  $('obBack').hidden=n===1;
  $('obSkip').hidden=n<4;
  $('obNext').textContent=n===OB_STEPS?t('Concluir'):t('Continuar');
  $('obError').textContent='';
  const first=document.querySelector(`[data-onboarding-step="${n}"] input,[data-onboarding-step="${n}"] select`);
  if(first)first.focus();
}
function openOnboarding(prefill){
  obMode=prefill?'redo':'first';
  const a=prefill||{};
  $('obName').value=a.me||'';$('obBusiness').value=a.business||'';
  $('obGoal').value=a.goalPerMonth||'';$('obCity').value=a.city||'';
  $('obSells').value=a.sells||'once';
  renderObPresets(a.presetId||(presets.find(p=>p.id==='sites')||presets[0]||{}).id);
  $('obCancel').hidden=obMode==='first';
  $('onboarding').classList.add('show');
  showObStep(1);
}
const OB_PROBLEMS={name:tk('Informe o seu nome.'),goal:tk('Use só números inteiros, até 100000.'),city:tk('Cidade inválida: use até 120 letras, sem chaves.')};
async function obNext(){
  const problem=onboardingProblem(obStep,obValues());
  if(problem){$('obError').textContent=t(OB_PROBLEMS[problem]);return}
  if(obStep===2&&!obPresetId()){$('obError').textContent=t('Escolha um ramo.');return}
  if(obStep===2&&obMode==='first'){const p=presets.find(x=>x.id===obPresetId());if(p)$('obSells').value=p.sells}
  if(obStep<OB_STEPS)return showObStep(obStep+1);
  await finishOnboarding();
}
async function finishOnboarding(){
  const preset=presets.find(p=>p.id===obPresetId());
  if(!preset)return showObStep(2);
  const keep=obMode==='redo'&&profile&&profile.baseId===preset.id; // mesmo ramo: mantém as edições do perfil
  if(obMode==='redo'&&!keep&&!await askConfirm(t('Trocar de ramo substitui os textos, os pontos e os tipos de cliente do seu perfil pelos do perfil pronto "{name}". Seus leads não mudam.',{name:presetText(preset,'name')}),{title:t('Trocar de ramo'),ok:t('Trocar')}))return;
  const next=buildProfile(keep?profile:preset,obValues());
  $('obNext').disabled=true;
  try{
    const res=await api('PUT','/api/profile',next);
    profile=res.profile;needsOnboarding=false;
    $('onboarding').classList.remove('show');
    renderProfileCard(true);
    render();
    if(obMode==='first')location.hash='#/buscar';
    notify(t('Perfil salvo.'));
  }catch(e){
    $('obError').textContent=e.detail||t('Não foi possível salvar o perfil.');
  }finally{$('obNext').disabled=false}
}
$('obNext').onclick=obNext;
$('obBack').onclick=()=>{if(obStep>1)showObStep(obStep-1)};
$('obSkip').onclick=()=>{$('obError').textContent='';if(obStep<OB_STEPS)showObStep(obStep+1);else finishOnboarding()};
$('obCancel').onclick=()=>$('onboarding').classList.remove('show');
$('onboarding').addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT'&&e.target.type!=='radio'){e.preventDefault();obNext()}});

/* ================= Início ================= */
(async function init(){
  await load();
  await loadProfile();
  migrateSaleModel(leads);
  await setLang(pickLang(getSetting('lang')));
  if(loaded&&!getSetting('defaultCountryCode'))setSetting('defaultCountryCode',defaultCountry());
  syncCountryInput();
  refreshFindingsBadge();
  if(!storageUnavailable)await save(); // grava a base já normalizada
  initRouter(route=>{
    viewEnter(route);
    if(route==='funil')setView('kanban');
    else if(route==='leads')setView('list');
    else render();
    if(route==='config'){renderInfo();renderKit();renderProfileCard()}
    if(route==='buscar'){prefillSearch();loadSearches()}else clearTimeout(searchTimer);
    if(route==='achados')enterFindings();
  });
  if(needsOnboarding)openOnboarding();
})();
