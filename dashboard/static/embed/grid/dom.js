// Elements for the parts of the grid.
//
// Built with textContent only: nothing from the page or from the API is ever
// read as HTML.

export function el(tag, cls, text) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

export function button(text, onClick) {
  var b = el('button', null, text);
  b.type = 'button';
  if (onClick) b.addEventListener('click', onClick);
  return b;
}
