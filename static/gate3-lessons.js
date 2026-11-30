document.querySelectorAll('[data-gate3-lessons]').forEach((section) => {
  const form = document.querySelector('[data-gate3-review]');
  const cause = form.elements.namedItem('root_cause');
  const evidence = form.elements.namedItem('root_cause_evidence');
  const status = form.elements.namedItem('sales_performance');
  const update = () => {
    const issue = section.dataset.priorStatusIssue === 'true' || ['Amber','Red'].includes(status.dataset.cogsStatus);
    cause.closest('.gate0-field').hidden = !issue;
    const needed = issue && cause.value !== '';
    evidence.closest('.gate0-field').hidden = !needed;
    evidence.setAttribute('aria-required', String(needed));
    const star = evidence.closest('.gate0-field').querySelector('[data-cause-evidence-required]');
    if (star) star.hidden = !needed;
  };
  cause.addEventListener('change', update);
  form.addEventListener('gate3-status-change', update);
  form.addEventListener('reset', () => setTimeout(update, 0));
  update();
});
