// The staff's list of finished tasks: taking a task off the board is asked about once.
//
// The page posts its own form; this only lets the person step back.
//
// Vanilla JS, no framework, no build step.

(function () {
  'use strict';

  document.querySelectorAll('form.dones-delete').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!window.confirm('Take this task off the board?')) event.preventDefault();
    });
  });
})();
