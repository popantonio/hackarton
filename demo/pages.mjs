import { concepts, offerName } from './fixtures.mjs';

const screens = { upload: 'Upload', scenario: 'Scenario', campaign: 'Campaign' };
const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const escape = (value) => String(value).replace(/[&<>"']/g, (c) => entities[c]);

function action(path, label) {
  return `<form action="/${path}" method="post"><button>${escape(label)}</button></form>`;
}

function card(title, contents) {
  return `<section class="card"><h2>${escape(title)}</h2>${contents}</section>`;
}

function choice(title, detail, path, label) {
  return `<li class="choice"><div><strong>${escape(title)}</strong>
    <small>${escape(detail)}</small></div>${action(path, label)}</li>`;
}

function choices(items) {
  return `<ul class="choices">${items.join('')}</ul>`;
}

function next(path, label) {
  return `<a class="next" href="/${path}">${label} <span aria-hidden="true">→</span></a>`;
}

function importSummary({ accepted, skipped, errors }) {
  const rows = errors.map(({ line, reason }) => `<li>Line ${escape(line)} · ${escape(reason)}</li>`);
  const remaining = skipped > errors.length ? `<p>Showing the first ${errors.length} skipped rows.</p>` : '';
  return `<p>${accepted} accepted · ${skipped} skipped</p>${rows.length ? `<ul>${rows.join('')}</ul>` : ''}${remaining}`;
}

function feedback({ error }) {
  return error ? `<p class="error" role="alert">${escape(error)}</p>` : '';
}

function uploadScreen({ upload, samples }, problem) {
  const options = samples.map((item) => choice(item.name, item.sourceType,
    `upload/${item.id}`, `Load ${item.name.toLowerCase()}`));
  return card('Upload audience data', `<form class="entry" action="/upload/file" method="post" enctype="multipart/form-data">
      <label>Comments or livestream chat CSV<input name="csv" type="file" accept=".csv,text/csv" required></label>
      <small>Use a UTF-8 CSV up to 1 MiB with source_type and text columns. Timestamp is optional.</small>
      <button>Upload CSV</button></form>${feedback(problem)}${problem.report ? importSummary(problem.report) : ''}
      <details><summary>Use a sample upload</summary>${choices(options)}</details>`) +
    card('Active upload', `<h3>${escape(upload.name)}</h3>${importSummary(upload.report)}${next('scenario', 'Open scenario')}`);
}

function runStatus(scenario) {
  const { status, report } = scenario;
  if (status === 'pending') return next('scenario', 'Check run status');
  const counts = report ? `<p>${report.accounting.accepted} of ${report.overall.persona_count} simulated responses</p>` : '';
  if (status === 'failed') return counts + '<p>The run could not finish. Submit the scenario again to retry.</p>';
  return counts + action(`campaign/draft?run=${scenario.id}`, 'Approve as private draft');
}

function scenarioScreen({ upload, scenario }, problem) {
  const values = problem.values ?? {};
  const options = concepts.map((item) => choice(item.name, `€${item.priceEur} ticket`,
    `scenario/${item.id}?upload=${upload.id}`, `Run ${item.name}`));
  return card('Test a scenario', `<p>Active upload · ${escape(upload.name)}</p>
    <form class="entry" action="/scenario/run?upload=${upload.id}" method="post">
    <small>Enter a headliner, an event concept, or both.</small>
    <label>Headliner<input name="headliner" value="${escape(values.headliner ?? '')}"></label>
    <label>Event concept<input name="concept" value="${escape(values.concept ?? '')}"></label>
    <label>Ticket price (EUR)<input name="price_eur" inputmode="decimal" required value="${escape(values.price ?? '')}"></label>
    <button>Run scenario</button></form>${feedback(problem)}
    <details><summary>Use a sample scenario</summary>${choices(options)}</details>`) +
    card('Latest simulated run', `<span class="status">${escape(scenario.status)}</span>
      <h3>${escape(offerName(scenario.offer))}</h3><p>€${scenario.offer.price_eur} ticket · ${escape(scenario.upload.name)}</p>
      <small>Fixture mode uses a fixed synthetic panel and sample answers for every upload.</small>${runStatus(scenario)}`);
}

function campaignScreen({ campaign, emailPreview }) {
  const { offer, upload } = campaign.scenario;
  const preview = emailPreview
    ? `<h3>${escape(emailPreview.subject)}</h3><p>${escape(emailPreview.body)}</p>`
    : '<p>Generate a sample verification email for this draft. It stays in this workspace.</p>';
  return card('Campaign details', `<span class="status">${escape(campaign.status)}</span><h3>${escape(offerName(offer))}</h3>
    <dl><dt>Ticket price</dt><dd>€${offer.price_eur}</dd><dt>Audience upload</dt><dd>${escape(upload.name)}</dd>
    <dt>Reservation target</dt><dd>${campaign.target}</dd><dt>Deadline (UTC)</dt><dd>${campaign.deadline.toISOString().slice(0, 16).replace('T', ' ')}</dd></dl>`) +
    card('Local email preview', `${preview}${action(`campaign/email-preview?run=${campaign.scenario.id}`, 'Preview verification email')}`);
}

const renderScreen = { upload: uploadScreen, scenario: scenarioScreen, campaign: campaignScreen };

export function renderPage(screen, state, problem = {}) {
  const nav = Object.entries(screens).map(([id, name]) =>
    `<a href="/${id}"${id === screen ? ' aria-current="page"' : ''}>${name}</a>`).join('');
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${screens[screen]} · Fieldwork Festival</title><link rel="stylesheet" href="/style.css"></head>
<body><header><strong class="brand">Hackarton</strong><span>Organizer workspace</span></header>
<main><p class="workspace">Fieldwork Festival · Local demo</p><h1>${screens[screen]}</h1>
<nav aria-label="Workspace">${nav}</nav>${screen === 'campaign' ? feedback(problem) : ''}<div class="panels">${renderScreen[screen](state, problem)}</div></main></body></html>`;
}
