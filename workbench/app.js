const text = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;',
})[char]);
const names = { collect:'Collect news', layout:'Xiumi layout', review:'Review results' };
const jobStates = {
  queued:'Queued', running:'Running', completed:'Completed', paused:'Manually paused',
  interrupted:'Interrupted', quota_paused:'Quota paused', needs_review:'Needs review', needs_user:'Action required',
  starting:'Preparing', syncing:'Reading back',
};
const desktopApps = { wechatappex:'WeChat article window', wechat:'WeChat', weixin:'WeChat', chrome:'Chrome' };
const dt = new Intl.DateTimeFormat('en-GB', {
  timeZone:'Asia/Shanghai', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit',
});
const $ = selector => document.querySelector(selector);
const renderTime = value => Number.isFinite(value) ? dt.format(value) : 'Not read yet';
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
  if (!res.ok) throw new Error(payload.error || 'Workbench request failed');
  return payload;
}

function quotaCard(label, value) {
  const remaining = Number.isFinite(value?.remaining) ? Math.round(value.remaining*10)/10 : null;
  return `<section class="quota-item"><div class="quota-head"><h2>${label}</h2><strong>${remaining === null ? '—' : `<small>Remaining</small>${remaining}%`}</strong></div><div class="progress-track" role="meter" aria-label="${label}" aria-valuenow="${remaining ?? 0}" aria-valuemin="0" aria-valuemax="100"><span style="width:${remaining ?? 0}%"></span></div><div class="quota-note">Resets · ${renderTime(value?.resetsAt)}</div></section>`;
}
function quotas() {
  const config = state.settings;
  const recheck = config.autoResume ? `Resume after recovery; recheck every ${config.checkMinutes} minutes` : 'Resume manually after quota recovery';
  const schedule = config.scheduleMode === 'off' ? '' :
    `${config.scheduleMode === 'daily' ? 'Daily' : config.scheduleDate} ${config.scheduleTime} · ${names[config.scheduleTask]}`;
  return quotaCard('Codex five-hour quota',state.windows?.fiveHour) + quotaCard('Codex weekly quota',state.windows?.weekly) +
    `<section class="quota-item quota-policy"><h2>Execution policy</h2><div class="scope-label">Five-hour <= ${config.fiveHourFloor}% · Weekly <= ${config.weeklyFloor}% Pause</div><div class="quota-note">${text(state.quotaError || recheck)}${schedule ? ' · ' + text(schedule) : ''}</div></section>`;
}
function setup(type) {
  const latestDraft = Math.max(1, Number(state.nextIssue) - 1);
  const defaults = state.presets[type] || (type === 'collect' ? state.collectDefaults :
    { fromIssue:type==='review' ? latestDraft : state.nextIssue,count:1 });
  const batches = state.jobs.filter(j => j.type==='collect' && j.result?.written?.length >= 5).slice(-12).reverse();
  const source = preferredCollection ? batches.find(j=>j.id===preferredCollection) : null;
  const collection = type !== 'layout' ? '' : field('Article batch',`<select name="sourceJobId"><option value="">All selected, unassigned articles</option>
    ${batches.map(j=>`<option value="${j.id}" ${j.id===source?.id?'selected':''}>${text(renderTime(j.createdAt))} · ${j.result.written.length} articles</option>`).join('')}</select>`);
  const fields = type === 'collect' ?
    field('Published on or after',`<input name="fromDate" type="date" min="${text(state.collectDefaults.fromDate)}" value="${text(defaults.fromDate)}" required>`) + field('Target new articles',control('count',defaults.count,1,100)) :
    field('Starting issue',control('fromIssue',type==='layout' ? Math.max(defaults.fromIssue,state.nextIssue) : defaults.fromIssue,1,999)) +
    field('Issue count',control('count',source ? Math.floor(source.result.written.length / 5) : defaults.count,1,type==='review'?50:10)) + collection;
  const button = {collect:'Start collection',layout:'Start layout',review:'Start review'}[type];
  const note = { collect:'Search WeChat articles by keyword in the global search box', layout:'Five articles per issue; save Xiumi drafts', review:'' }[type];
  return `<form id="task-setup" class="card process"><h2><i class="headline-mark"></i>${names[type]} settings</h2><div class="fields">${fields}</div><div class="action-row"><button class="btn primary" type="submit">${button}</button><span class="sub-note">${note}</span></div></form>`;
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
  collect:['Article title','Publisher','Publication date','Feishu status','View'],
  layout:['Issue','Draft title','Body images','Draft and Feishu','View'],
  review:['Position','Check','Result','Status','Action'],
};
function results(type, job) {
  const list = type==='collect' ? job ? job.result?.written : state.news?.rows : type==='layout' ? job?.result?.drafts : job?.result?.findings;
  if (!Array.isArray(list) || !list.length) return `<tr><td colspan="5" class="empty">${text((type==='collect' && !job && state.newsError) || 'No results returned yet')}</td></tr>`;
  return list.map((row,index) => {
    const columns = type==='collect' ? [row.title,row.source,row.date,job ? 'Automatically selected; readback confirmed' : row.status] :
      type==='layout' ? [`Issue ${row.issue}`,row.title,`${row.articles.filter(item=>item.imageVerified).length} / 5`,
        row.issueVerified?'Assigned and read back':row.verified?'Draft verified; Feishu assignment pending':'Draft needs review'] :
      [`Issue ${row.issue}${row.article ? ' / Article '+row.article : ''}`,row.check,row.detail,row.state];
    let actions = safeLink(row.url,type==='collect'?'Original':type==='layout'?'Xiumi draft':'View');
    if (type==='collect' && state.news?.tableLink && /^rec[A-Za-z0-9]+$/.test(row.recordId)) {
      const recordLink = new URL(state.news.tableLink);
      recordLink.searchParams.set('record',row.recordId);
      actions += safeLink(recordLink,'Feishu');
    }
    if (type==='review' && row.state==='needs_repair' && !/Feishu|issue assignment/i.test(row.check)) {
      actions += `<button type="button" class="text-btn" data-repair="${index}" data-id="${job.id}">Repair and recheck</button>`;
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
    $('#view').innerHTML = `<header class="topbar"><b>Workbench / ${names[type]}</b><div class="top-actions"><span id="destination"></span><button type="button" class="btn" data-refresh>Refresh quotas</button><button type="button" class="btn quota-settings" data-settings>Quota and schedule</button></div></header><div class="quota-strip"></div><div class="page-head"><h1>${names[type]}</h1></div><div class="work-grid">${setup(type)}<section class="card run" id="current"></section></div><p id="workbench-status" class="data-note" role="status"></p><section id="pending-approval"></section><section class="card"><div class="results-head"><h2 id="table-title">Results</h2><div id="history"></div></div><div class="table-scroll"><table><thead><tr>${headings[type].map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody id="results"></tbody></table></div></section>`;
  }
  $('.quota-strip').innerHTML = quotas();
  $('#destination').innerHTML = type==='layout' ? '<a class="text-btn" href="https://xiumi.us/#/studio/papers" target="_blank" rel="noopener">My Xiumi ↗</a>' : safeLink(state.news?.tableLink,'Feishu daily news');
  $('#workbench-status').textContent = statusMessage;
  const choices = state.jobs.filter(j=>j.type===type).slice(-60).reverse();
  const selection = selectedJobs[type];
  const job = selection==='pool' ? null : choices.find(j=>j.id===selection) ?? choices[0];
  const status = job ? jobStates[job.status] : 'Not started';
  const action = ['queued','starting','running','quota_paused'].includes(job?.status) ? 'pause' :
    ['paused','interrupted','needs_user','needs_review'].includes(job?.status) ? 'resume' : '';
  const written = job?.result?.written?.length ?? 0;
  const blocker = job?.status === 'needs_user' ? job.result?.blocker : null;
  const app = blocker?.type === 'app_permission' ? desktopApps[blocker.app] : null;
  $('#current').innerHTML = `<div class="run-head"><h2>${selection && selection!=='pool'?'Current task':'Latest task'}</h2><span class="state">${text(status)}</span></div><p class="run-caption">${text(job?.message || 'Use the setup panel to start')}</p>
    ${app ? `<p class="run-caption">Open ${app} and keep it visible. In ChatGPT desktop, use computer control to read that window, handle the actual permission prompt, then continue this task.</p>` : ''}
    ${type==='collect' && job ? `<div class="run-main"><strong>${written} / ${job.params.count}</strong><span> records read back</span></div>` : ''}
    <div class="action-row">${action ? `<button class="btn" data-job-action="${action}" data-id="${job.id}">${action==='pause'?'Pause':app?'Permission granted; continue':'Continue task'}</button>` : ''}
    ${type==='collect' && written >= 5 && written % 5 === 0 ? `<button class="btn" data-use-collection="${job.id}">Lay out this batch</button>` : ''}</div>`;
  $('#table-title').textContent = type==='collect' && !job ? 'Daily news: Feishu readback' : 'Results';
  const history = $('#history');
  if (!history.contains(document.activeElement)) {
    history.innerHTML = choices.length ? `<select aria-label="View task history" id="job-history">${type==='collect'?'<option value="pool">Feishu news pool</option>':''}${choices.map(j=>`<option value="${j.id}">${text(renderTime(j.createdAt))} · ${text(jobStates[j.status])}</option>`).join('')}</select>` : '';
    if ($('#job-history')) $('#job-history').value = job?.id ?? 'pool';
  }
  const a = state.approval;
  $('#pending-approval').innerHTML = a ? `<div class="card process"><h2>Codex requests confirmation</h2><p>${text(a.reason)}</p>${a.command?`<pre>${text(a.command)}</pre>`:''}<div class="action-row"><button class="btn primary" data-approval="accept" data-id="${a.jobId}">Approve this action</button><button class="btn" data-approval="decline" data-id="${a.jobId}">Decline</button></div></div>` : '';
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
dialog.querySelector('.settings-head p').textContent = 'Applies across the workbench';
dialog.querySelector('.settings-footer p').textContent = 'Settings are stored locally';
window.addEventListener('hashchange',render);
const refresh = () => update().catch(() => {
  if (!state) $('#view').textContent = 'The local workbench is disconnected. Check the launcher.';
});
void refresh();
setInterval(refresh,3000);
