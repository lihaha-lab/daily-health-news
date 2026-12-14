import assert from 'node:assert/strict';
import test from 'node:test';
import { readWindows } from './codex.mjs';
import { defaults, gate, localTime, makePrompt, normalizeState, scheduledSlot, validateJob, validateSettings } from './workflow.mjs';
import { candidates, highestAssignedIssue, issueName, issueSelection, recentDaily, report } from './results.mjs';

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
const article = i => ({title:'Title '+i,date:'2026-11-28',url:url(i),source:'Source',excerpt:'Excerpt',topic:'Topic'});
const records = Array.from({length:8},(_,i)=>({record_id:'recA'+i,fields:{
  \u6587\u672c:article(i).title,\u6765\u6e90\u94fe\u63a5:url(i),\u53d1\u5e03\u65e5\u671f:'2026-11-28',\u5ba1\u6838\u72b6\u6001:'\u81ea\u52a8\u9009\u5165',
}}));
test('publisher readback accepts English and historical hints without changing Feishu states', () => {
  const hintField = '\u521d\u7b5b\u63d0\u793a';
  for (const hint of ['Publisher: Example Publisher. Original reviewed in WeChat.',
    '\u516c\u4f17\u53f7\uff1aExample Publisher\u3002']) {
    const row = structuredClone(records[0]);
    row.fields[hintField] = hint;
    const [result] = recentDaily({daily:[row]});
    assert.equal(result.source, 'Example Publisher');
    assert.equal(result.status, '\u81ea\u52a8\u9009\u5165');
  }
});
test('new and legacy collection requests use global WeChat article search', () => {
  const params = { fromDate:'2026-11-01', count:5 };
  const legacy = { ...params, mode:'sources' };
  const expected = params;
  assert.deepEqual(validateJob('collect',params,'2026-11-29'),expected);
  assert.deepEqual(validateJob('collect',legacy,'2026-11-29'),expected);

  const paths = { repo:'repo', result:'result.json', snapshot:'before.json', existingDrafts:'drafts.json', written:[article(0)] };
  const oldCheckpoint = 'Legacy list: continue account 32 history';
  const prompt = makePrompt({ type:'collect', params:legacy },paths,oldCheckpoint);
  assert.match(prompt,/global search box/);
  assert.match(prompt,/Search > Articles/);
  assert.doesNotMatch(prompt,/"mode":"sources"/);
  assert.match(prompt,/Confirmed records: 1; remaining: 4/);
  assert.ok(!prompt.includes(oldCheckpoint));
  const keywordCheckpoint = 'Global keyword: myocardial infarction; reviewed through 2026-11-27';
  assert.ok(makePrompt({ type:'collect', params:expected },paths,keywordCheckpoint).includes(keywordCheckpoint));
});

test('cleanup drops cancelled jobs and elapsed one-time schedules, preserving paused work', () => {
  const params = { fromDate:'2026-11-01',count:5,mode:'sources' };
  const written = [article(0)];
  const state = normalizeState({
    settings:{scheduleMode:'once',scheduleDate:'2026-11-28'},
    presets:{collect:params},
    jobs:[{status:'cancelled'},{status:'canceled'},
      {type:'collect',status:'paused',params,checkpoint:'Legacy account checkpoint',result:{written}}],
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
  const receipt = report({ status: 'needs_user', checkpoint: 'WeChat search entry', findings: [
    { type: 'tool_permission', detail: 'Computer Use was not approved to use wechatappex.' },
  ] }, job);
  assert.deepEqual(receipt.blocker, { type: 'app_permission', app: 'wechatappex' });
  assert.deepEqual(receipt.candidates, []);
  assert.equal(receipt.checkpoint, 'WeChat search entry');
  assert.deepEqual(report({ blocker: { detail: 'registered Core process has no package identity' } }, job).blocker,
    { type: 'windows_identity' });
});

test('layout batch uses the same records and rejects substitutions and issue collisions', () => {
  const job={type:'layout',params:{fromIssue:18,count:1}};
  const selection=issueSelection({daily:records,reference:[]},job,
    records.slice(2,7).map(row=>({recordId:row.record_id})));
  assert.deepEqual(selection[0].articles.map(row=>row.recordId),['recA2','recA3','recA4','recA5','recA6']);
  assert.equal(issueName(18),'\u7b2c\u5341\u516b\u671f');
  const output={status:'completed',drafts:[{issue:18,title:'Example draft',url:'https://xiumi.us/studio/v5#/paper/for/1/cube/0',
    articles:selection[0].articles.map(row=>({...row,imageVerified:true})),verified:true}]};
  assert.equal(report(output,job,{selection}).drafts[0].verified,true);
  output.drafts[0].articles[0].url=url(7);
  assert.equal(report(output,job,{selection}).drafts[0].verified,false);
  assert.throws(()=>issueSelection({daily:records,reference:[{fields:{\u5c55\u793a\u671f\u53f7:'\u7b2c\u5341\u516b\u671f'}}]},job));
});

test('layout resume rechecks eligibility, preserving its own already assigned issue', () => {
  const job = {type:'layout',params:{fromIssue:18,count:1}};
  const snapshot = {daily:structuredClone(records),reference:[]};
  const selection = issueSelection(snapshot,job);
  snapshot.daily[0].fields.\u5c55\u793a\u671f\u53f7='\u7b2c\u5341\u516b\u671f';
  assert.deepEqual(issueSelection(snapshot,job,null,selection)[0].articles.map(r=>r.recordId),
    selection[0].articles.map(r=>r.recordId));
  snapshot.daily[0].fields.\u5ba1\u6838\u72b6\u6001='\u6dd8\u6c70';
  assert.throws(()=>issueSelection(snapshot,job,null,selection),/changed/);
  assert.equal(highestAssignedIssue({daily:snapshot.daily,reference:[{fields:{\u5c55\u793a\u671f\u53f7:'\u7b2c 023 \u671f'}}]}),23);
});
