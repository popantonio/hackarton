import { execFile, execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const pipelineRoot = fileURLToPath(new URL('../', import.meta.url));
const python = process.platform === 'win32' ? 'python' : 'python3';
const worker = fileURLToPath(new URL('./fixture_worker.py', import.meta.url));
const args = (operation) => ['-B', '-X', 'utf8', worker, operation];
const options = {
  cwd: pipelineRoot, env: { ...process.env, PYTHONPATH: pipelineRoot },
  encoding: 'utf8', windowsHide: true, timeout: 30000,
};

export function seedDemo() {
  return JSON.parse(execFileSync(python, args('seed'), options));
}

function runWorker(operation, input) {
  return new Promise((resolveResult, reject) => {
    const child = execFile(python, args(operation), options, (error, output) => {
      if (error) return reject(error);
      try {
        resolveResult(JSON.parse(output));
      } catch (parseError) {
        reject(parseError);
      }
    });
    child.stdin.on('error', reject);
    child.stdin.end(input);
  });
}

export const importCsv = (bytes) => runWorker('upload', bytes);
export const simulate = (id, offer) => runWorker('scenario', JSON.stringify({ id, offer }));
