'use strict';
/* Tarefas de BDR: regras puras (testadas com node). A tarefa vem da API:
   {id, leadId, type, due 'AAAA-MM-DD', time 'HH:MM'|'', status 'open'|'done', outcome, note, createdAt, doneAt}.
   Catalogo igual ao de leadpan/tasks.py (um teste confere). */

const TASK_TYPES=['call','whatsapp','email','meeting','other'];
const TASK_OUTCOMES={call:['answered','no_answer','voicemail','wrong_number','callback'],whatsapp:['sent','replied','no_reply','no_whatsapp'],email:['sent','replied','bounced'],meeting:['held','no_show','rescheduled','canceled'],other:['done']};
// Texto de "Proxima acao" do lead por tipo (as opcoes do formulario).
const TASK_NEXT_ACTION={call:'Ligar',whatsapp:'Enviar WhatsApp',email:'Enviar e-mail',meeting:'Agendar reunião',other:'Fazer follow-up'};

// Igual a SUGGESTIONS de leadpan/tasks.py (um teste compara). stage: advance | first | lost | nurture | null.
const _n=(type,days)=>({type,days});
const TASK_SUGGESTIONS={
  call:{answered:{next:_n('meeting',2),stage:'advance'},no_answer:{next:_n('call',1),stage:null},voicemail:{next:_n('whatsapp',0),stage:null},wrong_number:{next:null,stage:'lost'},callback:{next:_n('call',1),stage:null}},
  whatsapp:{sent:{next:_n('whatsapp',2),stage:null},replied:{next:_n('call',0),stage:'advance'},no_reply:{next:_n('call',2),stage:null},no_whatsapp:{next:_n('call',0),stage:null}},
  email:{sent:{next:_n('whatsapp',2),stage:null},replied:{next:_n('call',0),stage:'advance'},bounced:{next:_n('call',0),stage:null}},
  meeting:{held:{next:_n('other',1),stage:'advance'},no_show:{next:_n('meeting',1),stage:null},rescheduled:{next:_n('meeting',1),stage:null},canceled:{next:null,stage:'nurture'}},
  other:{done:{next:null,stage:null}}
};
// Lead em Nutrição que conclui a tarefa de retorno: sugere voltar ao funil. Sem nada a sugerir: null.
function taskSuggestion(task,outcome,stageKind){
  if(stageKind==='nurture'&&task.type==='other'&&outcome==='done')return{next:null,stage:'first'};
  const s=(TASK_SUGGESTIONS[task.type]||{})[outcome];
  return s&&(s.next||s.stage)?{next:s.next?{...s.next}:null,stage:s.stage}:null;
}

const taskDueState=(task,today)=>task.due<today?'overdue':task.due===today?'today':'future';
const taskSortOpen=list=>list.slice().sort((a,b)=>a.due.localeCompare(b.due)||(a.time||'').localeCompare(b.time||'')||a.id-b.id);
const taskOpenOf=(tasks,leadId)=>taskSortOpen((tasks||[]).filter(t=>t.status==='open'&&String(t.leadId)===String(leadId)));
const taskNext=(tasks,leadId)=>taskOpenOf(tasks,leadId)[0]||null;
// Espelho do agendamento do lead: a tarefa aberta mais proxima. null = o lead nao tem tarefa aberta.
function taskSchedule(tasks,leadId){
  const t=taskNext(tasks,leadId);
  return t?{followUpDate:t.due,nextAction:TASK_NEXT_ACTION[t.type]||''}:null;
}
function taskTodayGroups(tasks,today){
  const open=taskSortOpen((tasks||[]).filter(t=>t.status==='open'&&t.due<=today));
  return{overdue:open.filter(t=>t.due<today),today:open.filter(t=>t.due===today)};
}
// Historico antigo + tarefas concluidas do lead, do mais novo ao mais velho; data vazia ou invalida vai para o fim.
function taskTimeline(history,tasks,leadId){
  const linked=new Set((history||[]).filter(h=>h.taskId).map(h=>h.taskId));   // o historico ja mostra essa tarefa
  const items=[
    ...(history||[]).map((h,index)=>({kind:'history',index,date:h.date||'',type:h.type,text:h.text})),
    ...(tasks||[]).filter(t=>t.status==='done'&&String(t.leadId)===String(leadId)&&!linked.has(t.id)).map(t=>({kind:'task',date:t.doneAt||'',task:t}))
  ];
  const ms=i=>{const n=Date.parse(i.date);return isNaN(n)?null:n};
  return items.map((i,k)=>({i,k,n:ms(i)})).sort((a,b)=>(a.n===null)-(b.n===null)||(b.n||0)-(a.n||0)||a.k-b.k).map(x=>x.i);
}
const taskDoneOnDay=(tasks,day,dayOf)=>(tasks||[]).filter(t=>t.status==='done'&&t.doneAt&&dayOf(t.doneAt)===day).length;
function taskDueFrom(today,days){
  const d=new Date(today+'T12:00:00Z');
  d.setUTCDate(d.getUTCDate()+days);
  return d.toISOString().slice(0,10);
}
// Numeros de atividade de BDR entre dois dias (AAAA-MM-DD, inclusive). `dayOf(iso)` devolve o dia local de um instante.
function taskMetrics(tasks,fromDay,toDay,dayOf){
  const all=tasks||[];
  const done=all.filter(t=>{if(t.status!=='done'||!t.doneAt)return false;const d=dayOf(t.doneAt);return !!d&&d>=fromDay&&d<=toDay});
  const byOutcome={};
  for(const t of done){const k=t.type+':'+t.outcome;byOutcome[k]=(byOutcome[k]||0)+1}
  const n=(type,outcome)=>done.filter(t=>t.type===type&&(!outcome||t.outcome===outcome)).length;
  const calls=n('call'),held=n('meeting','held'),noShow=n('meeting','no_show');
  const count={};
  for(const t of done){const d=dayOf(t.doneAt);count[d]=(count[d]||0)+1}
  const perDay=[];
  for(let d=fromDay,i=0;d<=toDay&&i<400;i++,d=taskDueFrom(fromDay,i))perDay.push({day:d,n:count[d]||0});
  return{done:done.length,byOutcome,answerRate:calls?n('call','answered')/calls:0,noShowRate:held+noShow?noShow/(held+noShow):0,
    meetingsHeld:held,overdueOpen:all.filter(t=>t.status==='open'&&t.due<toDay).length,perDay};
}

const taskReturnDue=(today,days=30)=>taskDueFrom(today,days);   // data de volta padrão da Nutrição
function taskEntryOf(funnel,stageKey){
  const s=((funnel&&funnel.stages)||[]).find(x=>x.key===stageKey);
  return s&&s.entryTask?{type:s.entryTask.type,days:s.entryTask.days}:null;
}

if(typeof module!=='undefined')module.exports={taskMetrics,taskReturnDue,TASK_SUGGESTIONS,taskSuggestion,TASK_TYPES,TASK_OUTCOMES,TASK_NEXT_ACTION,taskDueState,taskSortOpen,taskOpenOf,taskNext,taskSchedule,taskTodayGroups,taskTimeline,taskDoneOnDay,taskDueFrom,taskEntryOf};
