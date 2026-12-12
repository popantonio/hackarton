import { comparison, overview, prediction } from './dashboard.mjs';
import { action, card, escape, percent } from './html.mjs';

function percentage(value, numerator, denominator) {
  return value == null ? 'Unavailable' : `${percent(value)} (${numerator} of ${denominator})`;
}

function objections({ objections, support_count }) {
  if (!support_count) return '<p>Unavailable</p>';
  if (!objections.length) return '<p>None reported</p>';
  const items = objections.map(({ category, count }) => `<li>${escape(category)} (${count})</li>`);
  return `<ol>${items.join('')}</ol>`;
}

function segmentCard(segment, price) {
  const hype = percentage(segment.hype_pct, segment.favorable_count, segment.support_count);
  const atPrice = percentage(segment.at_or_above_pct, segment.at_or_above_count, segment.price_count);
  const median = segment.median_wtp_eur == null ? 'Unavailable' : `€${segment.median_wtp_eur}`;
  return card(segment.segment_id, `<p>${segment.support_count} of ${segment.persona_count} simulated responses</p>
    <dl><dt>Hype (favorable support)</dt><dd>${hype}</dd>
    <dt>Median willingness to pay</dt><dd>${median}</dd>
    <dt>Stated price responses</dt><dd>${segment.price_count}</dd>
    <dt>Willing to pay €${price} or more</dt><dd>${atPrice}</dd></dl>
    <h3>Ranked objections</h3>${objections(segment)}`);
}

const models = {
  'choice-v1': 'Answers come from choice-v1, an uncalibrated model. Each persona has an assumed budget around €60 that drops for streams and value fans and rises for lineup fans when a headliner is named. Treat the results as directional.',
  'choice-v2': 'Answers come from choice-v2, an uncalibrated model. Budgets start from the festival price and shift with each fan\'s price sensitivity, engagement and whether the offer names artists they mentioned. Treat the results as directional.',
  fixture: 'Fixture runs replay sample answers and ignore the offer.',
};

function modelNote(provider) {
  return escape(models[provider] ?? `Answers come from ${provider}.`);
}

const parts = {
  support: 'Favorable support',
  at_price: 'Willing to pay the asking price',
  core_support: 'Support among repeat fans and superfans',
};

function withRange(value, range) {
  if (value == null) return 'Unavailable';
  return range ? `${percent(value)} <small>(95% range ${range[0]}–${range[1]})</small>` : percent(value);
}

export function verdictCard(verdict) {
  if (!verdict) return '';
  const rows = Object.entries(parts).map(([key, label]) => {
    const part = verdict.components[key];
    return `<dt>${label} <small>weight ${Math.round(part.weight * 100)}%</small></dt><dd>${withRange(part.value, part.range)}</dd>`;
  }).join('');
  const { go_score: go, go_lower_bound: lower, no_go_below: noGo } = verdict.thresholds;
  const tone = { GO: 'go', REVISE: 'revise', 'NO-GO': 'no-go' }[verdict.verdict];
  return `<section class="card verdict verdict-${tone}"><div class="kicker"><i></i> Decision</div>
    <h2>${escape(verdict.verdict)}</h2>
    <p class="verdict-score">Score <strong>${verdict.score}</strong> of 100 <small>(95% range ${verdict.range[0]}–${verdict.range[1]}, from ${verdict.author_count} real authors)</small></p>
    <dl>${rows}</dl>
    <p class="assumption">GO needs a score of at least ${go} and a range starting at ${lower} or more. NO-GO is below ${noGo}. Everything else is REVISE. These thresholds and weights are assumptions, not a sales forecast.</p>
    <small>${escape(verdict.method)}</small>
    ${verdict.warning ? `<p class="warning" role="note">${escape(verdict.warning)}</p>` : ''}</section>`;
}

function bar(value, label) {
  const width = value == null ? 0 : Math.max(0, Math.min(100, value));
  return `<div class="track" title="${label}"><i style="width:${width}%"></i></div><b>${value == null ? '–' : percent(value)}</b>`;
}

export function leversCard(levers) {
  if (!levers) return '';
  const rows = levers.sweep.map((row) => `<div class="sweep-row${row.current ? ' current' : ''}">
    <span>€${row.price_eur}${row.current ? ' <small>now</small>' : ''}</span>${bar(row.support_pct, 'Favorable support')}${bar(row.at_price_pct, 'Willing to pay')}
    <em>${row.score ?? '–'}</em></div>`).join('');
  const list = levers.levers.length
    ? `<ol class="levers">${levers.levers.map((lever) => `<li>${escape(lever.text)}</li>`).join('')}</ol>`
    : '<p>No single change in this sweep improves the score.</p>';
  return `<section class="card sweep"><div class="kicker"><i></i> What would change the answer</div><h2>Price sweep and top levers</h2>
    <div class="sweep-head"><span>Price</span><span>Favorable support</span><span></span><span>Willing to pay</span><span></span><em>Score</em></div>
    ${rows}<h3>Top levers</h3>${list}<small>${escape(levers.note)}</small></section>`;
}

export function reactionsCard(reactions) {
  if (!reactions?.length) return '';
  const items = reactions.map((group) => `<li><strong>${percent(group.favorable_pct)}</strong> <span>${escape(group.text)}</span></li>`).join('');
  return `<section class="card reactions"><div class="kicker"><i></i> Fan types</div><h2>How each kind of fan reacts</h2>
    <ul>${items}</ul><small>Groups combine segment, how often the fans commented and the language they wrote in. Each sentence is built from that group's simulated numbers; no fan comment is quoted.</small></section>`;
}

export function reportScreen({ scenario }) {
  if (scenario.status !== 'completed') return card('Report unavailable', '<p>Complete a scenario to review its results.</p>');
  const { report, offer } = scenario;
  const segments = report.segments.map((row) => segmentCard(row, offer.price_eur));
  return overview(scenario) + verdictCard(report.verdict) + leversCard(report.levers) + reactionsCard(report.reactions) + '<div class="explore">' + comparison(report) + prediction(report, offer.price_eur) + '</div>' +
    `<div class="detail-title"><h2>Inside the segments</h2><p>${modelNote(report.provider)} Price metrics use only stated amounts.</p></div>` +
    segments.join('') + card('Campaign approval',
    `<p>Use this scenario and its €${offer.price_eur} asking price for a private campaign.</p>
    ${action(`campaign/draft?run=${scenario.id}`, 'Approve as private draft')}`);
}
