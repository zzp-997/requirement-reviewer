// Prepare reviewed source files for an API deployment. Never packages credentials or data.
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const files = [];
function walk(relative) {
  for (const entry of fs.readdirSync(path.join(root, relative), { withFileTypes: true })) {
    if (entry.name === '__pycache__') continue;
    const name = path.posix.join(relative, entry.name);
    if (entry.isDirectory()) walk(name);
    else if (!entry.name.endsWith('.pyc')) files.push(name);
  }
}
for (const directory of ['backend', 'sql', 'frontend/src', 'frontend/public']) walk(directory);
files.push('vercel.json', '.python-version', 'requirements.txt',
  'frontend/package.json', 'frontend/package-lock.json', 'frontend/vite.config.js',
  'frontend/index.html', 'frontend/.prettierrc.json');
const manifest = [], payload = [];
for (const file of files.sort()) {
  if (file.split('/').some(segment => /^\.env(?:\.|$)/.test(segment)) ||
      /^(?:knowledge|evals|\.artifacts|\.tools|\.venv)\//.test(file)) {
    throw new Error('Excluded file in deployment source: ' + file);
  }
  const absolute = path.join(root, file);
  if (fs.lstatSync(absolute).isSymbolicLink()) throw new Error('Deployment sources must not be symlinks.');
  const body = fs.readFileSync(absolute);
  manifest.push({ file, size: body.length, sha256: createHash('sha256').update(body).digest('hex') });
  payload.push({ file, data: body.toString('base64'), encoding: 'base64' });
}
const output = path.join(root, '.artifacts/deployment');
fs.mkdirSync(output, { recursive: true });
fs.writeFileSync(path.join(output, 'source-files.json'), JSON.stringify(payload));
fs.writeFileSync(path.join(output, 'source-manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
console.log(JSON.stringify({ files: files.length, bytes: manifest.reduce((sum, file) => sum + file.size, 0),
  output: '.artifacts/deployment', credentialsAndBusinessDataExcluded: true }));
