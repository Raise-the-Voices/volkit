// The card's heading, the drag handle, and beside it the button that moves the card
// from the keyboard and the control that hides it.
//
// onHide: the card the person hid, by id.
// onMove: the card and the arrow key the person pressed on it, or no key for a plain press.

import { el } from './dom.js';

export function cardTitle(card) {
  if (card.node.dataset.title) return card.node.dataset.title;
  var t = card.node.querySelector('.card-title, h2, h3');
  return t ? t.firstChild && t.firstChild.nodeType === 3 ? t.firstChild.textContent.trim() : t.textContent.trim() : card.id;
}

export function decorateHead(card, onHide, onMove) {
  // A band heading is the name of the band of cards under it. It is part of the
  // page's frame, not a card the person arranges: there is nothing to drag it
  // by and nothing to hide it behind.
  if (card.node.hasAttribute('data-band-heading')) return;
  var head = card.node.querySelector('.card-head, .card-header, h2, h3');
  if (!head) return;
  head.classList.add('bg-handle');
  // The controls stand in the card's heading row. Where the handle is the heading itself
  // they go after it: inside it, their names would be read as part of the card's name.
  var last = head;
  function put(control) {
    if (/^H[1-6]$/.test(head.tagName)) last.after(control);
    else head.appendChild(control);
    last = control;
  }
  var move = el('button', 'bg-move', '↕');
  move.type = 'button';
  move.title = 'Arrow keys move this card';
  move.setAttribute('aria-label', 'Move ' + cardTitle(card));
  move.addEventListener('mousedown', function (e) { e.stopPropagation(); });
  move.addEventListener('keydown', function (e) {
    if (e.key.indexOf('Arrow') !== 0) return;
    e.preventDefault();
    onMove(card.id, e.key);
  });
  move.addEventListener('click', function () { onMove(card.id, null); });
  put(move);
  var hide = el('button', 'bg-hide', '×');
  hide.type = 'button';
  hide.setAttribute('aria-label', 'Hide ' + cardTitle(card));
  hide.addEventListener('mousedown', function (e) { e.stopPropagation(); });
  hide.addEventListener('click', function (e) {
    e.stopPropagation();
    onHide(card.id);
  });
  put(hide);
}
