document.querySelectorAll('[data-gate3-review]').forEach((form) => {
  const profit = form.elements.namedItem('promotion_incremental_profit');
  const cost = form.elements.namedItem('promotion_cost');
  const roi = form.elements.namedItem('promotion_roi');
  if (!profit || !cost || !roi) return;
  const update = () => {
    const amount = profit.value.trim() !== '' && profit.validity.valid ? Number(profit.value) : null;
    const budget = cost.value.trim() !== '' ? Number(cost.value) : null;
    roi.value = amount !== null && Number.isFinite(amount) && budget > 0 && Number.isFinite(budget)
      ? (amount / budget).toFixed(4) : '';
  };
  profit.addEventListener('input', update);
  profit.addEventListener('change', update);
  form.addEventListener('reset', () => setTimeout(update, 0));
  update();
});
