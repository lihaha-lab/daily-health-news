const text = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;',
})[char]);
const names = { collect:'新闻摘取', layout:'秀米排版', review:'检查核对' };
const jobStates = {
  queued:'等待运行', running:'运行中', completed:'已完成', paused:'手动暂停',
  interrupted:'已中断', quota_paused:'额度暂停', needs_review:'待核对', needs_user:'需要操作',
  starting:'正在准备', syncing:'正在回读',
};
const desktopApps = { wechatappex:'微信文章窗口', wechat:'微信', weixin:'微信', chrome:'Chrome' };
const dt = new Intl.DateTimeFormat('zh-CN', {
  timeZone:'Asia/Shanghai', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit',
});
const $ = selector => document.querySelector(selector);
const renderTime = value => Number.isFinite(value) ? dt.format(value) : '暂未读取';
const field = (label, element) => `<label class="field">${label}${element}</label>`;
const control = (name, value, min, max) => `<input type="number" name="${name}" value="${value}" min="${min}" max="${max}" required>`;
const bindSettings = {shortFloor:'fiveHourFloor', weekFloor:'weeklyFloor', checkInterval:'checkMinutes',
  scheduleMode:'scheduleMode', scheduleTask:'scheduleTask', scheduleDate:'scheduleDate', scheduleTime:'scheduleTime', autoResume:'autoResume'};
let state;
let statusMessage = '';
let actionInFlight = false;
let pageName = '';
const selectedJobs = {};
let preferredCollection = '';

function selectPage() {
  const key = location.hash.slice(1);
  return Object.hasOwn(names,key) ? key : 'collect';
}

async function api(url, value) {
  const res = await fetch(url, value === undefined ? { cache:'no-store' } : {
    method:'POST', headers:{ 'Content-Type':'application/json', 'X-Workbench-Token':state.csrf },
    body:JSON.stringify(value),
  });
  const payload = await res.json();
  if (!res.ok) throw new Error(payload.error || '工作台请求失败');
  return payload;
}

function quotaCard(label, value) {
  const remaining = Number.isFinite(value?.remaining) ? Math.round(value.remaining*10)/10 : null;
  return `<section class="quota-item"><div class="quota-head"><h2>${label}</h2><strong>${remaining === null ? '—' : `<small>剩余</small>${remaining}%`}</strong></div><div class="progress-track" role="meter" aria-label="${label}" aria-valuenow="${remaining ?? 0}" aria-valuemin="0" aria-valuemax="100"><span style="width:${remaining ?? 0}%"></span></div><div class="quota-note">重置 · ${renderTime(value?.resetsAt)}</div></section>`;
}
function quotas() {
  const config = state.settings;
  const recheck = config.autoResume ? `额度恢复续跑 · 每 ${config.checkMinutes} 分钟查额` : '额度恢复后手动继续';
  const schedule = config.scheduleMode === 'off' ? '' :
    `${config.scheduleMode === 'daily' ? '每天' : config.scheduleDate} ${config.scheduleTime} · ${names[config.scheduleTask]}`;
  return quotaCard('Codex 五小时额度',state.windows?.fiveHour) + quotaCard('Codex 每周额度',state.windows?.weekly) +
    `<section class="quota-item quota-policy"><h2>运行规则</h2><div class="scope-label">五小时 ≤ ${config.fiveHourFloor}% · 每周 ≤ ${config.weeklyFloor}% 暂停</div><div class="quota-note">${text(state.quotaError || recheck)}${schedule ? ' · ' + text(schedule) : ''}</div></section>`;
}
function setup(type) {
  const latestDraft = Math.max(1, Number(state.nextIssue) - 1);
  const defaults = state.presets[type] || (type === 'collect' ? state.collectDefaults :
    { fromIssue:type==='review' ? latestDraft : state.nextIssue,count:1 });
  const batches = state.jobs.filter(j => j.type==='collect' && j.result?.written?.length >= 5).slice(-12).reverse();
  const source = preferredCollection ? batches.find(j=>j.id===preferredCollection) : null;
  const collection = type !== 'layout' ? '' : field('素材批次',`<select name="sourceJobId"><option value="">所有已选未排期</option>
    ${batches.map(j=>`<option value="${j.id}" ${j.id===source?.id?'selected':''}>${text(renderTime(j.createdAt))} · ${j.result.written.length} 条</option>`).join('')}</select>`);
  const fields = type === 'collect' ?
    field('发布日期从',`<input name="fromDate" type="date" min="${text(state.collectDefaults.fromDate)}" value="${text(defaults.fromDate)}" required>`) + field('目标新增',control('count',defaults.count,1,100)) :
    field('起始期号',control('fromIssue',type==='layout' ? Math.max(defaults.fromIssue,state.nextIssue) : defaults.fromIssue,1,999)) +
    field('处理期数',control('count',source ? Math.floor(source.result.written.length / 5) : defaults.count,1,type==='review'?50:10)) + collection;
  const button = {collect:'开始采集',layout:'开始排版',review:'开始检查'}[type];
  const note = { collect:'在微信搜索框按关键词搜公众号文章', layout:'每期五条，保存秀米草稿', review:'' }[type];
  return `<form id="task-setup" class="card process"><h2><i class="headline-mark"></i>${names[type]}设置</h2><div class="fields">${fields}</div><div class="action-row"><button class="btn primary" type="submit">${button}</button><span class="sub-note">${note}</span></div></form>`;
}
const safeLink = (value, caption) => {
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' && ['xiumi.us','mp.weixin.qq.com','my.feishu.cn'].includes(url.hostname) && !url.username && !url.password) {
      return `<a class="text-btn" target="_blank" rel="noopener" href="${text(url.href)}">${text(caption)} ↗</a>`;
    }
  } catch {}
  return '';
};
const headings = {
  collect:['新闻标题','公众号','发布日期','飞书状态','查看'],
  layout:['期号','图文标题','正文配图','草稿与飞书','查看'],
  review:['位置','检查项','检查结果','状态','处理'],
};
function results(type, job) {
  const list = type==='collect' ? job ? job.result?.written : state.news?.rows : type==='layout' ? job?.result?.drafts : job?.result?.findings;
  if (!Array.isArray(list) || !list.length) return `<tr><td colspan="5" class="empty">${text((type==='collect' && !job && state.newsError) || '暂无已回传结果')}</td></tr>`;
  return list.map((row,index) => {
    const columns = type==='collect' ? [row.title,row.source,row.date,job ? '自动选入 · 已回读' : row.status] :
      type==='layout' ? [`第 ${row.issue} 期`,row.title,`${row.articles.filter(item=>item.imageVerified).length} / 5`,
        row.issueVerified?'已回填并回读':row.verified?'草稿已核对 · 飞书待回填':'草稿待核对'] :
      [`第 ${row.issue} 期${row.article ? ' · 第 '+row.article+' 条' : ''}`,row.check,row.detail,row.state];
    let actions = safeLink(row.url,type==='collect'?'原文':type==='layout'?'秀米草稿':'查看');
    if (type==='collect' && state.news?.tableLink && /^rec[A-Za-z0-9]+$/.test(row.recordId)) {
      const recordLink = new URL(state.news.tableLink);
      recordLink.searchParams.set('record',row.recordId);
      actions += safeLink(recordLink,'飞书');
    }
    if (type==='review' && row.state==='待修正' && !/飞书|展示期号/.test(row.check)) {
      actions += `<button type="button" class="text-btn" data-repair="${index}" data-id="${job.id}">修正并复检</button>`;
    }
    return `<tr>${columns.map((value,i)=>`<td${i===0 && type==='collect'?' class="title-cell"':''}>${text(value)}</td>`).join('')}<td><div class="links">${actions}</div></td></tr>`;
  }).join('');
}
function render() {
  if (!state) return;
  const type = selectPage();
  document.querySelectorAll('nav a').forEach(a => {
    if (a.dataset.page === type) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  });
  if (pageName !== type) {
    pageName = type;
    $('#view').innerHTML = `<header class="topbar"><b>工作台 / ${names[type]}</b><div class="top-actions"><span id="destination"></span><button type="button" class="btn" data-refresh>刷新额度</button><button type="button" class="btn quota-settings" data-settings>额度与定时</button></div></header><div class="quota-strip"></div><div class="page-head"><h1>${names[type]}</h1></div><div class="work-grid">${setup(type)}<section class="card run" id="current"></section></div><p id="workbench-status" class="data-note" role="status"></p><section id="pending-approval"></section><section class="card"><div class="results-head"><h2 id="table-title">执行结果</h2><div id="history"></div></div><div class="table-scroll"><table><thead><tr>${headings[type].map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody id="results"></tbody></table></div></section>`;
  }
  $('.quota-strip').innerHTML = quotas();
  $('#destination').innerHTML = type==='layout' ? '<a class="text-btn" href="https://xiumi.us/#/studio/papers" target="_blank" rel="noopener">我的秀米 ↗</a>' : safeLink(state.news?.tableLink,'飞书 · 每日新闻');
  $('#workbench-status').textContent = statusMessage;
  const choices = state.jobs.filter(j=>j.type===type).slice(-60).reverse();
  const selection = selectedJobs[type];
  const job = selection==='pool' ? null : choices.find(j=>j.id===selection) ?? choices[0];
  const status = job ? jobStates[job.status] : '未运行';
  const action = ['queued','starting','running','quota_paused'].includes(job?.status) ? 'pause' :
    ['paused','interrupted','needs_user','needs_review'].includes(job?.status) ? 'resume' : '';
  const written = job?.result?.written?.length ?? 0;
  const blocker = job?.status === 'needs_user' ? job.result?.blocker : null;
  const app = blocker?.type === 'app_permission' ? desktopApps[blocker.app] : null;
  $('#current').innerHTML = `<div class="run-head"><h2>${selection && selection!=='pool'?'当前任务':'最近任务'}</h2><span class="state">${text(status)}</span></div><p class="run-caption">${text(job?.message || '点击左侧按钮开始')}</p>
    ${app ? `<p class="run-caption">请打开${app}并保持可见。回到 ChatGPT 桌面端，使用电脑操控读取该窗口，在弹出的授权提示中选择「始终允许」，然后继续本次任务。</p>` : ''}
    ${type==='collect' && job ? `<div class="run-main"><strong>${written} / ${job.params.count}</strong><span>条已回读</span></div>` : ''}
    <div class="action-row">${action ? `<button class="btn" data-job-action="${action}" data-id="${job.id}">${action==='pause'?'暂停':app?'已授权，继续':'继续任务'}</button>` : ''}
    ${type==='collect' && written >= 5 && written % 5 === 0 ? `<button class="btn" data-use-collection="${job.id}">排版这一批</button>` : ''}</div>`;
  $('#table-title').textContent = type==='collect' && !job ? '每日新闻 · 飞书回读' : '执行结果';
  const history = $('#history');
  if (!history.contains(document.activeElement)) {
    history.innerHTML = choices.length ? `<select aria-label="查看任务记录" id="job-history">${type==='collect'?'<option value="pool">飞书新闻池</option>':''}${choices.map(j=>`<option value="${j.id}">${text(renderTime(j.createdAt))} · ${text(jobStates[j.status])}</option>`).join('')}</select>` : '';
    if ($('#job-history')) $('#job-history').value = job?.id ?? 'pool';
  }
  const a = state.approval;
  $('#pending-approval').innerHTML = a ? `<div class="card process"><h2>Codex 请求你的确认</h2><p>${text(a.reason)}</p>${a.command?`<pre>${text(a.command)}</pre>`:''}<div class="action-row"><button class="btn primary" data-approval="accept" data-id="${a.jobId}">同意本次操作</button><button class="btn" data-approval="decline" data-id="${a.jobId}">拒绝</button></div></div>` : '';
  $('#results').innerHTML = results(type,job);
}

async function update() {
  state = await api('/api/state');
  render();
}
async function perform(url, value) {
  if (actionInFlight) return false;
  actionInFlight = true;
  try {
    await api(url,value);
    statusMessage = '';
    await update();
    return true;
  } catch (error) {
    statusMessage = error.message;
    render();
    return false;
  } finally { actionInFlight = false; }
}
const dialog = $('#quota-settings');
const form = $('#quota-form');
const inputs = form.elements;
function syncControls() {
  const mode = inputs.scheduleMode.value;
  $('#resume-fields').hidden = !inputs.autoResume.checked;
  $('#schedule-task').hidden = mode === 'off';
  $('#schedule-time-fields').hidden = mode === 'off';
  $('#schedule-date').hidden = mode !== 'once';
  inputs.scheduleDate.required = mode === 'once';
  inputs.scheduleTime.required = mode !== 'off';
}
form.addEventListener('change', syncControls);
form.addEventListener('submit', async event => {
  event.preventDefault();
  const settings = Object.fromEntries(Object.entries(bindSettings).map(([id,key]) => [key,
    inputs[id].type==='checkbox' ? inputs[id].checked :
    ['shortFloor','weekFloor','checkInterval'].includes(id) ? Number(inputs[id].value) : inputs[id].value,
  ]));
  if (await perform('/api/settings',settings)) dialog.close();
  else form.querySelector('.settings-footer p').textContent = statusMessage;
});
document.addEventListener('submit', event => {
  if (event.target.id !== 'task-setup') return;
  event.preventDefault();
  const params = Object.fromEntries(new FormData(event.target));
  const sourceJobId = params.sourceJobId || null;
  delete params.sourceJobId;
  params.count = Number(params.count);
  if (params.fromIssue !== undefined) params.fromIssue = Number(params.fromIssue);
  delete selectedJobs[selectPage()];
  void perform('/api/jobs',{type:selectPage(),params,sourceJobId});
});
document.addEventListener('change',event=>{
  if (event.target.id==='job-history') {
    selectedJobs[selectPage()] = event.target.value;
    render();
  }
});
document.addEventListener('click', event => {
  const target = event.target.closest('button');
  if (!target || !state) return;
  if (target.hasAttribute('data-refresh')) void perform('/api/quota',{});
  if (target.dataset.jobAction) void perform('/api/'+target.dataset.jobAction,{id:target.dataset.id});
  if (target.dataset.approval) void perform('/api/approval',{id:target.dataset.id,allow:target.dataset.approval==='accept'});
  if (target.dataset.repair !== undefined) {
    delete selectedJobs.review;
    void perform('/api/repair',{id:target.dataset.id,index:Number(target.dataset.repair)});
  }
  if (target.dataset.useCollection) {
    preferredCollection = target.dataset.useCollection;
    location.hash = 'layout';
  }
  if (target.hasAttribute('data-close-settings')) dialog.close();
  if (target.hasAttribute('data-settings')) {
    for (const [id,key] of Object.entries(bindSettings)) {
      if (inputs[id].type === 'checkbox') inputs[id].checked = state.settings[key];
      else inputs[id].value = state.settings[key];
    }
    syncControls();
    dialog.showModal();
  }
});
dialog.querySelector('.settings-head p').textContent = '全工作台生效';
dialog.querySelector('.settings-footer p').textContent = '设置保存在本机';
window.addEventListener('hashchange',render);
const refresh = () => update().catch(() => {
  if (!state) $('#view').textContent = '本机工作台暂未连接，请检查启动程序。';
});
void refresh();
setInterval(refresh,3000);
