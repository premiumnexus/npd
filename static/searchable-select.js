document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('select[data-searchable-select]').forEach(select => {
    const wrapper = document.createElement('div');
    wrapper.className = 'searchable-select';
    const input = document.createElement('input');
    input.type = 'text';
    input.id = `${select.id}_search`;
    input.autocomplete = 'off';
    input.placeholder = 'Орц эсвэл нийлүүлэгч хайх…';
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('aria-required', String(select.required));
    input.disabled = select.disabled;
    const panel = document.createElement('div');
    panel.className = 'searchable-select-panel';
    panel.hidden = true;
    const list = document.createElement('div');
    list.id = `${select.id}_results`;
    list.className = 'searchable-select-options';
    list.setAttribute('role', 'listbox');
    input.setAttribute('aria-controls', list.id);
    const status = document.createElement('div');
    status.className = 'searchable-select-status';
    status.setAttribute('role', 'status');
    panel.append(list, status);
    wrapper.append(input, panel);
    // Keep the real select for Django validation, submission and price updates.
    const labels = Array.from(select.labels);
    select.after(wrapper);
    labels.forEach(label => { label.htmlFor = input.id; });
    select.hidden = true;
    let options = [];
    let visible = [];
    let active = -1;
    const normalize = value => value.normalize('NFKC').toLocaleLowerCase().trim();
    const sync = () => {
      input.value = select.value ? select.selectedOptions[0]?.textContent || '' : '';
      input.disabled = select.disabled;
    };
    const close = () => {
      panel.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      active = -1;
    };
    const highlight = index => {
      active = index;
      Array.from(list.children).forEach((row, position) => {
        row.setAttribute('aria-selected', String(position === active));
      });
      const row = list.children[active];
      if (row) {
        input.setAttribute('aria-activedescendant', row.id);
        row.scrollIntoView({block: 'nearest'});
      } else input.removeAttribute('aria-activedescendant');
    };
    const choose = option => {
      select.value = option.value;
      select.dispatchEvent(new Event('change', {bubbles: true}));
      sync();
      close();
    };
    const render = query => {
      const terms = normalize(query).split(/\s+/).filter(Boolean);
      const matches = options.filter(item => item.option.value !== '__add_option__' && terms.every(term => item.search.includes(term)));
      // Bound the rendered list even when the catalog contains thousands of rows.
      visible = matches.slice(0, 50).map(item => item.option);
      const add = options.find(item => item.option.value === '__add_option__');
      if (add) visible.push(add.option);
      list.replaceChildren();
      visible.forEach((option, index) => {
        const row = document.createElement('div');
        row.id = `${list.id}_${index}`;
        row.className = 'searchable-select-option';
        row.setAttribute('role', 'option');
        row.setAttribute('aria-selected', 'false');
        row.textContent = option.textContent;
        row.addEventListener('mousedown', event => event.preventDefault());
        row.addEventListener('click', () => choose(option));
        list.append(row);
      });
      status.textContent = matches.length === 0 ? 'Орц олдсонгүй.' : matches.length > 50 ? `${matches.length} орц олдлоо. Хайлтаа нарийвчилна уу.` : `${matches.length} орц олдлоо.`;
      active = -1;
      input.removeAttribute('aria-activedescendant');
      panel.hidden = false;
      input.setAttribute('aria-expanded', 'true');
    };
    const refresh = () => {
      options = Array.from(select.options).filter(option => option.value && !option.disabled)
        .map(option => ({option, search: normalize(option.textContent)}));
    };
    input.addEventListener('focus', () => { render(''); input.select(); });
    input.addEventListener('click', () => { if (panel.hidden) render(''); });
    input.addEventListener('input', () => {
      if (select.value) {
        select.value = '';
        // Keep the query while the existing change handlers clear the price.
        const query = input.value;
        select.dispatchEvent(new Event('change', {bubbles: true}));
        input.value = query;
      }
      render(input.value);
    });
    input.addEventListener('keydown', event => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (panel.hidden) render(input.value === select.selectedOptions[0]?.textContent ? '' : input.value);
        if (visible.length) highlight((active + (event.key === 'ArrowDown' ? 1 : active < 0 ? 0 : -1) + visible.length) % visible.length);
      } else if (event.key === 'Enter' && !panel.hidden) {
        event.preventDefault();
        if (active >= 0) choose(visible[active]);
        else if (visible.length && visible[0].value !== '__add_option__') choose(visible[0]);
      } else if (event.key === 'Escape') {
        event.preventDefault();
        close();
        sync();
      }
    });
    input.addEventListener('blur', () => { close(); sync(); });
    select.addEventListener('change', () => { refresh(); sync(); });
    select.addEventListener('invalid', event => {
      event.preventDefault();
      input.focus();
      input.setAttribute('aria-invalid', 'true');
      status.textContent = 'Жагсаалтаас орц сонгоно уу.';
    });
    select.addEventListener('change', () => input.removeAttribute('aria-invalid'));
    select.form?.addEventListener('reset', () => setTimeout(() => { sync(); close(); }, 0));
    new MutationObserver(refresh).observe(select, {childList: true, subtree: true});
    refresh();
    sync();
  });
});
