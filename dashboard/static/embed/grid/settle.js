// When the page's cards have answered: the grid waits for this before it brings
// them in, so they arrive together and not one by one.

// Calm is a frame in which no card is waiting for its answer and no custom
// element is still undefined (its script has not loaded).
export function isCalm(root) {
  return !root.querySelector('[aria-busy="true"]') && !root.querySelector(':not(:defined)');
}

// Resolves after three calm frames in a row, or when `limit` ms have passed:
// a card that never answers does not hold the page.
export function whenSettled(root, limit) {
  return new Promise(function (resolve) {
    var started = performance.now(), calm = 0;
    (function frame() {
      calm = isCalm(root) ? calm + 1 : 0;
      if (calm >= 3 || performance.now() - started > limit) { resolve(); return; }
      window.requestAnimationFrame(frame);
    })();
  });
}

// Resolves when the page's fonts are ready, or after `limit` ms.
export function whenFonts(limit) {
  var f = document.fonts;
  if (!f || !f.ready) return Promise.resolve();
  return Promise.race([f.ready, new Promise(function (r) { setTimeout(r, limit); })]);
}
