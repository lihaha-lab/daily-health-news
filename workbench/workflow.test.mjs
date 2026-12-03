import assert from 'node:assert/strict';
import test from 'node:test';
import { readWindows } from './codex.mjs';
import { defaults, gate, localTime, makePrompt, normalizeState, scheduledSlot, validateJob, validateSettings } from './workflow.mjs';
import { candidates, highestAssignedIssue, issueName, issueSelection, report } from './results.mjs';

const now = Date.parse('2026-11-29T00:10:00+08:00');
const reset = now + 600_000;
test('both quota windows are keyed by duration and pause exactly at either configured floor', () => {
  const input = { rateLimitsByLimitId:{ codex:{
    primary:{ usedPercent:99, windowDurationMins:10080, resetsAt:reset / 1000 },
    secondary:{ usedPercent:20, windowDurationMins:300, resetsAt:reset / 1000 },
  } } };
  const reading=readWindows(input,now);
  assert.equal(reading.fiveHour.remaining,80);
  assert.equal(gate(reading,defaults,now).ok,false);
  assert.equal(gate(reading,defaults,now).recheckAfter,reset);
  input.rateLimitsByLimitId.codex.primary.usedPercent=98;
  assert.equal(gate(readWindows(input,now),defaults,now).ok,true);
  assert.equal(gate(reading,defaults,now+180001).ok,false);
  delete input.rateLimitsByLimitId.codex.primary;
  assert.equal(gate(readWindows(input,now),defaults,now).ok,false);
});

test('a one-time launch is scoped to the configured Shanghai date and minute', () => {
  const config=validateSettings({ ...defaults,scheduleMode:'once',scheduleDate:'2026-11-29',scheduleTime:'00:10' });
  assert.deepEqual(localTime(now),{date:'2026-11-29',time:'00:10'});
  assert.equal(scheduledSlot(config,null,now-60_000),null);
  const slot=scheduledSlot(config,null,now);
  assert.equal(slot,'2026-11-29T00:10:collect');
  assert.equal(scheduledSlot(config,slot,now+120_000),null);
  assert.equal(scheduledSlot(config,null,now+86_400_000),null);
});

const url = i => 'https://mp.weixin.qq.com/s/orig_' + i;
const article = i => ({title:'标题'+i,date:'2026-11-28',url:url(i),source:'来源',excerpt:'摘录',topic:'主题'});
const records = Array.from({length:8},(_,i)=>({record_id:'recA'+i,fields:{
  文本:article(i).title,来源链接:url(i),发布日期:'2026-11-28',审核状态:'自动选入',
}}));
test('new and legacy collection requests use global WeChat article search', () => {
  const params = { fromDate:'2026-11-01', count:5 };
  const legacy = { ...params, mode:'sources' };
  const expected = params;
  assert.deepEqual(validateJob('collect',params,'2026-11-29'),expected);
  assert.deepEqual(validateJob('collect',legacy,'2026-11-29'),expected);

  const paths = { repo:'repo', result:'result.json', snapshot:'before.json', existingDrafts:'drafts.json', written:[article(0)] };
  const oldCheckpoint = '旧列表：从账号 32 的历史文章继续';
  const prompt = makePrompt({ type:'collect', params:legacy },paths,oldCheckpoint);
  assert.match(prompt,/全局搜索框/);
  assert.match(prompt,/「搜一搜」的「文章」/);
  assert.doesNotMatch(prompt,/"mode":"sources"/);
  assert.match(prompt,/已确认入表 1 条，剩余 4 条/);
  assert.ok(!prompt.includes(oldCheckpoint));
  const keywordCheckpoint = '全局关键词「心梗」，已查看到 2026-11-27';
  assert.ok(makePrompt({ type:'collect', params:expected },paths,keywordCheckpoint).includes(keywordCheckpoint));
});

test('cleanup drops cancelled jobs and elapsed one-time schedules, preserving paused work', () => {
  const params = { fromDate:'2026-11-01',count:5,mode:'sources' };
  const written = [article(0)];
  const state = normalizeState({
    settings:{scheduleMode:'once',scheduleDate:'2026-11-28'},
    presets:{collect:params},
    jobs:[{status:'cancelled'},{status:'canceled'},
      {type:'collect',status:'paused',params,checkpoint:'旧账号断点',result:{written}}],
  }, now);
  assert.equal(state.settings.scheduleMode,'off');
  assert.equal(state.settings.scheduleDate,'');
  assert.equal(state.jobs.length,1);
  assert.equal(state.jobs[0].status,'paused');
  assert.equal(state.jobs[0].checkpoint,'');
  assert.deepEqual(state.jobs[0].result.written,written);
  assert.deepEqual(state.presets.collect,{fromDate:'2026-11-01',count:5});
});

test('collection rejects duplicate, old, non-WeChat and future results', () => {
  const job={type:'collect',params:validateJob('collect',{mode:'keyword',fromDate:'2026-11-01',count:5},'2026-11-29')};
  const result=candidates([article(0),article(0),{...article(1),date:'2026-10-01'},
    {...article(2),date:'2026-11-30'},{...article(3),url:'https://example.com/'},article(4)],job,'2026-11-29');
  assert.deepEqual(result.map(x=>x.url),[url(0),url(4)]);
});

test('a blocked WeChat article window preserves its app permission error', () => {
  const job = { type: 'collect', params: { fromDate: '2026-11-01', count: 5 } };
  const receipt = report({ status: 'needs_user', checkpoint: '微信搜索入口', findings: [
    { type: 'tool_permission', detail: 'Computer Use was not approved to use wechatappex.' },
  ] }, job);
  assert.deepEqual(receipt.blocker, { type: 'app_permission', app: 'wechatappex' });
  assert.deepEqual(receipt.candidates, []);
  assert.equal(receipt.checkpoint, '微信搜索入口');
  assert.deepEqual(report({ blocker: { detail: 'registered Core process has no package identity' } }, job).blocker,
    { type: 'windows_identity' });
});

test('layout batch uses the same records and rejects substitutions and issue collisions', () => {
  const job={type:'layout',params:{fromIssue:18,count:1}};
  const selection=issueSelection({daily:records,reference:[]},job,
    records.slice(2,7).map(row=>({recordId:row.record_id})));
  assert.deepEqual(selection[0].articles.map(row=>row.recordId),['recA2','recA3','recA4','recA5','recA6']);
  assert.equal(issueName(18),'第十八期');
  const output={status:'completed',drafts:[{issue:18,title:'测试草稿',url:'https://xiumi.us/studio/v5#/paper/for/1/cube/0',
    articles:selection[0].articles.map(row=>({...row,imageVerified:true})),verified:true}]};
  assert.equal(report(output,job,{selection}).drafts[0].verified,true);
  output.drafts[0].articles[0].url=url(7);
  assert.equal(report(output,job,{selection}).drafts[0].verified,false);
  assert.throws(()=>issueSelection({daily:records,reference:[{fields:{展示期号:'第十八期'}}]},job));
});

test('layout resume rechecks eligibility, preserving its own already assigned issue', () => {
  const job = {type:'layout',params:{fromIssue:18,count:1}};
  const snapshot = {daily:structuredClone(records),reference:[]};
  const selection = issueSelection(snapshot,job);
  snapshot.daily[0].fields.展示期号='第十八期';
  assert.deepEqual(issueSelection(snapshot,job,null,selection)[0].articles.map(r=>r.recordId),
    selection[0].articles.map(r=>r.recordId));
  snapshot.daily[0].fields.审核状态='淘汰';
  assert.throws(()=>issueSelection(snapshot,job,null,selection),/已有变动/);
  assert.equal(highestAssignedIssue({daily:snapshot.daily,reference:[{fields:{展示期号:'第 023 期'}}]}),23);
});
