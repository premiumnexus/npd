document.querySelectorAll('[data-gate3-review]').forEach((form) => {
  const count = form.elements.namedItem('complaints');
  if (!count) return;
  const update = () => {
    const required = count.validity.valid && Number(count.value) > 0;
    ['complaint_types', 'complaints_closed'].forEach((name) => {
      const input = form.elements.namedItem(name);
      if (!input) return;
      input.setAttribute('aria-required', String(required));
      const star = input.closest('.gate0-field')?.querySelector('[data-complaint-required]');
      if (star) star.hidden = !required;
    });
  };
  count.setAttribute('aria-required', 'true');
  count.addEventListener('input', update);
  count.addEventListener('change', update);
  form.addEventListener('reset', () => setTimeout(update, 0));
  update();
});
