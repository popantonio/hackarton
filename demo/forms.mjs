import { randomUUID } from 'node:crypto';
import { importCsv } from './pipeline.mjs';

const fileLimit = 1024 * 1024;
const formLimit = 2 * fileLimit + 16384;

export class FormError extends Error {
  constructor(message, status = 422, details = {}) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

async function readForm(req, limit) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    size += chunk.length;
    if (size > limit) {
      req.resume();
      throw new FormError('The form is too large. Use a CSV up to 1 MiB or shorten the scenario.', 413);
    }
    chunks.push(chunk);
  }
  try {
    return await new Response(Buffer.concat(chunks), { headers: req.headers }).formData();
  } catch {
    throw new FormError('The form could not be read. Select the file or enter the scenario again.', 400);
  }
}

function selectedCsvFiles(form) {
  const files = form.getAll('csv');
  if (!files.length || files.length > 2) throw new FormError('Choose one or two UTF-8 CSV files.');
  for (const file of files) {
    if (!(file instanceof File) || !file.name) throw new FormError('Choose a UTF-8 CSV file.');
    if (file.size > fileLimit) throw new FormError('Choose CSV files up to 1 MiB each.', 413);
  }
  return files;
}

export async function uploadFile(req, workspace) {
  const files = selectedCsvFiles(await readForm(req, formLimit));
  const { report, panel } = await importCsv(files);
  if (report.error) throw new FormError(report.error, 422, { report: report.accepted != null ? report : undefined });
  workspace.loadUpload({ id: randomUUID(), name: files.map((file) => file.name).join(' + '), report, panel });
}

function formText(form, key) {
  const value = form.get(key);
  return typeof value === 'string' ? value.trim() : '';
}

export async function submitScenario(req, workspace, expectedUpload) {
  const form = await readForm(req, 16384);
  const headliner = formText(form, 'headliner');
  const concept = formText(form, 'concept');
  const price = formText(form, 'price_eur');
  const details = { values: { headliner, concept, price } };
  if (!headliner && !concept) throw new FormError('Enter a headliner, an event concept, or both.', 422, details);
  const decimal = price.replace(',', '.');
  const priceEur = Number(decimal);
  if (!/^(?:\d+|\d*\.\d{1,2})$/.test(decimal) || priceEur <= 0 || priceEur > 1e12) {
    throw new FormError('Enter a ticket price between €0.01 and €1,000,000,000,000 with at most two decimal places.', 422, details);
  }
  if (workspace.read().upload.id !== expectedUpload) throw new FormError('The active upload changed. Review it and submit again.', 409, details);
  workspace.runScenario({ headliner, concept, price_eur: priceEur });
}
