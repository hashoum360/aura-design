(() => {
  const get = id => document.getElementById(id);
  const dialog = get('item-dialog');
  if (dialog) {
    if (dialog.hasAttribute('data-start')) dialog.showModal();
    get('add-item').onclick = () => {
      if (dialog.querySelector('[name=id]').value || dialog.querySelector('[name=starter]')) location.assign('/?lang='+document.documentElement.lang+'#new');
      else dialog.showModal();
    };
    if (location.hash === '#new' && !dialog.open) dialog.showModal();
    dialog.querySelector('[data-dismiss]').onclick = () => dialog.close();
  }
  if (get('find')) {
    const rows = Array.from(document.querySelectorAll('tr[data-search]'));
    const normalize = str => str.normalize('NFKC').toLowerCase().replace(/[\u064B-\u065F\u0640]/g,'');
    const search = get('find'), category = get('filter-category'), status = get('filter-status');
    const filter = () => {
      const q = normalize(search.value.trim());
      let count = 0;
      for (const row of rows) {
        row.hidden = !normalize(row.dataset.search).includes(q) ||
          (category.value && row.dataset.cat !== category.value) ||
          (status.value && row.dataset.active !== status.value);
        if (!row.hidden) count++;
      }
      get('matches').textContent = count;
      get('empty').hidden = count !== 0;
    };
    for(const field of [search,category,status]) field.addEventListener('input',filter);
    if(get('clear')) get('clear').onclick = () => {
      search.value = category.value = status.value = '';
      filter();
      search.focus();
    };
    filter();
  }
  document.querySelectorAll('#result table,article table').forEach(table=>{
    if (table.parentElement.classList.contains('scroll')) return;
    const wrapper=document.createElement('div');
    wrapper.className='table-wrap';
    table.before(wrapper);
    wrapper.append(table);
  });
  const editor=document.getElementById('editor');
  if(editor) {
    const preview=editor.querySelector('[value=preview]');
    preview.addEventListener('click',()=>{editor.action='/rules#result';});
    editor.querySelector('[value=save]').addEventListener('click',()=>{editor.action='/rules';});
  }
})();
const shortcuts = Array.from(document.querySelectorAll('.jump a'));
if (shortcuts.length) {
  const highlight = () => {
    const at = shortcuts.filter(a=>document.querySelector(a.hash)?.getBoundingClientRect().top < 140).pop() || shortcuts[0];
    shortcuts.forEach(a=>a.classList.toggle('active',a===at));
  };
  window.addEventListener('scroll',highlight,{passive:true});
  highlight();
}

(() => {
  const file = document.getElementById('quote-photo');
  if (!file) return;
  const image = document.getElementById('photo-preview');
  const remove = file.form.elements.remove_photo;
  const label = document.getElementById('remove-label');
  const message = document.getElementById('photo-message');
  const saved = image.getAttribute('src');
  const ar = document.documentElement.lang === 'ar';
  let url;
  function show(src) {
    if (url) URL.revokeObjectURL(url);
    url = src?.startsWith('blob:') ? src : null;
    if (src) image.src = src;
    else image.removeAttribute('src');
    image.hidden = !src;
    label.hidden = !src && !remove.checked;
  }
  function reject() {
    file.value = '';
    message.textContent = ar ? 'اختر صورة JPEG سليمة حتى 8 ميجابايت و25 مليون بكسل.' : 'Choose a valid JPEG up to 8 MiB and 25 megapixels.';
    show(remove.checked ? null : saved);
  }
  image.onerror = () => { if (url) reject(); };
  image.onload = () => {
    if (url && image.naturalWidth * image.naturalHeight > 25000000) reject();
  };
  file.onchange = () => {
    message.textContent = '';
    const photo = file.files[0];
    if (!photo) return show(remove.checked ? null : saved);
    if (photo.size > 8 * 1024 ** 2 || (photo.type && photo.type !== 'image/jpeg')) return reject();
    remove.checked = false;
    show(URL.createObjectURL(photo));
  };
  remove.onchange = () => {
    file.value = '';
    message.textContent = '';
    show(remove.checked ? null : saved);
  };
})();

(() => {
  const field = document.getElementById('design-search');
  if (!field) return;
  const normalize = s => s.normalize('NFKC').toLowerCase()
    .replace(/[\u064B-\u065F\u0640]/g,'')
    .replace(/[٠-٩]/g, n => String(n.charCodeAt(0)-1632));
  const entries = [...document.querySelectorAll('.design-row')].map(row =>
    [row, normalize(row.dataset.index+' '+row.querySelector('a').textContent)]);
  const filter = () => {
    const words = normalize(field.value.trim()).split(/\s+/);
    for (const [row, index] of entries) row.hidden = !words.every(w => index.includes(w));
    document.getElementById('no-design').hidden = !field.value.trim() || entries.some(([row]) => !row.hidden);
  };
  field.addEventListener('input', filter);
  filter();
})();

(() => {
  const search = document.getElementById('pending-query');
  if (search) search.oninput = () => {
    const q = search.value.trim().toLowerCase();
    for (const group of document.querySelectorAll('#pending details')) {
      const items = [...group.querySelectorAll('[data-pending]')];
      items.forEach(item => item.hidden = !item.dataset.pending.toLowerCase().includes(q));
      group.hidden = items.every(item => item.hidden);
      if (q && !group.hidden) group.open = true;
    }
  };
  const basis = document.getElementById('basis');
  if (basis) {
    const unit = basis.form.elements.unit;
    basis.onchange = () => {
      const codes = basis.selectedOptions[0].dataset.units.split(',').filter(Boolean);
      if (codes.length && !codes.includes(unit.value)) {
        unit.value = codes.find(code => [...unit.options].some(o => o.value === code)) || '';
      }
      basis.form.elements.price.placeholder = basis.value === 'percent' ? '%' : 'EGP';
    };
  }
  for (const row of document.querySelectorAll('.service-choices>div')) {
    const quantity = row.querySelector('input[type=number]');
    const check = row.querySelector('input[type=checkbox]');
    if (!quantity || !check) continue;
    check.onchange = () => { quantity.required = check.checked; };
    check.onchange();
    quantity.oninput = () => { check.checked = !!quantity.value; check.onchange(); };
  }
})();
