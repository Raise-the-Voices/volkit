// The "Add a card" dropdown: the cards the person hid, waiting to come back.

import { el, button } from './dom.js';

export class AddMenu {
  // onPick: the card the person chose, by id.
  constructor(onPick) {
    var self = this;
    this.onPick = onPick;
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
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || self.list.hidden) return;
      self.close();
      self.button.focus();
    });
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
  render(entries, canSave) {
    var self = this;
    this.list.textContent = '';
    entries.forEach(function (entry) {
      var li = el('li');
      li.appendChild(button(entry.title, function () {
        self.close();
        self.onPick(entry.id);
      }));
      self.list.appendChild(li);
    });
    this.el.hidden = !canSave || !this.list.children.length;
  }
}
