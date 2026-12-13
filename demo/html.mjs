const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
/** One decimal for every percentage, so columns line up: 61.5%, 75.0%. */
export const percent = (value) => value == null ? 'Unavailable' : `${(Math.round(value * 10) / 10).toFixed(1)}%`;

export const escape = (value) => String(value).replace(/[&<>"']/g, (c) => entities[c]);

export function action(path, label) {
  return `<form action="/${escape(path)}" method="post"><button>${escape(label)}</button></form>`;
}

export function card(title, contents) {
  return `<section class="card"><h2>${escape(title)}</h2>${contents}</section>`;
}

export function next(path, label) {
  return `<a class="next" href="/${escape(path)}">${escape(label)} <span aria-hidden="true">→</span></a>`;
}
