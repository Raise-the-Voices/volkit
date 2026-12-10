// <site-nav>: the dashboard app's nav bar, mounted on its pages and on any other app
// that loads this file, so every place looks like one (CONTRACT.md section 6).
//
//   <script src="https://dashboard.example/static/embed/nav.js" defer></script>
//   <site-nav></site-nav>
//
// It reads from the dashboard app that served the script; data-up names another.
//
// The bar is one row: the site's name on the left, the places a volunteer goes
// to in the middle, and the person who is signed in on the right. All of it
// comes from the dashboard app (GET <data-up>/api/nav/), shown to anyone
// signed in. No hostname is built here. Signed out: the site name and "Sign in".
// Quiet failure: if the dashboard app does not answer, the bar shows nothing.
// Vanilla JS, no shadow DOM, textContent-only writes. Restyle from the host page
// with `site-nav .bn-bar`, `site-nav a`, `site-nav a[aria-current="page"]`.

(function () {
  'use strict';
  if (window.customElements && customElements.get('site-nav')) return;

  // Counts the bars, so each bar's places have an id of their own. Two bars on
  // one page each need an id the button can name.
  var SEQ = 0;

  // The mark of each tool: a shape of its own colour, so a place in the row is
  // told apart from the others at a glance. A tool this bar does not know
  // gets no mark at all, rather than one that means nothing.
  //
  // The mark is found by the name of the place, so a place renamed by an admin
  // loses its mark until its new name is added here. The server could say
  // what kind of place this is instead; it does not yet.
  // A place is named by whoever named it last: the settings say "Task board"
  // and an admin says "Tasks", and both are the task board. So each mark
  // answers to every name that place goes by.
  var MARKS = [
    [/^(task board|tasks?)$/i, 'bn-mark-b'],
    [/^cases?$/i, 'bn-mark-c'],
    [/^(onboarding guide|handbook)$/i, 'bn-mark-o'],
    [/^team chat$/i, 'bn-mark-t'],
  ];

  function markOf(label) {
    var name = (label || '').trim();
    for (var i = 0; i < MARKS.length; i++) {
      if (MARKS[i][0].test(name)) return MARKS[i][1];
    }
    // A place this bar does not know is a plain link: no disc, no shape. The
    // row would be saying something about it that nobody has said.
    return '';
  }

  // The letters of a person's name, for the round mark beside their own.
  function initials(name) {
    var parts = (name || '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return '';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  // The dashboard app that served this file; data-up overrides it.
  var ORIGIN = document.currentScript ? new URL(document.currentScript.src).origin : '';

  function ensureStyles() {
    if (document.getElementById('site-nav-styles')) return;
    var s = document.createElement('style');
    s.id = 'site-nav-styles';
    s.textContent = [
      // --- the bar: the name of the site, the places, the person ---
      'site-nav { display: block; background: var(--theme-bg, #faf7f2); font: var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); }',
      'site-nav .bn-inner { max-width: var(--theme-width-page, 1400px); margin: 0 auto; padding: 0 var(--theme-width-gutter, 30px); }',
      // The bar is one row: the name of the site on the left, the places a
      // volunteer goes to in the middle, and the person who is signed in on
      // the right.
      'site-nav .bn-bar { display: flex; align-items: center; gap: var(--theme-space-16, 16px); min-height: var(--theme-height-bar, 48px); }',
      // The name of the site. It is the accent; the page's own heading says
      // what this place is.
      'site-nav .bn-site { display: flex; align-items: baseline; gap: var(--theme-space-8, 8px); font-weight: var(--theme-weight-bold, 700); font-size: var(--theme-size-wordmark, 17px); letter-spacing: var(--theme-track-tight, -0.01em); color: var(--theme-accent-deep, #5b2d91); padding: 0; white-space: nowrap; flex: none; }',
      'site-nav .bn-site:hover { color: var(--theme-accent-deep, #5b2d91); background: none; }',
      'site-nav a { color: var(--theme-ink-2, #4a423a); text-decoration: none; transition: color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav a:hover { color: var(--theme-ink, #1f1a16); }',
      'site-nav a[aria-current="page"] { color: var(--theme-accent-deep, #5b2d91); font-weight: var(--theme-weight-bold, 700); }',

      // --- the places: a row of pills, each with a mark of its own ---
      // The row does not wrap: the bar is one row, and below 1100px the places
      // go behind the button that opens them.
      'site-nav .bn-tools { display: flex; flex-wrap: nowrap; align-items: center; gap: var(--theme-space-8, 8px); }',
      'site-nav .bn-tool { display: inline-flex; align-items: center; gap: var(--theme-space-8, 8px); color: var(--theme-ink-2, #4a423a); text-decoration: none; font: var(--theme-weight-medium, 600) var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); padding: var(--theme-space-4, 4px) var(--theme-space-12, 12px) var(--theme-space-4, 4px) var(--theme-space-4, 4px); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(31, 26, 22, 0.12)); border-radius: var(--theme-radius-pill, 999px); background: var(--theme-surface, #ffffff); white-space: nowrap; transition: border-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)), background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-tool:hover { color: var(--theme-ink, #1f1a16); background: var(--theme-neutral-soft, #f2ede4); border-color: var(--theme-rail, #cdb891); }',
      // The page you are on: the pill says so, with a ground of its own and
      // the accent for its words.
      'site-nav .bn-tool[aria-current="page"] { color: var(--theme-accent-deep, #5b2d91); background: var(--theme-pill-active, #efe6f7); border-color: var(--theme-accent-line, #cdbfdd); }',
      'site-nav .bn-tool:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      // A place on another site: a small arrow, so a volunteer sees that the
      // link leaves this app before they follow it.
      'site-nav .bn-tool-out { display: inline-block; width: var(--theme-space-8, 8px); height: var(--theme-space-8, 8px); border-top: var(--theme-hairline, 1px) solid currentColor; border-right: var(--theme-hairline, 1px) solid currentColor; transform: rotate(45deg) translateY(-2px); opacity: 0.55; }',

      // --- the marks: a pale disc with the shape of the place on it ---
      // The shape is drawn in CSS: no image is fetched. Every disc is a pale
      // ground, so one of them is never read as the one that is picked.
      'site-nav .bn-mark { flex: none; display: inline-flex; align-items: center; justify-content: center; width: var(--theme-shape-mark, 20px); height: var(--theme-shape-mark, 20px); border-radius: 50%; background: var(--theme-chip-sand, #f3eee5); color: var(--theme-mark-amber, #8a5b00); }',
      'site-nav .bn-mark-b { background: var(--theme-chip-lilac, #efedf0); color: var(--theme-mark-purple, #5b2d91); }',
      'site-nav .bn-mark-c { background: var(--theme-chip-sand, #f3eee5); color: var(--theme-mark-amber, #8a5b00); }',
      'site-nav .bn-mark-o { background: var(--theme-chip-moss, #edf1ec); color: var(--theme-mark-green, #4f7440); }',
      'site-nav .bn-mark-t { background: var(--theme-chip-lilac, #efedf0); color: var(--theme-mark-plum, #624c70); }',
      // The marks themselves. Each is a small shape, drawn with the borders
      // and the shadows of the box model: no picture, no font.
      // The board: a list of rows.
      'site-nav .bn-mark-b::after { content: ""; width: var(--theme-space-10, 10px); height: var(--theme-space-8, 8px); border: 2px solid currentColor; border-radius: 2px; box-shadow: inset 0 3px 0 -1px currentColor, inset 0 7px 0 -1px currentColor; }',
      // The cases: a folder, its tab cut out of the top.
      'site-nav .bn-mark-c::after { content: ""; width: var(--theme-space-10, 10px); height: var(--theme-space-8, 8px); border: 2px solid currentColor; border-radius: 2px; border-top-width: 2px; }',
      // The guide: a page, its spine down the left.
      'site-nav .bn-mark-o::after { content: ""; width: var(--theme-space-8, 8px); height: var(--theme-space-10, 10px); border: 2px solid currentColor; border-radius: 2px; border-left-width: 4px; }',
      // The team chat: a bubble with its tail.
      'site-nav .bn-mark-t::after { content: ""; width: var(--theme-space-10, 10px); height: var(--theme-space-8, 8px); border: 2px solid currentColor; border-radius: 3px; transform: translateY(-1px); }',

      // --- the account: the person's initials, and the menu under them ---
      // It sits at the far right of the bar.
      'site-nav .bn-account { position: relative; flex: none; width: max-content; display: flex; align-items: center; gap: var(--theme-space-8, 8px); margin-left: auto; }',
      'site-nav .bn-since { order: -1; padding: var(--theme-space-4, 4px) var(--theme-space-12, 12px); border-radius: var(--theme-radius-pill, 999px); background: var(--theme-chip-ground, #f1e8dc); color: var(--theme-ink-2, #4a423a); font: var(--theme-weight-regular, 400) var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); white-space: nowrap; }',
      'site-nav .bn-me { display: inline-flex; align-items: center; justify-content: center; width: var(--theme-shape-badge, 26px); height: var(--theme-shape-badge, 26px); flex: none; font-family: var(--theme-font-body, system-ui, sans-serif); font-size: var(--theme-size-label, 11.5px); font-weight: var(--theme-weight-bold, 700); color: var(--theme-accent-deep, #5b2d91); background: var(--theme-surface, #ffffff); border: var(--theme-hairline-strong, 1.5px) solid var(--theme-accent, #6b3fa0); border-radius: 50%; padding: 0; cursor: pointer; white-space: nowrap; transition: background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-me:hover { background: var(--theme-accent-soft, #efe6f7); }',
      'site-nav .bn-me:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-menu { position: absolute; right: 0; top: 100%; z-index: 50; min-width: 9rem; padding: var(--theme-space-4, 4px) 0; background: var(--theme-surface, #ffffff); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(31, 26, 22, 0.12)); border-radius: var(--theme-radius, 7px); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); }',
      'site-nav .bn-menu[hidden] { display: none; }',
      'site-nav .bn-menu-note { padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); font: var(--theme-size-meta, 12px)/1.4 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-muted, #6d6459); border-bottom: var(--theme-hairline, 1px) solid var(--theme-border, rgba(31, 26, 22, 0.12)); }',
      'site-nav .bn-menu button { display: block; width: 100%; text-align: left; font-family: inherit; font-size: inherit; font-weight: inherit; color: var(--theme-ink, #1f1a16); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); cursor: pointer; }',
      'site-nav .bn-menu button:hover { background: var(--theme-neutral-soft, #f2ede4); }',
      'site-nav .bn-signin { margin-left: auto; }',

      // --- the button that opens the places on a narrow screen ---
      'site-nav .bn-burger { display: none; align-items: center; gap: var(--theme-space-8, 8px); flex: none; font: var(--theme-weight-medium, 600) var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-ink-2, #4a423a); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-10, 10px); border-radius: var(--theme-radius-pill, 999px); cursor: pointer; white-space: nowrap; }',
      'site-nav .bn-burger:hover { color: var(--theme-ink, #1f1a16); background: var(--theme-neutral-soft, #f2ede4); }',
      'site-nav .bn-burger:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-burger-bars { display: grid; gap: var(--theme-space-4, 4px); width: var(--theme-space-12, 12px); }',
      'site-nav .bn-burger-bars span { display: block; height: var(--theme-space-2, 2px); background: currentColor; border-radius: var(--theme-radius-pill, 999px); }',
      // The button that opens the places and the person are together at the
      // right of the bar: the two controls a volunteer reaches for. The button
      // takes the room that is left, so the person's own initials sit right
      // beside it rather than at the far edge.
      'site-nav .bn-bar > .bn-burger { margin-left: auto; }',
      'site-nav .bn-bar > .bn-burger + .bn-account { margin-left: var(--theme-space-8, 8px); }',

      // --- the narrow screen: the places open under the bar ---
      // Below this width the places do not fit in one row with the name and the
      // account: they go behind a button, and open under the bar. This is the
      // width at which the page itself drops its sidebar, so the bar and the
      // page change over together.
      '@media (max-width: 1100px) { site-nav .bn-inner { padding: 0 var(--theme-space-12, 12px); } site-nav .bn-bar { position: relative; flex-wrap: nowrap; gap: var(--theme-space-10, 10px); } site-nav .bn-tools { display: none; position: absolute; top: 100%; left: 0; right: 0; z-index: 40; flex-direction: column; align-items: flex-start; gap: var(--theme-space-8, 8px); padding: var(--theme-space-12, 12px) 0 var(--theme-space-16, 16px); background: var(--theme-surface, #ffffff); border-bottom: var(--theme-hairline, 1px) solid var(--theme-tan-hairline, #e6ddd0); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); } site-nav .bn-bar.bn-open .bn-tools { display: flex; } site-nav .bn-burger { display: inline-flex; } site-nav .bn-account { flex: 0 1 auto; width: auto; min-width: 0; margin-left: var(--theme-space-8, 8px); } site-nav .bn-since { display: none; } }',
      // In the panel the places are a list: each one is a row of its own, the
      // width of the panel, so a thumb can follow them down.
      'site-nav .bn-tools .bn-tool { width: 100%; padding: var(--theme-space-10, 10px) var(--theme-space-12, 12px); border-radius: var(--theme-radius, 7px); }',
      'site-nav .bn-tools .bn-tool:hover { background: var(--theme-neutral-soft, #f2ede4); }',

      // --- the motion off: the bar still does everything, it just does not move ---
      '@media (prefers-reduced-motion: reduce) { site-nav .bn-tool, site-nav .bn-me, site-nav a { transition: none; } }',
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

  // Where a place is, told from here: whether it is the page the person is on,
  // and whether it is on another site, so the link leaves this app.
  function where(href) {
    try {
      var u = new URL(href, location.href);
      var want = u.pathname.replace(/\/+$/, '');
      var here = location.pathname.replace(/\/+$/, '');
      var same = u.origin === location.origin;
      return {
        here: same && want !== '' && (here === want || here.indexOf(want + '/') === 0),
        outside: !same,
      };
    } catch (e) { return { here: false, outside: false }; }
  }

  // The month and the year a date falls in, the way a person says it.
  function monthYear(iso) {
    var d = new Date(iso + 'T00:00:00');
    if (isNaN(d.getTime())) return '';
    return d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  }

  class SiteNav extends HTMLElement {
    connectedCallback() {
      // The things to undo when this bar goes: the listeners it put on the
      // document. One abort controller takes them all off at once, so a bar
      // that is taken off the page takes nothing of its own with it.
      this.abort = new AbortController();
      ensureStyles();
      var up = this.up = (this.dataset.up || ORIGIN).replace(/\/$/, '');
      var self = this;
      if (!up) return;
      fetch(up + '/api/nav/', { credentials: 'include' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (nav) { self.render(nav); })
        .catch(function () {});
    }

    disconnectedCallback() {
      if (this.abort) this.abort.abort();
    }

    render(nav) {
      var inner = document.createElement('div');
      inner.className = 'bn-inner';
      inner.appendChild(this.bar(nav));
      this.textContent = '';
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
      var tools = this.tools(nav);
      if (tools) bar.appendChild(tools);
      // The two controls a volunteer reaches for are together at the right of
      // the row: the button that opens the places, and the person's own
      // initials. On a wide screen the places are in the bar itself and the
      // button is not there, so the initials stand alone at the right.
      var burger = this.burger(bar, tools);
      if (burger) bar.appendChild(burger);
      if (nav.me) {
        bar.appendChild(this.account(nav.me, nav.site.url));
      } else if (location.href !== nav.site.url) {
        // The dashboard app's front page carries its own Sign in; say it once.
        bar.appendChild(link(nav.login_url + '?next=' + encodeURIComponent(location.href), 'Sign in', 'bn-signin'));
      }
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

    // The places: the row of tools, in the middle of the bar.
    tools(nav) {
      var tools = nav.tools || [];
      if (!tools.length) return null;
      var row = document.createElement('div');
      row.className = 'bn-tools';
      row.id = 'bn-tools-' + (++SEQ);
      row.setAttribute('role', 'group');
      row.setAttribute('aria-label', 'Places to go');
      tools.forEach(function (t) { row.appendChild(this.pill(t)); }, this);
      return row;
    }

    // The button that opens the places when the bar is too narrow for them. On a
    // wide screen it is hidden and the places sit in the bar itself.
    burger(bar, tools) {
      if (!tools) return null;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'bn-burger';
      button.setAttribute('aria-expanded', 'false');
      button.setAttribute('aria-controls', tools.id);
      var bars = document.createElement('span');
      bars.className = 'bn-burger-bars';
      bars.setAttribute('aria-hidden', 'true');
      for (var i = 0; i < 3; i++) bars.appendChild(document.createElement('span'));
      button.appendChild(bars);
      button.appendChild(document.createTextNode('Menu'));

      function close(returnFocus) {
        if (!bar.classList.contains('bn-open')) return;
        bar.classList.remove('bn-open');
        button.setAttribute('aria-expanded', 'false');
        if (returnFocus) button.focus();
      }
      button.addEventListener('click', function (e) {
        e.stopPropagation();
        var open = !bar.classList.contains('bn-open');
        bar.classList.toggle('bn-open', open);
        button.setAttribute('aria-expanded', String(open));
        // The place that opened is the first place: the keyboard follows it
        // there, so the places are read without reaching for the mouse.
        if (open) {
          var first = tools.querySelector('a');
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

    // One pill: its name and where it goes.
    pill(t) {
      var a = document.createElement('a');
      a.className = 'bn-tool';
      a.href = t.url;
      var kind = markOf(t.label);
      var at = where(t.url);
      if (kind) {
        var mark = document.createElement('span');
        mark.className = 'bn-mark ' + kind;
        // The mark is a picture of the tool, not a word of it: it is quiet to
        // a screen reader, which reads the name beside it.
        mark.setAttribute('aria-hidden', 'true');
        a.appendChild(mark);
      }
      a.appendChild(document.createTextNode(t.label || ''));
      if (at.outside) {
        // The place is on another site. The arrow says so, and the words of it
        // say so too, for a screen reader that reads the link out.
        var out = document.createElement('span');
        out.className = 'bn-tool-out';
        out.setAttribute('aria-hidden', 'true');
        a.appendChild(out);
        a.setAttribute('title', t.label + ' is on another site');
      }
      if (at.here) a.setAttribute('aria-current', 'page');
      return a;
    }

    // The person's initials open a menu with what is known of them, and Sign
    // out. Signing out ends the session on this dashboard app and lands on its
    // front page; the sign-in provider keeps its own session, so signing back
    // in is one click.
    account(me, home) {
      var up = this.up;
      var wrap = document.createElement('span');
      wrap.className = 'bn-account';
      var toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'bn-me';
      toggle.textContent = initials(me.name);
      toggle.setAttribute('aria-label', me.name);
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
      out.addEventListener('click', function () {
        fetch(up + '/api/logout/', { method: 'POST', credentials: 'include', headers: { 'X-Embed': '1' } })
          .then(function () { location.assign(home); });
      });
      menu.appendChild(out);
      toggle.addEventListener('click', function (e) {
        e.stopPropagation();
        menu.hidden = !menu.hidden;
        toggle.setAttribute('aria-expanded', String(!menu.hidden));
      });
      // A click elsewhere closes the menu. The listener goes with the bar.
      document.addEventListener('click', function () {
        menu.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
      }, { signal: this.abort.signal });
      wrap.append(toggle, menu);
      return wrap;
    }
  }

  customElements.define('site-nav', SiteNav);
})();
