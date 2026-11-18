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
function vercel(...args) {
  return run(process.execPath, [
    process.env.npm_execpath, 'exec', '--yes', '--package=vercel@66.0.0', '--',
    'vercel', ...args,
  ], true);
}
function api(endpoint) {
  return JSON.parse(vercel('api', endpoint + '?teamId=' + teamId, '--raw'));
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
  let id;
  try {
    const archive = path.join(temp, 'snapshot.tar');
    run('git', ['archive', '--format=tar', '-o', archive, commit, 'backend', 'sql', 'frontend',
      'vercel.json', '.python-version', 'requirements.txt', 'scripts/prepare-vercel.mjs']);
    run('tar', ['-xf', archive, '-C', temp]);
    run(process.execPath, [path.join(temp, 'scripts/prepare-vercel.mjs')]);
    const manifest = JSON.parse(fs.readFileSync(path.join(temp, '.artifacts/deployment/source-manifest.json'), 'utf8'));
    const source = path.join(temp, 'upload');
    for (const { file } of manifest) {
      const dest = path.join(source, file);
      fs.mkdirSync(path.dirname(dest), { recursive: true });
      fs.copyFileSync(path.join(temp, file), dest);
    }
    process.env.VERCEL_ORG_ID = teamId;
    process.env.VERCEL_PROJECT_ID = projectId;
    // The CLI streams source files and waits for the protected preview to finish building.
    const result = JSON.parse(vercel('deploy', '--cwd', source, '--environment', 'preview', '--yes', '--format', 'json',
      '--scope', 'zzp-997s-projects', '--meta', 'releaseCommit=' + commit));
    const created = result.deployment ?? result;
    const deployment = api(endpoint + created.id);
    if (deployment.projectId !== projectId || deployment.readyState !== 'READY' ||
        deployment.meta?.releaseCommit !== commit) throw Error('新部署的状态或提交号不匹配。');
    id = deployment.id;
    console.log('部署已就绪：' + id);
    vercel('alias', 'set', deployment.url, host, '--scope', 'zzp-997s-projects');
  } finally {
    try {
      fs.rmSync(temp, { recursive: true, force: true, maxRetries: 6, retryDelay: 200 });
    } catch (error) {
      console.warn('临时发布目录待清理：' + temp + ' (' + error.code + ')');
    }
  }
  for (let attempt = 0; attempt < 12; attempt++) {
    const stable = api(endpoint + host);
    if (stable.id === id && stable.meta?.releaseCommit === commit) {
      console.log('发布完成：https://' + host);
      return;
    }
    await delay(5000);
  }
  throw Error('新部署已就绪，但尚未验证固定域名切换。部署 ID 为 ' + id);
}

release().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
