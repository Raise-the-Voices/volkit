// When the page's cards have answered: the grid waits for this before it brings
// them in, so they arrive together and not one by one.

// An element whose script has not loaded, of this page's own; and one of any page.
// Another app's component says so: it carries the app's page (data-app), or the
// card around it is marked data-outside.
var UNDEFINED = ':not(:defined)';
var OWN_UNDEFINED = ':not(:defined):not([data-app]):not([data-outside] *)';

// How long another app's script is waited for, in milliseconds. A script that comes
// with the rest is in by then; one that is missing, or slow, does not hold the page:
// its card keeps its place and fills in when the script lands.
export var OUTSIDE_MAX = 250;

// Calm is a frame in which no card is waiting for its answer and no custom element is
// still undefined. With `ownOnly`, another app's undefined element is not waited for.
export function isCalm(root, ownOnly) {
  return !root.querySelector('[aria-busy="true"]')
    && !root.querySelector(ownOnly ? OWN_UNDEFINED : UNDEFINED);
}

// Resolves after three calm frames in a row, or when `limit` ms have passed:
// a card that never answers does not hold the page.
export function whenSettled(root, limit) {
  return new Promise(function (resolve) {
    var started = performance.now(), calm = 0;
    (function frame() {
      var waited = performance.now() - started;
      calm = isCalm(root, waited > OUTSIDE_MAX) ? calm + 1 : 0;
      if (calm >= 3 || waited > limit) { resolve(); return; }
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
