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

const doorMode = document.querySelector('[name=front_mode]');
function toggleInputs(container, enabled) {
  container.hidden = !enabled;
  for (const el of container.querySelectorAll('input,select')) el.disabled = !enabled;
}
function showDoors() {
  const mode = doorMode.value;
  for (const node of document.querySelectorAll('[data-front]')) toggleInputs(node, node.dataset.front === mode);
  for (const node of document.querySelectorAll('[data-leaf]'))
    toggleInputs(node, mode === 'hinged' && Number(node.dataset.leaf) <= (bayCount.valueAsNumber || 1));
  for (const name of ['doors','cost_tracks','cost_rollers','cost_hinges']) {
    const field = document.querySelector('[name='+name+']');
    toggleInputs(field.closest('label'),name==='doors' ? mode==='equal' :
      name==='cost_hinges' ? mode!=='sliding' : mode==='sliding');
  }
  toggleInputs(document.querySelector('[name=threshold]').closest('fieldset'),mode!=='sliding');
}
bayCount.addEventListener('input',showDoors);
doorMode.addEventListener('change',showDoors);
showDoors();
