import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readFile, writeFile } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { localTime, originalKey } from './workflow.mjs';
import { candidates, highestAssignedIssue, recentDaily } from './results.mjs';

export function runFeishu(repo, script, args) {
  const executable = process.env.WORKBENCH_PWSH || 'pwsh.exe';
  const file = path.isAbsolute(script) ? script : path.join(repo, 'scripts', 'health', script);
  return new Promise((resolve, reject) => {
    const ps = spawn(executable, ['-NoProfile', '-NonInteractive', '-File', file, ...args], {
      cwd: repo, windowsHide: true, stdio: ['ignore', 'ignore', 'ignore'],
    });
    const timer = setTimeout(() => {
      ps.kill();
      reject(new Error('Feishu request timed out. Check the configuration and network.'));
    }, 100_000);
    ps.once('error', () => {
      clearTimeout(timer);
      reject(new Error('Cannot start PowerShell 7, or the health-news repository path is invalid'));
    });
    ps.once('exit', code => {
      clearTimeout(timer);
      if (code === 0) resolve();
      else reject(new Error(`Feishu script did not complete (exit code ${code ?? 'signal'}). Check the project Feishu configuration and connection`));
    });
  });
}

const parse = async file => JSON.parse((await readFile(file, 'utf8')).replace(/^\uFEFF/, ''));
const operations = fileURLToPath(new URL('./feishu-operations.ps1', import.meta.url));

export async function snapshot(repo, file) {
  await runFeishu(repo, operations, ['-Mode','snapshot','-Repo',repo,'-OutputPath',file]);
  return parse(file);
}

export async function append(repo, dir, job, rows) {
  const old = new Set((job.result?.written ?? []).map(row => originalKey(row.url)));
  const news = candidates(rows, job).filter(row => !old.has(originalKey(row.url))).slice(0, job.params.count - old.size);
  if (!news.length) return [];
  const nonce = randomUUID();
  const candidate = path.join(dir, `candidates-${nonce}.json`);
  const receipt = path.join(dir, `receipt-${nonce}.json`);
  await writeFile(candidate, JSON.stringify(news), { encoding: 'utf8', flag: 'wx' });
  try {
    await runFeishu(repo, 'append-daily-news.ps1', [
      '-CandidatePath', candidate, '-ReceiptPath', receipt, '-CollectedOn',localTime().date,'-FromDate',job.params.fromDate,
    ]);
  } catch (error) {
    const partial = await parse(receipt).catch(() => []);
    if (!partial.length) throw error;
  }
  const results = await parse(receipt);
  return news.flatMap(article => {
    const row = results.find(row => row.title === article.title && row.date === article.date && row.source === article.source && row.status === '\u81ea\u52a8\u9009\u5165');
    return row ? [{ ...article, recordId: row.id, status: '\u81ea\u52a8\u9009\u5165', verified: true }] : [];
  });
}

export async function recoverReceipts(dir, job, names) {
  const found = new Map((job.result?.written ?? []).map(row => [originalKey(row.url),row]));
  for (const name of names.filter(n => /^receipt-[\da-f-]+\.json$/.test(n))) {
    const known = await parse(path.join(dir,name)).catch(() => []);
    const candidateRows = await parse(path.join(dir,name.replace('receipt-','candidates-'))).catch(() => []);
    for (const record of known) {
      const source = candidateRows.find(row => row.title === record.title && row.date === record.date && row.source === record.source);
      if (source && /^rec[A-Za-z0-9]+$/.test(record.id) && record.status === '\u81ea\u52a8\u9009\u5165') {
        found.set(originalKey(source.url),{ ...source, recordId:record.id, status:record.status, verified:true });
      }
    }
  }
  return [...found.values()].slice(0,job.params.count);
}

export async function assignIssue(repo, dir, group) {
  const nonce = randomUUID();
  const input = path.join(dir, `issue-${group.issue}-${nonce}.json`);
  const output = path.join(dir, `issue-receipt-${group.issue}-${nonce}.json`);
  await writeFile(input, JSON.stringify(group), { encoding:'utf8', flag:'wx' });
  await runFeishu(repo, operations, ['-Mode','assign','-Repo',repo,'-InputPath',input,'-OutputPath',output]);
  return parse(output);
}

export function newsFromSnapshot(value) {
  return { tableLink:value.tableLink, capturedAt:value.capturedAt, rows:recentDaily(value), highestIssue:highestAssignedIssue(value) };
}
