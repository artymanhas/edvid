/* No provider credentials in the browser. The token below is local CSRF only. */
(() => {
  const byId = id => document.getElementById(id);
  const create = (tag, cls, text) => {const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const dock=create('aside','chat-dock hidden');dock.id='chatDock';dock.setAttribute('aria-label','Conversa do projeto');
  // All model and user content is assigned with textContent, never HTML.
  dock.innerHTML=`<div class="chat-head"><div><div class="chat-eyebrow">Edvid · seu projeto</div><h2>Vamos editar.</h2></div><button class="chat-close" id="chatClose" aria-label="Fechar conversa">×</button></div>
    <div class="chat-engines" role="group" aria-label="Escolher IA"><button class="chat-engine" data-provider="codex" aria-pressed="true"><span class="chat-dot"></span>Codex</button><button class="chat-engine" data-provider="claude" aria-pressed="false"><span class="chat-dot"></span>Claude Code</button></div>
    <div class="chat-account" id="chatAccount">Verificando suas conexões…</div><div class="chat-log" id="chatLog" role="log" aria-label="Mensagens"></div>
    <div class="chat-bottom"><div id="chatApprovals" class="chat-approvals"></div><div id="chatProgress" class="chat-progress" role="status"></div><div id="chatError" class="chat-error" role="alert"></div><div id="chatContext" class="chat-context"></div>
    <form id="chatForm" class="chat-compose"><textarea id="chatInput" rows="3" maxlength="20000" aria-label="Mensagem para a IA" placeholder="Descreva o que você quer mudar…"></textarea><div class="chat-compose-actions"><button id="chatStop" type="button" class="chat-small hidden">Interromper</button><button id="chatSend" type="submit" class="btn primary small chat-send">Enviar ↗</button></div></form>
    <div class="chat-foot"><button id="chatApply" class="chat-small">Aplicar ajustes salvos</button><button id="chatNew" class="chat-small">Nova conversa</button></div></div>`;
  document.body.append(dock);
  let provider=localStorage.getItem('edvid.chatProvider')||'codex';if(!['codex','claude'].includes(provider))provider='codex';
  let data=null,token='',revision=-1,approvalSig='',sending=false;
  const label=()=>provider==='codex'?'Codex':'Claude Code';
  function open(value){dock.classList.toggle('hidden',!value);document.body.classList.toggle('chat-open',value);byId('chatToggle').setAttribute('aria-expanded',String(value));localStorage.setItem('edvid.chatOpen',value?'1':'0');window.dispatchEvent(new Event('resize'));}
  byId('chatToggle').addEventListener('click',()=>open(dock.classList.contains('hidden')));byId('chatClose').addEventListener('click',()=>open(false));
  const stored=localStorage.getItem('edvid.chatOpen');open(stored===null?window.innerWidth>1100:stored==='1');
  dock.querySelectorAll('[data-provider]').forEach(button=>button.addEventListener('click',()=>{provider=button.dataset.provider;localStorage.setItem('edvid.chatProvider',provider);revision=-1;render();}));
  function context(){
    const value={};
    if(typeof S!=='undefined'){
      value.phase=S.tab;const v=document.querySelector('video');value.time=Math.round((v?.currentTime||0)*1000)/1000;
      if(S.selected>=0&&S.draft[S.selected]){const r=S.draft[S.selected];value.selection={source:r.source,start:r.start,end:r.end};}
    }
    return value;
  }
  function showError(message){byId('chatError').textContent=message||'';}
  async function api(route,body){
    const response=await fetch('/api/chat/'+route,{method:'POST',headers:{'Content-Type':'application/json','X-Edvid-Token':token},body:JSON.stringify(body||{})});
    const result=await response.json();if(!response.ok)throw Error(result.error||'Não foi possível concluir.');return result;
  }
  async function send(text){
    if(sending||data?.busy||!text.trim())return;sending=true;showError('');byId('chatSend').disabled=true;
    try{await api('send',{provider,message:text,context:context()});byId('chatInput').value='';await poll();}
    catch(error){showError(error.message);}finally{sending=false;updateControls();}
  }
  byId('chatForm').addEventListener('submit',event=>{event.preventDefault();send(byId('chatInput').value);});
  byId('chatInput').addEventListener('keydown',event=>{event.stopPropagation();if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();send(event.target.value);}});
  byId('chatStop').addEventListener('click',async()=>{try{await api('interrupt');await poll();}catch(error){showError(error.message);}});
  byId('chatApply').addEventListener('click',()=>send('Confira os ajustes salvos no editor (preview_edits.json e preview_style.json), aplique os pedidos autorizados e atualize a prévia. Se houver uma decisão pendente, explique antes de executar.'));
  byId('chatNew').addEventListener('click',async()=>{try{await api('new',{provider});revision=-1;await poll();}catch(error){showError(error.message);}});
  function updateControls(){const busy=!!data?.busy;byId('chatSend').disabled=busy||sending||!token;byId('chatApply').disabled=busy||!token;byId('chatNew').disabled=busy||!token;byId('chatStop').classList.toggle('hidden',!busy);}
  function render(){
    if(!data)return;
    dock.querySelectorAll('[data-provider]').forEach(button=>{
      button.setAttribute('aria-pressed',String(button.dataset.provider===provider));const status=data.providers[button.dataset.provider];
      const dot=button.querySelector('.chat-dot');dot.className='chat-dot '+(status?.authenticated?'ready':status?.authenticated===false?'missing':'');
    });
    const status=data.providers[provider]||{};
    byId('chatAccount').textContent=status.authenticated?`${label()} conectado à sua conta. Cada IA mantém seu histórico neste projeto.`:status.authenticated===false?`${label()}: entre na sua conta pelo aplicativo para conectar.`:'Verificando suas conexões…';
    if(provider==='claude'&&status.runtimeReady===false)byId('chatAccount').textContent='O suporte ao Claude Code precisa ser instalado neste editor.';
    byId('chatProgress').textContent=data.busy?`${data.activeProvider==='claude'?'Claude Code':'Codex'} · ${data.progress||'Trabalhando…'}`:'';
    updateControls();
    if(revision!==data.revision){
      revision=data.revision;const log=byId('chatLog'),nearEnd=log.scrollHeight-log.scrollTop-log.clientHeight<90;
      log.replaceChildren();const messages=data.sessions[provider]?.messages||[];
      if(!messages.length){const welcome=create('div','chat-welcome');welcome.append(create('h3','',`O que vamos criar com ${label()}?`),create('p','','Peça cortes, legendas e ajustes por aqui. A conversa acompanha o projeto aberto.'),create('div','chat-example','“Destaque essa palavra em laranja e aproxime um pouco o rosto.”'));log.append(welcome);}
      for(const message of messages){const item=create('article','chat-message '+message.role);if(message.role!=='system')item.append(create('div','chat-author',message.role==='user'?'Você':label()));item.append(create('div','chat-message-text',message.text||''));if(message.error)item.append(create('div','chat-message-error',message.error));if(message.status==='interrupted')item.append(create('div','chat-message-status','Resposta interrompida.'));log.append(item);}
      if(nearEnd)log.scrollTop=log.scrollHeight;
    }
    renderApprovals();
  }
  function renderApprovals(){
    const pending=data.approvals||[],signature=JSON.stringify(pending);if(signature===approvalSig)return;approvalSig=signature;
    const host=byId('chatApprovals');host.replaceChildren();
    for(const request of pending){
      const card=create('div','chat-approval');card.append(create('h3','',request.title),create('pre','',request.detail));const fields={};
      const questions=request.questions||[];
      if(request.kind==='form'&&!request.url){for(const [id,field]of Object.entries(request.schema?.properties||{}))questions.push({id,question:field.title||id,options:field.enum?.map(label=>({label})),inputType:field.type});}
      for(const question of questions){const labelNode=create('label','',question.question||question.header||'Sua resposta');
        const input=create('input');input.type='text';input.required=true;input.setAttribute('list','options-'+request.id+'-'+Object.keys(fields).length);
        if(question.options?.length){const list=create('datalist');list.id=input.getAttribute('list');for(const option of question.options){const o=create('option');o.value=option.label||option;list.append(o);}labelNode.append(list);}
        fields[question.id||question.question]=input;labelNode.append(input);card.append(labelNode);
      }
      if(request.url){try{const url=new URL(request.url);if(url.protocol==='https:'||url.protocol==='http:'){const a=create('a','','Abrir solicitação');a.href=url.href;a.target='_blank';a.rel='noopener noreferrer';card.append(a);}}catch{}card.append(create('p','','Conclua o fluxo no aplicativo de origem.'));}
      const actions=create('div','chat-approval-actions'),deny=create('button','btn ghost small','Recusar'),allow=create('button','btn primary small',request.kind==='input'?'Responder':'Permitir esta ação');allow.disabled=!!request.url;
      async function answer(approved){const answers={};for(const [key,input]of Object.entries(fields)){if(approved&&!input.value.trim()){input.focus();return;}answers[key]=input.value;}try{await api('respond',{id:request.id,allow:approved,answers});await poll();}catch(error){showError(error.message);}}
      deny.onclick=()=>answer(false);allow.onclick=()=>answer(true);actions.append(deny,allow);card.append(actions);host.append(card);
    }
  }
  async function poll(){try{const response=await fetch('/api/chat/state');if(!response.ok)throw Error('A conversa ainda não está disponível. Reabra o editor após atualizar.');data=await response.json();token=data.token;render();}catch(error){showError(error.message);}}
  setInterval(()=>{if(!document.hidden)poll();},900);
  setInterval(()=>{const c=context();byId('chatContext').textContent=c.selection?`Take selecionado · ${c.selection.start.toFixed(1)}s → ${c.selection.end.toFixed(1)}s`:'';},1000);
  poll();
})();
