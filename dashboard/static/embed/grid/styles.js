// The grid's styles live in grid.css, beside this file. A page that loads only
// the script still needs the rules that decide the layout, so they are here as
// well: the same rules, the same order, the same declarations. :where() keeps
// their weight below the stylesheet's, so grid.css always wins where the two meet.

export var FALLBACK_CSS = [
  ':where(dashboard-grid) { display: block; }',
  ':where(dashboard-grid) .bg-out { display: none; }',
  ':where(dashboard-grid) .grid-stack-item-content { overflow: visible !important; }',
  ':where(dashboard-grid).bg-static .bg-hide { display: none; }',
  ':where(dashboard-grid).bg-static .bg-move { display: none; }',
  ':where(dashboard-grid).bg-narrow .grid-stack { display: flex; flex-direction: column; gap: var(--theme-space-12, 12px); height: auto !important; min-height: 0 !important; }',
  ':where(dashboard-grid).bg-narrow .grid-stack-item { position: relative !important; top: auto !important; left: auto !important; width: 100% !important; height: auto !important; transform: none !important; }',
  ':where(dashboard-grid).bg-narrow .grid-stack-item > .grid-stack-item-content { position: relative !important; inset: auto !important; }',
  ':where(dashboard-grid).bg-narrow .ui-resizable-handle { display: none !important; }',
  ':where(dashboard-grid).bg-one .grid-stack { height: auto !important; min-height: 0 !important; }',
  ':where(dashboard-grid).bg-one .grid-stack-item { display: none; }',
  ':where(dashboard-grid).bg-one .grid-stack-item.bg-current { display: block; position: relative !important; top: auto !important; left: auto !important; width: 100% !important; height: auto !important; transform: none !important; }',
  ':where(dashboard-grid).bg-one .grid-stack-item.bg-current > .grid-stack-item-content { position: relative !important; inset: auto !important; }',
  ':where(dashboard-grid).bg-one .ui-resizable-handle { display: none !important; }',
].join('\n');

// The stylesheet: the page's own link if it brought one (its name may carry a hash: grid.1a2b3c.css), otherwise this one.
// If the page's link did not load, the rules above stand in.
export function ensureStyles(base) {
  var brought = document.querySelector('head link[href*="/grid/grid."][href*=".css"]');
  if (brought) {
    if (!brought.sheet) installFallback();
    return;
  }
  installFallback();
  var link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = base + 'grid/grid.css';
  link.dataset.gridStyle = '';
  document.head.appendChild(link);
}

function installFallback() {
  if (document.getElementById('dashboard-grid-styles')) return;
  var s = document.createElement('style');
  s.id = 'dashboard-grid-styles';
  s.textContent = FALLBACK_CSS;
  document.head.appendChild(s);
}
