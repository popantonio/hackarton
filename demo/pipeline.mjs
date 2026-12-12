import { execFile, execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const pipelineRoot = fileURLToPath(new URL('../', import.meta.url));
const python = process.platform === 'win32' ? 'python' : 'python3';
const worker = fileURLToPath(new URL('./fixture_worker.py', import.meta.url));
const args = (operation) => ['-B', '-X', 'utf8', worker, operation];
const options = {
  cwd: pipelineRoot, env: { ...process.env, PYTHONPATH: pipelineRoot },
  // Panels with persona traits exceed the 1 MiB default output buffer.
  encoding: 'utf8', windowsHide: true, timeout: 30000, maxBuffer: 64 * 1024 * 1024,
};

export function seedDemo() {
  return JSON.parse(execFileSync(python, args('seed'), options));
}

export function listProfiles() {
  return JSON.parse(execFileSync(python, args('profiles'), options));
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

export async function importCsv(files, profile) {
  const sources = await Promise.all(files.map(async (file) => ({
    name: file.name, data: Buffer.from(await file.arrayBuffer()).toString('base64'),
  })));
  return runWorker('upload', JSON.stringify({ files: sources, profile }));
}

export const parseAnnouncement = (request) => runWorker('announce', JSON.stringify(request));

export const simulate = (id, offer, panel, profile) => runWorker('scenario', JSON.stringify({ id, offer, panel, profile }));
