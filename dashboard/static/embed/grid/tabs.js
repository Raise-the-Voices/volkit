// The row of tabs, shown when the grid shows one card at a time.

import { el, button } from './dom.js';

export class ViewTabs {
  // onPick: the card the person chose, by id.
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
