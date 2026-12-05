// <site-nav>: the dashboard app's nav bar, mounted on its pages and on any other app
// that loads this file, so every place looks like one (CONTRACT.md section 6).
//
//   <script src="https://dashboard.example/static/embed/nav.js" defer></script>
//   <site-nav></site-nav>
//
// It reads from the dashboard app that served the script; data-up names another.
//
// The bar has two rows. The top row names the site and says who is signed in;
// the row under it holds the places a volunteer goes to. Both come from the
// dashboard app (GET <data-up>/api/nav/), shown to anyone signed in. No hostname
// is built here. Signed out: the site name and "Sign in". Quiet failure: if the
// dashboard app does not answer, the bar shows nothing.
// Vanilla JS, no shadow DOM, textContent-only writes. Restyle from the host page
// with `site-nav .bn-bar`, `site-nav a`, `site-nav a[aria-current="page"]`.

(function () {
  'use strict';
  if (window.customElements && customElements.get('site-nav')) return;

  // The dashboard app that served this file; data-up overrides it.
  var ORIGIN = document.currentScript ? new URL(document.currentScript.src).origin : '';

  // The colours of the marks on the tools. The theme holds them; this is the
  // order they are used in.
  var MARKS = 6;

  function ensureStyles() {
    if (document.getElementById('site-nav-styles')) return;
    var s = document.createElement('style');
    s.id = 'site-nav-styles';
    s.textContent = [
      'site-nav { display: block; font: var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); }',
      'site-nav .bn-inner { max-width: var(--theme-width-page, 1400px); margin: 0 auto; padding: 0 var(--theme-space-24, 24px); }',
      // The top row: the site's name, what is known of the person, the account.
      'site-nav .bn-bar { display: flex; align-items: center; flex-wrap: wrap; gap: var(--theme-space-10, 10px); min-height: 44px; padding: var(--theme-space-8, 8px) 0; border-bottom: var(--theme-hairline, 1px) solid var(--theme-border-strong, #e2e6e5); }',
      'site-nav .bn-spacer { flex: 1; }',
      'site-nav .bn-site { font-weight: var(--theme-weight-bold, 700); font-size: var(--theme-size-wordmark, 17px); letter-spacing: var(--theme-track-tight, -0.01em); color: var(--theme-accent-deep, #1d5257); padding-left: 0; white-space: nowrap; }',
      'site-nav .bn-chips { display: flex; gap: var(--theme-space-8, 8px); }',
      'site-nav .bn-chip { font: var(--theme-size-control, 12.5px)/1 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-ink-2, #4c5453); background: var(--theme-neutral-soft, #eef1f0); border-radius: var(--theme-radius-pill, 999px); padding: var(--theme-space-4, 4px) var(--theme-space-12, 12px); white-space: nowrap; }',
      'site-nav .bn-account { position: relative; flex: none; margin-left: auto; }',
      'site-nav .bn-me { display: flex; align-items: center; gap: var(--theme-space-8, 8px); font: inherit; color: var(--theme-ink-2, #4c5453); background: none; border: 0; padding: var(--theme-space-4, 4px) var(--theme-space-12, 12px); border-radius: var(--theme-radius-pill, 999px); cursor: pointer; white-space: nowrap; }',
      'site-nav .bn-me:hover { background: var(--theme-neutral-soft, #eef1f0); }',
      'site-nav .bn-avatar { display: grid; place-items: center; width: var(--theme-control-box, 28px); height: var(--theme-control-box, 28px); border-radius: var(--theme-radius-pill, 999px); background: var(--theme-accent, #25646a); color: var(--theme-on-accent, #ffffff); font: var(--theme-weight-bold, 700) var(--theme-size-badge, 11px)/1 var(--theme-font-body, system-ui, sans-serif); }',
      'site-nav .bn-name { max-width: 12em; overflow: hidden; text-overflow: ellipsis; }',
      'site-nav .bn-menu { position: absolute; right: 0; top: 100%; z-index: 50; min-width: 9rem; padding: var(--theme-space-4, 4px) 0; background: var(--theme-surface, #ffffff); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(22, 26, 26, 0.10)); border-radius: var(--theme-radius, 7px); box-shadow: var(--theme-shadow-menu, 0 6px 20px rgba(0,0,0,0.08)); }',
      'site-nav .bn-menu[hidden] { display: none; }',
      'site-nav .bn-menu button { display: block; width: 100%; text-align: left; font: inherit; color: var(--theme-ink, #161a1a); background: none; border: 0; padding: var(--theme-space-8, 8px) var(--theme-space-12, 12px); cursor: pointer; }',
      'site-nav .bn-menu button:hover { background: var(--theme-neutral-soft, #eef1f0); }',
      // The row of tools: the places a volunteer goes to.
      'site-nav .bn-tools { display: flex; flex-wrap: wrap; gap: var(--theme-space-10, 10px); padding: var(--theme-space-16, 16px) 0 var(--theme-space-24, 24px); }',
      'site-nav .bn-tool { display: flex; align-items: center; gap: var(--theme-space-8, 8px); font: var(--theme-weight-bold, 700) var(--theme-size-nav, 13px)/1 var(--theme-font-body, system-ui, sans-serif); color: var(--theme-ink, #161a1a); text-decoration: none; background: var(--theme-surface, #ffffff); border: var(--theme-hairline, 1px) solid var(--theme-border, rgba(22, 26, 26, 0.10)); border-radius: var(--theme-radius-pill, 999px); padding: var(--theme-space-8, 8px) var(--theme-space-16, 16px); box-shadow: var(--theme-shadow, 0 1px 3px rgba(22, 26, 26, 0.07)); }',
      'site-nav .bn-tool:hover { border-color: var(--theme-accent, #25646a); }',
      'site-nav .bn-tool:focus-visible { outline: var(--theme-focus-ring, 2px) solid var(--theme-accent, #25646a); outline-offset: var(--theme-focus-ring, 2px); }',
      'site-nav .bn-ic { display: grid; place-items: center; width: var(--theme-control-box, 28px); height: var(--theme-control-box, 28px); border-radius: var(--theme-radius, 7px); color: var(--theme-on-accent, #ffffff); font: var(--theme-weight-bold, 700) var(--theme-size-badge, 11px)/1 var(--theme-font-body, system-ui, sans-serif); }',
      'site-nav .bn-ic-0 { background: var(--theme-cat-0, #007fa3); }',
      'site-nav .bn-ic-1 { background: var(--theme-cat-1, #c94f58); }',
      'site-nav .bn-ic-2 { background: var(--theme-cat-2, #5c8a27); }',
      'site-nav .bn-ic-3 { background: var(--theme-cat-3, #9d4270); }',
      'site-nav .bn-ic-4 { background: var(--theme-cat-4, #a3780a); }',
      'site-nav .bn-ic-5 { background: var(--theme-cat-5, #009b83); }',
      'site-nav a { color: var(--theme-ink-2, #4c5453); text-decoration: none; padding: var(--theme-space-4, 4px) var(--theme-space-10, 10px); border-radius: var(--theme-radius-pill, 999px); white-space: nowrap; }',
      'site-nav a:hover { color: var(--theme-ink, #161a1a); background: var(--theme-neutral-soft, #eef1f0); }',
      'site-nav a[aria-current="page"] { color: var(--theme-ink, #161a1a); font-weight: var(--theme-weight-medium, 600); }',
      'site-nav .bn-signin { margin-left: auto; }',
      // On a narrow screen the top row keeps only the name and the account; the
      // badge of the person drops to a row of its own under them.
      '@media (max-width: 760px) { site-nav .bn-inner { padding: 0 var(--theme-space-12, 12px); } site-nav .bn-spacer { display: none; } site-nav .bn-chips { order: 3; flex-basis: 100%; } }',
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
      inner.appendChild(this.topBar(nav));
      var tools = this.toolRow(nav);
      if (tools) inner.appendChild(tools);
      this.textContent = '';
      this.appendChild(inner);
    }

    // The top row: the site's name, what is known of the person, the account.
    topBar(nav) {
      var bar = document.createElement('nav');
      bar.className = 'bn-bar';
      bar.setAttribute('aria-label', nav.site.name);
      bar.appendChild(link(nav.site.url, nav.site.name, 'bn-site'));
      var chips = this.chips(nav.me);
      if (chips) bar.appendChild(chips);
      var spacer = document.createElement('span');
      spacer.className = 'bn-spacer';
      bar.appendChild(spacer);
      if (nav.me) {
        bar.appendChild(this.account(nav.me, nav.site.url));
      } else if (location.href !== nav.site.url) {
        // The dashboard app's front page carries its own Sign in; say it once.
        bar.appendChild(link(nav.login_url + '?next=' + encodeURIComponent(location.href), 'Sign in', 'bn-signin'));
      }
      return bar;
    }

    // What is known of the person. A team is not here: no team is known yet,
    // and a badge that named one would be made up.
    chips(me) {
      if (!me || !me.since) return null;
      var wrap = document.createElement('span');
      wrap.className = 'bn-chips';
      var chip = document.createElement('span');
      chip.className = 'bn-chip';
      chip.textContent = 'Volunteer since ' + monthYear(me.since);
      wrap.appendChild(chip);
      return wrap;
    }

    // The row of tools: the places a volunteer goes to.
    toolRow(nav) {
      var tools = nav.tools || [];
      if (!tools.length) return null;
      var row = document.createElement('nav');
      row.className = 'bn-tools';
      row.setAttribute('aria-label', 'Where to go');
      tools.forEach(function (t, i) { row.appendChild(this.tool(t, i)); }, this);
      return row;
    }

    // One tool: its mark, its name, and where it goes.
    tool(t, i) {
      var a = document.createElement('a');
      a.className = 'bn-tool';
      a.href = t.url;
      if (isHere(t.url)) a.setAttribute('aria-current', 'page');
      var mark = document.createElement('span');
      mark.className = 'bn-ic bn-ic-' + (i % MARKS);
      mark.textContent = (t.label || '').charAt(0);
      a.appendChild(mark);
      var name = document.createElement('span');
      name.className = 'bn-name';
      name.textContent = t.label || '';
      a.appendChild(name);
      return a;
    }

    // The person's name opens a menu with Sign out. Signing out ends the session on
    // this dashboard app and lands on its front page; the sign-in provider keeps its own
    // session, so signing back in is one click.
    account(me, home) {
      var up = this.up;
      var wrap = document.createElement('span');
      wrap.className = 'bn-account';
      var toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'bn-me';
      if (me.initials) {
        var mark = document.createElement('span');
        mark.className = 'bn-avatar';
        mark.textContent = me.initials;
        toggle.appendChild(mark);
      }
      var name = document.createElement('span');
      name.className = 'bn-name';
      name.textContent = me.name;
      toggle.appendChild(name);
      toggle.setAttribute('aria-haspopup', 'true');
      toggle.setAttribute('aria-expanded', 'false');
      var menu = document.createElement('div');
      menu.className = 'bn-menu';
      menu.hidden = true;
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
