"use strict";
const $=selector=>document.querySelector(selector);
const icons={
  ...extraIcons,
  grid:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  star:"m12 2 3.05 6.45 7.13.94-5.17 4.99 1.3 7.07L12 18l-6.31 3.45 1.3-7.07-5.17-4.99 7.13-.94Z",
  track:"M7 5H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2M8 3h8v4H8zM8 14l3 3 5-6",
  report:"M3 3v18h18M8 16v-4m5 4V6m5 10V9",
  source:"M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0M4 6v12a8 3 0 1 0 16 0V6M4 12a8 3 0 1 0 16 0",
  adjust:"M3 6h4m4 0h10M7 4h4v4H7zM3 12h10m4 0h4M13 10h4v4h-4zM3 18h4m4 0h10M7 16h4v4H7z",
  upload:"M4 15v5h16v-5M12 16V3m-5 5 5-5 5 5",download:"M4 16v5h16v-5M12 15V3m-5 7 5 5 5-5",
  refresh:"M20 5v5h-5M4 19v-5h5M20 10A8.1 8.1 0 0 0 5 8m-1 6a8.1 8.1 0 0 0 15 2",
  arrow:"M5 12h14m-6-6 6 6-6 6",down:"m6 9 6 6 6-6",right:"m9 6 6 6-6 6",
  search:"M18 10.5a7.5 7.5 0 1 0-15 0 7.5 7.5 0 1 0 15 0M16 16l5 5",
  filter:"M3 4h18l-7 9v6l-4 2v-8Z",close:"m6 6 12 12M6 18 18 6",
  flash:"m14 2-10 12h7l-1 8 10-12h-7Z",money:"M6 3l6 7 6-7M5 10h14M5 15h14M12 10v11",
  heat:"M12 2c0 5-8 7-8 13a8 8 0 0 0 16 0c0-3-1-5-3-7 0 3-2 4-2 4 1-5-3-10-3-10Z",
  info:"M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0M12 8h.01M12 12v5",
  link:"M14 4h6v6M20 4l-9 9M10 5H4v15h15v-6",
  layers:"m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5",
};
const icon=(name,size=18,extra='')=>`<svg class="${extra}" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const yuan=n=>'¥'+(n/100).toLocaleString('zh-CN',{maximumFractionDigits:2});
const dateText=iso=>new Date(iso).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
const humanTime=iso=>{
  const hours=Math.floor((Date.now()-Date.parse(iso))/3600000);
  return hours<1?'刚刚':hours<24?hours+' 小时前':hours<168?Math.floor(hours/24)+' 天前':dateText(iso).split(' ')[0];
};
const button=(action,label,ico,css='',extra='')=>`<button type="button" data-action="${action}" class="${css}" aria-label="${label}" title="${label}" ${extra}>${ico?icon(ico):''}${label}</button>`;
const options=(arr,selected,all='')=>(all?`<option value="">${all}</option>`:'')+arr.map(x=>{
  const [value,text]=Array.isArray(x)?x:[x,x];
  return `<option value="${esc(value)}" ${value===selected?'selected':''}>${esc(text)}</option>`;
}).join('');
const radar=`<svg class="radar" viewBox="0 0 180 180" fill="none" aria-hidden="true">
<defs><linearGradient id="beam"><stop stop-color="#8de4bd" stop-opacity=".03"/><stop offset="1" stop-color="#8af3a4" stop-opacity=".65"/></linearGradient>
<pattern id="mesh" width="14" height="14" patternUnits="userSpaceOnUse"><path d="M0 14V0H14" stroke="#91e2c8" opacity=".18"/></pattern></defs>
<circle cx="90" cy="90" r="89" fill="url(#mesh)"/><g stroke="#79d9bc" opacity=".36">
${[18,35,52,69,86].map(r=>`<circle cx="90" cy="90" r="${r}"/>`).join('')}
<path d="M90 5v170M5 90h170M30 30l120 120M30 150 150 30"/></g>
<path d="M90 90 61 10A85 85 0 0 1 146 26Z" fill="url(#beam)"/><path d="M90 90 146 26" stroke="#adffc3" stroke-width="1.6"/>
${[[90,90],[53,66],[73,123],[111,49],[124,111]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="7" fill="#9bf8b7" opacity=".2"/><circle cx="${x}" cy="${y}" r="3" fill="#afffb4"/>`).join('')}
</svg>`;
let data, params={demo:'auto',view:'all'}, report=false, seq=0, timer, searchDelay, refreshing=false;
const titles={watch:'监控订阅',trash:'回收站',all:'今日机会榜',fav:'我的收藏',active:'跟进清单',report:'收益复盘',high:'高分机会',due:'到期跟进',won:'已成交',paid:'付费信号'};
const modal=$('#modal');
try{
  const library=localStorage.getItem('radar-library');
  if(['0','1'].includes(library))params.demo=library;
}catch{}
function toast(text){
  $('#toast').textContent=text;
  $('#toast').hidden=false;
  clearTimeout(timer);
  timer=setTimeout(()=>$('#toast').hidden=true,4000);
}
async function api(url,obj){
  const r=await fetch('/api/'+url,obj?{method:'POST',headers:{'Content-Type':'application/json','X-Radar':'1'},body:JSON.stringify(obj)}:{});
  const out=await r.json();
  if(!r.ok)throw Error(out.error||'请求未完成');
  return out;
}
async function load(){
  const id=++seq;
  let out;
  try{
    out=await api('radar?'+new URLSearchParams(params));
  }catch(err){
    if(id===seq&&params.watch&&params.watch!=='active'&&err.message.includes('订阅不存在')){
      reset('watch');return load();
    }
    throw err;
  }
  if(id!==seq)return;
  data=out;
  params.demo=data.demo?'1':'0';
  params.page=data.page;
  try{if(data.real||data.subscriptions.length||!data.demo)localStorage.setItem('radar-library',params.demo);}catch{}
  render();
}
function reset(view='all'){
  clearTimeout(searchDelay);
  params={demo:params.demo,view,sort:view==='active'||view==='due'?'follow':'score'};
  if(view==='watch')params.watch='active';
  report=view==='report';
  if(report)params.view='all';
  $('#filters').hidden=true;
  $('#search').value='';
}
function render(){
  const {totals:t,demo}=data;
  const active=report?'report':params.view;
  const nav=(id,label,ico,count='')=>`<button data-view="${id}" title="${label}" class="${id===active?'selected':''}">${icon(ico,19)}${label}${count!==''?`<small>${count}</small>`:''}</button>`;
  $('#navigation').innerHTML=nav('all','机会发现','grid',t.count)+nav('watch','监控订阅','bell',data.unread||'')+nav('fav','我的收藏','star')+nav('active','跟进清单','track',t.active||'')+nav('report','收益复盘','report');
  $('#admin').innerHTML=button('feeds','数据来源','source')+button('rules','评分规则','adjust')+button('management','数据管理','tray')+button('more','管理','adjust','mobile');
  $('#library').innerHTML=`<b>${icon('layers',16)}${demo?'演示数据库':'正式数据库'}</b>${demo?'当前展示虚构样例，跟进与收益独立保存。':'数据仅保存在本机。可定期导出备份。'}<br><button data-action="library">切换数据库 ${icon('arrow',14)}</button>`;
  $('h1').textContent=titles[active];
  document.title='商机雷达 · '+titles[active];
  $('#switch').className=demo?'':'real';
  $('#switch').innerHTML=(demo?'演示数据':'正式数据')+icon('down',13);
  const date=new Date(data.today+'T12:00:00');
  $('#today').textContent=date.toLocaleDateString('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'long'})+' · 共 '+t.count+' 条机会';
  $('#actions').innerHTML=active==='watch'?
    button('export','导出','download')+button('brief','生成日报','daily')+button('new-watch','新建订阅','plus','primary'):
    active==='trash'?button('all','返回机会榜','grid')+button('management','数据管理','tray'):
    button('brief','日报','daily','desktop-brief')+button('import','导入','upload')+button('export','导出','download')+
    (refreshing?`<button disabled class="primary">${icon('refresh',17,'spin')}采集中</button>`:button('refresh','立即采集','refresh','primary'));
  const metric=(view,ico,title,value,hint,hero=false)=>`<button data-view="${view}" class="metric ${hero?'hero':''}">
    ${hero?radar:''}<span class="cardhead">${hero?icon(ico,17):''}${title}${hero?'':`<span class="tile">${icon(ico)}</span>`}</span>
    <strong style="font-size:${String(value).length>10?'21px':''}">${value}</strong><small>${hint}</small></button>`;
  $('#metrics').innerHTML=report?
    metric('won','flash','已成交',t.won,`成交率 ${(100*t.won/(t.count||1)).toFixed(1)}%`,true)+
    metric('report','money','总收入',yuan(t.revenue),'全部机会累计')+metric('report','report','总成本',yuan(t.cost),'含未成交投入')+
    metric('report','money','净收益',yuan(t.revenue-t.cost),'收入减去成本'):
    metric('high','flash','高分机会',t.high,'综合评分 ≥ 70 分',true)+metric('fav','star','我的收藏',t.fav,'重点关注的机会')+
    metric('active','track','跟进中',t.active,`${t.due} 条已到跟进日`)+metric('report','money','累计净收益',yuan(t.revenue-t.cost),'查看收益复盘 →');
  $('#list').hidden=report;
  $('#report').hidden=!report;
  renderWorkbench(active);
  if(report)return renderReport();
  if($('#list').hidden)return;
  $('#categories').innerHTML=['',...data.categories].map(c=>`<button data-category="${c}" class="${(params.category||'')===c?'on':''}">${c||'全部'}</button>`).join('');
  const filters=[
    ['source',Object.keys(data.sources),'全部来源'],['stage',Object.keys(data.stages),'全部阶段'],
    ['period',[['today','今天发布'],['7','近 7 天'],['30','近 30 天']],'全部时间'],
    ['competition_estimate',data.levels.slice(1).map(l=>[l,'竞争 · '+l]),'竞争程度'],
    ['min',[['70','70 分以上'],['50','50 分以上']],'全部评分'],
  ];
  const count=filters.filter(([k])=>params[k]).length;
  $('#filter').innerHTML=icon('filter',15)+'筛选'+(count?' '+count:'');
  $('#filter').className=count||!$('#filters').hidden?'active':'';
  $('#filters').innerHTML=filters.map(([k,items,label])=>`<select aria-label="${label}" data-key="${k}">${options(items,params[k],label)}</select>`).join('')+button('clear','清空筛选','','plain');
  $('#sort').value=params.sort||'score';
  $('#results').innerHTML=data.rows.length?data.rows.map(active==='trash'?trashRow:row).join(''):extraEmpty()||
    `<div class="empty">${icon('search',32)}<h3>${t.count?'没有符合条件的机会':'正式库还没有数据'}</h3>
      ${t.count?'可以切换视图，或放宽筛选条件。':'从公开来源采集，或导入现有的 CSV / JSON 文件。'}<br>
      ${t.count?button('all','查看全部机会','grid'):button('import','导入线索','upload')}</div>`;
  $('#pages').innerHTML=`<span>共 ${data.matches} 条 · 第 ${data.page} / ${data.pages} 页</span><span>${data.pages>1?
    button('prev','上一页','','',data.page===1?'disabled':'')+button('next','下一页','','',data.page===data.pages?'disabled':''):
    button('rules','评分说明','info','plain')}</span>`;
}
function row(x){
  const level=x.competition_estimate;
  const status=`<span class="stage s${Object.keys(data.stages).indexOf(x.stage)}">${x.stage}</span>`;
  return `<article class="row" data-id="${x.id}">
    <div class="ring" title="综合评分 ${x.score}" style="--value:${x.score}%;--accent:${x.score>=70?'#0b9272':x.score>=50?'#c48c2f':'#8092a0'}"><b>${x.score}</b></div>
    <div class="description"><div class="row-heading">
      ${unreadHere(x)?'<span class="unread-dot" title="未读"></span>':''}<button data-action="detail">${esc(x.title)}</button>
      ${budgetTag(x)}</div>
      <p>${esc(x.description||'点击查看来源与分析')}</p>
      <div class="meta"><span class="category c${data.categories.indexOf(x.category)}">${x.category}</span><span class="source">${esc(x.source)}</span>
        <i></i><span title="${esc(x.published)}">${humanTime(x.published)}</span>
        <span class="heat">${icon('heat',14)}${x.heat}</span><i></i>
        <span class="competition ${level==='低'?'low':level==='高'?'high':''}">竞争${level==='待核实'?'待核实':' · '+level}</span>
        ${params.view==='watch'?`<span class="green">${matchingNames(x).slice(0,2).join('、')}</span>`:''}
        ${x.follow_date?`<span class="${x.due?'danger':''}">跟进 ${x.follow_date}</span>`:''}
        ${x.stage!=='待评估'?`<span class="mobile">${x.stage}</span>`:''}
      </div>
    </div>
    <div class="end">${status}<button class="star plain ${x.favorite?'yes':''}" data-action="star" title="${x.favorite?'取消收藏':'收藏'}" aria-label="${x.favorite?'取消收藏':'收藏'}">${icon('star',20)}</button>${icon('right',17)}</div>
  </article>`;
}
function renderReport(){
  const {sources,stages}=data;
  $('#report').innerHTML=`<h3>机会阶段</h3><div class="steps">${Object.entries(stages).map(([s,n])=>`<button data-stage="${s}">${s}<b>${n}</b></button>`).join('')}</div>
    <div class="pair"><h3>来源表现</h3><span class="hint">按净收益排序 · 人民币</span></div>
    <div class="table-wrap"><table><thead><tr><th>来源</th><th>机会</th><th>成交</th><th>收入</th><th>成本</th><th>净收益</th></tr></thead>
    <tbody>${Object.entries(sources).sort((a,b)=>(b[1].revenue-b[1].cost)-(a[1].revenue-a[1].cost)).map(([s,g])=>`<tr>
    <td>${esc(s)}</td><td>${g.count}</td><td>${g.won}</td><td>${yuan(g.revenue)}</td><td>${yuan(g.cost)}</td><td class="${g.revenue>=g.cost?'green':'danger'}">${yuan(g.revenue-g.cost)}</td></tr>`).join('')}</tbody></table></div>
    <p class="hint">金额按当前数据库内每条机会的累计实收和投入计算。点击机会标题可修改阶段、收入和成本。</p>`;
}
function openDialog(kind,title,body,submit='',drawer=false){
  modal.className=drawer?'drawer':'';
  $('#content').innerHTML=`<form id="editor" data-kind="${kind}"><div class="dialogtop"><h2>${title}</h2>
    <button class="plain" type="button" data-action="close" aria-label="关闭">${icon('close',21)}</button></div><div class="dialogbody">${body}</div>
    ${submit?`<div class="foot"><span class="error" role="alert"></span>${button('close','取消')}<button class="primary" type="submit">${submit}</button></div>`:''}</form>`;
  if(!modal.open)modal.showModal();
  modal.scrollTop=0;
}
function detail(x){
  openDialog('track','机会详情'+(data.demo?' · 演示':''),
    `<input type="hidden" name="id" value="${x.id}">
    <div class="stack"><h2>${esc(x.title)}</h2><div class="meta">${esc(x.source)} · ${dateText(x.published)} · ${x.category}
    ${x.url?`<a target="_blank" rel="noopener noreferrer" href="${esc(x.url)}">查看原文 ${icon('link',13)}</a>`:''}</div>
    <p>${esc(x.description||'暂无详细描述')}</p>
    <div class="hint"><b>预算</b>　${x.budget_estimate===null?'待核实':yuan(x.budget_estimate)} · ${esc(x.budget_hint)}</div>
    ${x.matched.length?`<div class="hint"><b>命中订阅</b>　${matchingNames(x).join('、')}</div>`:''}</div>
    ${editPanel(x)}
    <div class="breakdown"><div class="pair"><h3>评分依据</h3><strong class="green">${x.score} / 100</strong></div>
    ${x.breakdown.map(([n,hint],i)=>{
      const [key,max]=data.rules[i];
      return `<div><div class="pair"><b>${key}</b><span>${esc(hint)}</span><b>${n} / ${max}</b></div><div class="bar"><i style="width:${100*n/max}%"></i></div></div>`;
    }).join('')}</div>
    <div class="tip"><b>竞争程度 · ${x.competition_estimate}</b><br>${esc(x.reason)}<br><b>建议行动</b>　${x.suggestion}</div>
    <div class="line"><h3>跟进记录</h3><p class="hint">本库内独立保存，金额为累计值。</p></div>
    <div class="grid">
      <label class="field">跟进阶段<select name="stage">${options(Object.keys(data.stages),x.stage)}</select></label>
      <label class="field">下次跟进<input type="date" name="follow_date" value="${x.follow_date}"></label>
      <label class="field">竞争程度<select name="competition">${options(data.levels,x.competition)}</select></label>
      <label class="flex"><input name="favorite" type="checkbox" ${x.favorite?'checked':''}>加入收藏</label>
      <label class="field">实收（元）<input name="revenue" type="number" step="0.01" min="0" max="999999999" value="${x.revenue/100}"></label>
      <label class="field">成本（元）<input name="cost" type="number" step="0.01" min="0" max="999999999" value="${x.cost/100}"></label>
    </div>
    <label class="field">跟进备注<textarea maxlength="4000" name="note" placeholder="记录关键联系人、需求和下一步行动">${esc(x.note)}</textarea></label>`,'保存记录',true);
}
const sourceHints={
  hn:'按搜索词获取最新社区讨论和投稿',
  github:'按搜索词获取开放中的 enhancement 需求',
  tender:'中央预算单位公开招标公告，读取最新列表',
  news:'读取最新 RSS 行业动态摘要',
};
function preferences(kind){
  const cfg=data.cfg;
  const history=data.runs.map(r=>`<div class="hint">${esc(dateText(r.stamp))}　${esc(r.source)}　${r.error?`<span class="danger">${esc(r.error)}</span>`:`新增 ${r.added} · 重复 ${r.duplicate}`}</div>`).join('');
  if(kind==='feeds'){
    openDialog(kind,'数据来源',`<div class="tip">只在主动采集时联网。公开数据进入正式库，每个来源每次最多 25 条，重复采集保留跟进记录。</div>
      <div class="stack">${Object.entries(data.feeds).map(([k,v])=>`<label class="choice"><input name="source" value="${k}" type="checkbox" ${cfg.sources.includes(k)?'checked':''}><span><b>${v}</b><small>${sourceHints[k]}</small></span></label>`).join('')}</div>
      <label class="field">社区搜索词（会发送给所选社区）<input type="text" name="query" required maxlength="80" value="${esc(cfg.query)}"></label>
      <div><h3>最近采集</h3>${history||'<p class="hint">本机还没有采集记录</p>'}</div>`,'保存来源');
  }else{
    openDialog(kind,'评分规则',`<div class="tip">综合分为五项相加，每日按发布时间更新。高分表示值得优先核实，不能预测成交概率。</div>
      <div class="stack">${data.rules.map(([title,n,hint])=>`<div><b>${title} · ${n} 分</b><p class="hint">${hint}</p></div>`).join('')}</div>
      <label class="field">关注词（最多 30 个，用逗号分隔）<textarea name="keywords">${esc(cfg.keywords.join('，'))}</textarea></label>
      <p class="hint">关注词用于本地评分，两个数据库均生效。竞争程度由文本线索单独推测，不影响分数，支持在详情中手动校正。</p>`,'保存并重新评分');
  }
}

function inputDialog(){
  openDialog('import','导入线索',`<div class="tip">导入正式库。重复链接会跳过，没有链接时按标题去重。校验失败时整批取消。</div>
    <label class="field">上传 UTF-8 文件，最多 5 MB<input type="file" name="file" accept=".csv,.json"></label>
    <div class="hint">CSV 第一行需要表头，JSON 使用对象数组。至少包含「标题」或 title 字段。<a href="/template.csv" download>下载 CSV 模板</a></div>
    <div class="line stack"><h3>或手动添加一条</h3>
    <label class="field">标题<input name="title" type="text" maxlength="300" placeholder="简述一项需求"></label>
    <label class="field">描述<textarea name="description" maxlength="4000" placeholder="填写痛点、预算、使用频率"></textarea></label>
    <div class="grid"><label class="field">来源<input name="source" maxlength="80" placeholder="客户访谈"></label><label class="field">分类<select name="category">${options(data.categories,'','自动识别')}</select></label></div>
    <label class="field">预算（人民币元）<input name="budget" type="number" min="0" step="0.01" max="999999999999" placeholder="选填，留空从文本识别"></label>
    <label class="field">来源链接<input name="url" type="url" maxlength="2048" placeholder="https://"></label></div>`,'导入正式库');
}
function exportDialog(){
  const makeLink=(fmt)=>`<a class="btn" href="/api/export?${esc(new URLSearchParams({...params,format:fmt}))}" download>${icon('download')}下载 ${fmt.toUpperCase()}</a>`;
  openDialog('export','导出机会',`<div>导出${data.demo?'演示':'正式'}库当前筛选范围内的全部 ${data.matches} 条记录，包含备注与金额。</div>
    <div class="grid">${makeLink('csv')}${makeLink('json')}</div>
    ${button('brief','生成中文商机日报','daily')}
    <p class="hint">CSV 适合表格查看，JSON 可保存完整文本。请妥善保管本地文件。</p>`);
}
function library(){
  openDialog('library','切换数据库',`<div class="tip">演示库使用虚构样例。采集和导入只写入正式库，两个库的跟进和收益分别计算。</div>
    <div class="grid">${button('real','正式库','source',!data.demo?'primary':'')}${button('demo','演示库','layers',data.demo?'primary':'')}</div>`);
}
async function refresh(){
  refreshing=true;
  render();
  try{
    const result=await api('refresh',{});
    const runs=result.runs;
    const added=runs.reduce((total,r)=>total+r.added,0);
    if(added){reset();params.demo='0';}
    await load();
    if(modal.open){toast('采集已结束，请在数据来源中查看记录');return;}
    openDialog('done','采集结果',`<h3>正式库新增 ${added} 条机会</h3>
    ${runs.map(r=>`<div><b>${esc(r.source)}</b>　${r.error?`<span class="danger">采集失败</span><p class="hint">${esc(r.error)}</p>`:`新增 ${r.added} · 重复 ${r.duplicate}`}</div>`).join('')}
    <p class="hint">网络错误或来源限流时可稍后再试，已有记录会保留。</p>
    <div class="flex">${button('feeds','数据来源','source')}${button('real','查看正式库','arrow','primary')}</div>`);
  }finally{refreshing=false;render();}
}
async function runAction(event){
  const target=event.target.closest('button,article');
  if(!target||(target.type==="submit"&&target.form))return;
  const info=target.dataset;
  const row=target.closest('article');
  const item=row&&data.rows.find(x=>x.id===Number(row.dataset.id));
  if(info.action&&extraActions[info.action])return extraActions[info.action](info,item,target);
  if(info.view||info.stage){
    if(modal.open)modal.close();
    reset(info.view||'all');
    if(info.stage)params.stage=info.stage;
    window.scrollTo(0,0);
  }else if('category' in info){
    params.category=info.category;params.page=1;
  }else{
    switch(info.action||'detail'){
      case 'close':return modal.close();
      case 'detail':return detail(item);
      case 'star':
        target.disabled=true;
        await api('track',{id:item.id,favorite:!item.favorite});
        break;
      case 'library':return library();
      case 'real':case 'demo':
        modal.close();reset();params.demo=info.action==='demo'?'1':'0';break;
      case 'rules':case 'feeds':return preferences(info.action);
      case 'import':return inputDialog();
      case 'export':return exportDialog();
      case 'refresh':return refresh();
      case 'filter':
        $('#filters').hidden=!$('#filters').hidden;render();return;
      case 'prev':params.page--;break;
      case 'next':params.page++;break;
      case 'clear':{
        const rule=params.watch;
        reset(params.view);
        if(rule)params.watch=rule;
        break;
      }
      case 'all':reset();break;
      default:return;
    }
  }
  await load();
  if(['prev','next'].includes(info.action))$('#list').scrollIntoView();
}
async function submit(form){
  const values=new FormData(form);
  const fields=Object.fromEntries(values);
  const kind=form.dataset.kind;
  let message='设置已保存';
  if(kind==='watch'){
    await saveWatch(values);message='订阅已保存';
  }else if(kind==='remove-watch'){
    await api('subscription',{demo:params.demo,id:fields.id,action:'remove'});
    reset('watch');message='已删除订阅，线索已保留';
  }else if(kind==='archive'||kind==='purge'){
    await api('trash',{...fields,action:kind});
    message=kind==='archive'?'已移入回收站，可从数据管理恢复':'已永久删除';
  }else if(kind==='track'){
    if(fields.edit==='1')fields.published=new Date(fields.published).toISOString();
    await api('track',{...fields,favorite:values.has('favorite')});
    message='已保存跟进记录';
  }else if(kind==='import'){
    let content,format;
    if(fields.file.name){
      if(fields.file.size>5000000)throw Error('文件不能大于 5 MB');
      format=fields.file.name.split('.').pop().toLowerCase();
      content=new TextDecoder('utf-8',{fatal:true}).decode(await fields.file.arrayBuffer());
    }else{
      if(!fields.title.trim())throw Error('请选择文件或填写标题');
      delete fields.file;
      content=JSON.stringify([fields]);format='json';
    }
    const r=await api('import',{content,format});
    message=`正式库新增 ${r.added} 条，跳过重复 ${r.duplicate} 条`;
    reset();params.demo='0';
  }else if(kind==='rules'){
    const keywords=fields.keywords.split(/[,，、\n]/).map(w=>w.trim()).filter(Boolean);
    await api('settings',{...data.cfg,keywords});
  }else if(kind==='feeds'){
    await api('settings',{...data.cfg,sources:values.getAll('source'),query:fields.query});
  }else{return;}
  modal.close();toast(message);await load();
}
document.addEventListener('submit',e=>{
  e.preventDefault();
  const form=e.target,save=form.querySelector('[type=submit]');
  if(!save)return;
  save.disabled=true;
  submit(form).catch(err=>{
    if(modal.open)form.querySelector('.error').textContent=err.message;
    else toast(err.message);
  }).finally(()=>save.disabled=false);
});
document.addEventListener('click',e=>{
  if(e.target===modal){
    const rect=modal.getBoundingClientRect();
    if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)modal.close();
    return;
  }
  runAction(e).catch(err=>toast(err.message));
});
$('#sort').addEventListener('change',e=>{params.sort=e.target.value;params.page=1;load().catch(err=>toast(err.message));});
$('#filters').addEventListener('change',e=>{params[e.target.dataset.key]=e.target.value;params.page=1;load().catch(err=>toast(err.message));});
$('#searchIcon').innerHTML=icon('search',17);
$('#search').addEventListener('input',e=>{
  params.q=e.target.value.trim();params.page=1;
  clearTimeout(searchDelay);
  searchDelay=setTimeout(()=>load().catch(err=>toast(err.message)),220);
});
load().catch(err=>$('#results').textContent='读取失败，请检查本机服务。'+err.message);
setInterval(()=>{if(!document.hidden&&!modal.open&&!refreshing)load().catch(()=>{});},120000);

