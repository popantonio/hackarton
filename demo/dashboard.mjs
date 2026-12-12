import { escape } from './html.mjs';
import { offerName } from './fixtures.mjs';

const number = new Intl.NumberFormat('en');
const display = (value, suffix = '') => value == null ? 'Unavailable' : number.format(value) + suffix;

function metric(label, value, detail, symbol, accent) {
  return `<article class="metric ${accent}"><div class="metric-label"><span class="metric-icon" aria-hidden="true">${symbol}</span>${label}</div>
    <strong>${value}</strong><small>${detail}</small></article>`;
}

export function overview({ offer, upload, report }) {
  const { overall, segments } = report;
  const hero = `<section class="festival-hero"><div class="hero-copy"><span class="tag"><i></i> Scenario complete</span>
    <h2>${escape(offerName(offer))}</h2><p>€${offer.price_eur} ticket · ${escape(upload.name)}</p>
    <p>${overall.support_count} of ${overall.persona_count} simulated responses across ${segments.length} segments.</p></div></section>`;
  return hero + `<div class="metrics">` +
    metric('Favorable support', display(overall.hype_pct, '%'), `${number.format(overall.favorable_count)} of ${number.format(overall.support_count)} support responses`, '↗', 'lime') +
    metric('Median willingness to pay', overall.median_wtp_eur == null ? 'Unavailable' : '€' + display(overall.median_wtp_eur), `${number.format(overall.price_count)} stated prices`, '€', 'apricot') +
    metric('Simulated responses', display(overall.support_count), `Across ${segments.length} audience segments`, '≋', 'lilac') + '</div>';
}

function bars(segments, field, label) {
  return `<div class="bar-series" aria-label="${label}">${segments.map(row => {
    const value = row[field];
    const track = value == null ? '' : `<i style="width:${value}%"></i>`;
    return `<div class="bar-row"><span>${escape(row.segment_id)}</span><div class="track">${track}</div><b>${display(value, '%')}</b></div>`;
  }).join('')}<div class="axis"><span>0%</span><span>50%</span><span>100%</span></div></div>`;
}

export function comparison({ segments }) {
  return `<section class="card comparison"><div class="kicker"><i></i> Audience signals</div><h2>Segment breakdown</h2>
    <fieldset class="chart-controls"><legend class="sr-only">Compare segments by</legend>
    <input id="support-mode" type="radio" name="chart" checked><label for="support-mode">Favorable support</label>
    <input id="price-mode" type="radio" name="chart"><label for="price-mode">At asking price</label>
    ${bars(segments, 'hype_pct', 'Favorable share of valid support responses')}
    ${bars(segments, 'at_or_above_pct', 'Share of stated prices at or above the asking price')}</fieldset></section>`;
}

export function prediction({ overall, segments }, price) {
  const priced = segments.filter(row => row.price_count > 0).sort((a, b) => b.at_or_above_pct - a.at_or_above_pct);
  const candidates = new Set([overall, priced[0], priced.at(-1)]);
  const rounds = [...candidates].filter(row => row?.price_count > 0).map(row => ({
    group: row.segment_id ? `the ${row.segment_id} segment` : 'the full audience',
    met: row.at_or_above_count, total: row.price_count, answer: row.at_or_above_pct,
  }));
  if (!rounds.length) return '';
  return `<section class="card challenge" id="crowd-call"><div class="kicker"><span aria-hidden="true">✦</span> Prediction game</div>
    <h2>Call the crowd.</h2><p>In <strong data-group>the full audience</strong>, what share of stated prices reached <strong>€${price}</strong> or more?</p>
    <form class="guess" data-rounds="${escape(JSON.stringify(rounds))}" hidden>
    <div class="scoreline"><span data-round>Round 1 / ${rounds.length}</span><span data-score>0 pts</span></div>
    <label for="guess-share">Your prediction <output for="guess-share">50%</output></label>
    <input id="guess-share" type="range" min="0" max="100" step="1" value="50">
    <button type="submit">Reveal result <span aria-hidden="true">↗</span></button>
    <small class="game-rule">100 points for an exact call. Each percentage point off costs one.</small>
    <p role="status" class="verdict"></p></form>
    <noscript>${overall.at_or_above_count} of ${overall.price_count} stated prices met the asking price.</noscript></section>`;
}

export function audienceMix(panel) {
  const total = panel.persona_count;
  const pieces = panel.segments.map((row, index) => {
    const share = total ? 100 * row.persona_count / total : 0;
    return `<i class="tone-${index % 5}" style="width:${share}%"></i>`;
  });
  const legend = panel.segments.map((row, index) => `<li><i class="tone-${index % 5}"></i>${escape(row.segment_id)} <b>${display(row.persona_count)}</b></li>`);
  return `<div class="mix"><h3>Audience mix</h3><div class="stack" aria-hidden="true">${pieces.join('')}</div>
    <ul class="mix-legend">${legend.join('')}</ul></div>`;
}
