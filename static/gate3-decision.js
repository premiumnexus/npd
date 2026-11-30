document.querySelectorAll('[data-gate3-decision]').forEach((section) => {
  const form = document.querySelector('[data-gate3-review]');
  const decision = form.elements.namedItem('decision');
  const groups = {
    expand:['expansion_store_count','expansion_date'],
    improve:['improvement_actions-TOTAL_FORMS'],
    remove:['discontinue_date','remaining_stock_plan'],
    handover:['handover_package'],
  };
  const update = () => {
    const handover = ['expand','continue','improve'].includes(decision.value);
    Object.entries(groups).forEach(([group,names]) => {
      const active = group === 'handover' ? handover : decision.value === group;
      names.forEach((name) => {
        const input = form.elements.namedItem(name);
        const wrapper = input.closest('.gate0-field');
        wrapper.hidden = !active;
        input.setAttribute('aria-required', String(active));
        const star = wrapper.querySelector('[data-decision-required]');
        if (star) star.hidden = !active;
      });
    });
    section.querySelector('[data-handover-file]').hidden = !handover;
  };
  decision.addEventListener('change', update);
  form.addEventListener('reset', () => setTimeout(update, 0));
  update();
});
