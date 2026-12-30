// A page the browser kept, brought back by the Back button.
//
// Browsers keep the last pages whole and show them again without asking the
// server. After Sign out that would show whoever sits down next the names and
// addresses the last person was reading. So a page is hidden as it is left,
// and when the browser brings it back it stays hidden until the server says
// that the person it was drawn for is still the one signed in. Then it shows
// as it was, with what they had typed. Anybody else, or no answer: the page is
// read again, and the server decides what they see.
//
// `data-held` on the root is what hides it (css/access.css): a card that comes in
// with an animation is visible whatever the page around it says.
//
// data-viewer is the account the page was drawn for. The page loads this file
// only for somebody signed in.

(function () {
  'use strict';
  var viewer = document.currentScript.getAttribute('data-viewer');
  var root = document.documentElement;
  // How long the server has to answer before the page is read again.
  var WAIT = 5000;
  // Where the keyboard was: a hidden page loses it.
  var focused = null;

  window.addEventListener('pagehide', function (e) {
    if (!e.persisted) return;
    focused = document.activeElement;
    root.dataset.held = '';
  });

  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    root.dataset.held = '';
    fetch('/api/me/viewer/', { cache: 'no-store', signal: AbortSignal.timeout(WAIT) })
      .then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then(function (now) {
        if (String(now.viewer) !== viewer) throw new Error('somebody else');
        delete root.dataset.held;
        if (focused && focused !== document.body) focused.focus({ preventScroll: true });
      })
      .catch(function () { location.reload(); });
  });
})();
