import { comparison, overview, prediction } from './dashboard.mjs';
import { action, card, escape } from './html.mjs';

function percentage(value, numerator, denominator) {
  return value == null ? 'Unavailable' : `${value}% (${numerator} of ${denominator})`;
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

export function reportScreen({ scenario }) {
  if (scenario.status !== 'completed') return card('Report unavailable', '<p>Complete a scenario to review its results.</p>');
  const { report, offer } = scenario;
  const segments = report.segments.map((row) => segmentCard(row, offer.price_eur));
  return overview(scenario) + '<div class="explore">' + comparison(report) + prediction(report, offer.price_eur) + '</div>' +
    `<div class="detail-title"><h2>Inside the segments</h2><p>${modelNote(report.provider)} Price metrics use only stated amounts.</p></div>` +
    segments.join('') + card('Campaign approval',
    `<p>Use this scenario and its €${offer.price_eur} asking price for a private campaign.</p>
    ${action(`campaign/draft?run=${scenario.id}`, 'Approve as private draft')}`);
}
