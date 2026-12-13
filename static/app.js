const filters = document.querySelector('#filters');
const people = document.querySelector('#people');
const box = document.querySelector('#lightbox');

document.querySelectorAll('[data-confirm]').forEach(form => {
  form.onsubmit = () => confirm(form.dataset.confirm);
});
document.querySelectorAll('[data-photo]').forEach(button => {
  button.onclick = () => {
    box.querySelector('img').src = '/photo/' + button.dataset.photo + '/full/';
    box.showModal();
  };
});
for (const dialog of document.querySelectorAll('dialog')) {
  dialog.onclick = e => {
    if (e.target.closest('[data-close]') || e.target === dialog) dialog.close();
  };
}
if (filters) {
  const trigger = document.getElementById('choose');
  filters.onchange = e => {
    if (e.target.matches('select')) filters.requestSubmit();
  };
  document.querySelectorAll('[data-tab]').forEach(btn => {
    btn.onclick = () => {
      filters.elements.tab.value = btn.dataset.tab;
      filters.requestSubmit();
    };
  });
  const search = filters.elements.q;
  if (search) search.onsearch = () => { if (!search.value) filters.requestSubmit(); };
  function align() {
    let left = trigger.getBoundingClientRect().left;
    people.style.setProperty('--left', Math.max(12, Math.min(left, innerWidth - 340))+'px');
    people.style.setProperty('--top', trigger.getBoundingClientRect().bottom + 8 + 'px');
  }
  trigger.onclick = () => {
    align();
    people.showModal();
    const input = people.querySelector('input');
    input.value = '';
    input.focus();
    htmx.trigger(input, 'refresh');
  };
  window.addEventListener('resize', align);
  function mark() {
    people.querySelectorAll('[data-person]').forEach(el =>
      el.setAttribute('aria-pressed', String(el.dataset.person === filters.elements.person.value)));
  }
  mark();
  people.addEventListener('htmx:afterSwap', mark);
  people.addEventListener('click', e => {
    const button = e.target.closest('[data-person]');
    if (!button) return;
    filters.elements.person.value = button.dataset.person;
    filters.requestSubmit();
  });
}

const stream = document.querySelector('.waterfall');
if (stream?.querySelector('article') && window.ResizeObserver) {
  const sizeCards = new ResizeObserver(entries => {
    for (const entry of entries) {
      const height = entry.target.getBoundingClientRect().height;
      entry.target.style.gridRowEnd = 'span ' + Math.ceil(height + 16);
    }
    stream.classList.add('packed');
  });
  stream.querySelectorAll('article').forEach(item => sizeCards.observe(item));
}
