const bayCount = document.querySelector('[name=bays]');
function showBays() {
  for (const row of document.querySelectorAll('[data-bay]')) {
    const active = Number(row.dataset.bay) <= (bayCount.valueAsNumber || 1);
    row.style.display = active ? 'grid' : 'none';
    for(const field of row.querySelectorAll('input')) field.disabled = !active;
  }
}
bayCount.addEventListener('input',showBays);
showBays();
