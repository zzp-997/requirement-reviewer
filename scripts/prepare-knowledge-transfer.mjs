// Explicit private transfer packaging. Ordinary deployment never includes data.
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const [bundlePath, expectedHash] = process.argv.slice(2);
if (!bundlePath || !/^[a-f0-9]{64}$/.test(expectedHash ?? '')) {
  throw new Error('Usage: node scripts/prepare-knowledge-transfer.mjs <private bundle> <sha256>');
}
const absolute = fs.realpathSync(path.resolve(root, bundlePath));
const relative = path.relative(path.join(root, '.artifacts/migration'), absolute);
if (relative.startsWith('..') || path.isAbsolute(relative) || !absolute.endsWith('.json.gz')) {
  throw new Error('Bundle must be a private .artifacts/migration/*.json.gz file.');
}
const body = fs.readFileSync(absolute);
if (createHash('sha256').update(body).digest('hex') !== expectedHash) {
  throw new Error('Private bundle digest mismatch.');
}
execFileSync(process.execPath, [path.join(root, 'scripts/prepare-vercel.mjs')], { cwd: root });
const output = path.join(root, '.artifacts/deployment');
const files = JSON.parse(fs.readFileSync(path.join(output, 'source-files.json'), 'utf8'));
const configFile = files.find(file => file.file === 'vercel.json');
const config = JSON.parse(Buffer.from(configFile.data, 'base64').toString('utf8'));
const privatePath = 'migration-private/registered-knowledge.json.gz';
config.services.backend.buildCommand +=
  ` && python -m backend.cloud_migration import --bundle ${privatePath} --sha256 ${expectedHash} --execute`;
configFile.data = Buffer.from(JSON.stringify(config)).toString('base64');
files.push({ file: privatePath, data: body.toString('base64'), encoding: 'base64' });
fs.writeFileSync(path.join(output, 'knowledge-transfer-files.json'), JSON.stringify(files));
const manifest = files.map(file => {
  const bytes = Buffer.from(file.data, 'base64');
  return { file: file.file, size: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') };
});
fs.writeFileSync(path.join(output, 'knowledge-transfer-manifest.json'), JSON.stringify(manifest, null, 2));
console.log(JSON.stringify({ files: files.length, bundleDigest: expectedHash,
  bytes: manifest.reduce((sum, file) => sum + file.size, 0),
  privateTransferOnly: true, credentialsExcluded: true, runtimeBundleExcludesMigration: true }));
