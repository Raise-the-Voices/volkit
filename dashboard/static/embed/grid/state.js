// The arrangement: what the person saved, and where each card sits.
//
// Bookkeeping only: it knows nothing about the DOM and nothing about the network.

// The grid is twelve columns wide.
export var COLS = 12;

// Default positions: the cards that say where they go sit there, in the column
// and the row the page gives them. The rest are packed left to right in page
// order, below them, 12 columns a row. y is only an ordering key; heights come
// from content and the grid packs up.
export function defaults(cards) {
  var out = {}, x = 0, row = 0;
  cards.forEach(function (c) {
    if (c.x === undefined) return;
    out[c.id] = { x: c.x, y: c.y, w: c.w };
    if (c.y + 1 > row) row = c.y + 1;
  });
  cards.forEach(function (c) {
    if (c.x !== undefined) return;
    if (x + c.w > COLS) { x = 0; row += 1; }
    out[c.id] = { x: x, y: row, w: c.w };
    x += c.w;
  });
  return out;
}

export class LayoutState {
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

  // Cards on the grid in reading order: the columns in turn, each from the top.
  // On a narrow screen the grid's own rows are distorted by tall content, so the
  // order comes from where the cards were put on a wide one.
  //
  // A card that spans the whole width is a band under the columns, so it reads
  // after them: it is in no column of its own.
  order(nodes, narrow) {
    var self = this;
    var placed = (nodes || []).filter(function (n) { return n.id; }).map(function (n) {
      var p = narrow ? self.intended(n.id) : n;
      return { id: n.id, x: p.x, y: p.y, w: p.w || n.w };
    });
    placed.sort(function (a, b) {
      var aBand = a.w >= COLS, bBand = b.w >= COLS;
      if (aBand !== bBand) return aBand ? 1 : -1;
      return a.x - b.x || a.y - b.y;
    });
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
