import { spawn } from 'node:child_process';
import { EventEmitter } from 'node:events';
import { createInterface } from 'node:readline';

export class Codex extends EventEmitter {
  #next = 0;
  #pending = new Map();
  #child;
  #closed = false;

  constructor({ executable = process.env.WORKBENCH_CODEX || 'codex.exe', cwd, args = ['app-server', '--listen', 'stdio://'] } = {}) {
    super();
    this.#child = spawn(executable, args, { cwd, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
    const reader = createInterface({ input: this.#child.stdout });
    reader.on('line', line => this.#receive(line));
    this.#child.stderr.resume();
    this.#child.stdin.on('error', error => this.#disconnect(error));
    this.#child.on('error', error => this.#disconnect(error));
    this.#child.on('exit', code => this.#disconnect(new Error(`Codex executor exited (${code ?? 'signal'})`)));
  }

  async initialize() {
    const result = await this.request('initialize', {
      clientInfo: { name: 'health_brief_workbench', title: 'Health News Workbench', version: '1.0.0' },
      capabilities: { experimentalApi: false },
    });
    this.#write({ method: 'initialized' });
    return result;
  }

  request(method, params, timeout = 30_000) {
    const id = ++this.#next;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.#pending.delete(id);
        reject(new Error(`Codex request ${method} timed out`));
      }, timeout);
      this.#pending.set(id, { resolve, reject, timer });
      try {
        this.#write({ id, method, ...(params === undefined ? {} : { params }) });
      } catch (error) {
        clearTimeout(timer);
        this.#pending.delete(id);
        reject(error);
      }
    });
  }

  respond(id, result) {
    this.#write({ id, result });
  }

  rejectRequest(id, message) {
    this.#write({ id, error: { code: -32601, message } });
  }

  close() {
    if (this.#closed) return;
    this.#disconnect(new Error('Codex executor stopped'));
    this.#child.stdin.end();
    this.#child.kill();
  }

  #write(message) {
    if (this.#closed) throw new Error('Codex executor is disconnected');
    this.#child.stdin.write(JSON.stringify(message) + '\n');
  }

  #receive(line) {
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      return;
    }
    if (!message || typeof message !== 'object') return;
    if (message.method) {
      this.emit(message.id === undefined ? 'notification' : 'server-request', message);
      return;
    }
    const pending = this.#pending.get(message.id);
    if (!pending) return;
    clearTimeout(pending.timer);
    this.#pending.delete(message.id);
    if (message.error) {
      const error = new Error(message.error.message || 'Codex rejected this request');
      error.code = message.error.code;
      pending.reject(error);
    } else {
      pending.resolve(message.result);
    }
  }

  #disconnect(error) {
    if (this.#closed) return;
    this.#closed = true;
    for (const pending of this.#pending.values()) {
      clearTimeout(pending.timer);
      pending.reject(error);
    }
    this.#pending.clear();
    this.emit('disconnect', error);
  }
}

export function readWindows(result, now = Date.now()) {
  const account = result?.rateLimitsByLimitId?.codex ?? result?.rateLimits;
  const values = [account?.primary, account?.secondary];
  const read = minutes => {
    const raw = values.find(item => item?.windowDurationMins === minutes);
    if (!Number.isFinite(raw?.usedPercent) || raw.usedPercent < 0 || raw.usedPercent > 100) return null;
    return {
      remaining: 100 - raw.usedPercent,
      resetsAt: Number.isFinite(raw.resetsAt) ? raw.resetsAt * 1_000 : null,
    };
  };
  return {
    fiveHour: read(300),
    weekly: read(10_080),
    allowed: result?.ordinaryUsageAllowed !== false && account?.spendControlReached !== true,
    checkedAt: now,
  };
}
