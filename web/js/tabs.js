'use strict';
/* Abas rapidas da lista de leads: cada uma e um atalho para os filtros de retorno, site e temperatura. */
const TAB_FILTERS={
  todos:{follow:'',site:'',temp:''},
  retornos:{follow:'overdue',site:'',temp:''},
  semsite:{follow:'',site:'SEM_SITE',temp:''},
  quentes:{follow:'',site:'',temp:'QUENTE'}
};

function filtersFor(tab){return {...(TAB_FILTERS[tab]||TAB_FILTERS.todos)}}

// Qual aba combina com os filtros atuais; null quando o usuario combinou filtros a mao.
function tabFor(f){
  const cur={follow:(f&&f.follow)||'',site:(f&&f.site)||'',temp:(f&&f.temp)||''};
  return Object.keys(TAB_FILTERS).find(k=>Object.keys(cur).every(x=>TAB_FILTERS[k][x]===cur[x]))||null;
}

if(typeof module!=='undefined')module.exports={TAB_FILTERS,filtersFor,tabFor};
