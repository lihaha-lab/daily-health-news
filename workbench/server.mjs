import { createServer } from 'node:http';
import { randomUUID } from 'node:crypto';
import { access, mkdir, readdir, readFile, writeFile, rename } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Codex, readWindows } from './codex.mjs';
import { append, assignIssue, newsFromSnapshot, recoverReceipts, snapshot } from './feishu.mjs';
import { issueSelection, publicJob, recentDaily, report } from './results.mjs';
import { collectDefaults, expiredSchedule, gate, jobLabels, makePrompt, normalizeState, originalKey, scheduledSlot, validateJob, validateSettings } from './workflow.mjs';

const root = path.dirname(fileURLToPath(import.meta.url));
const local = await readJson(path.join(root, 'workbench.local.json'), {});
const host = '127.0.0.1';
const port = Number(process.env.WORKBENCH_PORT || 8765);
const origin = `http://${host}:${port}`;
const repo = path.resolve(root, process.env.WORKBENCH_NEWS_REPO || local.newsRepo || '..');
const data = path.resolve(root, process.env.WORKBENCH_DATA || local.data || 'data');
const stateFile = path.join(data, 'state.json');
const csrf = randomUUID();
const workspace = path.resolve(root, local.codexWorkspace || '..');
const productDirectory = path.join(root, 'xiumi-products');
const configuredCatalog = path.join(productDirectory, 'catalog.md');
const productCatalog = await access(configuredCatalog).then(() => configuredCatalog,
  () => path.join(productDirectory, 'catalog.example.md'));
await access(path.join(repo, 'scripts', 'health', 'feishu-session.ps1')).catch(() => {
  throw new Error('Cannot find the health-news repository. Check WORKBENCH_NEWS_REPO or newsRepo in workbench.local.json.');
});
await mkdir(data, { recursive: true });

async function readJson(at, fallback) {
  try { return JSON.parse((await readFile(at, 'utf8')).replace(/^\uFEFF/, '')); }
  catch (error) {
    if (error.code === 'ENOENT' && fallback !== undefined) return fallback;
    throw error;
  }
}

const state = normalizeState(await readJson(stateFile, {}));
const knownDraftsSeed = await readJson(path.join(data,'known-drafts.json'),[]);
for (const task of state.jobs) {
  if (['running','starting','syncing'].includes(task.status)) {
    task.status = 'interrupted';
    task.message = 'The previous executor stopped. Progress is preserved for manual resume.';
  }
  if (task.status === 'needs_user' && task.result && !task.result.blocker) {
    const raw = await readJson(path.join(data, task.id, 'result.json'), {}).catch(() => ({}));
    task.result.blocker = report(raw, task).blocker;
  }
}
let saveChain = Promise.resolve();
function save() {
  const payload = JSON.stringify(state, null, 2);
  saveChain = saveChain.catch(() => {}).then(async () => {
    const temp = stateFile + '.next';
    await writeFile(temp, payload, 'utf8');
    await rename(temp, stateFile);
  });
  return saveChain;
}

let bridge;
let active;
let windows;
let quotaError = '';
let polling;
let ticking = false;
let lastReadAttempt = 0;
let news;
let newsError = '';
let newsRequest;
const launchStatuses = new Set(['queued','running','starting','syncing','quota_paused','needs_user']);
const approvalMethods = new Set([
  'item/commandExecution/requestApproval', 'item/fileChange/requestApproval',
]);

function connection() {
  if (bridge) return bridge;
  const engine = new Codex({
    cwd: workspace,
    args: process.env.WORKBENCH_TRANSPORT === 'proxy' ? ['app-server', 'proxy'] : undefined,
  });
  const ready = engine.initialize();
  engine.on('notification', ({method, params}) => {
    if (method === 'account/rateLimits/updated') quotaChanged(engine, params);
    if (!active || active.engine !== engine || active.threadId !== params?.threadId) return;
    if (method === 'error') active.job.message = String(params?.error?.message || 'Codex is retrying the connection').slice(0, 500);
    if (method === 'item/completed' && params?.item?.type === 'agentMessage') {
      active.job.message = String(params.item.text ?? '').slice(0, 1200);
    }
    if (method === 'item/completed' && /mcpToolCall|commandExecution|fileChange/.test(params?.item?.type ?? '')) {
      active.lastActivity = Date.now();
    }
    if (method === 'turn/completed') active.finished(params.turn);
  });
  engine.on('server-request', event => {
    if (active?.engine === engine && approvalMethods.has(event.method) && !active.approval) {
      const p = event.params;
      active.approval = {
        id: event.id, method: event.method, jobId: active.job.id,
        reason: String(p?.reason || 'Codex requests additional permission').slice(0, 1000),
        command: typeof p?.command === 'string' ? p.command.slice(0, 1800) : null,
        cwd: typeof p?.cwd === 'string' ? p.cwd : null,
      };
      return;
    }
    engine.rejectRequest(event.id, 'The workbench did not accept this request. Save the checkpoint and report the required user action.');
  });
  engine.on('disconnect', () => {
    if (bridge?.engine === engine) bridge = null;
    if (active?.engine === engine) active.finished?.({ status: 'failed' });
  });
  ready.catch(() => { if (bridge?.engine === engine) bridge = null; engine.close(); });
  bridge = { engine, ready };
  return bridge;
}

function quotaChanged(engine, data) {
  if (bridge?.engine !== engine) return;
  const parsed = readWindows(data);
  if (parsed.fiveHour && parsed.weekly) {
    windows = parsed;
    quotaError = '';
  }
}

function refreshQuota() {
  if (polling) return polling;
  lastReadAttempt = Date.now();
  polling = (async () => {
    try {
      const { engine, ready } = connection();
      await ready;
      windows = readWindows(await engine.request('account/rateLimits/read', null));
      quotaError = '';
    } catch {
      windows = null;
      quotaError = 'Codex quota is temporarily unavailable';
    }
    return windows;
  })().finally(() => { polling = null; });
  return polling;
}

function queue(type, params, scheduled = false, sourceJobId = null, repairTarget = null) {
  const inQueue = state.jobs.find(j => j.type === type && launchStatuses.has(j.status) &&
    j.sourceJobId === sourceJobId && JSON.stringify(j.params) === JSON.stringify(params) &&
    JSON.stringify(j.repairTarget ?? null) === JSON.stringify(repairTarget));
  if (inQueue) return inQueue;
  const job = {
    id: randomUUID(), type, params, status: 'queued', createdAt: Date.now(),
    scheduled, sourceJobId, repairTarget, message: 'Waiting for a quota check', checkpoint: '',
  };
  state.jobs.push(job);
  if (!repairTarget) state.presets[type] = params;
  return job;
}

async function refreshNews() {
  if (newsRequest) return newsRequest;
  newsRequest = snapshot(repo, path.join(data,`news-${randomUUID()}.json`))
    .then(value => { news = newsFromSnapshot(value); newsError = ''; })
    .catch(error => { newsError = error.message; })
    .finally(() => { newsRequest = null; });
  return newsRequest;
}

async function collectReadback(job, dir, output) {
  const known = await recoverReceipts(dir, job, await readdir(dir));
  const found = new Map(known.map(row => [originalKey(row.url),row]));
  if (output.candidates?.length && found.size < job.params.count) {
    const check = await snapshot(repo, path.join(dir,`after-${randomUUID()}.json`));
    news = newsFromSnapshot(check);
    const baseline = await readJson(path.join(dir,'baseline.json'), []);
    const oldKeys = new Set(baseline);
    const rows = new Map(recentDaily(check,Infinity).filter(row =>
      row.url && row.status === '\u81ea\u52a8\u9009\u5165').map(row => [originalKey(row.url),row]));
    for (const article of output.candidates) {
      const key = originalKey(article.url);
      const row = rows.get(key);
      if (row && row.title === article.title && row.date === article.date && row.source === article.source && !oldKeys.has(key)) {
        found.set(key,{ ...article,recordId:row.recordId,status:row.status,verified:true });
      }
    }
  }
  return [...found.values()].slice(0,job.params.count);
}

async function syncCollection(task, output, force = false) {
  if (task.sync) await task.sync;
  const job = task.job;
  const key = JSON.stringify(output.candidates);
  if (!output.candidates.length || (!force && key === task.lastSync)) return;
  const run = (async () => {
    job.result ??= { written:[] };
    job.result.written = await recoverReceipts(task.dir, job, await readdir(task.dir));
    try {
      const written = await append(repo, task.dir, job, output.candidates);
      job.result.written.push(...written);
    } catch (error) {
      const recovered = await collectReadback(job,task.dir,output).catch(() => job.result.written);
      job.result.written = recovered;
      throw error;
    } finally {
      await save();
    }
    task.lastSync = key;
  })();
  task.sync = run;
  try { await run; } finally { if (task.sync === run) task.sync = null; }
}

async function syncLayout(task, output) {
  const assigned = new Set((task.job.result?.drafts ?? []).filter(draft => draft.issueVerified).map(draft => draft.issue));
  for (const draft of output.drafts) {
    if (!draft.verified) continue;
    if (!assigned.has(draft.issue)) {
      const group = task.prepared.selection.find(g => g.issue === draft.issue);
      const receipt = await assignIssue(repo, task.dir, group).catch(error => {
        output.findings.push({ issue:draft.issue, article:0, check:'Feishu issue assignment', detail:error.message, state:'needs_repair', url:draft.url });
        return null;
      });
      if (receipt?.verified) assigned.add(draft.issue);
    }
    draft.issueVerified = assigned.has(draft.issue);
  }
}

async function runJob(task) {
  const job = task.job;
  const dir = task.dir;
  let finished;
  const completion = new Promise(resolve => { finished = resolve; });
  try {
    const { engine, ready } = connection();
    await ready;
    task.engine = engine;
    task.finished = finished;
    await mkdir(dir, { recursive:true });
    const before = path.join(dir,`feishu-before-${randomUUID()}.json`);
    const fresh = await snapshot(repo, before);
    news = newsFromSnapshot(fresh);
    newsError = '';
    const baseline = path.join(dir,'baseline.json');
    await writeFile(baseline, JSON.stringify(recentDaily(fresh,Infinity).map(row => originalKey(row.url)).filter(Boolean)),
      { encoding:'utf8', flag:'wx' }).catch(error => { if (error.code !== 'EEXIST') throw error; });
    if (job.type === 'collect') {
      job.result ??= { written:[] };
      const previous = report(await readJson(task.resultFile,{}), job);
      await syncCollection(task,previous);
      job.result.written = await collectReadback(job,dir,previous);
      if (job.result.written.length >= job.params.count) {
        job.status = 'completed';
        job.message = `Feishu readback confirmed ${job.result.written.length} records`;
        return;
      }
    }
    const input = path.join(dir,'selected-articles.json');
    if (job.type === 'layout') {
      const collect = job.sourceJobId ? state.jobs.find(j => j.id === job.sourceJobId) : null;
      const prior = await readJson(input,[]);
      task.prepared.selection = issueSelection(fresh, job, collect?.result?.written, prior);
      if (!prior.length) await writeFile(input, JSON.stringify(task.prepared.selection,null,2),{encoding:'utf8',flag:'wx'});
    }
    if (task.pauseAs) { job.status = task.pauseAs; return; }
    const { thread } = await engine.request('thread/start', {
      cwd: workspace, approvalPolicy:'on-request', sandbox:'workspace-write',
    });
    task.threadId = thread.id;
    job.status = 'running';
    job.message = `${jobLabels[job.type]} delegated to Codex`;
    job.startedAt ??= Date.now();
    task.lastActivity = Date.now();
    await save();
    const knownDrafts = path.join(dir,'known-drafts.json');
    const drafts = new Map(knownDraftsSeed.map(d => [d.issue,d]));
    for (const prior of state.jobs.flatMap(j => j.result?.drafts ?? [])) if (prior.url) drafts.set(prior.issue,prior);
    await writeFile(knownDrafts, JSON.stringify([...drafts.values()],null,2));
    const { turn } = await engine.request('turn/start', {
      threadId: thread.id, input: [{ type: 'text', text_elements: [], text: makePrompt(job, {
        repo, result:task.resultFile, snapshot:before, existingDrafts:knownDrafts,
        layoutSelection:input, productCatalog, written:job.result?.written ?? [],
      }, job.checkpoint) }],
    });
    task.turnId = turn.id;
    if (task.pauseAs) await engine.request('turn/interrupt',{threadId:task.threadId,turnId:task.turnId});
    const end = await completion;
    task.turnId = null;
    job.status = 'syncing';
    const output = report(await readJson(task.resultFile,{}),job,task.prepared);
    if (job.type === 'collect') {
      await syncCollection(task,output,true);
      output.written = await collectReadback(job,dir,output);
    } else if (job.type === 'layout') {
      await syncLayout(task,output);
    }
    job.result = output;
    job.checkpoint = output.checkpoint || job.checkpoint;
    job.message = output.summary || String(end.error?.message || job.message).slice(0, 1200);
    if (task.pauseAs) job.status = task.pauseAs;
    else if (output.status === 'quota_paused' || /quota guard|usage limit|quota guard/i.test(job.message)) {
      await refreshQuota();
      job.status = 'quota_paused';
      job.recheckAfter = gate(windows,state.settings).recheckAfter ?? windows?.fiveHour?.resetsAt ?? null;
    }
    else if (output.status === 'needs_user' || output.blocker || /sandbox failed|computer-use tool.*unavailable/i.test(job.message)) {
      job.status = 'needs_user';
      if (output.blocker?.type === 'windows_identity') {
        job.message = 'Codex responded, but Windows did not provide the app identity required by desktop tools. The task checkpoint is preserved.';
      }
    }
    else if (end.status === 'completed' && output.status === 'completed' &&
      (job.type !== 'collect' || output.written.length >= job.params.count) &&
      (job.type !== 'layout' || output.drafts.filter(d=>d.verified && d.issueVerified).length >= job.params.count) &&
      (job.type !== 'review' || output.findings.length)) job.status = 'completed';
    else job.status = 'needs_review';
  } catch (error) {
    job.status = task.pauseAs ?? 'needs_review';
    job.message = String(error.message || 'Execution incomplete').slice(0,700);
  } finally {
    active = null;
    job.updatedAt = Date.now();
    await save();
  }
}

async function tick() {
  if (ticking) return;
  ticking = true;
  try {
    const now = Date.now();
    if (expiredSchedule(state.settings, now)) {
      state.settings.scheduleMode = 'off';
      state.settings.scheduleDate = '';
      await save();
    }
    const slot = scheduledSlot(state.settings, state.lastSlot, now);
    const hasWaiting = state.jobs.some(j => j.status === 'queued' || canAutoResume(j, now));
    const interval = active || slot || hasWaiting ? Math.min(state.settings.checkMinutes * 60_000, 60_000) :
      state.settings.checkMinutes * 60_000;
    if (!lastReadAttempt || Date.now() - lastReadAttempt >= interval) await refreshQuota();
    const access = gate(windows, state.settings);
    if (active) {
      const task = active;
      if (!access.ok && task.turnId && !task.pauseAs && !quotaError) {
        task.job.recheckAfter = access.recheckAfter ?? null;
        await interrupt(task,'quota_paused',access.message);
      }
      if (task.turnId && task.job.type === 'collect' && !task.sync && !task.pauseAs) {
        const output = report(await readJson(task.resultFile,{}).catch(() => ({})),task.job);
        task.job.checkpoint = output.checkpoint || task.job.checkpoint;
        await syncCollection(task,output).catch(error => { task.job.message = error.message; });
      }
      if (task.turnId && !task.approval && !task.pauseAs && Date.now() - task.lastActivity > 8 * 60_000) {
        await interrupt(task,'interrupted','No Codex progress for eight minutes. Check the connection before resuming.');
      }
      return;
    }
    const scheduledType = state.settings.scheduleTask;
    if (slot) {
      const preset = state.presets[scheduledType];
      if (preset && !state.jobs.some(j => launchStatuses.has(j.status) && j.type === scheduledType)) {
        queue(scheduledType,scheduledType === 'layout' ? { ...preset, fromIssue:nextIssue() } : preset,true);
        state.lastSlot = slot;
        if (state.settings.scheduleMode === 'once') {
          state.settings.scheduleMode = 'off';
          state.settings.scheduleDate = '';
        }
        await save();
      }
    }
    const job = state.jobs.find(task => task.status === 'queued' || canAutoResume(task, now));
    if (!job) return;
    if (!access.ok) {
      job.message = access.message;
      if (access.recheckAfter) job.recheckAfter = access.recheckAfter;
      return;
    }
    const dir = path.join(data,job.id);
    job.status = 'starting';
    job.message = 'Reading back Feishu and starting Codex';
    const task = { job, dir, resultFile:path.join(dir,'result.json'), prepared:{}, lastActivity:Date.now() };
    active = task;
    await save();
    void runJob(task).catch(error => console.error(String(error?.code ?? 'runJob failed')));
  } finally { ticking = false; }
}

function canAutoResume(job, now) {
  return job.status === 'quota_paused' && state.settings.autoResume && (!job.recheckAfter || now >= job.recheckAfter);
}

function nextIssue() {
  const saved = state.jobs.flatMap(j => j.result?.drafts ?? []).map(row => row.issue).filter(Number.isInteger);
  const historical = knownDraftsSeed.map(row => row.issue).filter(Number.isInteger);
  return Math.max(news?.highestIssue ?? 0, ...historical, ...saved) + 1;
}

async function interrupt(task, status, message) {
  task.pauseAs = status;
  task.job.message = message;
  if (task.approval) {
    task.engine.respond(task.approval.id,{decision:'decline'});
    task.approval = null;
  }
  if (!task.turnId) return;
  try { await task.engine.request('turn/interrupt',{threadId:task.threadId,turnId:task.turnId}); }
  catch {
    if (active === task) task.job.message = 'Waiting for the Codex pause result';
  }
  await save();
}

async function jsonBody(request) {
  if (!/^application\/json(?:;|$)/i.test(request.headers['content-type'] || '')) throw new Error('A JSON request is required');
  let body = '';
  for await (const part of request) {
    body += part.toString('utf8');
    if (body.length > 16_384) throw new Error('Request body too large');
  }
  return JSON.parse(body);
}

function send(response, status, value, type = 'application/json; charset=utf-8') {
  response.writeHead(status, { 'content-type': type, 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' });
  response.end(type.startsWith('application/json') ? JSON.stringify(value) : value);
}

const server = createServer(async (request, response) => {
  if (request.headers.host !== `${host}:${port}`) return send(response, 403, { error: 'Local access only' });
  const route = new URL(request.url, origin).pathname;
  try {
    if (request.method === 'GET') {
      if (route === '/') return send(response, 200, await readFile(path.join(root, 'index.html')), 'text/html; charset=utf-8');
      if (route === '/app.js') return send(response, 200, await readFile(path.join(root, 'app.js')), 'application/javascript; charset=utf-8');
      if (route === '/api/state') return send(response, 200, {
        app: 'health-brief-workbench', csrf, settings:state.settings, presets:state.presets, collectDefaults,
        jobs:state.jobs.map(publicJob).filter(Boolean), windows, quotaError,
        approval:active?.approval, news, newsError, nextIssue:nextIssue(),
      });
      return send(response, 404, { error: 'Page not found' });
    }
    if (request.method !== 'POST' || request.headers.origin !== origin || request.headers['x-workbench-token'] !== csrf) {
      return send(response, 403, { error: 'Invalid local request' });
    }
    const input = await jsonBody(request);
    if (route === '/api/settings') {
      const settings = validateSettings(input);
      if (expiredSchedule(settings)) throw new Error('The one-time execution date has passed. Select a new date.');
      if (settings.scheduleMode !== 'off' && !state.presets[settings.scheduleTask]) {
        const preset = input.scheduleParams ?? (settings.scheduleTask === 'collect' ?
          collectDefaults : {fromIssue:settings.scheduleTask === 'review' ? Math.max(1,nextIssue()-1) : nextIssue(),count:1});
        state.presets[settings.scheduleTask] = validateJob(settings.scheduleTask,preset);
      }
      state.settings = settings;
    }
    else if (route === '/api/jobs') {
      const params = validateJob(input.type,input.params);
      let sourceJobId = null;
      if (input.type === 'layout' && input.sourceJobId) {
        const source = state.jobs.find(j => j.id === input.sourceJobId && j.type === 'collect');
        if (!source || (source.result?.written?.length ?? 0) !== params.count * 5) throw new Error('The collected batch count does not match the requested issue count');
        sourceJobId = source.id;
      }
      queue(input.type,params,false,sourceJobId);
      lastReadAttempt = 0;
    } else if (route === '/api/repair') {
      const previous = state.jobs.find(j => j.id === input.id && j.type === 'review');
      const finding = Number.isInteger(input.index) && previous?.result?.findings?.[input.index];
      if (!finding || finding.state !== 'needs_repair') throw new Error('The requested repair finding was not found');
      if (/Feishu|issue assignment/i.test(finding.check)) throw new Error('Assign Feishu issues from the corresponding verified Xiumi layout task');
      queue('review',{fromIssue:finding.issue,count:1},false,null,finding);
      lastReadAttempt = 0;
    } else if (route === '/api/quota') await refreshQuota();
    else if (route === '/api/news') await refreshNews();
    else if (route === '/api/approval') {
      if (!active?.approval || active.job.id !== input.id || typeof input.allow !== 'boolean') throw new Error('This action is not awaiting approval');
      active.engine.respond(active.approval.id, { decision: input.allow ? 'accept' : 'decline' });
      active.approval = null;
    } else if (route === '/api/pause') {
      const job = state.jobs.find(task => task.id === input.id);
      if (!job) throw new Error('Task not found');
      if (active?.job === job && ['starting','running'].includes(job.status)) {
        await interrupt(active,'paused','Pausing at the user request and preserving the checkpoint');
      } else if (['queued','quota_paused'].includes(job.status)) job.status = 'paused';
      else throw new Error('This task cannot currently be paused');
    } else if (route === '/api/resume') {
      const job = state.jobs.find(task => task.id === input.id);
      if (!job || !['paused','interrupted','quota_paused','needs_user','needs_review'].includes(job.status)) throw new Error('This task cannot currently be resumed');
      job.status = 'queued';
      job.recheckAfter = null;
      lastReadAttempt = 0;
    } else return send(response, 404, { error: 'Action not found' });
    await save();
    void tick().catch(() => {});
    return send(response, 200, { ok: true });
  } catch (error) { return send(response, 400, { error: String(error.message || 'Action failed').slice(0, 700) }); }
});
server.on('error', error => {
  console.error(error.code === 'EADDRINUSE' ? 'The workbench port is already in use' : error.message);
  process.exitCode = 1;
});
server.listen(port, host, () => {
  console.log(`Health News Workbench ${origin}`);
  void save().catch(error => console.error('Cannot save workbench task state', error.code));
  void tick().catch(() => {});
  if (process.env.WORKBENCH_SEND_NO_INITIAL_NEWS !== '1') void refreshNews();
  const timer = setInterval(() => void tick().catch(() => {}), 15_000);
  timer.unref();
});
