// The row of controls above the cards: what the grid shows, and what a person
// can change about it.
//
// actions: { view(view, persist), reset(), show(id) }.

import { el, button } from './dom.js';
import { AddMenu } from './add-menu.js';

export class Toolbar {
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
