// The arrangement: what the person saved, and where each card sits.
//
// Bookkeeping only: it knows nothing about the DOM and nothing about the network.

// The grid is twelve columns wide.
export var COLS = 12;

// Whether a card takes a row of the grid.
//
// A card that is not on the grid is not there to be looked at: it is parked,
// and the page's own scripts can still find it. A band whose name is carried
// by one of its own cards is such a card: the card says the name, in its own
// heading row, so a row of the grid saying it again would be an empty row
// above the band for the cards to stand clear of.
//
// The band still exists — the cards of the band are still its cards, and the
// grid needs to know that — but it takes no row.
export function takesRow(card) {
  if (card.band && card.titled) return false;
  return true;
}

// Default positions: the cards that say where they go sit there, in the column
// and the row the page gives them. The rest are packed left to right in page
// order, below them, 12 columns a row. y is only an ordering key; heights come
// from content and the grid packs up.
//
// A band heading is a row of its own, and it heads the cards that come after
// it. It takes the row above the band it heads, so it is read before them.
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
  // The heading of a band stands in the row of the band's own first card. The
  // heading is a row of its own, above the cards of the band, and it is put
  // half a row above that row, so it sorts before the cards of the band and
  // after the row above them.
  //
  // It is the band's first card and not its last: a band whose cards take two
  // rows would otherwise put its heading under the second of them, and the
  // heading would land on the row of the cards it heads.
  var headed = {};
  cards.forEach(function (c) {
    if (c.band) return;
    var head = out[c.bandId];
    if (!head) return;
    if (headed[c.bandId]) return;
    headed[c.bandId] = true;
    head.y = out[c.id].y;
  });
  return out;
}

// The cards of a row, by the row they are in. A row is what the page puts
// together, and what the person saved: the cards that share a row are the ones
// that are read across.
//
// The height of a row is the height of its tallest card, so the row has one
// bottom and the row under it starts under that. The heights are the cards'
// own, in the cells the grid counts in.
//
// The top of a row is where the row starts: the top of the card that is
// highest, and every card of the row is put there. A card that is missing
// from the row leaves a hole beside the ones that are there, and the grid
// would otherwise let the card below the hole slide up into it. Putting the
// row's cards at one top keeps the row a row, hole or no hole.
export function rows(cards, heights) {
  var groups = {};
  cards.forEach(function (c) {
    var row = c.row;
    if (!groups[row]) groups[row] = { cards: [], height: 0, top: null, heading: false };
    groups[row].cards.push(c.id);
    if (c.band) groups[row].heading = true;
    var h = heights[c.id] || 0;
    if (h > groups[row].height) groups[row].height = h;
    var y = c.y;
    if (typeof y === 'number' && (groups[row].top === null || y < groups[row].top)) {
      groups[row].top = y;
    }
  });
  return groups;
}

// Where each row starts, from the top down.
//
// A row starts under the row above it: the row above has one bottom, and this
// row begins there. A row with nothing above it starts at the top of the
// grid. The heights are the rows' own, in the cells the grid counts in.
export function rowTops(groups) {
  var tops = {};
  var keys = Object.keys(groups).map(Number).sort(function (a, b) { return a - b; });
  var bottom = 0;
  keys.forEach(function (key) {
    var group = groups[key];
    var top = group.top === null ? bottom : group.top;
    // A row that starts above the row above it would overlap it: it starts
    // under that row's bottom instead.
    if (top < bottom) top = bottom;
    tops[key] = top;
    bottom = top + group.height;
  });
  return tops;
}

// How many cells high a card's content is.
//
// The height is the outer box, not the border box: a card that carries its
// own margin outside it — a band heading does — is drawn that much lower than
// the row it was given, and a row that was measured without the margin is
// that much too short for it. The card below would then stand where the
// band's own room is, and the two would overlap.
//
// So the margin outside the card counts, and so does the room the grid leaves
// around it. The cells are whole ones: a card is never given a part of a cell.
export function cells(height, cell, margin, outer) {
  if (!cell) return 0;
  return Math.ceil((height + (margin || 0) + (outer || 0)) / cell);
}

// The floor of a row: the height its cards are held at, so the row has one
// bottom and the row under it starts under that.
//
// A card that is on a row of its own has no row to be the height of: it is a
// card, and its height is its own. A band heading is on a row of its own, but
// it is not that: it heads the row below it, and it holds the room of its own
// name. So it keeps the height it was measured at, and does not drift when the
// cards of its band come and go.
//
// The floor is 0 on a narrow screen, where every card is on a row of its own
// and there is no row to be the height of.
export function rowFloor(group, narrow) {
  if (narrow) return 0;
  if (group.cards.length < 2) {
    if (!group.heading) return null;
  }
  return group.height;
}

// The height of each row, for the rows that are held.
//
// A row is as high as the tallest card of it, measured now. A row whose cards
// are all still coming has no card to measure, and it is still that high: the
// height its cards say they will be, or the height the row was measured at
// before. Without that, the row under it slides up into the empty row, and
// the band heading above it is left with the next band's cards underneath it.
//
// The height a card says it will be is its own reservation, and the height it
// was measured at is what the row had the last time it was seen.
export function rowHeights(groups, wanted, reserved, remembered) {
  var heights = {};
  Object.keys(groups).forEach(function (row) {
    heights[row] = groups[row].height;
  });
  (wanted || []).forEach(function (c) {
    if (heights[c.row]) return;
    var said = reserved && reserved[c.id];
    if (said) heights[c.row] = said;
    else if (remembered && remembered[c.row]) heights[c.row] = remembered[c.row];
  });
  return heights;
}

// The cards of a row that are not on the grid, and so leave a hole beside the
// ones that are.
//
// The grid packs each column on its own: a card slides up until it meets the
// card above it in its own column. A card that is missing leaves a hole, and
// the card below the hole slides up into it: the row under that one is then
// beside the wrong card. Holding the hole keeps the rows where the page put
// them.
//
// The holes are named by the card they stand for, so a card that comes back
// takes its own place again.
export function holes(cards, present) {
  var groups = {};
  cards.forEach(function (c) {
    var row = c.row;
    if (!groups[row]) groups[row] = [];
    groups[row].push(c);
  });
  var out = {};
  Object.keys(groups).forEach(function (row) {
    groups[row].forEach(function (c) {
      if (present.indexOf(c.id) !== -1) return;
      out[c.id] = { id: c.id, row: Number(row), x: c.x, w: c.w };
    });
  });
  return out;
}

// Where a hole stands: under the rows above it that are in the same column.
//
// The rows of a column stand on one another, so a hole is where the row above
// it ends. A row that has no card in the hole's column is passed over: the
// hole stands on the last row above it that has one.
//
// The rows are counted in the cells the grid counts in, and each row is as
// high as its tallest card.
export function holeTops(holes, cards, heights) {
  var rows = Object.keys(heights).map(Number).sort(function (a, b) { return a - b; });

  // The cards of a row, and the column each of them takes.
  function inColumn(row, x, w) {
    return cards.some(function (c) {
      return c.row === row && c.x < x + w && x < c.x + c.w;
    });
  }

  // Where each row stands: on the rows above it that are in the same column.
  var rowTops = {};
  rows.forEach(function (row) {
    var top = 0;
    for (var i = 0; i < rows.length && rows[i] < row; i++) {
      var above = rows[i];
      if (!inColumn(above, 0, COLS)) continue;
      top = rowTops[above] + (heights[above] || 0);
    }
    rowTops[row] = top;
  });

  Object.keys(holes).forEach(function (id) {
    var hole = holes[id];
    // The last row above the hole that has a card in the hole's column.
    var top = 0;
    for (var i = 0; i < rows.length && rows[i] < hole.row; i++) {
      var row = rows[i];
      if (!inColumn(row, hole.x, hole.w)) continue;
      top = rowTops[row] + (heights[row] || 0);
    }
    hole.top = top;
  });
  return holes;
}

// Where cards go when one is moved by an arrow key: it changes places with its neighbour
// that way. `nodes` are the cards on the grid, {id, x, y, w, h}. Returns the new places by
// id, or null when there is nothing that way. A card above or below that is not the same
// width in the same column is in another shape of row, so the two rows change places whole.
export function moved(nodes, id, key) {
  var me = nodes.filter(function (n) { return n.id === id; })[0];
  var across = key === 'ArrowLeft' || key === 'ArrowRight';
  var step = key === 'ArrowLeft' || key === 'ArrowUp' ? -1 : 1;
  var axis = across ? 'x' : 'y', span = across ? 'y' : 'x', size = across ? 'h' : 'w';
  var other = me && nodes.filter(function (n) {
    return (n[axis] - me[axis]) * step > 0
      && n[span] < me[span] + me[size] && me[span] < n[span] + n[size];
  }).sort(function (a, b) { return (a[axis] - b[axis]) * step || a[span] - b[span]; })[0];
  if (!other) return null;
  var out = {};
  function put(n, x, y) { out[n.id] = { x: x, y: y, w: n.w }; }
  if (across) {
    var first = step < 0 ? me : other, second = step < 0 ? other : me;
    var left = Math.min(me.x, other.x), top = Math.min(me.y, other.y);
    put(first, left, top);
    put(second, left + first.w, top);
  } else if (me.x === other.x && me.w === other.w) {
    put(me, other.x, other.y);
    put(other, me.x, me.y);
  } else {
    nodes.forEach(function (n) {
      if (n.y === me.y) put(n, n.x, other.y);
      if (n.y === other.y) put(n, n.x, me.y);
    });
  }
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
  //
  // A band heading is not the person's to place: it heads the band of cards
  // under it, so it goes wherever the band went. The heading is not saved
  // either: what is saved is the arrangement of the cards themselves.
  intended(id) {
    var card = this.cards.filter(function (c) { return c.id === id; })[0];
    if (card && card.band) {
      var band = this.bandOf(card);
      if (band) return { x: 0, y: band.y - 0.5, w: COLS };
    }
    var at = this.saved.items[id];
    if (at) return card && card.ownW === at.w ? { x: 0, y: at.y, w: card.w } : at;
    var d = this.defaultPos[id];
    if (!Object.keys(this.saved.items).length) return d;
    return { x: d.x, y: 100000 + d.y, w: d.w };
  }

  // Where the band a heading heads sits: the place of the first card of the
  // band that the person has put, else the place the page gave it. Once there is
  // a saved arrangement, a band the person put no card of goes below it, as its
  // cards do (`intended`): a heading never stands above cards that are not its own.
  bandOf(head) {
    var members = this.cards.filter(function (c) { return !c.band && c.bandId === head.id; });
    for (var i = 0; i < members.length; i++) {
      if (this.saved.items[members[i].id]) return this.saved.items[members[i].id];
    }
    var d = this.defaultPos[head.id];
    if (!Object.keys(this.saved.items).length) return d;
    return { x: d.x, y: 100000 + d.y, w: d.w };
  }

  // Cards on the grid in reading order.
  //
  // On a wide screen the grid's own rows are the rows, so the order is the
  // columns in turn, each from the top: the left column reads down, then the
  // one beside it.
  //
  // On a narrow screen the grid's rows are distorted by tall content, so the
  // order comes from where the cards were put on a wide one. There the rows are
  // read as pairs: the two cards of a row are read across, one after the other,
  // and the row under them after that. So a person reads "Do this next" then
  // "Your certificates" then "Cases that need a voice" then "Your team", which
  // is how the wide screen reads too.
  //
  // A band is a band on both screens: the name of it comes first, then the
  // cards under it. On a wide screen the band is a row under the columns, so it
  // reads after them. On a narrow screen it is a stack, so its name comes
  // before the cards it heads and the band itself is read where it sits.
  order(nodes, narrow) {
    var self = this;
    var placed = (nodes || []).filter(function (n) { return n.id; }).map(function (n) {
      var p = narrow ? self.intended(n.id) : n;
      var card = self.cards.filter(function (c) { return c.id === n.id; })[0];
      return {
        id: n.id, x: p.x, y: p.y, w: p.w || n.w,
        band: !!(card && card.band), bandId: card && card.bandId,
      };
    });
    if (narrow) {
      // On a phone the band is a stack: its name comes first, then the cards
      // under it, and the band is read where its own cards are. A card that
      // heads no band is read on its own, where it was put.
      //
      // The place of a band is the place of the first card under it, so the
      // band is read where the cards it heads are read.
      var bandAt = {};
      placed.forEach(function (n) {
        if (n.band || !n.bandId) return;
        if (bandAt[n.bandId] === undefined) bandAt[n.bandId] = { y: n.y, x: n.x };
      });
      placed.forEach(function (n) {
        if (n.band) {
          var at = bandAt[n.id] || { y: n.y, x: n.x };
          n.bandY = at.y;
          n.bandX = at.x;
        } else if (n.bandId) {
          var at2 = bandAt[n.bandId] || { y: n.y, x: n.x };
          n.bandY = at2.y;
          n.bandX = at2.x;
        }
      });
      placed.sort(function (a, b) {
        var aBand = a.bandY !== undefined, bBand = b.bandY !== undefined;
        if (aBand !== bBand) return aBand ? -1 : 1;
        // The band is read where its own cards are, and the name of it comes
        // before them.
        var band = a.bandY - b.bandY;
        if (band) return band;
        if (a.band !== b.band) return a.band ? -1 : 1;
        return a.y - b.y || a.x - b.x;
      });
    } else {
      // On a wide screen the band is a row of its own, under the columns, and
      // the name of it comes before the cards it heads.
      placed.sort(function (a, b) {
        var aBand = a.w >= COLS, bBand = b.w >= COLS;
        if (aBand !== bBand) return aBand ? 1 : -1;
        return a.x - b.x || a.y - b.y;
      });
    }
    return placed.map(function (n) { return n.id; });
  }

  // Positions of what is on the grid now, merged over what was saved, so a card
  // that is absent today keeps its place for the day it comes back.
  merge(nodes) {
    var items = Object.assign({}, this.saved.items);
    (nodes || []).forEach(function (n) {
      if (n.id) items[n.id] = { x: n.x, y: n.y, w: n.w };
    });
    return this.own(items);
  }

  // The places, with a card the page shows wide for now at the width that is its own.
  own(items) {
    this.cards.forEach(function (c) {
      var at = items[c.id];
      if (c.ownW && at && at.w === c.w) items[c.id] = { x: at.x, y: at.y, w: c.ownW };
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
