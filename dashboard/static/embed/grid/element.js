// The element: <dashboard-grid>, the dashboard a person can arrange.
//
//   <dashboard-grid data-up="https://dashboard.example" data-dashboard="home">
//     <section class="card" data-card="pie" data-w="5"> ... </section>
//   </dashboard-grid>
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

import { el, button } from './dom.js';
import { ensureStyles } from './styles.js';
import { LayoutState, COLS } from './state.js';
import { LayoutApi } from './api.js';
import { Toolbar } from './toolbar.js';
import { ViewTabs } from './tabs.js';
import { cardTitle, decorateHead } from './card.js';
import { CardWatchers } from './watchers.js';

// The directory the script was served from: the stylesheet and GridStack are there.
var BASE = '';

// Below this width the grid is one column.
var NARROW = 760;

export function mount(base) {
  BASE = base;
  if (window.customElements && customElements.get('dashboard-grid')) return;
  customElements.define('dashboard-grid', DashboardGrid);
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

class DashboardGrid extends HTMLElement {
  connectedCallback() {
    if (this._started) return;
    this._started = true;
    ensureStyles(BASE);
    var self = this;
    this.up = (this.dataset.up || '').replace(/\/$/, '');
    this.dashboard = this.dataset.dashboard || 'default';
    this.cards = Array.prototype.filter.call(this.children, function (n) {
      return n.dataset && n.dataset.card;
    }).map(function (n) {
      var w = parseInt(n.dataset.w, 10);
      var card = { id: n.dataset.card, node: n, w: w > 0 && w <= COLS ? w : 4 };
      // Where the card sits by default: the column and the row the page gives
      // it. A card without them is packed into the row after the ones that do.
      var x = parseInt(n.dataset.x, 10);
      var y = parseInt(n.dataset.y, 10);
      if (!isNaN(x) && !isNaN(y)) { card.x = x; card.y = y; }
      return card;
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
    // The page may want the row of controls in a row of its own, beside its
    // heading: it marks the place with data-grid-tools. Without a place, the
    // controls stay at the top of the grid, as they always were.
    var slot = this.toolsSlot();
    if (slot) slot.appendChild(this.toolbar.el);
  }

  // The place the page marks for the row of controls, if it marks one.
  toolsSlot() {
    var parent = this.parentElement;
    if (!parent) return null;
    var slots = parent.querySelectorAll('[data-grid-tools]');
    for (var i = 0; i < slots.length; i++) {
      if (slots[i].dataset.gridTools) continue;  // a grid has taken this one
      slots[i].dataset.gridTools = 'taken';
      return slots[i];
    }
    return null;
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
  // the wide layout (the columns in turn, each from the top). The wide layout
  // itself is untouched, so nothing a person arranged is lost by opening it on a
  // phone.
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
    this.toolbar.add.render(entries, this.state.canSave);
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
