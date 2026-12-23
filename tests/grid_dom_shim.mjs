// A document small enough to read: the elements the grid's parts build, with
// their children, their attributes and the listeners put on them.

export class FakeElement {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.className = '';
    this.children = [];
    this.attributes = {};
    this.listeners = {};
    this.parentNode = null;
    this.hidden = false;
    this.text = '';
  }

  get firstChild() { return this.children[0] || null; }

  get textContent() {
    return this.text + this.children.map((c) => c.textContent).join('');
  }

  // Writing the text takes the children away, as the browser does.
  set textContent(value) {
    this.children.forEach((c) => { c.parentNode = null; });
    this.children = [];
    this.text = String(value);
  }

  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return name in this.attributes ? this.attributes[name] : null; }

  appendChild(node) {
    node.parentNode = this;
    this.children.push(node);
    return node;
  }

  append(...nodes) {
    nodes.forEach((n) => {
      if (typeof n === 'string') { const t = new FakeElement('#text'); t.text = n; this.appendChild(t); return; }
      this.appendChild(n);
    });
  }

  addEventListener(name, fn) {
    (this.listeners[name] = this.listeners[name] || []).push(fn);
  }

  // What the browser does when the thing happens to the element.
  fire(name) {
    (this.listeners[name] || []).forEach((fn) => fn({ stopPropagation() {}, preventDefault() {} }));
  }

  click() { this.fire('click'); }

  focus() { globalThis.document.activeElement = this; }

  // Every element under this one with the tag, in the order of the page.
  all(tag) {
    let found = [];
    this.children.forEach((c) => {
      if (c.tagName === tag.toUpperCase()) found.push(c);
      found = found.concat(c.all(tag));
    });
    return found;
  }
}

// Put a document in place for the test, and answer with the way to take it away.
export function withDocument() {
  const saved = globalThis.document;
  globalThis.document = {
    activeElement: null,
    createElement: (tag) => new FakeElement(tag),
    addEventListener() {},
  };
  return () => {
    if (saved === undefined) delete globalThis.document;
    else globalThis.document = saved;
  };
}
