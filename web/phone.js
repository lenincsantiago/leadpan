'use strict';
/* Telefone -> numero do WhatsApp (wa.me). Sem DOM: o mesmo arquivo roda no navegador e nos testes (node). */
function phoneDigits(s){return String(s||'').replace(/\D/g,'')}
const isInternational=raw=>/^(\+|00)/.test(raw);

// So digitos, com codigo de pais. Numero que ja vem com + ou 00 e usado como esta.
function waNumber(phone,cc){
  const raw=String(phone||'').trim(),digits=phoneDigits(raw);
  if(!digits)return '';
  if(isInternational(raw))return digits.replace(/^00/,'');
  const p=digits.replace(/^0+/,'');
  if(cc==='55')return p.length===10||p.length===11?'55'+p:p;
  return p.startsWith(cc)&&p.length>=cc.length+8?p:cc+p;
}

// No Brasil o WhatsApp so existe em celular: 11 digitos com 9 depois do DDD (ou 10 digitos de celular antigo).
function canWhatsapp(phone,cc){
  const raw=String(phone||'').trim();
  if(isInternational(raw)||cc!=='55'){const n=waNumber(raw,cc);return n.length>=8&&n.length<=15}
  let p=phoneDigits(raw).replace(/^0+/,'');
  if(p.startsWith('55')&&p.length>=12)p=p.slice(2);
  return(p.length===11&&p[2]==='9')||(p.length===10&&'6789'.includes(p[2]));
}

if(typeof module!=='undefined')module.exports={phoneDigits,waNumber,canWhatsapp};
