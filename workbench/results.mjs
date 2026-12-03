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
    if (!finding || !inRange(finding.issue) || !['通过', '待修正', '待核对'].includes(finding.state)) continue;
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
      result.findings.push({ issue: row.issue, article: 0, check: '期号重复', detail: '本轮挂载了两个不同秀米草稿。请核对后再回填。', state:'待核对' });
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
    return { recordId: item.record_id, title: clean(f['文本'], 300),
      url: originalKey(f['来源链接']) ? f['来源链接'] : '',
      source: clean(f['信息来源'], 120) || /^公众号：([^。]+)/.exec(f['初筛提示'] ?? '')?.[1] || '',
      date: clean(f['发布日期'], 10), topic: '', excerpt: clean(f['内容摘录'], 1250),
      status: clean(f['审核状态'], 20), issueName: clean(f['展示期号'], 30),
    };
  }).filter(row => idPattern.test(row.recordId) && row.title)
    .sort((first, second) => second.date.localeCompare(first.date)).slice(0, limit);
}

const numbers = '零一二三四五六七八九';
export function issueName(n) {
  if (!Number.isInteger(n) || n < 1 || n > 999) throw new Error('期号无效');
  const hundred = Math.floor(n / 100);
  const ten = Math.floor(n / 10) % 10;
  const one = n % 10;
  return '第' + (hundred ? numbers[hundred] + '百' : '') +
    (ten ? (ten === 1 && !hundred ? '' : numbers[ten]) + '十' : hundred && one ? '零' : '') +
    (one ? numbers[one] : '') + '期';
}

const issuesByName = new Map(Array.from({ length: 999 }, (_, i) => [issueName(i + 1), i + 1]));
export function issueNumber(label) {
  const text = clean(label, 30);
  const digits = /^第\s*(\d{1,3})\s*期$/.exec(text);
  return digits ? Number(digits[1]) : issuesByName.get(text) ?? 0;
}

export function highestAssignedIssue(snapshot) {
  return [...list(snapshot?.daily), ...list(snapshot?.reference)].reduce((max, row) =>
    Math.max(max, issueNumber(row.fields?.['展示期号'])), 0);
}

export function issueSelection(snapshot, job, collectRows, priorSelection) {
  const all = recentDaily(snapshot, Infinity);
  const byId = new Map(all.map(row => [row.recordId,row]));
  const reference = list(snapshot?.reference);
  const eligible = row => row && ['入选','自动选入'].includes(row.status) &&
    row.url && validDate(row.date) && row.date >= firstPublicationDate;
  if (priorSelection?.length) {
    if (priorSelection.length !== job.params.count) throw new Error('已保存的选稿期数不符');
    return priorSelection.map((prior, i) => {
      const issue = job.params.fromIssue + i;
      const name = issueName(issue);
      const rows = list(prior.articles).map(article => byId.get(article.recordId));
      const ids = new Set(rows.map(row => row?.recordId));
      if (prior.issue !== issue || prior.issueName !== name || rows.length !== 5 || ids.size !== 5 ||
          rows.some((row, j) => !eligible(row) || row.url !== prior.articles[j].url ||
            (row.issueName && row.issueName !== name)) ||
          all.some(row => issueNumber(row.issueName) === issue && !ids.has(row.recordId)) ||
          reference.some(row => issueNumber(row.fields?.['展示期号']) === issue)) {
        throw new Error(`${name}的选稿、原文或期号已有变动，先核对飞书和秀米草稿。`);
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
    throw new Error(`本次需要 ${5 * job.params.count} 条未排期新闻，飞书回读确认可用 ${group.length} 条。`);
  }
  return Array.from({ length: job.params.count }, (_, index) => {
    const issue = job.params.fromIssue + index;
    const name = issueName(issue);
    if (all.some(row => issueNumber(row.issueName) === issue) ||
        reference.some(row => issueNumber(row.fields?.['展示期号']) === issue)) {
      throw new Error(`${name}已有飞书稿件，调整期号或先核对原稿。`);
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
