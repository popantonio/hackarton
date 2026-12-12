import { concepts, offerName } from './fixtures.mjs';
import { action, card, escape, next, percent } from './html.mjs';
import { reportScreen } from './report.mjs';
import { audienceMix } from './dashboard.mjs';

const screens = { upload: 'Upload', scenario: 'Scenario', report: 'Simulated report', compare: 'Compare', campaign: 'Campaign' };

function choice(title, detail, path, label) {
  return `<li class="choice"><div><strong>${escape(title)}</strong>
    <small>${escape(detail)}</small></div>${action(path, label)}</li>`;
}

function choices(items) {
  return `<ul class="choices">${items.join('')}</ul>`;
}

function importSummary({ accepted, skipped, errors }) {
  const rows = errors.map(({ filename, line, reason }) => `<li>${escape(filename)} · Line ${escape(line)} · ${escape(reason)}</li>`);
  const remaining = skipped > errors.length ? `<p>Showing the first ${errors.length} skipped rows.</p>` : '';
  return `<p>${accepted} accepted · ${skipped} skipped</p>${rows.length ? `<ul>${rows.join('')}</ul>` : ''}${remaining}`;
}

function feedback({ error }) {
  return error ? `<p class="error" role="alert">${escape(error)}</p>` : '';
}

function festivalCard({ profile, festivals }) {
  const items = festivals.map((item) => {
    const when = `${item.location} · ${item.dates.start} to ${item.dates.end}`;
    return item.id === profile.id
      ? `<li class="choice current"><div><strong>${escape(item.name)}</strong><small>${escape(when)}</small></div><span class="status">Selected</span></li>`
      : choice(item.name, when, `upload/festival-${item.id}`, 'Choose');
  });
  return card('Festival', `<p>Uploads, artist matching, announcements and model prices use the selected festival profile. Each festival keeps its own upload and latest run.</p>${choices(items)}`);
}

function uploadScreen({ upload, samples, profile, festivals }, problem) {
  const options = samples.map((item) => choice(item.name, item.sourceType,
    `upload/${item.id}`, `Load ${item.name.toLowerCase()}`));
  return festivalCard({ profile, festivals }) + card('Upload audience data', `<form class="entry" action="/upload/file" method="post" enctype="multipart/form-data">
      <label>Comments or livestream chat CSVs<input name="csv" type="file" accept=".csv,text/csv" multiple required></label>
      <small>Choose one or two UTF-8 CSV files, up to 1 MiB each. Accepted rows from each file contribute to the panel. Include source_type and text. Timestamp is optional.</small>
      <button>Upload CSV</button></form>${feedback(problem)}${problem.report ? importSummary(problem.report) : ''}
      <details><summary>Use a sample upload</summary>${choices(options)}</details>`) +
    card('Active upload', `<h3>${escape(upload.name)}</h3>${importSummary(upload.report)}${audienceMix(upload.panel)}${next('scenario', 'Open scenario')}`);
}

function runStatus(scenario) {
  const { status, report } = scenario;
  if (status === 'pending') return '<div class="run-pulse" aria-hidden="true"></div>' + next('scenario', 'Check run status');
  const counts = report ? `<p>${report.accounting.accepted} of ${report.overall.persona_count} simulated responses</p>` : '';
  if (status === 'failed') return counts + '<p>The run could not finish. Submit the scenario again to retry.</p>';
  return counts + next('report', 'Review simulated report');
}

function money(value) {
  return `€${Number(value).toFixed(2).replace(/\.00$/, '')}`;
}

function priceExplanation(u) {
  if (u.price_basis === 'named') return `${money(u.price_eur)}, the lowest price in the text`;
  if (u.price_basis === 'change') {
    const sign = u.price_change_eur >= 0 ? '+' : '−';
    return `${money(u.price_eur)} = current ${money(u.current_price_eur)} ${sign} ${money(Math.abs(u.price_change_eur))}`;
  }
  return `${money(u.price_eur)}, the current price (the text names none)`;
}

function understoodSummary(understood) {
  if (!understood) return '';
  const unlisted = understood.unlisted_artists ?? [];
  const names = [...understood.artists.map(escape), ...unlisted.map((name) => `${escape(name)} <small>(not in this lineup)</small>`)];
  const prices = understood.prices.length
    ? understood.prices.map((p) => {
      const amount = p.currency === '%' ? `${p.amount}%` : p.currency === 'EUR' ? `€${p.amount}` : `${p.amount} lei (€${p.price_eur})`;
      return p.kind === 'set' ? amount : `${p.kind === 'increase' ? 'up' : 'down'} ${amount}`;
    }).join(', ')
    : 'none';
  return `<section class="understood" aria-label="What the announcement says"><h3>Understood from the announcement</h3>
    <dl><dt>Type</dt><dd>${escape(understood.type.replace('_', ' '))}</dd>
    <dt>Headliner</dt><dd>${understood.headliner ? escape(understood.headliner) : 'none named'}</dd>
    <dt>Artists</dt><dd>${names.length ? names.join(', ') : 'none recognized'}</dd>
    <dt>Prices</dt><dd>${escape(prices)}</dd>
    <dt>Ticket price used</dt><dd>${escape(priceExplanation(understood))}</dd></dl>
    <small>Edit the text and check again until this matches what you mean.</small></section>`;
}

function scenarioScreen({ upload, scenario, profile }, problem) {
  const values = problem.values ?? {};
  const options = concepts.map((item) => choice(item.name, `€${item.priceEur} ticket`,
    `scenario/${item.id}?upload=${upload.id}`, `Run ${item.name}`));
  return card('Test a scenario', `<p>Active upload · ${escape(upload.name)}</p>
    <form class="entry" action="/scenario/run?upload=${upload.id}" method="post">
    <label>Announcement draft<textarea name="announcement" rows="6" maxlength="2000" required placeholder="Write the post as you plan to publish it, in Romanian or English. For example: Travis Scott is coming to ${escape(profile.name)}! Prices go up by 15 euros.">${escape(values.announcement ?? '')}</textarea></label>
    <small>Name artists and prices the way fans would read them: a price (1.203 lei, 182€), a change (up by 15 euros, 20% off) or nothing, which keeps the current price.</small>
    ${understoodSummary(problem.understood)}
    <div class="form-actions"><button name="intent" value="run">Run scenario</button>
    <button name="intent" value="check" class="secondary">Check announcement</button></div></form>${feedback(problem)}
    <details><summary>Use a sample scenario</summary>${choices(options)}</details>`) +
    card('Latest simulated run', `<span class="status">${escape(scenario.status)}</span>
      <h3>${escape(offerName(scenario.offer))}</h3><p>€${scenario.offer.price_eur} ticket · ${escape(scenario.upload.name)}${scenario.offer.announcement_text ? ' · from an announcement' : ''}</p>
      <small>New runs use the active upload to generate 2,000 personas, and choice-v2 answers for each one, reacting to the price, the artists named and each fan's traits.</small>${runStatus(scenario)}`);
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
    card('Local email preview', `${preview}${action(`campaign/email-preview?run=${campaign.run_id}`, 'Preview verification email')}`);
}

function utcTime(deadline) {
  return new Date(deadline).toISOString().slice(0, 16).replace('T', ' ');
}

export function renderPublicCampaign(offer) {
  const name = escape(offerName(offer));
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>${name} · AI, Please!</title><link rel="stylesheet" href="/style.css"></head>
    <body><header><strong class="brand">AI, Please!</strong></header><main><h1>${name}</h1>
    ${card('Published campaign', `<dl><dt>Ticket price</dt><dd>€${offer.price_eur}</dd>
      <dt>Reservation target</dt><dd>${offer.target}</dd><dt>Deadline (UTC)</dt><dd>${utcTime(offer.deadline)}</dd></dl>`)}
    </main></body></html>`;
}

const signed = (value) => (value > 0 ? '+' : '') + Math.round(value * 10) / 10;

function metricCells(drafts, read, unit) {
  const base = read(drafts[0]);
  return drafts.map((draft, index) => {
    const value = read(draft);
    if (value == null) return '<td>Unavailable</td>';
    const shown = unit === '€' ? `€${value}` : unit === '%' ? percent(value) : `${value}${unit}`;
    const delta = index && base != null ? ` <small class="delta">(${signed(value - base)})</small>` : '';
    return `<td>${shown}${delta}</td>`;
  }).join('');
}

function comparisonTable(comparison) {
  const drafts = comparison.drafts;
  if (comparison.status === 'pending') return '<div class="run-pulse" aria-hidden="true"></div>' + next('compare', 'Check comparison status');
  if (comparison.status === 'failed') return '<p>At least one draft could not finish. Submit the comparison again to retry.</p>';
  const head = drafts.map((d) => `<th scope="col">Draft ${d.label}<small>${escape(offerName(d.offer))} · €${d.offer.price_eur}</small></th>`).join('');
  const objections = drafts.map((d) => `<td>${d.report.overall.objections.slice(0, 2).map((o) => `${escape(o.category)} (${o.count})`).join(', ') || 'None'}</td>`).join('');
  const verdicts = drafts.map((d) => `<td><strong>${escape(d.report.verdict?.verdict ?? '–')}</strong></td>`).join('');
  return `<table class="compare-table"><thead><tr><th scope="col">Same panel, same seed</th>${head}</tr></thead><tbody>
    <tr><th scope="row">Verdict</th>${verdicts}</tr>
    <tr><th scope="row">Score</th>${metricCells(drafts, (d) => d.report.verdict?.score, '')}</tr>
    <tr><th scope="row">Favorable support</th>${metricCells(drafts, (d) => d.report.overall.hype_pct, '%')}</tr>
    <tr><th scope="row">Willing to pay the price</th>${metricCells(drafts, (d) => d.report.overall.at_or_above_pct, '%')}</tr>
    <tr><th scope="row">Median willingness to pay</th>${metricCells(drafts, (d) => d.report.overall.median_wtp_eur, '€')}</tr>
    <tr><th scope="row">Top objections</th>${objections}</tr></tbody></table>
    <small>Differences are against draft A. Every draft ran on ${escape(comparison.upload.name)} with the same model seed, so the differences come from the drafts.</small>`;
}

function compareScreen({ upload, comparison, profile }, problem) {
  const drafts = problem.values?.drafts ?? [];
  const fields = ['A', 'B', 'C'].map((label, index) => `<fieldset class="draft"><legend>Draft ${label}${index === 2 ? ' (optional)' : ''}</legend>
    <label>Announcement<textarea name="announcement_${index}" rows="4" maxlength="2000">${escape(drafts[index]?.announcement ?? '')}</textarea></label></fieldset>`).join('');
  return card('Compare announcements', `<p>Active upload · ${escape(upload.name)} · ${escape(profile.name)}</p>
    <form class="entry compare-form" action="/compare/run?upload=${upload.id}" method="post"><div class="drafts">${fields}</div>
    <button>Compare drafts</button></form>${feedback(problem)}`) +
    card('Side by side', comparison ? comparisonTable(comparison) : '<p>Paste two or three drafts to see them side by side.</p>');
}

const renderScreen = { upload: uploadScreen, scenario: scenarioScreen, report: reportScreen, compare: compareScreen, campaign: campaignScreen };

export function renderPage(screen, state, problem = {}) {
  const nav = Object.entries(screens).map(([id, name], index) =>
    `<a href="/${id}"${id === screen ? ' aria-current="page"' : ''}><b aria-hidden="true">0${index + 1}</b>${name}</a>`).join('');
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${screens[screen]} · ${escape(state.workspaceName)} · AI, Please!</title><link rel="stylesheet" href="/style.css"></head>
<body><header class="mast"><div class="mast-inner"><div class="brand"><i class="brand-mark" aria-hidden="true">≋</i>AI, Please!</div>
<span class="mast-label">Organizer workspace</span><span class="local"><i></i>Local demo</span></div></header>
<main><nav aria-label="Workspace">${nav}</nav><div class="page-title"><div><p class="workspace">${escape(state.workspaceName)} / ${escape(state.profile.name)}</p><h1>${screens[screen]}</h1></div>
${screen === 'report' ? '<a class="quiet-action" href="/scenario">New scenario <span aria-hidden="true">↗</span></a>' : ''}</div>
${screen === 'campaign' ? feedback(problem) : ''}<div class="panels ${screen}">${renderScreen[screen](state, problem)}</div></main><script defer src="/prediction.js"></script></body></html>`;
}
