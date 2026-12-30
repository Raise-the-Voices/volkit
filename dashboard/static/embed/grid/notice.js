// What was just done to a card, and the way back: one quiet line at the foot of
// the window, so it is where the person is, whatever they scrolled to.
//
// The line is a status, so it is read out, and it never takes the keyboard: the
// grid decides where that goes. It leaves by itself after a while, but not from
// under a pointer or the keyboard, and the grid takes it away when the person
// changes something else: the way back is then no longer the way back.

import { el, button } from './dom.js';

// How long the line stays, in milliseconds: long enough to read it and reach
// the button.
export var NOTICE_MS = 10000;

export class Notice {
  constructor() {
    var self = this;
    this.el = el('div', 'bg-notice');
    this.el.setAttribute('role', 'status');
    this.timer = null;
    // Where the hidden cards wait is said the first time, and not again.
    this.hinted = false;
    this.over = false;
    this.within = false;
    this.el.addEventListener('mouseenter', function () { self.over = true; self.hold(); });
    this.el.addEventListener('mouseleave', function () { self.over = false; self.wait(); });
    this.el.addEventListener('focusin', function () { self.within = true; self.hold(); });
    this.el.addEventListener('focusout', function () { self.within = false; self.wait(); });
  }

  // words: what was done. hint: where to find it later, said once.
  // onUndo: the way back. Answers with the Undo button.
  say(words, hint, onUndo) {
    var self = this;
    this.clear();
    var line = el('p', 'bg-notice-line');
    var undo = button('Undo', function () {
      self.clear();
      onUndo();
    });
    line.append(el('span', null, this.hinted || !hint ? words : words + ' ' + hint), undo);
    if (hint) this.hinted = true;
    this.el.appendChild(line);
    this.wait();
    return undo;
  }

  // What happened and has no way back of its own: a card moved by a key moves back by one.
  tell(words) {
    this.clear();
    var line = el('p', 'bg-notice-line');
    line.append(el('span', null, words));
    this.el.appendChild(line);
    this.wait();
  }

  get shown() {
    return !!this.el.firstChild;
  }

  hold() {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  wait() {
    var self = this;
    this.hold();
    if (!this.shown || this.over || this.within) return;
    this.timer = setTimeout(function () { self.clear(); }, NOTICE_MS);
  }

  clear() {
    this.hold();
    this.over = false;
    this.within = false;
    this.el.textContent = '';
  }
}
