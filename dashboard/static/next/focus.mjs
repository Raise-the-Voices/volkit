// The keyboard's place in the list. Drawing the list again takes the control
// that has the keyboard off the page, so it is remembered and given back.

// The control that has the keyboard now, if it is one of the list's.
export function heldFocus(host) {
  var active = document.activeElement;
  if (!active || !host.contains(active)) return null;
  var row = active.closest('[data-task]');
  return { task: row && row.getAttribute('data-task'), cls: active.className, text: active.textContent };
}

// Back to the same control; where the press changed it, to another of the same
// row; where the row is gone, to the list's first.
export function returnFocus(host, held) {
  var rows = Array.prototype.slice.call(host.querySelectorAll('[data-task]'));
  var row = rows.filter(function (one) { return one.getAttribute('data-task') === held.task; })[0];
  var all = Array.prototype.slice.call((row || host).querySelectorAll('button, a'))
    .filter(function (one) { return !one.disabled; });
  var same = all.filter(function (one) { return one.className === held.cls; });
  var target = same.filter(function (one) { return one.textContent === held.text; })[0]
    || same[0] || all[0];
  if (!target) {
    target = host.status;
    target.tabIndex = -1;
  }
  target.focus({ preventScroll: true });
}
