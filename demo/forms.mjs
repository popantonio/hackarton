import { randomUUID } from 'node:crypto';
import { importCsv, parseAnnouncement } from './pipeline.mjs';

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

/** Show what the announcement parser understood without running the scenario. */
export class AnnouncementCheck extends FormError {
  constructor(details) {
    super('', 200, details);
  }
}

export async function uploadFile(req, workspace) {
  const files = selectedCsvFiles(await readForm(req, formLimit));
  const { report, panel } = await importCsv(files, workspace.read().profile.id);
  if (report.error) throw new FormError(report.error, 422, { report: report.accepted != null ? report : undefined });
  workspace.loadUpload({ id: randomUUID(), name: files.map((file) => file.name).join(' + '), report, panel });
}

function formText(form, key) {
  const value = form.get(key);
  return typeof value === 'string' ? value.trim() : '';
}

async function announcedOffer(form, announcement, details, announce, profile) {
  if (announcement.length > 2000) throw new FormError('Shorten the announcement to 2,000 characters.', 422, details);
  const result = await announce({ text: announcement, profile });
  details.understood = result.understood;
  if (form.get('intent') === 'check') throw new AnnouncementCheck(details);
  if (result.error) throw new FormError(result.error, 422, details);
  return result.offer;
}

export async function submitComparison(req, workspace, expectedUpload, announce = parseAnnouncement) {
  const form = await readForm(req, 16384);
  const drafts = ['A', 'B', 'C'].map((label, index) => ({
    label, announcement: formText(form, `announcement_${index}`),
  }));
  const details = { values: { drafts } };
  const filled = drafts.filter((draft) => draft.announcement);
  if (filled.length < 2) throw new FormError('Paste at least two announcement drafts to compare.', 422, details);
  const profile = workspace.read().profile.id;
  const offers = [];
  for (const draft of filled) {
    if (draft.announcement.length > 2000) throw new FormError(`Draft ${draft.label}: shorten it to 2,000 characters.`, 422, details);
    const result = await announce({ text: draft.announcement, profile });
    if (result.error) throw new FormError(`Draft ${draft.label}: ${result.error}`, 422, details);
    offers.push({ label: draft.label, offer: result.offer, understood: result.understood });
  }
  if (workspace.read().upload.id !== expectedUpload) throw new FormError('The active upload changed. Review it and submit again.', 409, details);
  workspace.runComparison(offers);
}

export async function submitScenario(req, workspace, expectedUpload, announce = parseAnnouncement) {
  const form = await readForm(req, 16384);
  const values = { announcement: formText(form, 'announcement') };
  const details = { values };
  if (!values.announcement) throw new FormError('Write the announcement you plan to publish.', 422, details);
  const offer = await announcedOffer(form, values.announcement, details, announce, workspace.read().profile.id);
  if (workspace.read().upload.id !== expectedUpload) throw new FormError('The active upload changed. Review it and submit again.', 409, details);
  workspace.runScenario(offer);
}
