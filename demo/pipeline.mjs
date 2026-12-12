import { execFile, execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
export const pipelineRoot = existsSync(resolve(root, 'simulation/contracts.py'))
  ? root : resolve(root, '../hackarton-contracts');
const python = process.platform === 'win32' ? 'python' : 'python3';
const worker = fileURLToPath(new URL('./fixture_worker.py', import.meta.url));
const args = (operation) => ['-B', '-X', 'utf8', worker, operation];
const options = {
  cwd: pipelineRoot, env: { ...process.env, PYTHONPATH: pipelineRoot },
  encoding: 'utf8', windowsHide: true, timeout: 30000,
};

export function seedDemo() {
  if (!existsSync(resolve(pipelineRoot, 'simulation/fixtures/demo.json'))) {
    throw new Error('Shared fixtures are missing. Follow the organizer demo checkout instructions in README.md.');
  }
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
