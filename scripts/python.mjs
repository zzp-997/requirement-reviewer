import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// 离线预览和测试使用本项目根目录的Python环境。
// 使用解释器的完整路径，因此无需先激活环境，也不会误用系统Python。
const python = fileURLToPath(new URL(process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python', import.meta.url));
if (!existsSync(python)) {
  console.error('未找到Python环境，请从项目根目录执行 python -m venv .venv；文档预览只使用标准库；Embedding和存储命令还需安装根目录requirements.txt。');
  process.exit(1);
}
// 后续参数原样交给Python；npm命令从项目根目录运行，保证backend包可被导入。
const child = spawn(python, process.argv.slice(2), {
  stdio: 'inherit', windowsHide: true,
  env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
});
child.on('exit', code => { process.exitCode = code ?? 1; });
child.on('error', () => { console.error('Python 启动失败。'); process.exitCode = 1; });
