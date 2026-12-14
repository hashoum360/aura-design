for (const button of document.querySelectorAll('[data-open]')) {
  button.addEventListener('click', () => document.getElementById(button.dataset.open).showModal());
}
for (const dialog of document.querySelectorAll("dialog#unit, dialog#category")) {
  const form = dialog.querySelector('form');
  const alert = dialog.querySelector('[role=alert]');
  const save = form.querySelector('button');
  form.querySelector('[type=button]').addEventListener('click', () => dialog.close());
  form.addEventListener('submit', async event => {
    event.preventDefault();
    save.disabled = true;
    alert.textContent = '';
    try {
      const response = await fetch(form.action, {
        method: 'POST', body: new FormData(form), headers: {Accept: 'application/json'}
      });
      const data = await response.json();
      if (!response.ok) {
        alert.textContent = data.error;
        return;
      }
      const select = document.querySelector('select[name=' + dialog.id + ']');
      select.add(new Option(data.label, data.code, false, true));
      form.reset();
      dialog.close();
    } catch {
      alert.textContent = document.documentElement.lang === 'ar' ? 'تعذر الحفظ' : 'Could not save';
    } finally {
      save.disabled = false;
    }
  });
}
