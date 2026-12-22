// The row of tabs, shown when the grid shows one card at a time.

import { el, button } from './dom.js';

export class ViewTabs {
  // onPick: the card the person chose, by id.
  constructor(onPick) {
    this.el = el('div', 'bg-tabs');
    this.el.setAttribute('role', 'tablist');
    this.el.hidden = true;
    this.onPick = onPick;
    var self = this;
    this.el.addEventListener('keydown', function (e) { self.onKey(e); });
  }

  // The arrows move along the row and pick what they land on; Home and End go to the ends.
  onKey(e) {
    var tabs = Array.prototype.slice.call(this.el.children);
    var at = tabs.indexOf(e.target);
    var to = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (at === -1 || to === undefined) return;
    e.preventDefault();
    var next = (to + tabs.length) % tabs.length;
    tabs[next].click();
    // The row was drawn again by the pick.
    this.el.children[next].focus();
  }

  // entries: the cards on the grid, [{id, title}]; current: the one on show.
  render(entries, current) {
    var self = this;
    this.el.textContent = '';
    entries.forEach(function (entry) {
      var b = button(entry.title, function () { self.onPick(entry.id); });
      b.setAttribute('role', 'tab');
      b.setAttribute('aria-selected', String(entry.id === current));
      // Tab reaches the row once; the arrows move inside it.
      b.tabIndex = entry.id === current ? 0 : -1;
      self.el.appendChild(b);
    });
  }
}
