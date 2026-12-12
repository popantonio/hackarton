const form = document.querySelector('.guess');

function play(form) {
  const rounds = JSON.parse(form.dataset.rounds);
  let index = 0;
  let score = 0;
  const slider = form.querySelector('input');
  const output = form.querySelector('output');
  const button = form.querySelector('button');
  const verdict = form.querySelector('.verdict');
  form.hidden = false;

  function reveal() {
    const { answer, met, total } = rounds[index];
    const gap = Math.round(Math.abs(Number(slider.value) - answer) * 100) / 100;
    const points = 100 - Math.round(gap);
    score += points;
    const headline = document.createElement('strong');
    headline.textContent = gap === 0 ? `Exact call! +${points} pts` : `Off by ${gap} pp · +${points} pts`;
    const count = new Intl.NumberFormat('en');
    verdict.replaceChildren(headline, ` ${answer}% met the price (${count.format(met)} of ${count.format(total)}).`);
    slider.disabled = true;
    form.querySelector('[data-score]').textContent = `${score} / ${(index + 1) * 100} pts`;
    button.textContent = index + 1 === rounds.length ? 'Play again' : 'Next round →';
  }

  function nextRound() {
    index = (index + 1) % rounds.length;
    if (index === 0) score = 0;
    form.closest('.challenge').querySelector('[data-group]').textContent = rounds[index].group;
    form.querySelector('[data-round]').textContent = `Round ${index + 1} / ${rounds.length}`;
    form.querySelector('[data-score]').textContent = `${score} pts`;
    slider.disabled = false;
    slider.value = '50';
    output.textContent = '50%';
    verdict.replaceChildren();
    button.textContent = 'Reveal result ↗';
    slider.focus();
  }

  slider.addEventListener('input', () => { output.textContent = slider.value + '%'; });
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (slider.disabled) nextRound();
    else reveal();
  });
}

if (form) play(form);
