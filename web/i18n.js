'use strict';
/* Idiomas: pt-BR (textos do proprio codigo) e en-US (web/locales/en-US.json).
   A chave de cada texto e o texto em portugues; {nome} marca valores a preencher. */
const I18N={lang:'pt-BR',dict:{},nodes:[],attrs:[]};
const LANGS=['pt-BR','en-US'];
const normText=s=>s.replace(/\s+/g,' ').trim();
const hasWords=s=>/[A-Za-zÀ-ú]{3,}/.test(s);

function t(key,vars){
  let s=(I18N.lang==='en-US'&&I18N.dict[key])||key;
  if(vars)s=s.replace(/\{(\w+)\}/g,(_,k)=>vars[k]==null?'':String(vars[k]));
  return s;
}

// Guarda os textos fixos do HTML (antes de qualquer render do app) para poder troca-los de idioma.
(function collectStatic(){
  const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  for(let n;(n=w.nextNode());){
    const p=n.parentElement;
    if(!p||p.closest('script,style')||!hasWords(n.nodeValue))continue;
    if(p.tagName==='OPTION'&&!p.hasAttribute('value'))p.setAttribute('value',normText(n.nodeValue));
    I18N.nodes.push({n,o:n.nodeValue});
  }
  for(const el of document.querySelectorAll('[placeholder],[title],[aria-label],[alt]'))
    for(const a of ['placeholder','title','aria-label','alt']){
      const v=el.getAttribute(a);
      if(v&&hasWords(v))I18N.attrs.push({el,a,o:v});
    }
})();

function applyStatic(){
  const en=I18N.lang==='en-US';
  for(const {n,o} of I18N.nodes){
    const key=normText(o);
    n.nodeValue=en&&I18N.dict[key]?o.match(/^\s*/)[0]+I18N.dict[key]+o.match(/\s*$/)[0]:o;
  }
  for(const {el,a,o} of I18N.attrs)el.setAttribute(a,en&&I18N.dict[normText(o)]||o);
  document.documentElement.lang=I18N.lang;
  const sel=document.getElementById('langSelect');
  if(sel)sel.value=I18N.lang;
}

function pickLang(saved){
  if(LANGS.includes(saved))return saved;
  return /^pt/i.test(navigator.language||'')?'pt-BR':'en-US';
}

async function setLang(lang){
  I18N.lang=LANGS.includes(lang)?lang:'pt-BR';
  if(I18N.lang==='en-US'&&!Object.keys(I18N.dict).length){
    try{I18N.dict=await (await fetch('/locales/en-US.json')).json()}catch(e){I18N.dict={}}
  }
  applyStatic();
}
