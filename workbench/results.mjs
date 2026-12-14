import { firstPublicationDate, jobLabels, localTime, originalKey, validDate, validDraftLink } from './workflow.mjs';

const clean = (value, size) => typeof value === 'string' ? value.trim().slice(0, size) : '';
const list = value => Array.isArray(value) ? value : [];
const idPattern = /^rec[A-Za-z0-9]+$/;
const headKey = title => String(title ?? '').normalize('NFKC').replace(/[^\p{L}\p{N}]/gu, '').toLowerCase();

function desktopBlocker(raw) {
  const detail = [raw.blocker?.detail, ...list(raw.findings).slice(0, 50).map(entry => entry?.detail), raw.summary]
    .filter(value => typeof value === 'string').map(value => value.slice(0, 1500)).join('\n');
  const denied = /Computer Use was not approved to use (wechatappex|wechat|weixin|chrome)(?:\.exe)?\b/i.exec(detail);
  if (denied) return { type: 'app_permission', app: denied[1].toLowerCase() };
  if (/registered Core process has no package identity/i.test(detail)) return { type: 'windows_identity' };
  return null;
}

export function candidates(rows, job, today = localTime().date) {
  const unique = new Map();
  const titles = new Set();
  for (const row of list(rows)) {
    if (!row) continue;
    const key = originalKey(row.url);
    const title = clean(row.title, 300);
    const titleKey = headKey(title);
    const source = clean(row.source, 120);
    const excerpt = clean(row.excerpt, 1250);
    if (!key || !titleKey || !source || !excerpt || unique.has(key) || titles.has(titleKey) ||
        !validDate(row.date) || row.date < job.params.fromDate || row.date > today) continue;
    unique.set(key, { title, source, url: row.url, date: row.date, excerpt, topic: clean(row.topic, 60) });
    titles.add(titleKey);
  }
  return [...unique.values()];
}

export function report(value, job, prepared = {}) {
  const raw = value && typeof value === 'object' ? value : {};
  const states = ['completed', 'partial', 'needs_user', 'quota_paused'];
  const status = states.includes(raw.status) ? raw.status : 'partial';
  const result = {
    status,
    summary: clean(raw.summary, 1200),
    checkpoint: clean(raw.checkpoint, 1500),
    blocker: desktopBlocker(raw),
    candidates: [], drafts: [], findings: [],
  };
  if (job.type === 'collect') {
    result.candidates = candidates(raw.candidates, job);
    return result;
  }
  const inRange = n => Number.isInteger(n) && n >= job.params.fromIssue && n < job.params.fromIssue + job.params.count;
  for (const finding of list(raw.findings).slice(0, 500)) {
    if (!finding || !inRange(finding.issue) || !['passed', 'needs_repair', 'needs_review'].includes(finding.state)) continue;
    if (!Number.isInteger(finding.article) || finding.article < 0 || finding.article > 5) continue;
    const check = clean(finding.check, 100);
    const detail = clean(finding.detail, 600);
    if (!check || !detail) continue;
    result.findings.push({ issue: finding.issue, article: finding.article, check, detail, state: finding.state,
      url: validDraftLink(finding.url) || originalKey(finding.url) ? finding.url : '' });
  }
  if (job.type !== 'layout') return result;
  const planned = new Map(list(prepared.selection).map(item => [item.issue, item.articles]));
  const drafts = new Map();
  for (const row of list(raw.drafts)) {
    if (!row || !inRange(row.issue) || !validDraftLink(row.url)) continue;
    const prior = drafts.get(row.issue);
    if (prior && prior.url !== row.url) {
      prior.verified = false;
      result.findings.push({ issue: row.issue, article: 0, check: 'Duplicate issue', detail: 'Two different Xiumi drafts were returned for this issue. Review before assignment.', state:'needs_review' });
      continue;
    }
    const accepted = new Map((planned.get(row.issue) ?? []).map(item => [item.recordId, item]));
    const articles = list(row.articles).filter(item => item && idPattern.test(item.recordId) &&
      originalKey(item.url) && originalKey(item.url) === originalKey(accepted.get(item.recordId)?.url));
    const verified = row.verified === true && articles.length === 5 &&
      new Set(articles.map(item => item.recordId)).size === 5 &&
      new Set(articles.map(item => originalKey(item.url))).size === 5 &&
      articles.every(item => item.imageVerified === true);
    drafts.set(row.issue, {
      issue: row.issue, title: clean(row.title, 240), url: row.url,
      articles: articles.map(({recordId,url,imageVerified}) => ({ recordId,url,imageVerified:imageVerified === true })),
      verified,
    });
  }
  result.drafts = [...drafts.values()];
  return result;
}

export function recentDaily(snapshot, limit = 50) {
  return list(snapshot?.daily).map(item => {
    const f = item.fields ?? {};
    return { recordId: item.record_id, title: clean(f['\u6587\u672c'], 300),
      url: originalKey(f['\u6765\u6e90\u94fe\u63a5']) ? f['\u6765\u6e90\u94fe\u63a5'] : '',
      source: clean(f['\u4fe1\u606f\u6765\u6e90'], 120) || /^Publisher: (.+?)\. Original reviewed in WeChat\./.exec(f['\u521d\u7b5b\u63d0\u793a'] ?? '')?.[1] || /^\u516c\u4f17\u53f7\uff1a([^\u3002]+)/.exec(f['\u521d\u7b5b\u63d0\u793a'] ?? '')?.[1] || '',
      date: clean(f['\u53d1\u5e03\u65e5\u671f'], 10), topic: '', excerpt: clean(f['\u5185\u5bb9\u6458\u5f55'], 1250),
      status: clean(f['\u5ba1\u6838\u72b6\u6001'], 20), issueName: clean(f['\u5c55\u793a\u671f\u53f7'], 30),
    };
  }).filter(row => idPattern.test(row.recordId) && row.title)
    .sort((first, second) => second.date.localeCompare(first.date)).slice(0, limit);
}

const numbers = '\u96f6\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d';
export function issueName(n) {
  if (!Number.isInteger(n) || n < 1 || n > 999) throw new Error('Invalid issue number');
  const hundred = Math.floor(n / 100);
  const ten = Math.floor(n / 10) % 10;
  const one = n % 10;
  return '\u7b2c' + (hundred ? numbers[hundred] + '\u767e' : '') +
    (ten ? (ten === 1 && !hundred ? '' : numbers[ten]) + '\u5341' : hundred && one ? '\u96f6' : '') +
    (one ? numbers[one] : '') + '\u671f';
}

const issuesByName = new Map(Array.from({ length: 999 }, (_, i) => [issueName(i + 1), i + 1]));
export function issueNumber(label) {
  const text = clean(label, 30);
  const digits = /^\u7b2c\s*(\d{1,3})\s*\u671f$/.exec(text);
  return digits ? Number(digits[1]) : issuesByName.get(text) ?? 0;
}

export function highestAssignedIssue(snapshot) {
  return [...list(snapshot?.daily), ...list(snapshot?.reference)].reduce((max, row) =>
    Math.max(max, issueNumber(row.fields?.['\u5c55\u793a\u671f\u53f7'])), 0);
}

export function issueSelection(snapshot, job, collectRows, priorSelection) {
  const all = recentDaily(snapshot, Infinity);
  const byId = new Map(all.map(row => [row.recordId,row]));
  const reference = list(snapshot?.reference);
  const eligible = row => row && ['\u5165\u9009','\u81ea\u52a8\u9009\u5165'].includes(row.status) &&
    row.url && validDate(row.date) && row.date >= firstPublicationDate;
  if (priorSelection?.length) {
    if (priorSelection.length !== job.params.count) throw new Error('Saved selection issue count does not match');
    return priorSelection.map((prior, i) => {
      const issue = job.params.fromIssue + i;
      const name = issueName(issue);
      const rows = list(prior.articles).map(article => byId.get(article.recordId));
      const ids = new Set(rows.map(row => row?.recordId));
      if (prior.issue !== issue || prior.issueName !== name || rows.length !== 5 || ids.size !== 5 ||
          rows.some((row, j) => !eligible(row) || row.url !== prior.articles[j].url ||
            (row.issueName && row.issueName !== name)) ||
          all.some(row => issueNumber(row.issueName) === issue && !ids.has(row.recordId)) ||
          reference.some(row => issueNumber(row.fields?.['\u5c55\u793a\u671f\u53f7']) === issue)) {
        throw new Error(`Selection, originals, or assignment for ${name} changed. Review Feishu and the Xiumi draft first.`);
      }
      return { issue, issueName:name, articles:rows };
    });
  }
  const pool = collectRows ? collectRows.map(row => byId.get(row.recordId)).filter(Boolean) : all;
  const group = [];
  const used = new Set();
  const seen = new Set();
  for (const row of pool) {
    if (row.issueName || !eligible(row) || used.has(row.recordId) || seen.has(originalKey(row.url))) continue;
    group.push(row);
    used.add(row.recordId);
    seen.add(originalKey(row.url));
    if (group.length === 5 * job.params.count) break;
  }
  if (group.length !== 5 * job.params.count) {
    throw new Error(`This task needs ${5 * job.params.count} unassigned articles; Feishu readback confirmed ${group.length} eligible records.`);
  }
  return Array.from({ length: job.params.count }, (_, index) => {
    const issue = job.params.fromIssue + index;
    const name = issueName(issue);
    if (all.some(row => issueNumber(row.issueName) === issue) ||
        reference.some(row => issueNumber(row.fields?.['\u5c55\u793a\u671f\u53f7']) === issue)) {
      throw new Error(`${name} already has Feishu records. Choose another issue or review the existing draft first.`);
    }
    return { issue, issueName: name, articles: group.slice(index * 5, index * 5 + 5) };
  });
}

export function publicJob(job) {
  const {id,type,params,status,createdAt,startedAt,updatedAt,scheduled,message,checkpoint,result} = job;
  if (!Object.hasOwn(jobLabels,type)) return null;
  return { id,type,params,status,createdAt,startedAt,updatedAt,scheduled,message,checkpoint,
    result: result && { written:result.written ?? [], drafts:result.drafts ?? [], findings:result.findings ?? [],
      blocker:result.blocker ?? null } };
}
