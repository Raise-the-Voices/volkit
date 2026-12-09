// <site-nav>: the dashboard app's nav bar, mounted on its pages and on any other app
// that loads this file, so every place looks like one (CONTRACT.md section 6).
//
//   <script src="https://dashboard.example/static/embed/nav.js" defer></script>
//   <site-nav></site-nav>
//
// It reads from the dashboard app that served the script; data-up names another.
//
// The bar is one row: the site's name on the left, the places a volunteer goes to
// in the middle, and the person who is signed in on the right. All of it comes from
// the dashboard app (GET <data-up>/api/nav/), shown to anyone signed in. No hostname
// is built here. Signed out: the site name and "Sign in". Quiet failure: if the
// dashboard app does not answer, the bar shows nothing.
// On a narrow screen the places do not fit in the row: they go behind a "Menu"
// button and open under the bar, so the row stays one row.
// Vanilla JS, no shadow DOM, textContent-only writes. Restyle from the host page
// with `site-nav .bn-bar`, `site-nav a`, `site-nav a[aria-current="page"]`.

(function () {
  'use strict';
  if (window.customElements && customElements.get('site-nav')) return;

  // Counts the bars, so each bar's places have an id of their own.
  var SEQ = 0;

  // The dashboard app that served this file; data-up overrides it.
  var ORIGIN = document.currentScript ? new URL(document.currentScript.src).origin : '';

  function ensureStyles() {
    if (document.getElementById('site-nav-styles')) return;
    var s = document.createElement('style');
    s.id = 'site-nav-styles';
    s.textContent = [
      'site-nav { display: block; background: var(--theme-surface, #ffffff); border-bottom: var(--theme-hairline, 1px) solid var(--theme-border-strong, #e8e1d6); font: var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); }',
      'site-nav .bn-inner { max-width: var(--theme-width-page, 1400px); margin: 0 auto; padding: 0 var(--theme-space-24, 24px); }',
      // The row: the name, the places, the account.
      'site-nav .bn-bar { display: flex; align-items: center; flex-wrap: wrap; gap: var(--theme-space-16, 16px); min-height: var(--theme-height-bar, 48px); }',
      'site-nav .bn-site { font-weight: var(--theme-weight-bold, 700); font-size: var(--theme-size-wordmark, 17px); letter-spacing: var(--theme-track-tight, -0.01em); color: var(--theme-accent-deep, #5b2d91); padding: 0; white-space: nowrap; }',
      'site-nav .bn-site:hover { color: var(--theme-accent-deep, #5b2d91); background: none; }',
      // The places: even links in the middle, no boxes.
      'site-nav .bn-tools { display: flex; flex: 1; flex-wrap: wrap; align-items: center; justify-content: center; gap: var(--theme-space-4, 4px); }',
      'site-nav .bn-tool { color: var(--theme-ink-2, #4a423a); text-decoration: none; font: var(--theme-weight-medium, 600) var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); padding: var(--theme-space-4, 4px) var(--theme-space-8, 8px); border-radius: var(--theme-radius-pill, 999px); white-space: nowrap; transition: color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)), background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-tool:hover { color: var(--theme-ink, #1f1a16); background: var(--theme-neutral-soft, #f2ede4); }',
      'site-nav .bn-tool[aria-current="page"] { color: var(--theme-accent-deep, #5b2d91); font-weight: var(--theme-weight-bold, 700); }',
      'site-nav .bn-tool:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      // The account: the person's name, and the menu under it. It sits at the
      // right because the places take the room between them.
      'site-nav .bn-account { position: relative; flex: none; width: max-content; }',
      'site-nav .bn-me { font-family: var(--theme-font-body, system-ui, sans-serif); font-size: var(--theme-size-nav, 13px); font-weight: var(--theme-weight-medium, 600); color: var(--theme-ink-2, #4a423a); background: none; border: 0; padding: var(--theme-space-4, 4px) var(--theme-space-8, 8px); border-radius: var(--theme-radius-pill, 999px); cursor: pointer; white-space: nowrap; max-width: 16em; text-align: right; overflow: hidden; text-overflow: ellipsis; transition: color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)), background-color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav .bn-me:hover { color: var(--theme-ink, #1f1a16); background: var(--theme-neutral-soft, #f2ede4); }',
      'site-nav .bn-me:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-menu { position: absolute; right: 0; top: 100%; z-index: 50; min-width: 9rem; padding: var(--theme-space-4, 4px) 0; background: var(--theme-surface, #ffffff); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(31, 26, 22, 0.12)); border-radius: var(--theme-radius, 7px); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); }',
      'site-nav .bn-menu[hidden] { display: none; }',
      'site-nav .bn-menu-note { padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); font: var(--theme-size-meta, 12px)/1.4 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-muted, #6d6459); border-bottom: var(--theme-hairline, 1px) solid var(--theme-border, rgba(31, 26, 22, 0.12)); }',
      'site-nav .bn-menu button { display: block; width: 100%; text-align: left; font-family: inherit; font-size: inherit; font-weight: inherit; color: var(--theme-ink, #1f1a16); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); cursor: pointer; }',
      'site-nav .bn-menu button:hover { background: var(--theme-neutral-soft, #f2ede4); }',
      'site-nav a { color: var(--theme-ink-2, #4a423a); text-decoration: none; transition: color var(--theme-duration-quick, 150ms) var(--theme-ease, cubic-bezier(0.2, 0, 0, 1)); }',
      'site-nav a:hover { color: var(--theme-ink, #1f1a16); }',
      'site-nav a[aria-current="page"] { color: var(--theme-accent-deep, #5b2d91); font-weight: var(--theme-weight-bold, 700); }',
      'site-nav .bn-signin { margin-left: auto; }',
      // The button that opens the places on a narrow screen: the bar is one
      // row, and the places would not fit in it.
      'site-nav .bn-burger { display: none; align-items: center; gap: var(--theme-space-8, 8px); flex: none; font: var(--theme-weight-medium, 600) var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-ink-2, #4a423a); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-10, 10px); border-radius: var(--theme-radius-pill, 999px); cursor: pointer; white-space: nowrap; }',
      'site-nav .bn-burger:hover { color: var(--theme-ink, #1f1a16); background: var(--theme-neutral-soft, #f2ede4); }',
      'site-nav .bn-burger:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #6b3fa0); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-burger-bars { display: grid; gap: var(--theme-space-4, 4px); width: var(--theme-space-12, 12px); }',
      'site-nav .bn-burger-bars span { display: block; height: var(--theme-space-2, 2px); background: currentColor; border-radius: var(--theme-radius-pill, 999px); }',
      // Below this width the places do not fit in one row with the name and the
      // account: they go behind a button, and open under the bar.
      '@media (max-width: 900px) { site-nav .bn-inner { padding: 0 var(--theme-space-12, 12px); } site-nav .bn-bar { position: relative; flex-wrap: nowrap; gap: var(--theme-space-10, 10px); } site-nav .bn-tools { display: none; position: absolute; top: 100%; left: 0; right: 0; z-index: 40; flex-direction: column; align-items: flex-start; gap: var(--theme-space-2, 2px); padding: var(--theme-space-8, 8px) 0; background: var(--theme-surface, #ffffff); border-bottom: var(--theme-hairline, 1px) solid var(--theme-border-strong, #e8e1d6); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(31, 26, 22, 0.10)); } site-nav .bn-bar.bn-open .bn-tools { display: flex; } site-nav .bn-burger { display: inline-flex; } site-nav .bn-account { flex: 0 1 auto; width: auto; min-width: 0; margin-left: auto; } site-nav .bn-me { display: block; max-width: 12em; } site-nav .bn-tool { padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); } }',
      // The motion off: the bar still does everything, it just does not move.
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

  function isHere(href) {
    try {
      var u = new URL(href, location.href);
      var want = u.pathname.replace(/\/+$/, '');
      var here = location.pathname.replace(/\/+$/, '');
      return u.origin === location.origin && want !== '' && (here === want || here.indexOf(want + '/') === 0);
    } catch (e) { return false; }
  }

  // The month and the year a date falls in, the way a person says it.
  function monthYear(iso) {
    var d = new Date(iso + 'T00:00:00');
    if (isNaN(d.getTime())) return '';
    return d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  }

  class SiteNav extends HTMLElement {
    connectedCallback() {
      if (this._started) return;
      this._started = true;
      ensureStyles();
      var up = this.up = (this.dataset.up || ORIGIN).replace(/\/$/, '');
      var self = this;
      if (!up) return;
      fetch(up + '/api/nav/', { credentials: 'include' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (nav) { self.render(nav); })
        .catch(function () {});
    }

    render(nav) {
      var inner = document.createElement('div');
      inner.className = 'bn-inner';
      inner.appendChild(this.bar(nav));
      this.textContent = '';
      this.appendChild(inner);
    }

    // The row: the site's name, the places, the account.
    bar(nav) {
      var bar = document.createElement('nav');
      bar.className = 'bn-bar';
      bar.setAttribute('aria-label', nav.site.name);
      bar.appendChild(link(nav.site.url, nav.site.name, 'bn-site'));
      var tools = this.tools(nav);
      if (tools) bar.appendChild(tools);
      if (nav.me) {
        bar.appendChild(this.account(nav.me, nav.site.url));
      } else if (location.href !== nav.site.url) {
        // The dashboard app's front page carries its own Sign in; say it once.
        bar.appendChild(link(nav.login_url + '?next=' + encodeURIComponent(location.href), 'Sign in', 'bn-signin'));
      }
      var burger = this.burger(bar, tools);
      if (burger) bar.appendChild(burger);
      return bar;
    }

    // The places: the row of tools, in the middle of the bar.
    tools(nav) {
      var tools = nav.tools || [];
      if (!tools.length) return null;
      var row = document.createElement('div');
      row.className = 'bn-tools';
      row.id = 'bn-tools-' + (++SEQ);
      tools.forEach(function (t) { row.appendChild(this.tool(t)); }, this);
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
      function close() {
        bar.classList.remove('bn-open');
        button.setAttribute('aria-expanded', 'false');
      }
      button.addEventListener('click', function (e) {
        e.stopPropagation();
        var open = !bar.classList.contains('bn-open');
        bar.classList.toggle('bn-open', open);
        button.setAttribute('aria-expanded', String(open));
      });
      // A click anywhere else, or the Escape key, closes the places again.
      document.addEventListener('click', close);
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') close();
      });
      return button;
    }

    // One tool: its name and where it goes.
    tool(t) {
      var a = document.createElement('a');
      a.className = 'bn-tool';
      a.href = t.url;
      a.textContent = t.label || '';
      if (isHere(t.url)) a.setAttribute('aria-current', 'page');
      return a;
    }

    // The person's name opens a menu with what is known of them, and Sign out.
    // Signing out ends the session on this dashboard app and lands on its front
    // page; the sign-in provider keeps its own session, so signing back in is
    // one click.
    account(me, home) {
      var up = this.up;
      var wrap = document.createElement('span');
      wrap.className = 'bn-account';
      var toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'bn-me';
      toggle.textContent = me.name;
      toggle.setAttribute('aria-haspopup', 'true');
      toggle.setAttribute('aria-expanded', 'false');
      var menu = document.createElement('div');
      menu.className = 'bn-menu';
      menu.hidden = true;
      if (me.since) {
        // What is known of the person. A team is not here: no team is known yet,
        // and a badge that named one would be made up.
        var note = document.createElement('div');
        note.className = 'bn-menu-note';
        note.textContent = 'Volunteer since ' + monthYear(me.since);
        menu.appendChild(note);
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
      document.addEventListener('click', function () {
        menu.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
      });
      wrap.append(toggle, menu);
      return wrap;
    }
  }

  customElements.define('site-nav', SiteNav);
})();
