// The element: <dashboard-grid>, the dashboard a person can arrange.
//
//   <dashboard-grid data-up="https://dashboard.example" data-dashboard="home">
//     <section class="card" data-card="pie" data-w="5"> ... </section>
//   </dashboard-grid>
//
// What a person can do: drag a card by its heading, drag its side to make it wider
// or narrower, hide it (x, with undo), bring it back (Add a card), see one card at a time, and
// reset to the page's default (asked first, with undo). Their arrangement is saved in the dashboard app
// (GET/PUT/DELETE /api/me/layouts/<dashboard>/) and only they change it.
//
// Cards come and go on their own: a card the page removes (not for this person) or
// that sets itself `hidden` leaves the grid and comes back if it is shown again.
// That is never saved as the person's choice.
//
// Heights follow content. On a narrow screen the grid is one column in the saved
// order, and nothing is dragged or saved there.
//
// Built on GridStack.js (MIT, vendor/). Same conventions as every card: vanilla JS,
// no shadow DOM, textContent-only writes, quiet failure.

import { el, button } from './dom.js';
import { ensureStyles } from './styles.js';
import { LayoutState, COLS, takesRow, rows as gridRows, holes as gridHoles, holeTops as gridHoleTops, moved as gridMoved, rowHeights as gridRowHeights, rowFloor as gridRowFloor, cells as gridCells } from './state.js';
import { LayoutApi } from './api.js';
import { Toolbar } from './toolbar.js';
import { ViewTabs } from './tabs.js';
import { cardTitle, decorateHead } from './card.js';
import { CardWatchers } from './watchers.js';
import { Frame } from './frames.js';
import { whenSettled, whenFonts } from './settle.js';
import { Entrance } from './entrance.js';
import { Notice } from './notice.js';

// The directory the script was served from: the stylesheet and GridStack are there.
var BASE = '';

// Below this width the grid is one column.
var NARROW = 760;

// The longest the grid waits for its cards to answer and its fonts to load before
// it brings the cards in anyway, in milliseconds.
var SETTLE_MAX = 3500;

// Where a hidden card waits. Said with the first card a person hides.
var HIDDEN_HINT = 'Hidden cards wait under \u201cAdd a card\u201d, at the top of the page.';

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
    // The page holds its placeholder until the cards are in (see arrive()).
    this.dataset.state = 'pending';
    this.entrance = new Entrance(this);
    ensureStyles(BASE);
    var self = this;
    this.up = (this.dataset.up || '').replace(/\/$/, '');
    this.dashboard = this.dataset.dashboard || 'default';
    this.cards = Array.prototype.filter.call(this.children, function (n) {
      return n.dataset && n.dataset.card;
    }).map(function (n) {
      var w = parseInt(n.dataset.w, 10);
      // A band heading is the name of the band of cards under it. It spans the
      // whole width of the grid, so it is a row of its own and the cards of the
      // band come under it.
      var band = n.hasAttribute('data-band-heading');
      // A band whose name is carried by one of its own cards has no heading of
      // its own to show: the card says the name, in its own heading row. The
      // band still exists — the grid needs to know which cards belong to it —
      // but it takes no row of its own, so there is no empty row above the
      // band for the cards to collide with.
      var titled = band && n.hasAttribute('data-band-in-card');
      var card = {
        id: n.dataset.card, node: n, w: band ? COLS : (w > 0 && w <= COLS ? w : 4),
        band: band, titled: titled,
      };
      // The page may show a card wide for now (its neighbour is still to come):
      // this is the width it is saved with.
      if (n.dataset.ownW) card.ownW = parseInt(n.dataset.ownW, 10);
      // Where the card sits by default: the column and the row the page gives
      // it. A card without them is packed into the row after the ones that do.
      var x = parseInt(n.dataset.x, 10);
      var y = parseInt(n.dataset.y, 10);
      if (!isNaN(x) && !isNaN(y)) { card.x = x; card.y = y; }
      return card;
    });
    this.byId = {};
    this.cards.forEach(function (c) { self.byId[c.id] = c; });
    // Which band each card is in, and which card heads it. A band heading
    // heads the cards that come after it, up to the next heading.
    var head = null;
    this.cards.forEach(function (c) {
      if (c.band) { head = c.id; c.bandId = c.id; return; }
      c.bandId = head;
    });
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
      decorateHead(c, function (id) { self.hideCard(id); },
        function (id, key) { self.moveCard(id, key); });
    });
    this.prepend(this.toolbar.el, this.tabs.el, this.gridEl);
    // The line that says a card was hidden. It is on the page from the start,
    // and empty, so what is put in it later is read out.
    this.notice = new Notice();
    this.appendChild(this.notice.el);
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
    this.dataset.state = 'ready';
    this.toolbar.el.hidden = true;
    var self = this;
    this.cards.forEach(function (c) {
      if (c.node.parentNode === c.content) self.appendChild(c.node);
      // Nothing can be arranged without the grid, so there is nothing to hide.
      c.node.querySelectorAll('.bg-hide, .bg-move').forEach(function (b) { b.remove(); });
    });
    this.gridEl.remove();
  }

  start(GS) {
    var self = this;
    this.grid = GS.init({
      column: COLS,
      cellHeight: 8,
      // The room between the cards: the mock's own space between two cards
      // in a row.
      margin: 10,
      float: false,
      animate: false,
      // In one column the page gives each card its height, so nothing is measured.
      sizeToContent: window.innerWidth > NARROW,
      handle: '.bg-handle',
      resizable: { handles: 'e,w' },
    }, this.gridEl);

    this.present = {};
    // The height each row was last measured at, so a row whose cards are all
    // still coming keeps the room it had.
    this.rowHeights = {};
    // The work the grid does again and again, asked for many times over as
    // the cards arrive: each is done once, on the next frame.
    this.reveal = new Frame(function () { self.relayout(); });
    this.rows = new Frame(function () {
      if (!self.grid) return;
      self.alignRows();
      self.grid.batchUpdate(false);
    });
    this.watchers = new CardWatchers(
      function (card) { self.syncCard(card); },
      function (card) {
        if (!self.present[card.id] || !self.grid || window.innerWidth <= NARROW) return;
        self.grid.resizeToContent(card.item);
        // The card is a different height now, so the row it is in is measured
        // again: the cards beside it keep their place beside it.
        self.scheduleRows();
      }
    );
    this.cards.forEach(function (c) { self.watchers.watch(c); });
    this.relayout();
    // Signed out, or the dashboard app unreachable: an arrangement could not be kept, so
    // nothing can be moved and only the page's own links show in the row.
    if (!this.state.canSave) this.toolbar.setEditable(false);
    this.toolbar.el.hidden = false;
    this.syncStatic();
    var wasNarrow = window.innerWidth <= NARROW;
    window.addEventListener('resize', function () {
      var narrow = window.innerWidth <= NARROW;
      if (narrow === wasNarrow) { self.syncStatic(); return; }
      // One column measures nothing, so the cards are laid out anew on the way to it and back.
      wasNarrow = narrow;
      self.relayout();
    });

    this.grid.on('dragstop resizestop', function () { self.save(); self.syncStatic(); });
    this.renderAddList();
    this.setView(this.state.saved.view, false);
    this.arrive();
  }

  disconnectedCallback() {
    if (this.entrance) this.entrance.stop();
  }

  // The cards are in the grid and answering. The page is shown when they have
  // answered and the fonts are in, or when SETTLE_MAX has passed: then the cards
  // come in together.
  arrive() {
    var self = this;
    Promise.all([
      whenSettled(this.parentElement || this, SETTLE_MAX),
      whenFonts(SETTLE_MAX),
    ]).then(function () { self.unveil(); });
  }

  unveil() {
    var items = this.grid.getGridItems().filter(function (item) {
      return !item.classList.contains('bg-placeholder');
    });
    this.entrance.hold(items);
    this.dataset.state = 'ready';
    this.entrance.play(items);
    this.grid.setAnimation(true);
  }

  // A card is on the grid when it is still in the page, not hidden by itself, and
  // not hidden by the person.
  shouldShow(c) {
    // A card that takes no row is not on the grid: a band whose name is
    // carried by one of its own cards. The card says the name, in its own
    // heading row, so a row of the grid saying it again would be an empty row
    // above the band for the cards to stand clear of.
    if (!takesRow(c)) return false;
    // A band heading is always there: it is the name of the band, and a band
    // whose name is gone is a band of nothing.
    if (c.band) {
      return c.node.isConnected && c.node.parentNode === c.content && !c.node.hidden;
    }
    return c.node.isConnected && c.node.parentNode === c.content && !c.node.hidden
      && this.state.saved.hidden.indexOf(c.id) === -1;
  }

  syncCard(c) {
    if (this.shouldShow(c) !== !!this.present[c.id]) this.scheduleRelayout();
  }

  // Measure the rows again, once, on the next frame.
  //
  // The cards of a row are given the height of their row, so a card that
  // grows makes its row taller and the cards beside it grow with it. The
  // cards are measured one at a time as their data arrives, and each one that
  // is measured moves the row. Measuring them one at a time moves the row
  // many times over, and the page moves under the person's eye while they
  // watch it.
  scheduleRows() {
    this.rows.ask();
  }

  // Lay the cards out again, once, on the next frame.
  //
  // The cards come at different moments, as their data arrives, and each one
  // that arrives changes what the grid should show. Laying the cards out
  // again for each of them means the grid is packed and repacked many times
  // over, and the page moves under the person's eye while they watch it.
  scheduleRelayout() {
    this.reveal.ask();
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
    // The placeholders go with the cards: they are held again once the cards
    // are back on the grid.
    Object.keys(this.placeholders || {}).forEach(function (id) {
      self.removePlaceholder(id);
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
      // A band heading is a row of its own and keeps its width: it is the name
      // of the band, not a card the person can make narrower.
      var opts = {
        id: c.id, x: p.x, y: rows.indexOf(p.y) * 1000, w: p.w || c.w,
        sizeToContent: window.innerWidth > NARROW,
      };
      if (c.band) {
        opts.w = COLS;
        opts.x = 0;
        opts.resizable = false;
        opts.disableDrag = true;
      }
      self.grid.makeWidget(c.item, opts);
      self.present[c.id] = true;
    });
    this.grid.batchUpdate(false);
    // The cards of a row are given the same height, and the grid packs the rows
    // up again: now that a row has one bottom, the row under it starts under
    // that.
    this.syncStatic();
    this.renderTabs();
  }

  // The cards of a row are the same height, and the row keeps its place when
  // one of its cards is missing, so the row reads as one band and the row
  // under it starts below both of them.
  //
  // The grid packs each column on its own: a card slides up until it meets the
  // card above it in its own column. Two cards of a row that are not the same
  // height therefore end up at two different heights, and the row under them
  // starts under the shorter one. Giving the cards of a row the same height
  // gives the row one bottom, and the row under it starts under that.
  //
  // A card that is missing leaves a hole, and the card below the hole slides
  // up into it: the rows after it are then beside the wrong card, and the row
  // the page asked for is not the row on the screen. So the hole is held by a
  // placeholder of the row's height: the grid has nothing to slide into, and
  // the row keeps its place. The placeholder is not a card — it is never seen,
  // never saved, and it goes when the card it stands for comes back.
  //
  // The height is the tallest card of the row, so no card loses room. A card
  // that is shorter than the row keeps its content at the top and has the space
  // under it. The floor is the grid's own (minH), so a card that grows later
  // grows past it, and one that shrinks keeps the height of its row.
  //
  // On a narrow screen every card is on a row of its own, so there is no row to
  // be the height of. The page's own flow gives the heights there (`bg-narrow`),
  // and a phone is spared measuring every card each time one answers.
  alignRows() {
    if (!this.grid || window.innerWidth <= NARROW) return;
    var self = this;
    // The cards that are on the grid now, each with the row it is in, where it
    // is now, and how high its own content is.
    var cards = [], heights = {};
    this.grid.getGridItems().forEach(function (item) {
      var node = item.gridstackNode;
      var card = node && self.byId[node.id];
      if (!card) return;
      cards.push({
        id: node.id, row: self.state.intended(node.id).y, y: node.y, band: card.band,
      });
      heights[node.id] = self.contentHeight(item);
    });
    var groups = gridRows(cards, heights);
    Object.keys(groups).forEach(function (row) {
      var group = groups[row];
      // A card that is on a row of its own has no row to be the height of.
      // A band heading is on a row of its own, but it is not that: it heads
      // the row below it, and it holds the room of its own name. So it keeps
      // the height it was measured at, and does not drift when the cards of
      // its band come and go.
      var height = gridRowFloor(group, false);
      if (height === null) return;
      group.cards.forEach(function (id) {
        var item = self.byId[id].item;
        var node = item.gridstackNode;
        if (!node || node.minH === height) return;
        node.minH = height;
        // The card is measured again, so it takes the height of its row.
        self.grid.resizeToContent(item);
      });
    });
    this.holdRows(groups);
  }

  // The holes of the rows are held, so a card that is missing does not let the
  // card below it slide up into its place.
  //
  // The placeholder is as high as the row it stands in, so the row after it
  // starts where the row would have started. It is not a card: it is not seen,
  // it is not saved, and the person's own arrangement is not changed by it.
  holdRows(groups) {
    var self = this;
    // The cards of the file, each with the row it is in and the column it
    // takes, so a hole is put where the card would have been.
    var wanted = this.cards.map(function (c) {
      var p = self.state.intended(c.id);
      return { id: c.id, row: p.y, x: p.x, w: p.w || c.w };
    });
    var present = this.cards.filter(function (c) { return !!self.present[c.id]; })
      .map(function (c) { return c.id; });
    var want = gridHoles(wanted, present);
    // A placeholder that is no longer wanted goes: the card it stood for is
    // here now, or the row is not a row any more.
    Object.keys(this.placeholders || {}).forEach(function (id) {
      if (want[id]) return;
      self.removePlaceholder(id);
    });
    // The height of each row, so a hole stands where the row would have stood.
    //
    // A row that has no card on the grid right now — every card of it is still
    // coming — has no height of its own to measure. It is still that high: the
    // height its cards reserve, or the height it was measured at before.
    // Without that, the row under it slides up into the empty row, and the
    // band heading that was above it is left with the next band's cards
    // underneath it.
    Object.keys(groups).forEach(function (row) {
      if (groups[row].height) self.rowHeights[row] = groups[row].height;
    });
    var reserved = {};
    wanted.forEach(function (w) {
      var said = self.reservedHeight(self.byId[w.id]);
      if (said) reserved[w.id] = said;
    });
    var heights = gridRowHeights(groups, wanted, reserved, self.rowHeights);
    gridHoleTops(want, wanted, heights);
    Object.keys(want).forEach(function (id) {
      var hole = want[id];
      var height = heights[hole.row] || 0;
      if (!height) return;
      self.holdPlaceholder(hole, height, hole.top);
    });
  }

  // A placeholder that holds a hole: the card's own column, the row's height,
  // at the row's top. It is put there before the grid packs the rows up, so
  // the grid finds the row's place already taken and the card below the hole
  // stays where the page put it.
  holdPlaceholder(hole, height, top) {
    var self = this;
    var item = this.placeholders && this.placeholders[hole.id];
    if (!item) {
      item = el('div', 'bg-placeholder');
      this.gridEl.appendChild(item);
      this.placeholders = this.placeholders || {};
      this.placeholders[hole.id] = item;
      this.grid.makeWidget(item, {
        id: hole.id, x: hole.x, y: top, w: hole.w, h: height,
        sizeToContent: false,
      });
      return;
    }
    var node = item.gridstackNode;
    if (!node) return;
    if (node.h === height && node.x === hole.x && node.w === hole.w && node.y === top) return;
    this.grid.update(item, { x: hole.x, y: top, w: hole.w, h: height });
  }

  // The placeholder for a card goes: the card is here, or it is not wanted.
  removePlaceholder(id) {
    var item = this.placeholders && this.placeholders[id];
    if (!item) return;
    this.grid.removeWidget(item, true, false);
    item.remove();
    delete this.placeholders[id];
  }

  // How many cells high a card's content is: its own height in the page, with
  // the space the grid leaves around it, rounded up to whole cells.
  //
  // The height is the outer box, not the border box: a card that carries its
  // own margin outside it — a band heading does — is drawn that much lower
  // than the row it was given, and a row that was measured without the margin
  // is that much too short for it. The card below would then stand where the
  // band's own room is, and the two would overlap.
  contentHeight(item) {
    var node = item.gridstackNode;
    var card = node && this.byId[node.id];
    if (!card) return 0;
    var style = window.getComputedStyle(item);
    var cell = parseFloat(style.getPropertyValue('--gs-cell-height')) || 0;
    if (!cell) return 0;
    var margin = (parseFloat(style.getPropertyValue('--gs-item-margin-top')) || 0)
      + (parseFloat(style.getPropertyValue('--gs-item-margin-bottom')) || 0);
    var own = window.getComputedStyle(card.node);
    var outer = (parseFloat(own.marginTop) || 0) + (parseFloat(own.marginBottom) || 0);
    var px = card.node.getBoundingClientRect().height;
    return gridCells(px, cell, margin, outer);
  }

  // How many cells high a card says it will be, before it has anything to
  // show.
  //
  // A card that is still coming reserves the room it will need. The room is
  // measured, not declared: a card is its heading, its own words and its
  // placeholder, and the heading's height is not something a stylesheet can
  // say. So the card is measured the way a card that has its content is
  // measured, and that is the room the grid holds for it.
  //
  // Without the reservation the row a card is in would have no height while
  // the card is empty, and the row under it would slide up into the space —
  // leaving the band heading above it with the next band's cards underneath
  // it.
  reservedHeight(card) {
    if (!card || !card.node) return 0;
    var style = window.getComputedStyle(card.node);
    var cell = parseFloat(style.getPropertyValue('--gs-cell-height')) || 0;
    if (!cell) return 0;
    var margin = (parseFloat(style.marginTop) || 0) + (parseFloat(style.marginBottom) || 0);
    // The card's own height, as it stands on the page now: the placeholder is
    // in it, so the card is as high as it will be when the answer lands.
    var px = card.node.getBoundingClientRect().height;
    if (!px) {
      // The card is not on the page yet: the stylesheet's own floor is what
      // it says it will be.
      px = parseFloat(style.minHeight) || 0;
      if (!px) return 0;
      return gridCells(px, cell, 0, margin);
    }
    return gridCells(px, cell, 0, margin);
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
    // A card that is on a row of its own on a phone is on a row of two on a
    // wide screen, so the height of the rows is measured again.
    this.alignRows();
    this.grid.batchUpdate(false);
    var self = this;
    this.inOrder().forEach(function (id, i) { self.byId[id].item.style.order = i; });
  }

  // Cards on the grid in reading order.
  inOrder() {
    return this.state.order(this.nodes(), window.innerWidth <= NARROW);
  }

  // What the grid holds right now: the cards, and not the placeholders that
  // hold the place of a card that is missing.
  nodes() {
    var self = this;
    return (this.grid ? (this.grid.engine.nodes || []) : []).filter(function (n) {
      return n.id && self.byId[n.id];
    });
  }

  // The cards whose place on the grid is the person's arrangement. In one column
  // the grid holds no such places, so a save from a phone keeps the ones saved.
  placed() {
    return window.innerWidth <= NARROW ? [] : this.nodes();
  }

  // Positions of what is on the grid now, merged over what was saved.
  // A band heading is not saved: it is the name of a band, and it goes
  // wherever the band goes.
  collect() {
    var self = this;
    var nodes = this.placed().filter(function (n) { return !self.byId[n.id].band; });
    return this.state.merge(nodes);
  }

  save() {
    if (!this.grid || window.innerWidth <= NARROW) return;
    this.state.saved.items = this.collect();
    this.put(this.state.saved);
  }

  put(layout) {
    var self = this;
    // The person changed something else: the way back to the card they hid is
    // no longer the way back.
    this.notice.clear();
    if (!this.state.canSave) return Promise.resolve();
    this.toolbar.setNote('');
    return this.api.put(layout)
      .catch(function () { self.toolbar.setNote('This arrangement is not saved.'); });
  }

  // An arrow key on a card's move button: the arrangement changes as it would by a
  // drag, and is saved the same way. A press with no arrow, and an arrow with nothing
  // that way, say so: neither changes what the person sees or hears.
  moveCard(id, key) {
    if (!this.grid || this.classList.contains('bg-static')) return;
    var self = this;
    if (!key) return this.notice.tell('Press an arrow key to move this card.');
    var places = gridMoved(this.nodes().filter(function (n) { return !self.byId[n.id].band; }), id, key);
    if (!places) return this.notice.tell('There is no card that way.');
    var button = document.activeElement;
    this.state.saved.items = this.state.own(Object.assign(this.collect(), places));
    this.relayout();
    this.save();
    if (button) button.focus();
    // Which card it passed, when it is one: a card of another width takes its whole row.
    var passed = Object.keys(places).filter(function (one) { return one !== id; });
    this.notice.tell('\u201c' + cardTitle(this.byId[id]) + '\u201d moved ' + key.slice('Arrow'.length).toLowerCase()
      + (passed.length === 1 ? ', past \u201c' + cardTitle(this.byId[passed[0]]) + '\u201d.' : '.'));
  }

  hideCard(id) {
    if (!this.grid) return;
    if (this.state.saved.hidden.indexOf(id) !== -1) return;
    var self = this;
    var card = this.byId[id];
    // The pressed control leaves the page with its card. If the keyboard was on
    // it, the keyboard would be nowhere.
    var held = card.node.contains(document.activeElement);
    this.state.saved.items = this.collect();
    this.state.saved.hidden = this.state.saved.hidden.concat([id]);
    this.syncCard(card);
    this.renderAddList();
    this.put(this.state.saved);
    var undo = this.notice.say('\u201c' + cardTitle(card) + '\u201d is hidden.', HIDDEN_HINT,
      function () { self.unhideCard(id); });
    if (held) undo.focus();
  }

  // Undo on the line that said a card was hidden: the card is back where it was.
  // Nothing else changed since (the line goes when something does), so the place
  // kept when it was hidden is still its place. Saved as any change is.
  unhideCard(id) {
    if (!this.grid) return;
    this.state.saved.hidden = this.state.saved.hidden.filter(function (h) { return h !== id; });
    this.relayout();
    this.renderAddList();
    this.put(this.state.saved);
    // The Undo button is gone, so the keyboard goes back to where it came from.
    var hide = this.byId[id].node.querySelector('.bg-hide');
    if (hide) hide.focus();
  }

  showCard(id) {
    this.state.saved.hidden = this.state.saved.hidden.filter(function (h) { return h !== id; });
    var c = this.byId[id];
    delete this.state.saved.items[id];
    this.state.defaultPos[id] = { x: 0, y: 100000, w: c.w };
    this.syncCard(c);
    this.renderAddList();
    // Not `save`: that one is for places, which a phone has none of.
    this.state.saved.items = this.collect();
    this.put(this.state.saved);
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
    this.notice.clear();
    var before = JSON.parse(JSON.stringify(this.state.snapshot(this.placed())));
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
    // The tabs are the cards a person can look at one at a time. A band
    // heading is not one of them: it is the name of the band.
    var order = this.inOrder().filter(function (id) { return !self.byId[id].band; });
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
