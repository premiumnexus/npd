document.querySelectorAll('[data-gate3-review]').forEach((form) => {
  const field = (name) => form.elements.namedItem(name);
  const read = (value) => value === null || value === undefined || String(value).trim() === '' ? null : Number(value);
  const actual = field('sales_vs_target');
  const target = field('sales_target');
  const result = field('sales_performance');
  const writeoff = field('writeoff_percent_of_cost');
  const profit = field('margin_after_writeoff');
  const update = () => {
    const totalMargin = read(profit.dataset.totalMargin);
    const actualWriteoff = writeoff.validity.valid ? read(writeoff.value) : null;
    profit.value = totalMargin !== null && actualWriteoff !== null ? (totalMargin - actualWriteoff).toFixed(2) : '';
    const observed = actual.validity.valid ? read(actual.value) : null;
    const planned = read(target.value);
    const difference = observed !== null && planned !== null ? observed - planned : null;
    const attainment = difference !== null && planned > 0 ? observed / planned * 100 : null;
    const tolerance = Number.EPSILON * Math.max(1, Math.abs(observed || 0), Math.abs(planned || 0)) * 8;
    const status = attainment === null ? 'Pending' : observed - planned >= -tolerance ? 'Green' : observed - planned * 0.8 >= -tolerance ? 'Amber' : 'Red';
    const label = {Green:'Ногоон', Amber:'Шар', Red:'Улаан', Pending:'Хүлээгдэж байна'}[status];
    result.value = `Зөрүү: ${difference === null ? '—' : difference.toFixed(2)} · Биелэлт: ${attainment === null ? '—' : attainment.toFixed(2) + '%'} · ${label}`;
    result.dataset.cogsStatus = status;
    form.dispatchEvent(new CustomEvent('gate3-status-change', {detail:{status}}));
  };
  actual.addEventListener('input', update);
  writeoff.addEventListener('input', update);
  form.addEventListener('reset', () => setTimeout(update, 0));
  update();
});
