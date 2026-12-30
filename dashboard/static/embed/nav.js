// <site-nav>: the dashboard app's nav bar, mounted on its pages and on any other app
// that loads this file, so every place looks like one (CONTRACT.md section 6).
//
//   <script src="https://dashboard.example/static/embed/nav.js" defer></script>
//   <site-nav></site-nav>
//
// It reads from the dashboard app that served the script; data-up names another.
//
// The bar is one row: the site's name on the left, the places a volunteer goes
// to in the middle, and the person who is signed in on the right. Each place is
// a pill with a mark of its own and a note beside its name. All of it comes
// from the dashboard app (GET <data-up>/api/nav/), shown to anyone signed in.
// No hostname is built here. Signed out: the site name and "Sign in".
// Quiet failure: if the dashboard app does not answer, the bar shows nothing.
// Vanilla JS, no shadow DOM, textContent-only writes. Restyle from the host page
// with `site-nav .bn-bar`, `site-nav .bn-places`, `site-nav a`,
// `site-nav a[aria-current="page"]`.

(function () {
  'use strict';
  if (window.customElements && customElements.get('site-nav')) return;

  // What a card on the page says when a task was finished or a finish taken
  // back: the points beside the name are older than that, so the bar reads
  // them again. These are the cards' own names for their kit's `changed`; a
  // page that has none of them never says it, and the bar is as it was.
  var POINTS_CHANGED = ['volkit-next:changed', 'volkit-task:changed', 'volkit-events:changed'];

  // Counts the bars, so each bar's places have an id of their own. Two bars on
  // one page each need an id the button can name.
  var SEQ = 0;

  // The letters of a person's name, for the round mark beside their own.
  function initials(name) {
    var parts = (name || '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return '';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  // The page's theme: the light page and the dark page. The page's own file
  // (theme.js) holds the choice and puts the page on it before the page is
  // drawn. A page that does not load that file has no choice of its own, so
  // the bar offers the switch anyway and keeps the choice for the page.
  function themeApi() {
    var api = window.volkitTheme;
    if (!api) {
      // The page did not bring the theme's own file: the bar keeps the choice
      // itself, under the same name, so the two agree when the page does have
      // the file later.
      var KEY = 'volkit-theme';
      api = {
        light: 'light',
        dark: 'dark',
        current: function () {
          var attr = document.documentElement.getAttribute('data-theme');
          return attr === 'dark' ? 'dark' : 'light';
        },
        set: function (value) {
          var next = value === 'dark' ? 'dark' : 'light';
          document.documentElement.setAttribute('data-theme', next);
          try { window.localStorage.setItem(KEY, next); } catch (e) {}
          return next;
        },
      };
      api.toggle = function () {
        return api.set(api.current() === 'dark' ? 'light' : 'dark');
      };
    }
    return api;
  }

  // The dashboard app that served this file; data-up overrides it.
  var ORIGIN = document.currentScript ? new URL(document.currentScript.src).origin : '';

  function ensureStyles() {
    if (document.getElementById('site-nav-styles')) return;
    var s = document.createElement('style');
    s.id = 'site-nav-styles';
    s.textContent = [
      // --- the bar: the name of the site, the places, the person ---
      'site-nav { display: block; background: var(--theme-bg, #ffffff); font: var(--theme-size-nav, 14px)/1 var(--theme-font-body, system-ui, sans-serif); }',
      'site-nav .bn-inner { max-width: var(--theme-width-page, 1400px); margin: 0 auto; padding: 0 var(--theme-width-gutter, 30px); }',
      // The bar is one row: the name of the site on the left, the places a
      // volunteer goes to in the middle, and the person who is signed in on
      // the right. The room between them is the row's own, so nothing bunches
      // near the name and the person is not left floating away from the edge.
      'site-nav .bn-bar { display: flex; align-items: center; justify-content: space-between; gap: var(--theme-space-16, 16px); min-height: var(--theme-height-bar, 60px); }',
      // The name of the site. It is the accent; the page's own heading says
      // what this place is.
      'site-nav .bn-site { display: flex; align-items: baseline; gap: var(--theme-space-8, 8px); font-weight: var(--theme-weight-bold, 700); font-size: var(--theme-size-wordmark, 19px); letter-spacing: var(--theme-track-tight, -0.015em); color: var(--theme-accent-deep, #5b2d91); padding: 0; white-space: nowrap; flex: none; }',
      'site-nav .bn-site:hover { color: var(--theme-accent-deep, #5b2d91); background: none; }',
      'site-nav a { color: var(--theme-ink-2, #4b4155); text-decoration: none; transition: color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav a:hover { color: var(--theme-ink, #21172b); }',
      'site-nav a[aria-current="page"] { color: var(--theme-accent-deep, #5b2d91); font-weight: var(--theme-weight-bold, 700); }',

      // --- the places: the row of pills in the middle of the bar ---
      // The row holds the places and nothing else. It sits in the middle of
      // the bar's own row, so the name of the site and the person are at the
      // two ends of it and the places between them.
      'site-nav .bn-places { display: flex; flex-wrap: nowrap; align-items: center; gap: var(--theme-space-16, 16px); }',
      // A place says what it is, and what it is for. It is words on the bar's
      // own ground: no box, no fill, no shape of its own. The row reads as
      // one line of names, and the eye goes to the words.
      'site-nav .bn-tool { display: inline-flex; align-items: center; gap: var(--theme-space-8, 8px); padding: var(--theme-space-8, 8px) var(--theme-space-10, 10px); color: var(--theme-ink-2, #4b4155); text-decoration: none; font: var(--theme-weight-medium, 600) var(--theme-size-nav, 14px)/1 var(--theme-font-body, system-ui, sans-serif); border-radius: var(--theme-radius, 9px); white-space: nowrap; transition: background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)), color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-tool:hover { color: var(--theme-ink, #21172b); background: var(--theme-neutral-soft, #f3eef7); }',
      // The page you are on: the place says so, with the accent for its words.
      'site-nav .bn-tool[aria-current="page"] { color: var(--theme-accent-deep, #5b2d91); background: var(--theme-pill-active, #efe6f7); }',
      'site-nav .bn-tool:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      // The note of a place, beside its name: how much of it is waiting, or
      // who to ask. It says so quietly, so the name is what the eye goes to.
      'site-nav .bn-tool-note { color: var(--theme-muted, #5f5569); font-weight: var(--theme-weight-regular, 400); font-size: var(--theme-size-meta, 14px); }',
      // The note sits beside the name, so a place says what it is and what it
      // is for on one line, and the row of places stays one line.
      'site-nav .bn-tool-text { display: inline-flex; align-items: baseline; gap: var(--theme-space-8, 8px); line-height: var(--theme-leading-tight, 1.3); }',

      // --- the account: the person's initials, and the menu under them ---
      // It sits at the far right of the bar. The bar's own room puts it there,
      // so the account asks for no room of its own: asking twice would push
      // the places into a corner.
      'site-nav .bn-account { position: relative; flex: none; width: max-content; display: flex; align-items: center; gap: var(--theme-space-8, 8px); }',
      'site-nav .bn-since, site-nav .bn-points { order: -1; padding: var(--theme-space-4, 4px) var(--theme-space-12, 12px); border-radius: var(--theme-radius-pill, 999px); background: var(--theme-chip-ground, #e9e2f0); color: var(--theme-ink-2, #4b4155); font: var(--theme-weight-regular, 400) var(--theme-size-nav, 14px)/1 var(--theme-font-body, system-ui, sans-serif); white-space: nowrap; }',
      // The team the person is on, on the same ground as the month they
      // joined. It sits before the month, the way the mock puts it.
      'site-nav .bn-team { order: -2; padding: var(--theme-space-4, 4px) var(--theme-space-12, 12px); border-radius: var(--theme-radius-pill, 999px); background: var(--theme-chip-ground, #e9e2f0); color: var(--theme-ink-2, #4b4155); font: var(--theme-weight-regular, 400) var(--theme-size-nav, 14px)/1 var(--theme-font-body, system-ui, sans-serif); white-space: nowrap; }',
      'site-nav .bn-me { display: inline-flex; align-items: center; justify-content: center; width: var(--theme-shape-badge, 32px); height: var(--theme-shape-badge, 32px); flex: none; font-family: var(--theme-font-body, system-ui, sans-serif); font-size: var(--theme-size-label, 13px); font-weight: var(--theme-weight-bold, 700); color: var(--theme-accent-deep, #5b2d91); background: var(--theme-surface, #ffffff); border: var(--theme-hairline-strong, 1.5px) solid var(--theme-accent, #6b3fa0); border-radius: 50%; padding: 0; cursor: pointer; white-space: nowrap; transition: background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-me { position: relative; }',
      'site-nav .bn-me::after { content: ""; position: absolute; inset: calc(var(--theme-space-8, 8px) * -1); }',
      'site-nav .bn-me:hover { background: var(--theme-accent-soft, #efe6f7); }',
      'site-nav .bn-me:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-menu { position: absolute; right: 0; top: 100%; z-index: 50; min-width: var(--theme-width-menu-account, 9rem); padding: var(--theme-space-4, 4px) 0; background: var(--theme-surface, #ffffff); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(33, 23, 43, 0.12)); border-radius: var(--theme-radius, 9px); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); }',
      'site-nav .bn-menu[hidden] { display: none; }',
      'site-nav .bn-menu-note { padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); font: var(--theme-size-meta, 14px)/1.4 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-muted, #5f5569); border-bottom: var(--theme-hairline, 1px) solid var(--theme-border, rgba(33, 23, 43, 0.12)); }',
      'site-nav .bn-menu button { display: block; width: 100%; text-align: left; font-family: inherit; font-size: inherit; font-weight: inherit; color: var(--theme-ink, #21172b); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); cursor: pointer; }',
      'site-nav .bn-menu-head { padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px) var(--theme-space-4, 4px); font: var(--theme-weight-medium, 600) var(--theme-size-meta, 14px)/1.4 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-muted, #5f5569); }',
      'site-nav .bn-menu-link { display: block; padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); color: var(--theme-ink, #21172b); white-space: nowrap; }',
      'site-nav .bn-menu-link:hover { background: var(--theme-neutral-soft, #f3eef7); color: var(--theme-ink, #21172b); }',
      'site-nav .bn-menu-link:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: calc(var(--theme-focus-ring, 2px) * -1); }',
      'site-nav .bn-menu button:hover { background: var(--theme-neutral-soft, #f3eef7); }',
      'site-nav .bn-signin { white-space: nowrap; }',

      // --- the button that switches the page between the light and the dark ---
      // It stands at the right of the bar, before the person, for everyone:
      // the page is the light or the dark page whoever is looking at it. The
      // mark is drawn by the button itself, so the reader's own fonts need
      // not have a sun or a moon in them.
      // The controls at the right of the row stand in a group of their own, so
      // the row's own room keeps them together at the right of the bar and the
      // name of the site at the left.
      'site-nav .bn-right { display: flex; align-items: center; gap: var(--theme-space-8, 8px); flex: none; }',
      'site-nav .bn-theme { display: inline-flex; align-items: center; justify-content: center; width: var(--theme-control-tap, 36px); height: var(--theme-control-tap, 36px); flex: none; padding: 0; background: none; border: 0; border-radius: var(--theme-radius-pill, 999px); color: var(--theme-toggle-ink, #4b4155); cursor: pointer; transition: background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)), color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-theme:hover { color: var(--theme-toggle-ink-hover, #21172b); background: var(--theme-toggle-bg-hover, #f3eef7); }',
      'site-nav .bn-theme:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      // The sun: a disc with four rays, one at each side. The rays are two
      // thin bars crossing in the middle of the mark — one standing upright,
      // one lying down — and the disc sits on top of them. The mark's own
      // ground carries them, so the rays travel on the ink of the bar.
      'site-nav .bn-theme-sun { position: relative; display: block; width: var(--theme-shape-toggle-sun, 15px); height: var(--theme-shape-toggle-sun, 15px); background: linear-gradient(currentColor, currentColor) center / var(--theme-shape-toggle-ray, 1.5px) 100% no-repeat, linear-gradient(currentColor, currentColor) center / 100% var(--theme-shape-toggle-ray, 1.5px) no-repeat; }',
      'site-nav .bn-theme-sun::before { content: ""; position: absolute; inset: calc((var(--theme-shape-toggle-sun, 15px) - var(--theme-shape-toggle-sun-disc, 8px)) / 2); border-radius: 50%; background: currentColor; }',
      // The moon: a disc with a bite taken out of it, the way a crescent is
      // drawn. The bite is a second disc of the page's own ground, set over
      // the moon's upper right and a little larger than the moon itself, so
      // that its edge crosses the moon's edge and no rim of the old outline
      // is left behind. What is left of the ink is a crescent with its horns
      // pointing up and to the right.
      'site-nav .bn-theme-moon { position: relative; display: block; width: var(--theme-shape-toggle-moon, 13px); height: var(--theme-shape-toggle-moon, 13px); border-radius: 50%; background: currentColor; overflow: hidden; }',
      'site-nav .bn-theme-moon::after { content: ""; position: absolute; top: calc(var(--theme-shape-toggle-moon-bite, 4px) * -1); right: calc(var(--theme-shape-toggle-moon-bite, 4px) * -1); width: var(--theme-shape-toggle-moon-bite-disc, 15px); height: var(--theme-shape-toggle-moon-bite-disc, 15px); border-radius: 50%; background: var(--theme-bg, #ffffff); }',
      // One mark at a time: the sun on the light page, the moon on the dark
      // one. The button says which one it is offering.
      'site-nav .bn-theme-sun, site-nav .bn-theme-moon { display: none; }',
      'site-nav .bn-theme[data-theme="light"] .bn-theme-sun { display: block; }',
      'site-nav .bn-theme[data-theme="dark"] .bn-theme-moon { display: block; }',

      // --- the bell: what is new for the person ---
      // It stands in the group at the right, before the person. The mark is
      // drawn by the button, in the ink of the bar: a dome and a clapper. The
      // count sits on its corner and is not there at 0.
      'site-nav .bn-bell-wrap { position: relative; flex: none; }',
      'site-nav .bn-bell { position: relative; display: inline-flex; align-items: center; justify-content: center; width: var(--theme-control-tap, 36px); height: var(--theme-control-tap, 36px); flex: none; padding: 0; background: none; border: 0; border-radius: var(--theme-radius-pill, 999px); color: var(--theme-toggle-ink, #4b4155); cursor: pointer; transition: background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)), color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-bell:hover { color: var(--theme-toggle-ink-hover, #21172b); background: var(--theme-toggle-bg-hover, #f3eef7); }',
      'site-nav .bn-bell:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      // The body is a dome, its rim is a wider bar across the foot, and the clapper hangs below.
      'site-nav .bn-bell-mark { position: relative; display: block; width: var(--theme-shape-bell-width, 14px); height: var(--theme-shape-bell-height, 12px); margin-bottom: var(--theme-space-4, 4px); background: currentColor; border-radius: var(--theme-shape-bell-width, 14px) var(--theme-shape-bell-width, 14px) 0 0; }',
      'site-nav .bn-bell-mark::before { content: ""; position: absolute; left: calc(var(--theme-space-2, 2px) * -1); right: calc(var(--theme-space-2, 2px) * -1); bottom: 0; height: var(--theme-space-2, 2px); background: currentColor; border-radius: var(--theme-radius-pill, 999px); }',
      'site-nav .bn-bell-mark::after { content: ""; position: absolute; left: 50%; top: 100%; width: var(--theme-shape-bell-clapper, 5px); height: var(--theme-space-4, 4px); margin-left: calc(var(--theme-shape-bell-clapper, 5px) / -2); background: currentColor; border-radius: 0 0 var(--theme-shape-bell-clapper, 5px) var(--theme-shape-bell-clapper, 5px); }',
      'site-nav .bn-badge { position: absolute; top: 0; right: 0; box-sizing: border-box; min-width: var(--theme-shape-bell-badge, 18px); height: var(--theme-shape-bell-badge, 18px); padding: 0 var(--theme-space-4, 4px); display: inline-flex; align-items: center; justify-content: center; border-radius: var(--theme-radius-pill, 999px); background: var(--theme-accent, #6b3fa0); color: var(--theme-on-accent, #ffffff); font: var(--theme-weight-bold, 700) var(--theme-size-label, 13px)/1 var(--theme-font-body, system-ui, sans-serif); pointer-events: none; }',
      'site-nav .bn-badge[hidden] { display: none; }',
      'site-nav .bn-notes { position: absolute; right: 0; top: 100%; z-index: 50; box-sizing: border-box; width: var(--theme-width-menu-notes, 22rem); max-height: var(--theme-height-menu-notes, 26rem); overflow-y: auto; background: var(--theme-surface, #ffffff); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(33, 23, 43, 0.12)); border-radius: var(--theme-radius, 9px); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); }',
      'site-nav .bn-notes[hidden] { display: none; }',
      'site-nav .bn-note { display: block; padding: var(--theme-space-10, 10px) var(--theme-space-12, 12px); border-top: var(--theme-hairline, 1px) solid var(--theme-border, rgba(33, 23, 43, 0.12)); color: var(--theme-ink, #21172b); overflow-wrap: anywhere; line-height: var(--theme-leading-tight, 1.3); }',
      'site-nav .bn-note:hover { background: var(--theme-neutral-soft, #f3eef7); color: var(--theme-ink, #21172b); }',
      'site-nav .bn-note[data-unread="true"] { background: var(--theme-accent-soft, #efe6f7); }',
      'site-nav .bn-note:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: calc(var(--theme-focus-ring, 2px) * -1); }',
      'site-nav .bn-note-title { display: block; font-weight: var(--theme-weight-medium, 600); }',
      'site-nav .bn-note-detail, site-nav .bn-note-time { display: block; margin-top: var(--theme-space-4, 4px); color: var(--theme-muted, #5f5569); font-size: var(--theme-size-meta, 14px); }',
      'site-nav .bn-note[data-unread="true"] .bn-note-time { color: var(--theme-accent-deep, #5b2d91); font-weight: var(--theme-weight-medium, 600); }',
      'site-nav .bn-notes-empty { margin: 0; padding: var(--theme-space-12, 12px); color: var(--theme-muted, #5f5569); font-size: var(--theme-size-meta, 14px); }',

      // --- the button that opens the places on a narrow screen ---
      'site-nav .bn-burger { display: none; align-items: center; gap: var(--theme-space-8, 8px); flex: none; font: var(--theme-weight-medium, 600) var(--theme-size-nav, 14px)/1 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-ink-2, #4b4155); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-10, 10px); border-radius: var(--theme-radius-pill, 999px); cursor: pointer; white-space: nowrap; }',
      'site-nav .bn-burger:hover { color: var(--theme-ink, #21172b); background: var(--theme-neutral-soft, #f3eef7); }',
      'site-nav .bn-burger:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-burger-bars { display: grid; gap: var(--theme-space-4, 4px); width: var(--theme-space-12, 12px); }',
      'site-nav .bn-burger-bars span { display: block; height: var(--theme-space-2, 2px); background: currentColor; border-radius: var(--theme-radius-pill, 999px); }',
      // The controls at the right of the row stand in a group of their own: the
      // button that opens the places, the button that switches the page
      // between the light and the dark, and the person. The group's own room
      // puts them side by side, and the row's own room keeps the group at the
      // right of the bar.
      'site-nav .bn-bar > .bn-right { margin-left: auto; }',

      // --- a laptop: the row is as wide as the bar allows, never wider ---
      // The team and the month are the first to give way, then the room between
      // the places. A row that is still too long goes on to a second line: the
      // page is never pushed sideways.
      '@media (min-width: 1101px) and (max-width: 1400px) { site-nav .bn-since, site-nav .bn-team { display: none; } site-nav .bn-places { flex: 0 1 auto; min-width: 0; flex-wrap: wrap; gap: 0 var(--theme-space-4, 4px); } site-nav .bn-bar .bn-places .bn-tool { width: auto; } }',

      // --- the narrow screen: the places open under the bar ---
      // Below this width the places do not fit in one row with the name and the
      // account: they go behind a button, and open under the bar. This is the
      // width at which the page itself drops its sidebar, so the bar and the
      // page change over together.
      '@media (max-width: 1100px) { site-nav .bn-inner { padding: 0 var(--theme-space-12, 12px); } site-nav .bn-bar { position: relative; flex-wrap: nowrap; gap: var(--theme-space-10, 10px); } site-nav .bn-places { display: none; position: absolute; top: 100%; left: 0; right: 0; z-index: 40; flex-direction: column; align-items: flex-start; gap: var(--theme-space-8, 8px); padding: var(--theme-space-12, 12px) 0 var(--theme-space-16, 16px); background: var(--theme-surface, #ffffff); border-bottom: var(--theme-hairline, 1px) solid var(--theme-tan-hairline, #ddd5e4); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); } site-nav .bn-places.bn-open { display: flex; } site-nav .bn-burger { display: inline-flex; } site-nav .bn-account { flex: 0 1 auto; width: auto; min-width: 0; } site-nav .bn-since { display: none; } site-nav .bn-team { display: none; } }',
      // In the panel the places are a list: each one is a row of its own, the
      // width of the panel, so a thumb can follow them down.
      'site-nav .bn-places .bn-tool { width: 100%; padding: var(--theme-space-10, 10px) var(--theme-space-12, 12px); border-radius: var(--theme-radius, 9px); }',
      'site-nav .bn-places .bn-tool:hover { background: var(--theme-neutral-soft, #f3eef7); }',

      // On the narrowest screens, or a page zoomed to 400%, the points give way (the
      // certificates card says them too) and the site's name goes on to a second line: the bar never pushes the page sideways.
      '@media (max-width: 600px) { site-nav .bn-site { flex: 0 1 auto; min-width: 0; white-space: normal; line-height: var(--theme-leading-tight, 1.3); } }',
      '@media (max-width: 360px) { site-nav .bn-points { display: none; } }',

      // On a phone the bell's list spans the bar, so it is never wider than the
      // screen: the bar is the box it is set against.
      '@media (max-width: 600px) { site-nav .bn-bell-wrap { position: static; } site-nav .bn-bar { position: relative; } site-nav .bn-notes { left: 0; right: 0; width: auto; } }',

      // --- the motion off: the bar still does everything, it just does not move ---
      '@media (prefers-reduced-motion: reduce) { site-nav .bn-tool, site-nav .bn-me, site-nav .bn-bell, site-nav a { transition: none; } }',
    ].join('\n');
    document.head.appendChild(s);
  }

  function link(href, text, cls) {
    var a = document.createElement('a');
    a.href = href;
    a.textContent = text;
    if (cls) a.className = cls;
    return a;
  }

  // Where a place is, told from here: whether it is the page the person is on.
  function where(href) {
    try {
      var u = new URL(href, location.href);
      var want = u.pathname.replace(/\/+$/, '');
      var here = location.pathname.replace(/\/+$/, '');
      var same = u.origin === location.origin;
      return {
        here: same && want !== '' && (here === want || here.indexOf(want + '/') === 0),
      };
    } catch (e) { return { here: false }; }
  }

  // The month and the year a date falls in, the way a person says it.
  function monthYear(iso) {
    var d = new Date(iso + 'T00:00:00');
    if (isNaN(d.getTime())) return '';
    return d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  }

  // When a thing happened, the way a person says it: "5 minutes ago".
  function ago(iso) {
    var then = new Date(iso).getTime();
    if (isNaN(then)) return '';
    var minutes = Math.floor((Date.now() - then) / 60000);
    if (minutes < 1) return 'Just now';
    if (minutes < 60) return minutes + (minutes === 1 ? ' minute ago' : ' minutes ago');
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return hours + (hours === 1 ? ' hour ago' : ' hours ago');
    var days = Math.floor(hours / 24);
    return days + (days === 1 ? ' day ago' : ' days ago');
  }

  // The time left to something that is still to come: "Starts in 19 hours". It is
  // rounded down. Once it has passed, a page left open says so: "Started".
  function timeLeft(iso, kind) {
    var due = new Date(iso).getTime();
    if (isNaN(due)) return '';
    var starts = kind === 'event-soon';
    var minutes = Math.floor((due - Date.now()) / 60000);
    if (due - Date.now() <= 0) return starts ? 'Started' : 'Ended';
    var verb = starts ? 'Starts in ' : 'Ends in ';
    if (minutes < 1) return verb + 'less than a minute';
    if (minutes < 60) return verb + minutes + (minutes === 1 ? ' minute' : ' minutes');
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return verb + hours + (hours === 1 ? ' hour' : ' hours');
    var days = Math.floor(hours / 24);
    return verb + days + (days === 1 ? ' day' : ' days');
  }

  // Whether an address is on another site than this page.
  function away(href) {
    try { return new URL(href, location.href).origin !== location.origin; } catch (e) { return false; }
  }

  class SiteNav extends HTMLElement {
    connectedCallback() {
      // The things to undo when this bar goes: the listeners it put on the
      // document. One abort controller takes them all off at once, so a bar
      // that is taken off the page takes nothing of its own with it.
      this.abort = new AbortController();
      // The menus of the bar, each with the way to close it: opening one closes the others.
      this.closers = [];
      ensureStyles();
      var up = this.up = (this.dataset.up || ORIGIN).replace(/\/$/, '');
      var self = this;
      if (!up) return;
      this.read().then(function (nav) { self.render(nav); }).catch(function () { self.renderBare(); });
      POINTS_CHANGED.forEach(function (name) {
        document.addEventListener(name, function (event) {
          if (event && event.detail && event.detail.type === 'points') self.rereadPoints();
        }, { signal: self.abort.signal });
      });
    }

    // What the dashboard app says about the bar, now.
    read() {
      return fetch(this.up + '/api/nav/', { credentials: 'include' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
    }

    // The points, read again after a task was finished on the page. Only the
    // chip is touched: the bar is not rebuilt, so an open menu stays open. Only
    // the newest read counts, and a read that fails leaves the chip as it was.
    rereadPoints() {
      var self = this;
      var turn = this.pointsTurn = (this.pointsTurn || 0) + 1;
      this.read().then(function (nav) {
        if (turn === self.pointsTurn && nav && nav.me) self.paintPoints(self.querySelector('.bn-account'), nav.me.points);
      }).catch(function () {});
    }

    // The chip that says what the finished tasks were worth. A person with
    // none, or a server that does not say, gets no chip.
    paintPoints(wrap, value) {
      if (!wrap) return;
      var chip = wrap.querySelector('.bn-points');
      if (!(typeof value === 'number' && value > 0)) {
        if (chip) chip.remove();
        return;
      }
      if (!chip) {
        chip = document.createElement('span');
        chip.className = 'bn-points';
        wrap.insertBefore(chip, wrap.querySelector('.bn-me'));
      }
      chip.textContent = value + (value === 1 ? ' point' : ' points');
    }

    disconnectedCallback() {
      if (this.abort) this.abort.abort();
    }

    render(nav) {
      var inner = document.createElement('div');
      inner.className = 'bn-inner';
      // The places are built first: the bar's button opens them.
      this.places = this.placesRow(nav);
      inner.appendChild(this.bar(nav));
      this.textContent = '';
      this.appendChild(inner);
    }

    // The places could not be read. The bar is not left out: the way home and the
    // button for the light and the dark need nothing from the server.
    renderBare() {
      if (this.children.length) return;
      var inner = document.createElement('div');
      inner.className = 'bn-inner';
      var bar = document.createElement('nav');
      bar.className = 'bn-bar';
      bar.setAttribute('aria-label', 'Site');
      bar.appendChild(this.wordmark({ name: 'Home', url: this.up + '/' }));
      var right = document.createElement('div');
      right.className = 'bn-right';
      right.appendChild(this.themeButton());
      bar.appendChild(right);
      inner.appendChild(bar);
      this.appendChild(inner);
    }

    // The bar: one row. The name of the site on the left, the places a
    // volunteer goes to in the middle, and the person who is signed in on the
    // right.
    bar(nav) {
      var bar = document.createElement('nav');
      bar.className = 'bn-bar';
      bar.setAttribute('aria-label', nav.site.name);
      bar.appendChild(this.wordmark(nav.site));
      // The places go in the middle of the row, between the name of the site
      // and the person. The row's own room keeps them there.
      if (this.places) bar.appendChild(this.places);
      // The controls a volunteer reaches for are together at the right of the
      // row: the button that opens the places, the button that switches the
      // page between the light and the dark, and the person's own initials.
      // They stand in a group of their own, so the row's own room keeps them
      // at the right and the name of the site at the left.
      var right = document.createElement('div');
      right.className = 'bn-right';
      var burger = this.burger(bar, this.places);
      if (burger) right.appendChild(burger);
      // The button that switches the page between the light and the dark. It
      // is there for everyone, signed in or out: the page is the light or
      // the dark page whoever is looking at it.
      right.appendChild(this.themeButton());
      // The bell, for someone signed in. A server that does not count what is
      // new (an older one) sends no number, and then there is no bell.
      if (nav.me && typeof nav.me.unread === 'number') right.appendChild(this.bell(nav.me.unread));
      if (nav.me) {
        right.appendChild(this.account(nav.me, nav.login_url));
      } else if (location.href !== nav.site.url) {
        // The dashboard app's front page carries its own Sign in; say it once.
        right.appendChild(link(nav.login_url + '?next=' + encodeURIComponent(location.href), 'Sign in', 'bn-signin'));
      }
      bar.appendChild(right);
      return bar;
    }

    // The name of the site. What this place is, the page's own heading says:
    // the bar has one job, which is to take a person where they go.
    wordmark(site) {
      var a = document.createElement('a');
      a.className = 'bn-site';
      a.href = site.url;
      a.appendChild(document.createTextNode(site.name));
      return a;
    }

    // The button that switches the page between the light and the dark.
    //
    // It is drawn, not a character: a sun on the light page and a moon on
    // the dark one, each in the ink of the bar. The mark says which page the
    // button will bring, and the button's own name says it in words, for a
    // reader who cannot see the mark.
    themeButton() {
      var api = themeApi();
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'bn-theme';
      var sun = document.createElement('span');
      sun.className = 'bn-theme-sun';
      sun.setAttribute('aria-hidden', 'true');
      var moon = document.createElement('span');
      moon.className = 'bn-theme-moon';
      moon.setAttribute('aria-hidden', 'true');
      button.appendChild(sun);
      button.appendChild(moon);

      // The mark follows the page, and the button's name says what it does
      // from where the page is now.
      function paint() {
        var now = api.current();
        button.setAttribute('data-theme', now);
        button.setAttribute('aria-label', now === api.dark ? 'Switch to the light page' : 'Switch to the dark page');
      }
      paint();

      button.addEventListener('click', function (e) {
        e.stopPropagation();
        api.toggle();
        paint();
      });
      return button;
    }

    // The places: the row of pills under the bar, on their own row between
    // two rules, the way the mock draws them. They sit to the left and do not
    // fill the width.
    placesRow(nav) {
      var tools = nav.tools || [];
      if (!tools.length) return null;
      var row = document.createElement('div');
      row.className = 'bn-places';
      row.id = 'bn-places-' + (++SEQ);
      row.setAttribute('role', 'group');
      row.setAttribute('aria-label', 'Places to go');
      tools.forEach(function (t) { row.appendChild(this.pill(t)); }, this);
      return row;
    }

    // The button that opens the places when the screen is too narrow for
    // them. On a wide screen it is hidden and the places sit on their own
    // row, in the open.
    burger(bar, places) {
      if (!places) return null;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'bn-burger';
      button.setAttribute('aria-expanded', 'false');
      button.setAttribute('aria-controls', places.id);
      var bars = document.createElement('span');
      bars.className = 'bn-burger-bars';
      bars.setAttribute('aria-hidden', 'true');
      for (var i = 0; i < 3; i++) bars.appendChild(document.createElement('span'));
      button.appendChild(bars);
      button.appendChild(document.createTextNode('Menu'));

      function close(returnFocus) {
        if (!places.classList.contains('bn-open')) return;
        places.classList.remove('bn-open');
        button.setAttribute('aria-expanded', 'false');
        if (returnFocus) button.focus();
      }
      button.addEventListener('click', function (e) {
        e.stopPropagation();
        var open = !places.classList.contains('bn-open');
        places.classList.toggle('bn-open', open);
        button.setAttribute('aria-expanded', String(open));
        // The place that opened is the first place: the keyboard follows it
        // there, so the places are read without reaching for the mouse.
        if (open) {
          var first = places.querySelector('a');
          if (first) first.focus();
        }
      });
      // A click anywhere else, or the Escape key, closes the places again.
      // The listeners go with the bar: they are on the controller it holds.
      var signal = this.abort.signal;
      document.addEventListener('click', function () { close(false); }, { signal: signal });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') close(true);
      }, { signal: signal });
      return button;
    }

    // One place: its name and where it goes. The note says what the place is
    // for — how much of it is waiting, or who to ask. There is no shape in
    // front of the name: the words are the whole of it.
    pill(t) {
      var a = document.createElement('a');
      a.className = 'bn-tool';
      a.href = t.url;
      var at = where(t.url);
      // The name, and under it the note: what the place is for.
      var text = document.createElement('span');
      text.className = 'bn-tool-text';
      text.appendChild(document.createTextNode(t.label || ''));
      if (t.note) {
        var note = document.createElement('span');
        note.className = 'bn-tool-note';
        note.textContent = t.note;
        text.appendChild(note);
      }
      a.appendChild(text);
      if (at.here) a.setAttribute('aria-current', 'page');
      return a;
    }

    // Closes every menu of the bar but the one that is being opened.
    closeOthers(keep) {
      this.closers.forEach(function (close) { if (close !== keep) close(); });
    }

    // The bell: a button, and under it the list of what is new. The count on it
    // came with the bar's facts. Opening it reads the list; only once the list
    // is on the screen is the bell told it was seen, and only then does the count
    // go. A list that cannot be read says so, and is not drawn as an empty one.
    bell(unread) {
      var up = this.up;
      var self = this;
      var wrap = document.createElement('span');
      wrap.className = 'bn-bell-wrap';
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'bn-bell';
      button.setAttribute('aria-haspopup', 'true');
      button.setAttribute('aria-expanded', 'false');
      var mark = document.createElement('span');
      mark.className = 'bn-bell-mark';
      mark.setAttribute('aria-hidden', 'true');
      var badge = document.createElement('span');
      badge.className = 'bn-badge';
      badge.setAttribute('aria-hidden', 'true');
      button.append(mark, badge);
      var panel = document.createElement('div');
      panel.className = 'bn-notes';
      panel.id = 'bn-notes-' + (++SEQ);
      panel.hidden = true;
      button.setAttribute('aria-controls', panel.id);

      function paint(count) {
        badge.hidden = !(count > 0);
        badge.textContent = count > 9 ? '9+' : String(count);
        button.setAttribute('aria-label', count > 0 ? 'Notifications, ' + count + ' unread' : 'Notifications');
      }
      paint(unread);

      // Whether the person wants it open: a press that is still waiting for the
      // list is not shown if they have closed it since.
      var wanted = false;
      var turn = 0;
      function close(returnFocus) {
        wanted = false;
        turn += 1;
        var was = !panel.hidden;
        panel.hidden = true;
        button.setAttribute('aria-expanded', 'false');
        if (returnFocus && was) button.focus();
      }
      this.closers.push(close);

      function say(text) {
        var p = document.createElement('p');
        p.className = 'bn-notes-empty';
        p.textContent = text;
        return p;
      }

      function row(entry) {
        var a = document.createElement('a');
        a.className = 'bn-note';
        a.href = entry.url;
        a.setAttribute('data-unread', entry.unread ? 'true' : 'false');
        if (away(entry.url)) {
          a.setAttribute('target', '_blank');
          a.setAttribute('rel', 'noopener noreferrer');
        }
        var title = document.createElement('span');
        title.className = 'bn-note-title';
        title.textContent = entry.title || '';
        a.appendChild(title);
        if (entry.detail) {
          var detail = document.createElement('span');
          detail.className = 'bn-note-detail';
          detail.setAttribute('dir', 'auto');
          detail.textContent = entry.detail;
          a.appendChild(detail);
        }
        var time = document.createElement('span');
        time.className = 'bn-note-time';
        time.textContent = (entry.unread ? 'New · ' : '') + (entry.due ? timeLeft(entry.due, entry.kind) : ago(entry.at));
        a.appendChild(time);
        return a;
      }

      function show(children) {
        var head = document.createElement('div');
        head.className = 'bn-menu-head';
        head.textContent = 'Notifications';
        panel.textContent = '';
        panel.appendChild(head);
        children.forEach(function (c) { panel.appendChild(c); });
        panel.hidden = false;
        button.setAttribute('aria-expanded', 'true');
      }

      // The bell is told only after the list is shown. If it cannot be told, the
      // count stays, so the next visit still says there is something new.
      function markSeen() {
        return fetch(up + '/api/me/notifications/seen/', {
          method: 'POST', credentials: 'include', headers: { 'X-Embed': '1' },
        }).then(function (r) {
          if (!r.ok) throw new Error(r.status);
          paint(0);
        }).catch(function () {});
      }

      function open() {
        wanted = true;
        var mine = ++turn;
        self.closeOthers(close);
        fetch(up + '/api/me/notifications/', { credentials: 'include' })
          .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
          .then(function (body) {
            if (!body || !Array.isArray(body.entries)) throw new Error('not a list');
            return body;
          })
          .then(function (body) {
            if (!wanted || mine !== turn) return;
            show(body.entries.length ? body.entries.map(row) : [say('Nothing new.')]);
            if (body.unread > 0) return markSeen();
            paint(0);
          }, function () {
            if (!wanted || mine !== turn) return;
            var failed = say('Your notifications could not be loaded.');
            failed.setAttribute('role', 'alert');
            show([failed]);
          });
      }

      button.addEventListener('click', function (e) {
        e.stopPropagation();
        if (wanted) close(false);
        else open();
      });
      // A press inside the list is not a press elsewhere.
      panel.addEventListener('click', function (e) { e.stopPropagation(); });
      document.addEventListener('click', function () { close(false); }, { signal: this.abort.signal });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && wanted) close(true);
      }, { signal: this.abort.signal });
      wrap.append(button, panel);
      return wrap;
    }

    // The person's initials open a menu with what is known of them, and Sign
    // out. Signing out ends the session on this dashboard app and lands on its
    // sign-in page, which says that the sign-in provider keeps a session of
    // its own.
    account(me, signIn) {
      var up = this.up;
      var wrap = document.createElement('span');
      wrap.className = 'bn-account';
      var toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'bn-me';
      toggle.textContent = initials(me.name);
      // The letters on the button are in its name too: a person who works by voice says what they see.
      toggle.setAttribute('aria-label', me.name + ', ' + toggle.textContent);
      toggle.setAttribute('aria-haspopup', 'true');
      toggle.setAttribute('aria-expanded', 'false');
      var menu = document.createElement('div');
      menu.className = 'bn-menu';
      menu.hidden = true;
      // Who the person is: their name, always. A team is not here: no team is
      // known yet, and a badge that named one would be made up.
      var note = document.createElement('div');
      note.className = 'bn-menu-note';
      note.textContent = me.since
        ? me.name + ' — volunteer since ' + monthYear(me.since)
        : me.name;
      menu.appendChild(note);
      // The person's own page of what this app keeps about them, for everyone signed in, so it
      // is not in the editors' group. A server that sends no address gets no link.
      if (typeof me.data_url === 'string' && me.data_url) {
        var mine = document.createElement('a');
        mine.className = 'bn-menu-link';
        mine.href = me.data_url;
        mine.textContent = 'Your data';
        menu.appendChild(mine);
      }
      // The pages an editor works on, from the server: a volunteer is given
      // none, and then there is no heading and no gap. Each is a real link.
      if (me.links && me.links.length) {
        var head = document.createElement('div');
        head.className = 'bn-menu-head';
        head.textContent = 'For editors';
        menu.appendChild(head);
        me.links.forEach(function (l) {
          var a = document.createElement('a');
          a.className = 'bn-menu-link';
          a.href = l.url;
          a.textContent = l.count > 0 ? l.label + ' (' + l.count + ')' : l.label;
          menu.appendChild(a);
        });
      }
      if (me.team) {
        // The team they are on, beside their initials. A person in no team
        // gets no chip: a badge that named one would be made up.
        var team = document.createElement('span');
        team.className = 'bn-team';
        team.textContent = me.team;
        wrap.appendChild(team);
      }
      if (me.since) {
        // Beside their initials: the month they joined, which is what is
        // known of them.
        var since = document.createElement('span');
        since.className = 'bn-since';
        since.textContent = 'Volunteer since ' + monthYear(me.since);
        wrap.appendChild(since);
      }
      var out = document.createElement('button');
      out.type = 'button';
      out.textContent = 'Sign out';
      var failed = null;
      out.addEventListener('click', function (e) {
        // The menu stays open, so a failure is said where the press was.
        e.stopPropagation();
        if (failed) { failed.remove(); failed = null; }
        fetch(up + '/api/logout/', { method: 'POST', credentials: 'include', headers: { 'X-Embed': '1' } })
          .then(function (r) {
            if (!r.ok) throw new Error(r.status);
            location.assign(signIn + '?signed_out=1');
          })
          .catch(function () {
            failed = document.createElement('div');
            failed.className = 'bn-menu-head';
            failed.setAttribute('role', 'alert');
            failed.textContent = 'Sign out did not work. Try again.';
            menu.appendChild(failed);
          });
      });
      menu.appendChild(out);
      var self = this;
      this.closers.push(function () {
        menu.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
      });
      var closeMe = this.closers[this.closers.length - 1];
      toggle.addEventListener('click', function (e) {
        e.stopPropagation();
        menu.hidden = !menu.hidden;
        toggle.setAttribute('aria-expanded', String(!menu.hidden));
        if (!menu.hidden) self.closeOthers(closeMe);
      });
      // A click elsewhere closes the menu. The listener goes with the bar.
      document.addEventListener('click', function () {
        menu.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
      }, { signal: this.abort.signal });
      document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape' || menu.hidden) return;
        menu.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
        toggle.focus();
      }, { signal: this.abort.signal });
      wrap.append(toggle, menu);
      // The points go in beside the name, before the round mark.
      this.paintPoints(wrap, me.points);
      return wrap;
    }
  }

  customElements.define('site-nav', SiteNav);
})();
