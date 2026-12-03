// <dashboard-grid> — a dashboard a person can arrange, and that stays arranged.
//
// The page lists its cards as children, in default order, each with an id and a
// width out of 12:
//
//   <dashboard-grid data-up="https://dashboard.example" data-dashboard="home">
//     <section class="card" data-card="pie" data-w="5"> <h2>The pie</h2> ... </section>
//     ...
//   </dashboard-grid>
//   <script src="https://dashboard.example/static/embed/grid.js" defer></script>
//
// What a person can do: drag a card by its heading, drag its side to make it wider
// or narrower, hide it (x), bring it back (Add a card), see one card at a time, and
// reset to the page's default (with undo). Their arrangement is saved in the dashboard app
// (GET/PUT/DELETE /api/me/layouts/<dashboard>/) and only they change it.
//
// Cards come and go on their own: a card the page removes (not for this person) or
// that sets itself `hidden` (nothing to show) leaves the grid and comes back if it
// fills in. That is never saved as the person's choice.
//
// Heights follow content. On a narrow screen the grid is one column in the saved
// order, and nothing is dragged or saved there.
//
// Built on GridStack.js (MIT, vendor/). Same conventions as every card: vanilla JS,
// no shadow DOM, textContent-only writes, quiet failure.
//
// One file on purpose: other apps mount <dashboard-grid> by loading this URL, so it
// must stand alone. The styles live in grid.css beside it; the rules that decide the
// layout are kept here too, for a page that loads only the script.

(function () {
  'use strict';
  if (window.customElements && customElements.get('dashboard-grid')) return;

  var HERE = (document.currentScript && document.currentScript.src) || '';
  var BASE = HERE.slice(0, HERE.lastIndexOf('/') + 1);
  var COLS = 12;
  var NARROW = 760;

  // ---- Elements ---------------------------------------------------------
  // Built with textContent only: nothing from the page or from the API is ever
  // read as HTML.

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function button(text, onClick) {
    var b = el('button', null, text);
    b.type = 'button';
    if (onClick) b.addEventListener('click', onClick);
    return b;
  }

  // ---- Styles -----------------------------------------------------------
  // The grid's styles live in grid.css. A page that loads only this script still
  // needs the rules that decide the layout, so they are here as well: the same
  // rules, the same order, the same declarations. :where() keeps their weight
  // below the stylesheet's, so grid.css always wins where the two meet.

  var FALLBACK_CSS = [
    ':where(dashboard-grid) { display: block; }',
    ':where(dashboard-grid) .bg-out { display: none; }',
    ':where(dashboard-grid) .grid-stack-item-content { overflow: visible !important; }',
    ':where(dashboard-grid).bg-static .bg-hide { display: none; }',
    ':where(dashboard-grid).bg-narrow .grid-stack { display: flex; flex-direction: column; gap: 12px; height: auto !important; min-height: 0 !important; }',
    ':where(dashboard-grid).bg-narrow .grid-stack-item { position: relative !important; top: auto !important; left: auto !important; width: 100% !important; height: auto !important; transform: none !important; }',
    ':where(dashboard-grid).bg-narrow .grid-stack-item > .grid-stack-item-content { position: relative !important; inset: auto !important; }',
    ':where(dashboard-grid).bg-narrow .ui-resizable-handle { display: none !important; }',
    ':where(dashboard-grid).bg-one .grid-stack { height: auto !important; min-height: 0 !important; }',
    ':where(dashboard-grid).bg-one .grid-stack-item { display: none; }',
    ':where(dashboard-grid).bg-one .grid-stack-item.bg-current { display: block; position: relative !important; top: auto !important; left: auto !important; width: 100% !important; height: auto !important; transform: none !important; }',
    ':where(dashboard-grid).bg-one .grid-stack-item.bg-current > .grid-stack-item-content { position: relative !important; inset: auto !important; }',
    ':where(dashboard-grid).bg-one .ui-resizable-handle { display: none !important; }',
  ].join('\n');

  function ensureStyles() {
    var brought = document.querySelector('head link[href*="grid.css"]');
    if (brought) {
      // The page brought the stylesheet. If it did not load, the rules below stand in.
      if (!brought.sheet) installFallback();
      return;
    }
    installFallback();
    var link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = BASE + 'grid.css';
    link.dataset.gridStyle = '';
    document.head.appendChild(link);
  }

  function installFallback() {
    if (document.getElementById('dashboard-grid-styles')) return;
    var s = document.createElement('style');
    s.id = 'dashboard-grid-styles';
    s.textContent = FALLBACK_CSS;
    document.head.appendChild(s);
  }

  function loadGridStack() {
    if (window.GridStack) return Promise.resolve(window.GridStack);
    if (!document.querySelector('link[data-gridstack]')) {
      var l = document.createElement('link');
      l.rel = 'stylesheet';
      l.href = BASE + 'vendor/gridstack.min.css';
      l.dataset.gridstack = '';
      document.head.appendChild(l);
    }
    return new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = BASE + 'vendor/gridstack-all.js';
      s.onload = function () { window.GridStack ? resolve(window.GridStack) : reject(); };
      s.onerror = reject;
      document.head.appendChild(s);
    });
  }

  // ---- The arrangement --------------------------------------------------
  // What the person saved, and where each card sits. Bookkeeping only: it knows
  // nothing about the DOM and nothing about the network.

  // Default positions: pack the cards left to right in page order, 12 columns a
  // row. y is only an ordering key; heights come from content and the grid packs up.
  function defaults(cards) {
    var out = {}, x = 0, row = 0;
    cards.forEach(function (c) {
      if (x + c.w > COLS) { x = 0; row += 1; }
      out[c.id] = { x: x, y: row * 100, w: c.w };
      x += c.w;
    });
    return out;
  }

  class LayoutState {
    constructor(cards) {
      this.cards = cards;
      this.defaultPos = defaults(cards);
      this.saved = { items: {}, hidden: [], view: 'grid', current: '' };
      this.canSave = false;
    }

    // Where a card was put on a wide screen: what the person saved, else the default.
    // A card the person has not placed yet goes after everything they arranged.
    intended(id) {
      if (this.saved.items[id]) return this.saved.items[id];
      var d = this.defaultPos[id];
      if (!Object.keys(this.saved.items).length) return d;
      return { x: d.x, y: 100000 + d.y, w: d.w };
    }

    // Cards on the grid in reading order: top to bottom, left to right.
    // On a narrow screen the grid's own rows are distorted by tall content, so the
    // order comes from where the cards were put on a wide one.
    order(nodes, narrow) {
      var self = this;
      var placed = (nodes || []).filter(function (n) { return n.id; }).map(function (n) {
        var p = narrow ? self.intended(n.id) : n;
        return { id: n.id, x: p.x, y: p.y };
      });
      placed.sort(function (a, b) { return a.y - b.y || a.x - b.x; });
      return placed.map(function (n) { return n.id; });
    }

    // Positions of what is on the grid now, merged over what was saved, so a card
    // that is absent today keeps its place for the day it comes back.
    merge(nodes) {
      var items = Object.assign({}, this.saved.items);
      (nodes || []).forEach(function (n) {
        if (n.id) items[n.id] = { x: n.x, y: n.y, w: n.w };
      });
      return items;
    }

    // The arrangement as it is now: to save, or to undo a reset with.
    snapshot(nodes) {
      return {
        items: this.merge(nodes),
        hidden: this.saved.hidden.slice(),
        view: this.saved.view,
        current: this.saved.current,
      };
    }

    // Take an arrangement as it was saved, or as it was handed over.
    apply(layout) {
      this.saved = {
        items: layout.items || {},
        hidden: layout.hidden || [],
        view: layout.view || 'grid',
        current: layout.current || '',
      };
      this.defaultPos = defaults(this.cards);
    }
  }

  // ---- The layout endpoint ----------------------------------------------
  // The person's own arrangement, in the dashboard app. It is theirs: nobody
  // else writes it, and this app copies nothing from it.

  class LayoutApi {
    constructor(up, dashboard) {
      this.up = up;
      this.dashboard = dashboard;
    }

    url() {
      return this.up + '/api/me/layouts/' + encodeURIComponent(this.dashboard) + '/';
    }

    // The saved arrangement, or null when there is none to keep: signed out, or
    // the dashboard app unreachable.
    load() {
      if (!this.up) return Promise.resolve(null);
      return fetch(this.url(), { credentials: 'include' })
        .then(function (r) {
          if (!r.ok) throw new Error(r.status);
          return r.json();
        })
        .then(function (data) {
          var l = (data && data.layout) || {};
          return {
            items: l.items && typeof l.items === 'object' && !Array.isArray(l.items) ? l.items : {},
            // Kept even for cards not on this page today, so the choice holds when they return.
            hidden: Array.isArray(l.hidden) ? l.hidden.filter(function (id) { return typeof id === 'string'; }) : [],
            view: l.view === 'one' ? 'one' : 'grid',
            current: typeof l.current === 'string' ? l.current : '',
          };
        })
        .catch(function () { return null; });
    }

    put(layout) {
      return fetch(this.url(), {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-Embed': '1' },
        body: JSON.stringify({ layout: layout }),
      })
        .then(function (r) { if (!r.ok) throw new Error(r.status); });
    }

    remove() {
      return fetch(this.url(), {
        method: 'DELETE', credentials: 'include', headers: { 'X-Embed': '1' },
      })
        .then(function (r) { if (!r.ok) throw new Error(r.status); });
    }
  }

  // ---- The pieces a person sees -----------------------------------------

  // The "Add a card" dropdown: the cards the person hid, waiting to come back.
  class AddMenu {
    constructor(onPick) {
      var self = this;
      this.el = el('span', 'bg-add');
      this.button = button('Add a card', function (e) {
        e.stopPropagation();
        self.toggle();
      });
      this.list = el('ul');
      this.list.hidden = true;
      this.el.append(this.button, this.list);
      this.button.setAttribute('aria-haspopup', 'true');
      this.button.setAttribute('aria-expanded', 'false');
      document.addEventListener('click', function () { self.close(); });
    }

    toggle() {
      this.list.hidden = !this.list.hidden;
      this.button.setAttribute('aria-expanded', String(!this.list.hidden));
    }

    close() {
      if (this.list.hidden) return;
      this.list.hidden = true;
      this.button.setAttribute('aria-expanded', 'false');
    }

    // entries: the hidden cards, [{id, title}].
    render(entries, canSave, onPick) {
      var self = this;
      this.list.textContent = '';
      entries.forEach(function (entry) {
        var li = el('li');
        li.appendChild(button(entry.title, function () {
          self.close();
          onPick(entry.id);
        }));
        self.list.appendChild(li);
      });
      this.el.hidden = !canSave || !this.list.children.length;
    }
  }

  // The row of controls above the cards: what the grid shows, and what a person
  // can change about it.
  class Toolbar {
    constructor(actions) {
      this.el = el('div', 'bg-tools');
      this.note = el('span', 'bg-note');
      this.grid = button('All cards', function () { actions.view('grid', true); });
      this.one = button('One at a time', function () { actions.view('one', true); });
      this.add = new AddMenu(function (id) { actions.show(id); });
      this.reset = button('Reset', function () { actions.reset(); });
      this.el.append(this.note, this.grid, this.one, this.add.el, this.reset);
      this.el.hidden = true;
    }

    // Links the page wants beside these controls (e.g. another view of the same
    // dashboard) are marked data-tool and join the row.
    takeLinks(host) {
      var self = this;
      Array.prototype.slice.call(host.querySelectorAll(':scope > [data-tool]')).forEach(function (t) {
        self.el.appendChild(t);
      });
    }

    // Signed out, or the dashboard app unreachable: an arrangement could not be
    // kept, so nothing can be moved and only the page's own links show in the row.
    setEditable(on) {
      [this.grid, this.one, this.add.el, this.reset].forEach(function (b) { b.hidden = !on; });
    }

    setView(view) {
      this.grid.setAttribute('aria-pressed', String(view === 'grid'));
      this.one.setAttribute('aria-pressed', String(view === 'one'));
    }

    setNote(text) {
      this.note.textContent = text;
    }

    // What was just done, and the way back.
    showReset(undo) {
      this.note.textContent = '';
      this.note.append('Reset. ', undo);
    }
  }

  // The row of tabs, shown when the grid shows one card at a time.
  class ViewTabs {
    constructor(onPick) {
      this.el = el('div', 'bg-tabs');
      this.el.setAttribute('role', 'tablist');
      this.el.hidden = true;
      this.onPick = onPick;
    }

    // entries: the cards on the grid, [{id, title}]; current: the one on show.
    render(entries, current) {
      var self = this;
      this.el.textContent = '';
      entries.forEach(function (entry) {
        var b = button(entry.title, function () { self.onPick(entry.id); });
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', String(entry.id === current));
        self.el.appendChild(b);
      });
    }
  }

  // The card's heading becomes the drag handle and carries the hide control.
  function cardTitle(card) {
    if (card.node.dataset.title) return card.node.dataset.title;
    var t = card.node.querySelector('.card-title, h2');
    return t ? t.firstChild && t.firstChild.nodeType === 3 ? t.firstChild.textContent.trim() : t.textContent.trim() : card.id;
  }

  function decorateHead(card, onHide) {
    var head = card.node.querySelector('.card-head, .card-header, h2');
    if (!head) return;
    head.classList.add('bg-handle');
    var hide = el('button', 'bg-hide', '×');
    hide.type = 'button';
    hide.setAttribute('aria-label', 'Hide ' + cardTitle(card));
    hide.addEventListener('mousedown', function (e) { e.stopPropagation(); });
    hide.addEventListener('click', function (e) {
      e.stopPropagation();
      onHide(card.id);
    });
    head.appendChild(hide);
  }

  // ---- Watching the cards -----------------------------------------------
  // A card fills in, empties itself or hides itself: the grid follows.

  class CardWatchers {
    constructor(change, resize) {
      this.change = change;
      this.resize = resize;
      this.observers = [];
    }

    watch(card) {
      var self = this;
      var sync = function () { self.change(card); };
      var attributes = new MutationObserver(sync);
      attributes.observe(card.node, {
        attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true,
      });
      this.observers.push(attributes);
      var children = new MutationObserver(sync);
      children.observe(card.content, { childList: true });
      this.observers.push(children);
      if (window.ResizeObserver) {
        var size = new ResizeObserver(function () { self.resize(card); });
        size.observe(card.node);
        this.observers.push(size);
      }
    }
  }

  // ---- The element -------------------------------------------------------

  class DashboardGrid extends HTMLElement {
    connectedCallback() {
      if (this._started) return;
      this._started = true;
      ensureStyles();
      var self = this;
      this.up = (this.dataset.up || '').replace(/\/$/, '');
      this.dashboard = this.dataset.dashboard || 'default';
      this.cards = Array.prototype.filter.call(this.children, function (n) {
        return n.dataset && n.dataset.card;
      }).map(function (n) {
        var w = parseInt(n.dataset.w, 10);
        return { id: n.dataset.card, node: n, w: w > 0 && w <= COLS ? w : 4 };
      });
      this.byId = {};
      this.cards.forEach(function (c) { self.byId[c.id] = c; });
      this.state = new LayoutState(this.cards);
      this.api = new LayoutApi(this.up, this.dashboard);
      this.buildFrame();
      Promise.all([loadGridStack(), this.loadLayout()])
        .then(function (r) { self.start(r[0]); })
        .catch(function () { self.fallback(); });
    }

    // The arrangement the person saved, if they are signed in and the app answers.
    loadLayout() {
      var self = this;
      return this.api.load().then(function (layout) {
        if (!layout) { self.state.canSave = false; return; }
        self.state.canSave = true;
        self.state.apply(layout);
      });
    }

    buildFrame() {
      var self = this;
      this.toolbar = new Toolbar({
        view: function (view, persist) { self.setView(view, persist); },
        reset: function () { self.reset(); },
        show: function (id) { self.showCard(id); },
      });
      this.toolbar.takeLinks(this);
      this.tabs = new ViewTabs(function (id) { self.select(id, true); });
      this.gridEl = el('div', 'grid-stack');
      // Every card stays in the page from the start, parked (display:none) until it
      // has something to show: its components load, and the page's own scripts can
      // still find it to decide who it is for.
      this.cards.forEach(function (c) {
        var item = el('div', 'bg-item bg-out');
        var content = el('div', 'grid-stack-item-content');
        item.appendChild(content);
        content.appendChild(c.node);
        self.gridEl.appendChild(item);
        c.item = item;
        c.content = content;
        decorateHead(c, function (id) { self.hideCard(id); });
      });
      this.prepend(this.toolbar.el, this.tabs.el, this.gridEl);
    }

    // GridStack could not load: the cards stay where the page put them, as a plain
    // stack. Nothing to arrange, nothing lost.
    fallback() {
      this.toolbar.el.hidden = true;
      var self = this;
      this.cards.forEach(function (c) {
        if (c.node.parentNode === c.content) self.appendChild(c.node);
        // Nothing can be arranged without the grid, so there is nothing to hide.
        var hide = c.node.querySelector('.bg-hide');
        if (hide) hide.remove();
      });
      this.gridEl.remove();
    }

    start(GS) {
      var self = this;
      this.grid = GS.init({
        column: COLS,
        cellHeight: 8,
        margin: 8,
        float: false,
        animate: true,
        sizeToContent: true,
        handle: '.bg-handle',
        resizable: { handles: 'e,w' },
      }, this.gridEl);

      this.present = {};
      this.watchers = new CardWatchers(
        function (card) { self.syncCard(card); },
        function (card) {
          if (self.present[card.id] && self.grid) self.grid.resizeToContent(card.item);
        }
      );
      this.cards.forEach(function (c) { self.watchers.watch(c); });
      this.relayout();
      // Signed out, or the dashboard app unreachable: an arrangement could not be kept, so
      // nothing can be moved and only the page's own links show in the row.
      if (!this.state.canSave) this.toolbar.setEditable(false);
      this.toolbar.el.hidden = false;
      this.syncStatic();
      window.addEventListener('resize', function () { self.syncStatic(); });

      this.grid.on('dragstop resizestop', function () { self.save(); self.syncStatic(); });
      this.renderAddList();
      this.setView(this.state.saved.view, false);
    }

    // A card is on the grid when it is still in the page, not hidden by itself, and
    // not hidden by the person.
    shouldShow(c) {
      return c.node.isConnected && c.node.parentNode === c.content && !c.node.hidden
        && this.state.saved.hidden.indexOf(c.id) === -1 && !this.empty(c);
    }

    // A card marked data-autohide leaves the grid while everything in it besides its
    // heading is hidden or empty (an app's card that has nothing for this person).
    empty(c) {
      if (!c.node.hasAttribute('data-autohide')) return false;
      var parts = Array.prototype.filter.call(c.node.children, function (n) {
        return !n.classList.contains('card-header');
      });
      return parts.every(function (n) { return n.hidden || !n.childNodes.length; });
    }

    syncCard(c) {
      if (this.shouldShow(c) !== !!this.present[c.id]) this.relayout();
    }

    // Place every card that should show, in the order it was put (top to bottom,
    // left to right). Cards appear at different moments as their data arrives;
    // laying them all out again in that order is what keeps the result the same
    // every time, whichever card answered first.
    relayout() {
      var self = this;
      var show = this.cards.filter(function (c) { return self.shouldShow(c); });
      show.sort(function (a, b) {
        var p = self.state.intended(a.id), q = self.state.intended(b.id);
        return p.y - q.y || p.x - q.x;
      });
      this.grid.batchUpdate();
      this.cards.forEach(function (c) {
        if (!self.present[c.id]) return;
        self.grid.removeWidget(c.item, false, false);
        delete self.present[c.id];
        c.item.className = 'bg-item bg-out';
        c.item.removeAttribute('style');
      });
      // Heights are only known once each card has rendered, so saved rows can
      // overlap while cards grow. Spread the rows far apart and let the grid pack
      // them up: the order holds, the gaps close.
      var rows = [];
      show.forEach(function (c) {
        var y = self.state.intended(c.id).y;
        if (rows.indexOf(y) === -1) rows.push(y);
      });
      rows.sort(function (a, b) { return a - b; });
      show.forEach(function (c) {
        var p = self.state.intended(c.id);
        c.item.classList.remove('bg-out');
        c.item.classList.add('grid-stack-item');
        self.grid.makeWidget(c.item, {
          id: c.id, x: p.x, y: rows.indexOf(p.y) * 1000, w: p.w || c.w, sizeToContent: true,
        });
        self.present[c.id] = true;
      });
      this.grid.batchUpdate(false);
      this.syncStatic();
      this.renderTabs();
    }

    // A narrow screen shows the cards as one column, in the order a person reads
    // the wide layout (top to bottom, left to right). The wide layout itself is
    // untouched, so nothing a person arranged is lost by opening it on a phone.
    syncStatic() {
      if (!this.grid) return;
      var narrow = window.innerWidth <= NARROW;
      var fixed = narrow || this.state.saved.view === 'one' || !this.state.canSave;
      this.grid.setStatic(fixed);
      this.classList.toggle('bg-static', fixed);
      this.classList.toggle('bg-narrow', narrow);
      var self = this;
      this.inOrder().forEach(function (id, i) { self.byId[id].item.style.order = i; });
    }

    // Cards on the grid in reading order.
    inOrder() {
      return this.state.order(this.nodes(), window.innerWidth <= NARROW);
    }

    // What the grid holds right now.
    nodes() {
      return this.grid ? (this.grid.engine.nodes || []) : [];
    }

    // Positions of what is on the grid now, merged over what was saved.
    collect() {
      return this.state.merge(this.nodes());
    }

    save() {
      if (!this.grid || window.innerWidth <= NARROW) return;
      this.state.saved.items = this.collect();
      this.put(this.state.saved);
    }

    put(layout) {
      var self = this;
      if (!this.state.canSave) return Promise.resolve();
      this.toolbar.setNote('');
      return this.api.put(layout)
        .catch(function () { self.toolbar.setNote('This arrangement is not saved.'); });
    }

    hideCard(id) {
      if (!this.grid) return;
      if (this.state.saved.hidden.indexOf(id) !== -1) return;
      this.state.saved.items = this.collect();
      this.state.saved.hidden = this.state.saved.hidden.concat([id]);
      this.syncCard(this.byId[id]);
      this.renderAddList();
      this.put(this.state.saved);
    }

    showCard(id) {
      this.state.saved.hidden = this.state.saved.hidden.filter(function (h) { return h !== id; });
      var c = this.byId[id];
      delete this.state.saved.items[id];
      this.state.defaultPos[id] = { x: 0, y: 100000, w: c.w };
      this.syncCard(c);
      this.renderAddList();
      this.save();
      if (this.state.saved.view === 'one') this.select(id);
    }

    renderAddList() {
      var self = this;
      var entries = [];
      this.state.saved.hidden.forEach(function (id) {
        var c = self.byId[id];
        if (!c || !c.node.isConnected) return;
        entries.push({ id: id, title: cardTitle(c) });
      });
      this.toolbar.add.render(entries, this.state.canSave, function (id) { self.showCard(id); });
    }

    reset() {
      var self = this;
      var before = JSON.parse(JSON.stringify(this.state.snapshot(this.nodes())));
      this.applyLayout({ items: {}, hidden: [], view: 'grid', current: '' });
      this.toolbar.setNote('');
      var deleted = !this.state.canSave ? Promise.resolve() : this.api.remove()
        .catch(function () { self.toolbar.setNote('The reset is not saved.'); });
      var undo = button('Undo', function () {
        self.applyLayout(before);
        self.toolbar.setNote('');
        deleted.then(function () { self.put(before); });
      });
      deleted.then(function () { if (!self.toolbar.note.textContent) self.toolbar.showReset(undo); });
    }

    applyLayout(layout) {
      this.state.apply(layout);
      this.relayout();
      this.renderAddList();
      this.setView(this.state.saved.view, false);
    }

    setView(view, persist) {
      this.state.saved.view = view;
      this.classList.toggle('bg-one', view === 'one');
      this.toolbar.setView(view);
      this.tabs.el.hidden = view !== 'one';
      this.syncStatic();
      this.renderTabs();
      if (persist) { this.state.saved.items = this.collect(); this.put(this.state.saved); }
    }

    renderTabs() {
      var self = this;
      if (this.state.saved.view !== 'one' || !this.grid) return;
      var order = this.inOrder();
      if (order.indexOf(this.state.saved.current) === -1) this.state.saved.current = order[0] || '';
      this.tabs.render(order.map(function (id) {
        return { id: id, title: cardTitle(self.byId[id]) };
      }), this.state.saved.current);
      this.cards.forEach(function (c) { c.item.classList.toggle('bg-current', c.id === self.state.saved.current); });
    }

    select(id, persist) {
      this.state.saved.current = id;
      this.renderTabs();
      if (persist) this.put(Object.assign({}, this.state.saved, { items: this.collect() }));
    }
  }

  customElements.define('dashboard-grid', DashboardGrid);
})();
