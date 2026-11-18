import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const root = fileURLToPath(new URL('../', import.meta.url));
const project = 'requirement-reviewer';
const projectId = 'prj_6zwfs4WO9paiNNACs7BjeJA5OC71';
const teamId = 'team_Rv2WOBGGpqzLdqbYgJsZB9D1';
const host = 'requirement-reviewer-zzp-997s-projects.vercel.app';

function run(program, args, capture = false) {
  return execFileSync(program, args, {
    cwd: root,
    encoding: 'utf8',
    stdio: ['inherit', capture ? 'pipe' : 'inherit', 'inherit'],
    maxBuffer: 16 * 1024 * 1024,
  })?.trim();
}
function git(...args) {
  return run('git', args, true);
}
function api(endpoint, ...args) {
  const output = run(process.execPath, [
    process.env.npm_execpath, 'exec', '--yes', '--package=vercel@66.0.0', '--',
    'vercel', 'api', endpoint + '?teamId=' + teamId, '--raw', ...args,
  ], true);
  return JSON.parse(output);
}

async function release() {
  if (git('branch', '--show-current') !== 'master') throw Error('请在 master 分支运行发布。');
  if (!git('diff', '--cached', '--name-only')) {
    // Auto-stage application code and documentation. Local data stays outside this path list.
    run('git', ['add', '-A', '--', 'backend', 'sql', 'frontend', 'scripts', 'docs',
      'README.md', 'AGENTS.md', 'package.json', 'package-lock.json', 'requirements.txt',
      'vercel.json', '.vercelignore', '.gitignore', '.python-version']);
  }
  if (git('diff', '--cached', '--name-only')) {
    run('git', ['commit', '-m', process.argv.slice(2).join(' ').trim() || 'chore: 更新知衡应用']);
  }
  const commit = git('rev-parse', 'HEAD');
  for (const remote of ['origin', 'github']) {
    run('git', ['push', remote, commit + ':refs/heads/master']);
  }

  const endpoint = '/v13/deployments/';
  const current = api(endpoint + host);
  if (current.projectId !== projectId) throw Error('固定域名未指向预期项目。');
  if (current.readyState === 'READY' && current.meta?.releaseCommit === commit) {
    console.log('该提交已上线：https://' + host);
    return;
  }

  // Package the exact commit sent to both remotes with the existing deployment allowlist.
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'zhiheng-release-'));
  let deployment;
  try {
    const archive = path.join(temp, 'snapshot.tar');
    run('git', ['archive', '--format=tar', '-o', archive, commit, 'backend', 'sql', 'frontend',
      'vercel.json', '.python-version', 'requirements.txt', 'scripts/prepare-vercel.mjs']);
    run('tar', ['-xf', archive, '-C', temp]);
    run(process.execPath, [path.join(temp, 'scripts/prepare-vercel.mjs')]);
    const files = JSON.parse(fs.readFileSync(path.join(temp, '.artifacts/deployment/source-files.json'), 'utf8'));
    const payload = path.join(temp, 'deployment.json');
    fs.writeFileSync(payload, JSON.stringify({
      name: project, project: projectId, target: 'staging', files, meta: { releaseCommit: commit },
    }));
    deployment = api('/v13/deployments', '-X', 'POST', '--input', payload);
  } finally {
    fs.rmSync(temp, { recursive: true, force: true });
  }
  const id = deployment.id;
  if (!id) throw Error('Vercel 未返回部署 ID。');
  console.log('部署 ' + id + '，提交 ' + commit.slice(0, 10));
  const deadline = Date.now() + 20 * 60_000;
  let lastState;
  while (Date.now() < deadline) {
    deployment = api(endpoint + id);
    if (lastState !== deployment.readyState) console.log(deployment.readyState);
    lastState = deployment.readyState;
    if (['ERROR', 'CANCELED'].includes(lastState)) {
      throw Error('部署未完成：' + (deployment.errorMessage || lastState));
    }
    if (lastState === 'READY') {
      if (deployment.aliasError) throw Error('固定域名绑定失败。');
      const stable = api(endpoint + host);
      if (stable.id === id && stable.meta?.releaseCommit === commit) {
        console.log('发布完成：https://' + host);
        return;
      }
    }
    await delay(5000);
  }
  throw Error('等待部署或域名切换超时，部署 ID 为 ' + id);
}

release().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
