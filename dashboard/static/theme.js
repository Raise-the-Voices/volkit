// The page's theme: the light page and the dark page.
//
// The page is one of two. The choice is the person's, and it is kept in the
// browser's own storage, so it follows the person from one page to the next
// of this app, and from one visit to the next.
//
// This file is loaded in the head of the page, without waiting for the rest:
// the page must not paint the light page on the way to the dark one, so the
// choice is read before the page is drawn. It is a file and not a script
// written in the page, because the page's own rules allow scripts from files
// only.
//
// The rule that decides is in embed/theme.css: the dark palette is in place
// when the page carries data-theme="dark", and also when the reader's own
// system asks for the dark page and the page says nothing about it. So the
// page always says which one it is: a person who has chosen the light page
// keeps it, whatever their system asks for.
//
// Without this file the page still works: it follows the reader's own system.

(function () {
  'use strict';

  // The key the choice is kept under. It is this app's own name and the
  // word for the thing, so it cannot be confused with another app's.
  var KEY = 'volkit-theme';

  // The two pages there are.
  var LIGHT = 'light';
  var DARK = 'dark';

  // The page that is on before the person has chosen: the light one.
  var DEFAULT = LIGHT;

  // Where the choice is kept. A browser that will not let a page keep
  // anything (a private window, a reader's settings) gives no storage
  // here, and the page then keeps the choice for as long as it is open.
  function store() {
    try {
      return window.localStorage;
    } catch (e) {
      return null;
    }
  }

  // The choice the person made, or nothing if they have not made one.
  function read() {
    var s = store();
    if (!s) return '';
    var v;
    try {
      v = s.getItem(KEY);
    } catch (e) {
      return '';
    }
    return v === LIGHT || v === DARK ? v : '';
  }

  // The choice, kept for next time.
  function write(value) {
    var s = store();
    if (!s) return;
    try {
      s.setItem(KEY, value);
    } catch (e) {
      // A browser that will not keep it: the page still changes, it just
      // does not remember. Nothing is broken, so nothing is said.
    }
  }

  // The page that is on now.
  function current() {
    var attr = document.documentElement.getAttribute('data-theme');
    return attr === DARK ? DARK : LIGHT;
  }

  // Put the page on the one that is named.
  function apply(value) {
    document.documentElement.setAttribute('data-theme', value);
  }

  // The page the person asked for: their own choice, or the one the page
  // starts on.
  function chosen() {
    return read() || DEFAULT;
  }

  // The person chooses the other page.
  function toggle() {
    var next = current() === DARK ? LIGHT : DARK;
    apply(next);
    write(next);
    return next;
  }

  // The page is put on the chosen one, before it is painted.
  apply(chosen());

  // The nav bar's button and anything else that asks about the theme finds
  // it here. It is one object on the page, and it is the only way in.
  window.volkitTheme = {
    key: KEY,
    light: LIGHT,
    dark: DARK,
    current: current,
    chosen: chosen,
    toggle: toggle,
    set: function (value) {
      var next = value === DARK ? DARK : LIGHT;
      apply(next);
      write(next);
      return next;
    },
  };
})();
