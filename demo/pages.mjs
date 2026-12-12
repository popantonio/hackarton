import { concepts, uploads } from './fixtures.mjs';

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

function uploadScreen({ upload }) {
  const options = uploads.map((item) => choice(item.name, item.sourceType,
    `upload/${item.id}`, `Load ${item.name.toLowerCase()}`));
  const rows = upload.messages.map((line) => `<li>${escape(line)}</li>`).join('');
  return card('Sample uploads', choices(options)) +
    card('Active upload', `<h3>${escape(upload.name)}</h3><p>${upload.messages.length} sample rows</p>
      <ul class="messages">${rows}</ul>${next('scenario', 'Open scenario')}`);
}

function scenarioScreen({ upload, scenario }) {
  const options = concepts.map((item) => choice(item.name, `€${item.priceEur} ticket`,
    `scenario/${item.id}?upload=${upload.id}`, `Run ${item.name}`));
  return card('Run a fixture scenario', `<p>Active upload · ${escape(upload.name)}</p>${choices(options)}`) +
    card('Latest simulated run', `<span class="status">${escape(scenario.status)}</span>
      <h3>${escape(scenario.concept.name)}</h3><p>€${scenario.concept.priceEur} ticket · ${escape(scenario.upload.name)}</p>
      ${action(`campaign/draft?run=${scenario.id}`, 'Approve as private draft')}`);
}

function campaignScreen({ campaign, emailPreview }) {
  const { concept, upload } = campaign.scenario;
  const preview = emailPreview
    ? `<h3>${escape(emailPreview.subject)}</h3><p>${escape(emailPreview.body)}</p>`
    : '<p>Generate a sample verification email for this draft. It stays in this workspace.</p>';
  return card('Campaign details', `<span class="status">${escape(campaign.status)}</span><h3>${escape(concept.name)}</h3>
    <dl><dt>Ticket price</dt><dd>€${concept.priceEur}</dd><dt>Audience upload</dt><dd>${escape(upload.name)}</dd>
    <dt>Reservation target</dt><dd>${campaign.target}</dd><dt>Deadline (UTC)</dt><dd>${campaign.deadline.toISOString().slice(0, 16).replace('T', ' ')}</dd></dl>`) +
    card('Local email preview', `${preview}${action(`campaign/email-preview?run=${campaign.scenario.id}`, 'Preview verification email')}`);
}

const renderScreen = { upload: uploadScreen, scenario: scenarioScreen, campaign: campaignScreen };

export function renderPage(screen, state) {
  const nav = Object.entries(screens).map(([id, name]) =>
    `<a href="/${id}"${id === screen ? ' aria-current="page"' : ''}>${name}</a>`).join('');
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${screens[screen]} · Fieldwork Festival</title><link rel="stylesheet" href="/style.css"></head>
<body><header><strong class="brand">Hackarton</strong><span>Organizer workspace</span></header>
<main><p class="workspace">Fieldwork Festival · Local demo</p><h1>${screens[screen]}</h1>
<nav aria-label="Workspace">${nav}</nav><div class="panels">${renderScreen[screen](state)}</div></main></body></html>`;
}
