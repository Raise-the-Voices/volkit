// Elements for the parts of the card.
//
// Built with textContent only: nothing from the page or from the API is ever
// read as HTML.

// A web address in a run of text, and what ends a sentence and not an address.
// The same two rules as the task's page (`linked` in dashboard_tags.py).
var ADDRESS = /https?:\/\/[^\s<>"']+/gi;
var AFTER = /[.,;:!?)\]}]+$/;

export function el(tag, cls, text) {
  var node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

export function button(cls, text, onClick) {
  var node = el('button', cls, text);
  node.type = 'button';
  if (onClick) node.addEventListener('click', onClick);
  return node;
}

// A quiet text button: the mock's "or pick another from the board".
export function quietButton(text, onClick) {
  return button('next-alt', text, onClick);
}

// A button that stays on the row and cannot be pressed: its words say why.
export function stoppedButton(cls, text) {
  var node = button(cls, text);
  node.disabled = true;
  return node;
}

// A link to another place: it opens in a tab of its own, and the dashboard
// stays where the person left it.
export function linkAway(cls, text, href) {
  var node = el('a', cls, text);
  node.href = href;
  node.target = '_blank';
  node.rel = 'noopener noreferrer';
  return node;
}

// A chip: the ground it sits on says what kind of fact it is. The kinds are
// the ones the mock uses: a team, a length of time, a certificate, and a
// plain fact with no colour of its own.
export function chip(text, kind) {
  return el('span', 'next-chip' + (kind ? ' next-chip-' + kind : ''), text);
}

// What the server said about a press the row could not finish. It is in the
// row that was pressed, so it is read where the eye is; the status line at
// the foot of the card says it too, for a screen reader.
export function noteLine(text) {
  return el('p', 'next-note', text);
}

// Put text in a node with its web addresses made links, and nothing else made
// of it: the words go in as text, and only an http or https address becomes a
// link, in a tab of its own. Text with no address is set as it always was.
export function linked(node, text) {
  text = String(text);
  var last = 0;
  var found;
  var any = false;
  ADDRESS.lastIndex = 0;
  while ((found = ADDRESS.exec(text))) {
    var address = found[0].replace(AFTER, '');
    if (!/^https?:\/\/[^/]/i.test(address)) continue;
    any = true;
    if (found.index > last) node.appendChild(document.createTextNode(text.slice(last, found.index)));
    node.appendChild(linkAway('', address, address));
    last = found.index + address.length;
  }
  if (!any) { node.textContent = text; return; }
  if (last < text.length) node.appendChild(document.createTextNode(text.slice(last)));
}
