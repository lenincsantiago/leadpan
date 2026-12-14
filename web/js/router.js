'use strict';
/* Telas por hash: #/painel, #/leads, #/funil, #/config. parseRoute e shows sao puras (testadas com node). */
const ROUTES=['painel','leads','funil','buscar','achados','config'];

function parseRoute(hash){
  const m=/^#\/([a-z]+)/.exec(hash||'');
  return m&&ROUTES.includes(m[1])?m[1]:'painel';
}

// So endereços #/algo sao telas; #main (link de pular) e outros nao mudam de tela.
function isRouteHash(hash){return typeof hash==='string'&&hash.startsWith('#/')}

// O titulo recebe foco ao trocar de tela, menos na carga da pagina e enquanto o usuario digita na busca.
function shouldFocusTitle(first,activeId){return !first&&activeId!=='search'}

// "leads funil" aparece nas rotas leads e funil.
function shows(views,route){
  return String(views||'').split(/\s+/).filter(Boolean).includes(route);
}

// O titulo da tela (h1) e da aba do navegador vem do texto do item do menu, ja traduzido.
function setTitle(route){
  const a=document.querySelector('[data-nav="'+route+'"]');
  const l=a&&(a.querySelector('.nav-label')||a);
  const label=l?l.textContent.trim():'';
  document.title=label?label+' · Leadpan':'Leadpan';
  const h=document.getElementById('viewTitle');
  if(h)h.textContent=label;
}
function refreshTitle(){setTitle(parseRoute(location.hash))}

let routerFirst=true;
function initRouter(onChange){
  const apply=()=>{
    if(location.hash&&!isRouteHash(location.hash)&&!routerFirst)return;   // ex.: #main
    const route=parseRoute(location.hash);
    for(const el of document.querySelectorAll('[data-view]'))el.hidden=!shows(el.dataset.view,route);
    for(const a of document.querySelectorAll('[data-nav]')){
      if(a.dataset.nav===route)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
    }
    setTitle(route);
    const h1=document.getElementById('viewTitle');
    if(h1&&shouldFocusTitle(routerFirst,document.activeElement&&document.activeElement.id))h1.focus({preventScroll:true});
    routerFirst=false;
    document.getElementById('side')?.classList.remove('open');
    document.getElementById('menuBtn')?.setAttribute('aria-expanded','false');
    if(onChange)onChange(route);
  };
  window.addEventListener('hashchange',apply);
  apply();
}

if(typeof module!=='undefined')module.exports={ROUTES,parseRoute,shows,isRouteHash,shouldFocusTitle};
