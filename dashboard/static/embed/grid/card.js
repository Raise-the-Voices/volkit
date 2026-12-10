// The card's heading: the drag handle, and the control that hides the card.
//
// onHide: the card the person hid, by id.

import { el } from './dom.js';

export function cardTitle(card) {
  if (card.node.dataset.title) return card.node.dataset.title;
  var t = card.node.querySelector('.card-title, h2');
  return t ? t.firstChild && t.firstChild.nodeType === 3 ? t.firstChild.textContent.trim() : t.textContent.trim() : card.id;
}

export function decorateHead(card, onHide) {
  // A band heading is the name of the band of cards under it. It is part of the
  // page's frame, not a card the person arranges: there is nothing to drag it
  // by and nothing to hide it behind.
  if (card.node.hasAttribute('data-band-heading')) return;
  var head = card.node.querySelector('.card-head, .card-header, h2');
  if (!head) return;
  head.classList.add('bg-handle');
  var hide = el('button', 'bg-hide', '×');
  hide.type = 'button';
  hide.setAttribute('aria-label', 'Hide ' + cardTitle(card));
  hide.addEventListener('mousedown', function (e) { e.stopPropagation(); });
  hide.addEventListener('click', function (e) {
    e.stopPropagation();
    onHide(card.id);
  });
  head.appendChild(hide);
}
