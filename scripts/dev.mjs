import { spawn, fork } from 'node:child_process';
import { createServer } from 'node:net';
import { createWriteStream, existsSync, mkdirSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { randomUUID } from 'node:crypto';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const delay = (ms) => new Promise((done) => setTimeout(done, ms));

export async function assertPortFree(port) {
  await new Promise((done, reject) => {
    const server = createServer();
    server.once('error', () =>
      reject(new Error(`127.0.0.1:${port} 已被占用，请先关闭原服务；未结束任何现有进程。`)),
    );
    server.listen({ host: '127.0.0.1', port, exclusive: true }, () => server.close(done));
  });
}

export async function stopOwnedProcess(child) {
  if (!child.pid || child.exitCode !== null || child.signalCode !== null) return;
  if (process.platform === 'win32') {
    const taskkill = join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'taskkill.exe');
    await new Promise((done, reject) => {
      const command = spawn(taskkill, ['/PID', String(child.pid), '/T', '/F'], {
        windowsHide: true,
        stdio: 'ignore',
      });
      command.once('error', reject);
      command.once('exit', (code) => {
        if (code === 0 || child.exitCode !== null || child.signalCode !== null) done();
        else reject(new Error('子进程停止未确认，请检查本次启动日志。'));
      });
    });
  } else {
    try {
      process.kill(-child.pid, 'SIGTERM');
    } catch (error) {
      if (error.code !== 'ESRCH') throw error;
    }
  }
  const deadline = Date.now() + 5000;
  while (child.exitCode === null && child.signalCode === null && Date.now() < deadline)
    await delay(50);
  if (child.exitCode === null && child.signalCode === null)
    throw new Error('子进程没有及时退出，请检查本次日志。');
}

// Injectable commands allow real process lifecycle tests without touching the real database.
export function createDevSession({
  cwd,
  ports,
  prepare = [],
  services,
  log = () => {},
  closeLog = async () => {},
}) {
  const owned = new Set();
  let stopping = false,
    stopPromise,
    resolveDone,
    protectedPreparation;
  const done = new Promise((resolve) => {
    resolveDone = resolve;
  });

  function launch(command, service = false) {
    if (stopping) throw new Error('启动已取消。');
    const child = spawn(command.program, command.args, {
      cwd,
      shell: false,
      windowsHide: true,
      detached: true,
      stdio: ['ignore', 'pipe', 'pipe'],
      env: {
        ...process.env,
        PYTHONUTF8: '1',
        PYTHONIOENCODING: 'utf-8',
        PYTHONDONTWRITEBYTECODE: '1',
      },
    });
    if (!command.preserveOnStop) owned.add(child);
    for (const stream of [child.stdout, child.stderr]) {
      createInterface({ input: stream }).on('line', (line) => log(command.name, line));
    } 
    child.once('error', () => {
      if (service && !stopping) void stop(1, `${command.name}启动失败。`);
    });
    child.once('exit', (code, signal) => {
      if (service && !stopping)
        void stop(1, `${command.name}已退出（${code ?? signal}），正在停止本次其他服务。`);
    });
    return child;
  }
  async function stop(code = 0, reason = '正在停止本次前后端服务…') {
    if (stopPromise) return stopPromise;
    stopping = true;
    stopPromise = (async () => {
      log('启动', reason);
      if (protectedPreparation) {
        log('启动', '正在等待数据库启动检查结束；不会强行结束数据库进程。');
        await protectedPreparation;
      }
      const results = await Promise.allSettled([...owned].reverse().map(stopOwnedProcess));
      const errors = results.filter((result) => result.status === 'rejected');
      for (const result of errors) log('启动', result.reason.message);
      log('启动', '本次前后端已清理；未停止已有服务或数据库，需要停库时可运行 npm run pg:stop。');
      await closeLog();
      resolveDone(errors.length ? 1 : code);
    })();
    return stopPromise;
  }
  async function once(command) {
    log('启动', command.name);
    const child = launch(command);
    let timer;
    try {
      const completion = Promise.race([
        new Promise((done, reject) => {
          child.once('error', () => reject(new Error(`${command.name}无法启动，请检查本机环境。`)));
          child.once('exit', (code) =>
            code === 0
              ? done()
              : reject(new Error(`${command.name}未完成（退出码${code ?? '未知'}），请查看日志。`)),
          );
        }),
        new Promise((_, reject) => {
          timer = setTimeout(
            () => reject(new Error(`${command.name}超时，未继续启动。`)),
            command.timeoutMs ?? 60000,
          );
        }),
      ]);
      if (command.preserveOnStop) protectedPreparation = completion.catch(() => {});
      await completion;
    } finally {
      clearTimeout(timer);
      if (command.preserveOnStop) protectedPreparation = null;
    }
  }
  async function waitReady(command, child) {
    const deadline = Date.now() + (command.timeoutMs ?? 30000);
    while (!stopping && Date.now() < deadline) {
      if (child.exitCode !== null || child.signalCode !== null)
        throw new Error(`${command.name}在就绪前已退出。`);
      try {
        const response = await fetch(command.url, {
          signal: AbortSignal.timeout(1000),
          cache: 'no-store',
        });
        if (response.ok) {
          await response.arrayBuffer();
          if (!stopping && child.exitCode === null && child.signalCode === null) return;
        } else await response.body?.cancel();
      } catch {
        /* Readiness GET probes do not execute models or retry a business action. */
      }
      await delay(100);
    }
    throw new Error(stopping ? '启动已取消。' : `${command.name}未在限时内就绪，请查看日志。`);
  }
  async function start() {
    try {
      for (const port of ports) {
        if (stopping) return false;
        await assertPortFree(port);
      }
      for (const command of prepare) {
        if (stopping) return false;
        await once(command);
      }
      for (const command of services) {
        if (stopping) return false;
        log('启动', `正在启动${command.name}…`);
        const child = launch(command, true);
        await waitReady(command, child);
      }
      if (stopping) return false;
      log('就绪', '前后端均已就绪。');
      return true;
    } catch (error) {
      if (!stopping) await stop(1, error.message);
      return false;
    }
  }
  return { start, stop, done };
}

export function defaultConfig() {
  const python = join(
    ROOT,
    '.venv',
    process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
  );
  const vite = join(ROOT, 'frontend/node_modules/vite/bin/vite.js');
  if (!existsSync(python)) throw new Error('缺少项目.venv，请按README准备Python环境。');
  if (!existsSync(vite)) throw new Error('缺少前端依赖，请先运行 npm ci --prefix frontend。');
  return {
    cwd: ROOT,
    ports: [8000, 5173],
    prepare: [
      {
        name: '检查并启动已有数据库',
        program: python,
        args: ['-B', '-m', 'backend.rag.local_postgres', 'start'],
        timeoutMs: 150000,
        preserveOnStop: true,
      },
    ],
    services: [
      {
        name: '后端',
        program: python,
        args: ['-B', '-m', 'uvicorn', 'backend.web:app', '--host', '127.0.0.1', '--port', '8000'],
        url: 'http://127.0.0.1:8000/openapi.json',
      },
      {
        name: '前端',
        program: process.execPath,
        args: [vite, '--config', 'frontend/vite.config.js'],
        url: 'http://127.0.0.1:5173/openapi.json',
      },
    ],
  };
}

async function runWorker(config) {
  const folder = join(config.cwd, '.artifacts/logs');
  mkdirSync(folder, { recursive: true });
  const path = join(
    folder,
    `dev-${new Date().toISOString().replace(/[:.]/g, '-')}-${randomUUID().slice(0, 6)}.log`,
  );
  const stream = createWriteStream(path, { flags: 'wx' });
  stream.on('error', () => {
    console.error('启动日志无法写入，正在停止本次服务。');
    void session.stop(1);
  });
  const log = (name, line) => {
    const message = `[${name}] ${line}`;
    console.log(message);
    if (!stream.destroyed && !stream.writableEnded) stream.write(message + '\n');
  };
  const session = createDevSession({
    ...config,
    log,
    closeLog: () => new Promise((done) => stream.end(done)),
  });
  const disconnected = () => {
    void session.stop(0, '启动入口已关闭，正在清理本次前后端…');
  };
  const message = (value) => {
    if (value?.type === 'shutdown') void session.stop(0);
  };
  process.on('disconnect', disconnected);
  process.on('message', message);
  if (!process.connected) disconnected();
  log('启动', `统一日志：${path}`);
  const ready = await session.start();
  if (ready) {
    log('就绪', '工作台唯一入口：http://127.0.0.1:5173');
    log('就绪', 'API文档：http://127.0.0.1:5173/docs  ·  后端API已在内部就绪');
    log('就绪', '按 Ctrl+C 一起停止本次前后端；启动与检查不调用模型。');
    if (process.connected) process.send({ type: 'ready' }, () => {});
  }
  process.exitCode = await session.done;
  process.off('disconnect', disconnected);
  process.off('message', message);
  if (process.connected) process.disconnect();
}

export function spawnDevWorker(config, { pipeOutput = false } = {}) {
  // A detached IPC supervisor survives npm/PowerShell's Ctrl+C teardown long enough
  // to clean its owned process trees. Disconnect also handles a closed terminal.
  const child = fork(fileURLToPath(import.meta.url), ['--worker'], {
    detached: true,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe', 'ipc'],
  });
  if (pipeOutput) {
    child.stdout.pipe(process.stdout);
    child.stderr.pipe(process.stderr);
  } else {
    child.stdout.resume();
    child.stderr.resume();
  }
  const done = new Promise((resolve) => {
    child.once('error', () => resolve(1));
    child.once('exit', (code) => resolve(code ?? 1));
  });
  child.send({ type: 'start', config }, (error) => {
    if (error && child.connected) child.disconnect();
  });
  return { child, done };
}

async function main() {
  let config;
  try {
    config = defaultConfig();
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
    return;
  }
  const { child, done } = spawnDevWorker(config, { pipeOutput: true });
  const interrupt = () => {
    if (child.connected) child.send({ type: 'shutdown' }, () => {});
  };
  process.on('SIGINT', interrupt);
  process.on('SIGTERM', interrupt);
  process.exitCode = await done;
  process.off('SIGINT', interrupt);
  process.off('SIGTERM', interrupt);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  if (process.argv[2] === '--worker') {
    if (!process.send) throw new Error('监督进程只能由统一启动入口创建。');
    // Lost terminal output must not interrupt cleanup after the IPC parent exits.
    process.stdout.on('error', () => {});
    process.stderr.on('error', () => {});
    process.once('message', (value) => {
      if (value?.type !== 'start') {
        process.disconnect();
        process.exitCode = 1;
        return;
      }
      void runWorker(value.config).catch(() => {
        console.error('统一启动监督进程失败，请检查日志。');
        process.exitCode = 1;
        if (process.connected) process.disconnect();
      });
    });
  } else await main();
}
