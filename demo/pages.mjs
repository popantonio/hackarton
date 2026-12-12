import { concepts, offerName, uploads } from './fixtures.mjs';
import { action, card, escape, next } from './html.mjs';
import { reportScreen } from './report.mjs';

const screens = { upload: 'Upload', scenario: 'Scenario', report: 'Simulated report', campaign: 'Campaign' };

function choice(title, detail, path, label) {
  return `<li class="choice"><div><strong>${escape(title)}</strong>
    <small>${escape(detail)}</small></div>${action(path, label)}</li>`;
}

function choices(items) {
  return `<ul class="choices">${items.join('')}</ul>`;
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
      <h3>${escape(offerName(scenario.offer))}</h3><p>€${scenario.offer.price_eur} ticket · ${escape(scenario.upload.name)}</p>
      ${next('report', 'Review simulated report')}`);
}

function campaignScreen({ campaign, emailPreview, publicLink }) {
  if (!campaign) return card('No campaign yet', `<p>Review a completed scenario and approve it to create a private draft.</p>${next('report', 'Review simulated report')}`);
  const isDraft = campaign.status === 'draft';
  const control = isDraft ? action(`campaign/publish?id=${campaign.id}`, 'Publish campaign')
    : `<a class="next" href="${escape(publicLink(campaign.public_slug))}">Open public campaign</a>`;
  const preview = emailPreview
    ? `<h3>${escape(emailPreview.subject)}</h3><p>${escape(emailPreview.body)}</p>`
    : '<p>Generate a sample verification email for this campaign. It stays in this workspace.</p>';
  const status = isDraft ? 'Private draft' : campaign.status;
  return card('Campaign details', `<span class="status">${escape(status)}</span><h3>${escape(offerName(campaign.scenario))}</h3>
    <dl><dt>Ticket price</dt><dd>€${campaign.price_eur}</dd><dt>Audience upload</dt><dd>${escape(campaign.uploadName)}</dd>
    <dt>Reservation target</dt><dd>${campaign.target}</dd><dt>Deadline (UTC)</dt><dd>${utcTime(campaign.deadline)}</dd></dl>${control}`) +
    card('Local email preview', `${preview}${action(`campaign/email-preview?run=${campaign.scenario.id}`, 'Preview verification email')}`);
}

function utcTime(deadline) {
  return new Date(deadline).toISOString().slice(0, 16).replace('T', ' ');
}

export function renderPublicCampaign(offer) {
  const name = escape(offerName(offer));
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>${name} · Hackarton</title><link rel="stylesheet" href="/style.css"></head>
    <body><header><strong class="brand">Hackarton</strong></header><main><h1>${name}</h1>
    ${card('Published campaign', `<dl><dt>Ticket price</dt><dd>€${offer.price_eur}</dd>
      <dt>Reservation target</dt><dd>${offer.target}</dd><dt>Deadline (UTC)</dt><dd>${utcTime(offer.deadline)}</dd></dl>`)}
    </main></body></html>`;
}

const renderScreen = { upload: uploadScreen, scenario: scenarioScreen, report: reportScreen, campaign: campaignScreen };

export function renderPage(screen, state) {
  const nav = Object.entries(screens).map(([id, name]) =>
    `<a href="/${id}"${id === screen ? ' aria-current="page"' : ''}>${name}</a>`).join('');
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${screens[screen]} · Fieldwork Festival</title><link rel="stylesheet" href="/style.css"></head>
<body><header><strong class="brand">Hackarton</strong><span>Organizer workspace</span></header>
<main><p class="workspace">Fieldwork Festival · Local demo</p><h1>${screens[screen]}</h1>
<nav aria-label="Workspace">${nav}</nav><div class="panels ${screen}">${renderScreen[screen](state)}</div></main></body></html>`;
}
