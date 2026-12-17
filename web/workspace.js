"use strict";
// UI for subscriptions, daily briefs and record management.
// Shared state and request helpers are defined in app.js.
const extraIcons={
  bell:"M18 9a6 6 0 0 0-12 0c0 7-3 7-3 8h18c0-1-3-1-3-8M10 20a2 2 0 0 0 4 0",
  daily:"M5 3h14a1 1 0 0 1 1 1v17H4V4a1 1 0 0 1 1-1M8 8h8M8 12h8M8 16h5",
  plus:"M12 5v14M5 12h14",tick:"M4 12l5 5L20 6",edit:"M4 16 16 4l4 4L8 20l-5 1zM13 7l4 4",
  tray:"M3 4h18v5H3zM5 9v11h14V9M10 13h4",trash:"M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",
  pause:"M8 5v14m8-14v14",play:"m7 4 12 8-12 8Z",copy:"M8 8h12v13H8zM4 16V3h12",
};
function matchingNames(x){
  return data.subscriptions.filter(r=>x.matched.includes(r.id)).map(r=>esc(r.name));
}
function budgetTag(x){
  if(x.budget_estimate!==null){
    return `<span class="tag budget" title="${esc(x.budget_hint)}">${x.budget===null?'预算约':'预算'} ${yuan(x.budget_estimate)}</span>`;
  }
  return x.paid?`<span class="tag">${icon('money',12)}付费信号</span>`:'';
}
function unreadHere(x){
  return params.view==='watch'&&(params.watch==='active'?x.unread.length>0:x.unread.includes(+params.watch));
}
function watchSummary(r){
  const bits=[];
  if(r.sources.length)bits.push(r.sources.join('、'));
  if(r.category)bits.push(r.category);
  if(r.keywords.length)bits.push((r.mode==='all'?'全部命中 ':'任一命中 ')+r.keywords.join('、'));
  if(r.exclude.length)bits.push('排除 '+r.exclude.join('、'));
  if(r.min_score)bits.push(r.min_score+' 分起');
  if(r.min_budget!==null)bits.push('预算 ≥ '+yuan(r.min_budget));
  if(r.days)bits.push('近 '+r.days+' 天');
  if(r.paid)bits.push('有付费信号');
  if(r.open_only)bits.push('未结案');
  return esc(bits.join(' · '));
}
function renderWorkbench(view){
  const monitor=view==='watch',trash=view==='trash';
  $('#metrics').hidden=monitor||trash;
  const el=$('#workbench');
  el.hidden=!(monitor||trash);
  if(el.hidden)return;
  if(trash){
    el.innerHTML=`<div class="notice pair"><span>回收站共 ${data.totals.archived} 条。这里的记录将退出订阅和收益统计，重复采集也不会恢复。</span>${button('all','返回机会榜','grid')}</div>`;
    return;
  }
  const rules=data.subscriptions;
  if(!rules.length){
    $('#list').hidden=true;
    el.innerHTML=`<div class="starter">
      <div>${radar}<b>${icon('bell',15)} 首次设置</b><h2>把注意力留给值得跟进的机会</h2>
      <p>选择来源，指定关键词或最低预算。每次入库后，符合条件的线索会出现在这里。</p>
      ${button('new-watch','创建第一条订阅','plus')}</div>
      <section><h3>从常用条件开始</h3>
      <p class="hint">选择模板可预填条件，保存后生效。</p>
      <div class="presets">${Object.entries(presets).map(([id,p])=>`<button data-action="new-watch" data-preset="${id}"><span>${icon(p.icon,20)}</span><div><b>${p.name}</b><small>${p.hint}</small></div>${icon('right',15)}</button>`).join('')}</div>
      </section></div>`;
    return;
  }
  const chosen=rules.find(r=>String(r.id)===params.watch);
  const current=chosen||{id:'active',name:'全部订阅',count:data.monitored,unread:data.unread,enabled:true};
  const card=r=>`<button class="sub-card ${current.id===r.id?'chosen':''}" data-action="pick-watch" data-rule="${r.id}">
      <span class="cardhead"><b>${esc(r.name)}</b>${r.enabled?icon(r.id==='active'?'layers':'bell',16):icon('pause',16)}</span>
      <span class="matches"><strong>${r.count}</strong> 匹配 <small>${r.enabled?r.unread+' 未读':'已暂停'}</small></span>
    </button>`;
  el.innerHTML=`<div class="cards">${card({id:'active',name:'全部订阅',count:data.monitored,unread:data.unread,enabled:true})}${rules.map(card).join('')}</div>
    <div class="sub-tools pair">
      <div class="stack">
        <div class="flex"><b>${esc(current.name)}</b>
         ${chosen?button('edit-watch','编辑','edit','plain')+button('toggle-watch',chosen.enabled?'暂停':'启用',chosen.enabled?'pause':'play','plain')+button('remove-watch','删除','trash','plain'):''}
        </div>
        <p class="hint">${chosen?watchSummary(chosen):'已启用 '+rules.filter(r=>r.enabled).length+' 条订阅，重复命中仅展示一次。'}</p>
      </div>
      <div class="flex">
        <label class="flex check"><input type="checkbox" id="unread-only" ${params.unread?'checked':''}>仅看未读</label>
        ${button('mark-read','本页已读','tick','',data.rows.some(unreadHere)?'':'disabled')}
      </div></div>`;
  const cards=el.querySelector('.cards'),selected=el.querySelector('.chosen');
  if(selected.offsetLeft+selected.offsetWidth>cards.offsetWidth)cards.scrollLeft=selected.offsetLeft-10;
}
const presets={
  automation:{name:'高意向自动化需求',icon:'flash',hint:'关注重复流程，排除招聘和课程',keywords:['自动化','对账','报表','排班','automation'],exclude:['招聘','课程','求职'],min_score:40},
  tender:{name:'万元以上采购',icon:'money',hint:'招标采购，明确预算 ≥ ¥10,000',category:'招标采购',min_budget:1000000},
  community:{name:'近期社区反馈',icon:'layers',hint:'近 30 天发布的开源社区需求',category:'开源社区',days:30},
};
function currentRule(){
  return data.subscriptions.find(r=>r.id===Number(params.watch));
}
function watchDialog(r={}){
  const sources=[...new Set([...Object.keys(data.sources), ...Object.values(data.feeds),...(r.sources||[])])];
  const checked=yes=>yes?'checked':'';
  openDialog('watch',r.id?'编辑订阅':'新建订阅',`
    <input type="hidden" name="id" value="${r.id||''}">
    <div class="tip">${data.demo?'本规则只用于演示库。':'本规则只用于正式库。'}在本地匹配已有和新入库的线索。${r.id?'修改筛选条件会重置本规则的已读状态。':'可以先设置一两个条件。'}</div>
    <label class="field">订阅名称<input name="name" required maxlength="36" value="${esc(r.name)}" placeholder="如 连锁门店软件采购"></label>
    <div class="stack">
      <div class="pair"><label for="inc">包含关键词</label>
      <select name="mode" aria-label="匹配模式">${options([['any','命中任意词'],['all','命中全部词']],r.mode)}</select></div>
      <input id="inc" name="keywords" value="${esc((r.keywords||[]).join('，'))}" placeholder="库存，订货，CRM">
      <label class="field">排除关键词<input name="exclude" value="${esc((r.exclude||[]).join('，'))}" placeholder="招聘，培训，已截止"></label>
      <small class="hint">在标题和描述中匹配。多个词以逗号分隔，排除词优先。</small>
    </div>
    <div class="grid">
      <label class="field">最低预算（元）<input name="min_budget" type="number" min="0" step="0.01" max="999999999999" value="${r.min_budget==null?'':r.min_budget/100}" placeholder="不限"></label>
      <label class="field">最低评分<input name="min_score" type="number" min="0" max="100" value="${r.min_score||''}" placeholder="0 至 100"></label>
      <label class="field">分类<select name="category">${options(data.categories,r.category,'全部分类')}</select></label>
      <label class="field">发布时间<select name="days">${options([1,3,7,30,90].map(n=>[n,'近 '+n+' 天']),r.days,'不限时间')}</select></label>
    </div>
    <p class="hint">设置最低预算后，未填报且无法从文本识别预算的线索将被排除。可在机会详情中校正。</p>
    <details class="source-options" ${r.sources?.length?'open':''}>
      <summary>限定来源 <span>不勾选则匹配全部来源</span></summary>
      <div class="grid">${sources.map(source=>`<label class="flex"><input type="checkbox" name="sources" value="${esc(source)}" ${checked(r.sources?.includes(source))}>${esc(source)}</label>`).join('')}</div>
    </details>
    <div class="flex flags">
      <label class="flex"><input type="checkbox" name="open_only" ${checked(r.open_only!==false)}>排除已成交和已放弃</label>
      <label class="flex"><input type="checkbox" name="paid" ${checked(r.paid)}>要求付费信号</label>
    </div>`,'保存订阅',true);
}
async function saveWatch(values){
  const split=k=>values.get(k).split(/[,，、\n]/).map(s=>s.trim()).filter(Boolean);
  const res=await api('subscription',{...Object.fromEntries(values),demo:params.demo,
    keywords:split('keywords'),exclude:split('exclude'),sources:values.getAll('sources'),
    open_only:values.has('open_only'),paid:values.has('paid')});
  reset('watch');
  params.watch=String(res.id);
}
function download(blob,name){
  const link=document.createElement('a');
  link.href=URL.createObjectURL(blob);
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
let briefVersion=0;
async function updateBrief(){
  const ticket=++briefVersion;
  const el=$('#brief-text'),status=$('#brief-status');
  const args=new URLSearchParams({demo:params.demo,watch:$('#brief-scope').value,limit:$('#brief-limit').value});
  const actions=$('#brief-actions');
  actions.hidden=true;
  status.textContent='正在生成…';
  try{
    const out=await api('daily?'+args);
    if(ticket!==briefVersion)return;
    el.textContent=out.markdown;
    el.dataset.date=out.date;
    status.textContent='';
    actions.hidden=false;
  }catch(err){status.textContent=err.message;el.textContent='';}
}
function briefDialog(){
  const active=data.subscriptions.filter(r=>r.enabled).map(r=>[String(r.id),r.name]);
  const scope=params.view==='watch'&&active.length?
    (active.some(([id])=>id===params.watch)?params.watch:'active'):'';
  openDialog('brief','商机日报',`<div class="grid">
    <label class="field">统计范围<select id="brief-scope">${options([['','全库'],['active','全部启用的订阅'],...active],scope)}</select></label>
    <label class="field">每节最多展示<select id="brief-limit">${options([5,10,20,50].map(n=>[n,n+' 条']),10)}</select></label>
    </div>
    <p class="hint">按本机今日入库时间和当前跟进日期生成，独立于列表筛选。包含原文摘要与链接，省略备注和收支。分享前请核对敏感内容。</p>
    <div id="brief-actions" class="flex">${button('download-brief','下载 Markdown','download','primary')}${button('copy-brief','复制内容','copy')}</div>
    <small class="green" id="brief-status" role="status"></small>
    <pre id="brief-text"></pre>`,'',true);
  $('#brief-scope').onchange=$('#brief-limit').onchange=updateBrief;
  return updateBrief();
}
function management(){
  openDialog('management','数据管理',`<div class="tip">${data.demo?'演示库':'正式库'}共 ${data.totals.count} 条可用记录，回收站 ${data.totals.archived} 条。移动到回收站后，记录将从统计和订阅中移除。</div>
    <div class="grid">${button('trash','打开回收站','trash')}${button('library','切换数据库','layers')}</div>
    <div class="line stack"><h3>备份与恢复</h3>
    <p class="hint">下载整个 SQLite 数据库，包含两个库的线索、收支、备注、回收站、订阅和设置。文件未加密，请妥善保管。</p>
    ${button('backup','下载完整备份','download','primary')}
    <span id="backup-status" role="status"></span>
    <p class="hint">恢复时用命令行写入新文件。只使用来自可信设备的备份。</p>
    <pre>./run.sh restore backup.sqlite3 restored.sqlite3
./run.sh --db restored.sqlite3 serve</pre></div>`);
}
function editPanel(x){
  const when=new Date(x.published);
  const local=new Date(when.getTime()-when.getTimezoneOffset()*60000).toISOString().slice(0,19);
  return `<div class="pair tools">${button('edit-record','修正资料','edit','plain')+button('archive','移到回收站','trash','plain',`data-id="${x.id}"`)}</div>
    <fieldset id="record-editor" disabled hidden class="stack">
      <input type="hidden" name="edit" value="1">
      <label class="field">标题<input name="title" required maxlength="300" value="${esc(x.title)}"></label>
      <label class="field">描述<textarea name="description" maxlength="4000">${esc(x.description)}</textarea></label>
      <div class="grid">
        <label class="field">来源<input name="source" required maxlength="80" value="${esc(x.source)}"></label>
        <label class="field">分类<select name="category">${options(data.categories,x.category)}</select></label>
        <label class="field">预算（人民币元）<input name="budget" type="number" step="0.01" min="0" max="999999999999" value="${x.budget===null?'':x.budget/100}" placeholder="留空自动识别"></label>
        <label class="field">热度<input name="heat" required type="number" min="0" max="1000000000" value="${x.heat}"></label>
      </div>
      <label class="field">发布时间<input name="published" required type="datetime-local" step="1" value="${esc(local)}"></label>
      <label class="field">链接<input name="url" type="url" maxlength="2048" value="${esc(x.url)}"></label>
      <p class="hint">修改后按新链接去重。人工修订的标题和描述会保留，再次采集仍会刷新热度。评分和预算推测保存后更新。</p>
    </fieldset>`;
}
function trashRow(x){
  return `<div class="row trashed"><div class="description">
    <h3>${esc(x.title)}</h3><p>${esc(x.description)}</p>
    <div class="meta">${esc(x.source)} · ${x.stage} · ${dateText(x.archived)} 移入</div>
    </div><div class="flex">${button('restore-record','恢复','','',`data-id="${x.id}"`)}${button('purge','彻底删除','','plain danger',`data-id="${x.id}"`)}</div></div>`;
}
function extraEmpty(){
  if(params.view==='trash')return `<div class="empty">${icon('trash',32)}<h3>${data.totals.archived?'没有符合条件的记录':'回收站为空'}</h3>${button('all','返回机会榜','grid')}</div>`;
  if(params.view==='watch'){
    const rule=currentRule(),paused=rule&&!rule.enabled;
    const unread=params.unread;
    return `<div class="empty">${icon('bell',32)}<h3>${paused?'这条订阅已暂停':unread?'没有符合条件的未读记录':'暂无匹配机会'}</h3>
      ${paused?'重新启用后会重新匹配现有线索。':unread?'可以切回全部匹配，查看已读记录。':'请检查订阅条件与列表筛选，或等待新线索入库。'}<br>
      ${paused?button('toggle-watch','重新启用','play'):unread?button('show-read','查看全部匹配','layers'):rule?button('edit-watch','编辑条件','edit'):button('new-watch','新建订阅','plus')}</div>`;
  }
  return '';
}

const extraActions={
  'new-watch':info=>watchDialog(presets[info.preset]),
  'edit-watch':()=>watchDialog(currentRule()),
  'pick-watch':async info=>{
    reset('watch');params.watch=info.rule;
    await load();
  },
  'toggle-watch':async()=>{
    const r=await api('subscription',{demo:params.demo,id:params.watch,action:'toggle'});
    toast(r.enabled?'订阅已启用':'订阅已暂停');
    await load();
  },
  'remove-watch':()=>openDialog('remove-watch','删除订阅',
    `<p>删除「${esc(currentRule().name)}」及其已读记录？已入库的机会和跟进不会受到影响。</p>
      <input type="hidden" name="id" value="${currentRule().id}">`,'确认删除'),
  'mark-read':async()=>{
    const items=data.rows.filter(unreadHere).map(x=>({id:x.id,rules:params.watch==='active'?x.unread:[Number(params.watch)]}));
    if(items.length){
      await api('read',{demo:params.demo,items});
      toast(`已将本页 ${items.length} 条匹配标为已读`);
      await load();
    }
  },
  'show-read':async()=>{delete params.unread;params.page=1;await load();},
  brief:briefDialog,
  'copy-brief':async()=>{
    try{
      await navigator.clipboard.writeText($('#brief-text').textContent);
      $('#brief-status').textContent='已复制日报内容';
    }catch{
      const range=document.createRange();
      range.selectNodeContents($('#brief-text'));
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      $('#brief-status').textContent='浏览器未允许自动复制，已选择正文，请手动复制。';
    }
  },
  'download-brief':()=>{
    const el=$('#brief-text');
    download(new Blob([el.textContent],{type:'text/markdown;charset=utf-8'}),'radar-daily-'+el.dataset.date+'.md');
  },
  management,
  more:()=>openDialog('menu','管理',`<div class="grid">${button('feeds','数据来源','source')+button('rules','评分规则','adjust')+button('management','数据管理','tray')+button('brief','商机日报','daily')}</div>`),
  backup:async(info,item,target)=>{
    const status=$('#backup-status');
    status.textContent='正在备份…';target.disabled=true;
    try{
      const r=await fetch('/api/backup',{method:'POST',headers:{'Content-Type':'application/json','X-Radar':'1'},body:'{}'});
      if(!r.ok)throw Error('备份未完成，请检查存储空间。');
      download(await r.blob(),`radar-${data.today}.sqlite3`);
      status.textContent='已生成备份，请查看浏览器下载记录。';
    }catch(err){status.textContent=err.message;}finally{target.disabled=false;}
  },
  trash:async()=>{
    modal.close();reset('trash');await load();window.scrollTo(0,0);
  },
  'edit-record':(info,item,target)=>{
    const panel=$('#record-editor');
    panel.hidden=panel.disabled=!panel.hidden;
    target.innerHTML=icon('edit')+(panel.hidden?'修正资料':'取消资料修正');
    if(!panel.hidden)panel.querySelector('[name=title]').focus();
  },
  archive:info=>{
    const x=data.rows.find(row=>row.id===Number(info.id));
    openDialog('archive','移到回收站',
      `<p>确认移入「${esc(x.title)}」？已保存的备注和金额可以随记录一起恢复。未保存的修改将丢失。</p>
        <input type="hidden" name="id" value="${x.id}">`,'移到回收站');
  },
  'restore-record':async info=>{
    await api('trash',{action:'restore',id:info.id});
    await load();toast('已恢复，记录已重新计入统计');
  },
  purge:info=>{
    const x=data.rows.find(row=>row.id===Number(info.id));
    openDialog('purge','彻底删除机会',
      `<p>将永久删除「${esc(x.title)}」及跟进记录。原有实收 ${yuan(x.revenue)}，成本 ${yuan(x.cost)}。此操作无法撤销。</p>
      <input type="hidden" name="id" value="${x.id}">
      <label class="field">请输入“删除${x.id}”确认<input required name="confirm" autocomplete="off"></label>`,'永久删除');
  },
};
document.addEventListener('change',event=>{
  if(event.target.id==='unread-only'){
    if(event.target.checked)params.unread='1';else delete params.unread;
    params.page=1;
    load().catch(err=>toast(err.message));
  }
});

