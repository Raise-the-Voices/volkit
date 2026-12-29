// The real kit, and a small DOM, for the component tests.
//
// The components ask the kit for the placeholder that stands in for a thing
// that is still coming. A test that mocks the kit has to mock that too, and a
// mock of it is a second copy of it that drifts. So the tests load the real
// kit.js and give it only the answers the test decides.
//
// The DOM here is the browser's names only. A method the browser does not
// offer is not here either, so a component that calls one fails in the test as
// it does in the browser — instead of passing here and failing there.
//
// Usage:
//
//   const page = makePage({ source, name: 'team', answers: { '/api/team/': team } });
//
// `page` is the VM context the component runs in, the document it builds in,
// and the custom element it defined.

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const KIT_SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/kit.js'), 'utf8');
const KIT_URL = 'http://testserver/static/embed/kit.js';

// --- the DOM the components run on -----------------------------------------
//
// The names the DOM has. Anything else is refused, so a component that calls
// a method the browser does not have fails here as well.
const DOM_METHODS = new Set([
  'setAttribute', 'getAttribute', 'hasAttribute', 'removeAttribute',
  'appendChild', 'replaceChildren', 'addEventListener', 'removeEventListener',
  'click', 'closest', 'querySelector', 'querySelectorAll',
  'contains', 'remove', 'replaceWith', 'focus', 'insertBefore', 'setProperty',
  'showModal', 'close',
]);

// The node itself, without the guard. The tree holds these.
const RAW = Symbol('raw');

// The element answers the DOM's names and refuses the rest.
const guard = (node) => new Proxy(node, {
  get(target, prop, receiver) {
    if (prop === RAW) return target;
    if (prop in target) return Reflect.get(target, prop, receiver);
    if (typeof prop === 'string' && DOM_METHODS.has(prop)) {
      throw new Error('the page has no method "' + prop + '"');
    }
    return undefined;
  },
});

// The node itself, without the guard.
const raw = (node) => (node && node[RAW]) || node;

// Does an element answer to the selector? The shim knows the kinds the
// components use: a tag, a class, an id, and an attribute, with or without a
// value.
function matches(node, selector) {
  // A text node is not an element: it matches nothing.
  if (!node.tagName) return false;
  let match = /^([a-z][\w-]*)$/.exec(selector);
  if (match) return node.tagName === match[1].toUpperCase();
  match = /^\.([\w-]+)$/.exec(selector);
  if (match) return node.classList.contains(match[1]);
  match = /^#([\w-]+)$/.exec(selector);
  if (match) return node.getAttribute('id') === match[1];
  match = /^\[([\w-]+)="([^"]*)"\]$/.exec(selector);
  if (match) return node.getAttribute(match[1]) === match[2];
  match = /^\[([\w-]+)\]$/.exec(selector);
  if (match) return node.hasAttribute(match[1]);
  throw new Error('the shim knows only tag, class, id and attribute selectors: ' + selector);
}

class Node {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    // The nodes under this one, text nodes included. The browser's name for
    // the same thing; a component that asks for it gets the same answer here.
    this.childNodes = [];
    this.parentNode = null;
    this.attributes = {};
    this.dataset = {};
    this.classList = new ClassList(this);
    this.hidden = false;
    this.textContent = '';
    this.value = '';
    this.href = '';
    this.type = '';
    this.listeners = {};
    this.style = {};
    // A dialog: it is either open or it is not, and the page is told when it
    // closes.
    this.open = false;
  }

  // The dialog opens: it is on the page, and it takes the page's attention.
  showModal() {
    this.open = true;
  }

  // The dialog closes: it goes away, and the page is told.
  close() {
    this.open = false;
    for (const fn of this.listeners.close || []) fn({});
  }

  get className() { return this.attributes.class || ''; }
  set className(value) {
    this.attributes.class = value;
    this.classList.names = new Set(String(value).split(/\s+/).filter(Boolean));
  }

  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] === undefined ? null : this.attributes[name]; }
  hasAttribute(name) { return name in this.attributes; }
  removeAttribute(name) { delete this.attributes[name]; }

  appendChild(child) {
    // A fragment is not a place of its own: what is in it moves into the
    // element it is put in.
    if (child.tagName === '#FRAGMENT') {
      for (const node of [...child.children]) this.appendChild(node);
      child.children = [];
      child.childNodes = [];
      return child;
    }
    child.parentNode = this;
    this.children.push(child);
    this.childNodes.push(child);
    return child;
  }

  replaceChildren(...nodes) {
    this.children = [];
    this.childNodes = [];
    for (const node of nodes) this.appendChild(node);
  }

  remove() {
    if (!this.parentNode) return;
    const mine = raw(this);
    this.parentNode.children = this.parentNode.children.filter((c) => c !== mine && raw(c) !== mine);
    this.parentNode.childNodes = this.parentNode.childNodes.filter((c) => c !== mine && raw(c) !== mine);
    this.parentNode = null;
  }

  replaceWith(node) {
    if (!this.parentNode) return;
    const mine = raw(this);
    // The tree holds the element itself; the test may hold its guard.
    const at = this.parentNode.children.findIndex((c) => c === mine || raw(c) === mine);
    if (at === -1) return;
    node.parentNode = this.parentNode;
    this.parentNode.children[at] = node;
    this.parentNode = null;
  }

  focus() { this.focused = true; }

  addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); }
  click() { for (const fn of this.listeners.click || []) fn({}); }

  // A tick of a box: the box's own state changes, then the page is told.
  // This is what a person's click on a checkbox does in the browser.
  tick() {
    this.checked = !this.checked;
    for (const fn of this.listeners.change || []) fn({ target: this });
  }

  // The nearest element up the tree that carries the class or the id.
  closest(selector) {
    const cls = /^\.([\w-]+)$/.exec(selector);
    const id = /^#([\w-]+)$/.exec(selector);
    if (!cls && !id) throw new Error('the shim knows only class and id selectors: ' + selector);
    let node = this;
    while (node) {
      const hit = cls ? node.classList.contains(cls[1]) : node.getAttribute('id') === id[1];
      if (hit) return guard(node);
      node = node.parentNode;
    }
    return null;
  }

  get text() {
    if (this.children.length) return this.children.map((c) => c.text).join('');
    return this.textContent;
  }

  // Every element under this one, in the order they are on the page.
  all() {
    return this.children.flatMap((c) => [c, ...c.all()]);
  }

  querySelector(selector) {
    const found = this.all().find((n) => matches(n, selector));
    return found ? guard(found) : null;
  }

  querySelectorAll(selector) {
    return this.all().filter((n) => matches(n, selector)).map(guard);
  }
}

// A text node: the words a component writes into an element. It is not an
// element, so it matches no selector, and it holds no children.
class TextNode {
  constructor(text) {
    this.tagName = '';
    this.textContent = String(text);
    this.children = [];
    this.parentNode = null;
  }

  all() { return []; }
  get text() { return this.textContent; }
  appendChild(child) {
    child.parentNode = this;
    this.children.push(child);
    return child;
  }
}

class ClassList {
  constructor(node) { this.node = node; this.names = new Set(); }
  add(...names) { names.forEach((n) => this.names.add(n)); this.sync(); }
  remove(...names) { names.forEach((n) => this.names.delete(n)); this.sync(); }
  contains(name) { return this.names.has(name); }
  toggle(name, on) {
    const has = this.names.has(name);
    const keep = on === undefined ? !has : !!on;
    if (keep) this.names.add(name);
    else this.names.delete(name);
    this.sync();
    return keep;
  }
  sync() { this.node.attributes.class = [...this.names].join(' '); }
}

// --- the real kit ----------------------------------------------------------

// The real kit, made in the context the component runs in, with the answers the
// test gives. `answers` maps a path to what the server said; a path that is
// not in it is an error, so a component that asks for something else fails.
//
// `register` says whether the page's kit becomes this one. A test that wants
// its own kit on the page — one that writes down what the component sent —
// passes false and takes the pieces it wants from the kit that is returned.
export function realKit(context, answers = {}, { register = true } = {}) {
  context.window.embedKits = context.window.embedKits || {};
  // The kit is served from its own address, and it registers itself under that
  // address; it makes its elements in the page the component runs in.
  const kitDocument = {
    currentScript: { src: KIT_URL },
    createElement: context.document.createElement,
    // What the kit says on the page (`changed`) is said on the component's page.
    dispatchEvent: (event) => context.document.dispatchEvent(event),
  };
  // The browser's own event, as far as the kit uses it: a name and a detail.
  class CustomEvent {
    constructor(type, init) {
      this.type = type;
      this.detail = init ? init.detail : null;
    }
  }
  const kitContext = vm.createContext({
    window: { embedKits: {} },
    document: kitDocument,
    console,
    Promise,
    Error,
    CustomEvent,
    fetch: () => Promise.reject(new Error('no network in this test')),
  });
  kitContext.globalThis = kitContext;
  vm.runInContext(KIT_SOURCE, kitContext, { filename: 'kit.js' });
  const kit = kitContext.window.embedKits[KIT_URL]('volkit-test');
  kit.getJSON = (host, path) => {
    if (!(path in answers)) {
      return Promise.reject(new Error('the component asked for something else: ' + path));
    }
    const answer = answers[path];
    return answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer);
  };
  if (register) context.window.embedKits[KIT_URL] = () => kit;
  return kit;
}

// --- the page a component runs on ------------------------------------------

// The page a component runs on: the document it builds in, the window it loads
// the kit into, and the custom element it defined.
//
// `source` is the component's own file, read as text; `name` is the tag it
// defines; `answers` is what the server says.
//
// `kit` is for a test that needs to see what the component wrote: it is put on
// the page instead of the real kit, and the test's own answers and writes stay
// the test's own. The parts of the kit the component does not touch — the
// placeholder, the busy mark — are the real ones.
export function makePage({ source, name, answers = {}, kit = null, location = null }) {
  const document = {
    currentScript: { src: 'http://testserver/static/' + name + '.js' },
    // The page's head. A component that asks for the kit by putting a script
    // in the head waits for it to load: the kit is already on the page, so the
    // script says it has loaded. A component that finds the kit already there
    // never asks, and never comes here.
    head: {
      appendChild(node) {
        const script = raw(node);
        if (script && script.tagName === 'SCRIPT' && script.onload) {
          script.onload();
        }
      },
    },
    createElement: (tag) => guard(new Node(tag)),
    // The words a component writes into an element: a text node, not an
    // element.
    createTextNode: (text) => guard(new TextNode(text)),
    // A fragment: a bundle of elements that is put into a place, not a place
    // of its own. What is in it moves there when it is appended.
    createDocumentFragment: () => guard(new Node('#fragment')),
    // The page's own events: a component says what it found, another listens.
    addEventListener() {},
    // What was said on the page is written down (`said`), so a test can read it.
    said: [],
    dispatchEvent(event) { document.said.push(event); return true; },
    querySelector: () => null,
  };
  // The page the elements are on: a component builds its placeholder in the
  // host's own document.
  Node.prototype.ownerDocument = document;
  const window = { embedKits: {} };
  // The element the component defines: it extends HTMLElement, and the page
  // keeps it so a test can put it on the page.
  class HTMLElement extends Node {
    constructor() { super('div'); this.listeners = {}; }
  }
  const defined = {};
  const customElements = {
    define(tag, klass) { defined[tag] = klass; },
    get(tag) { return defined[tag]; },
  };
  const context = vm.createContext({
    document, window, console, customElements, HTMLElement,
    URL, Promise, Error, Array, Object, Math, isFinite, String, Number, JSON,
    Date, setTimeout, clearTimeout,
    // In the browser `location` is a global of its own. A component that
    // navigates asks for it, so the page's own stand-in is given here.
    location: location || { href: 'http://testserver/', assign() {} },
  });
  context.globalThis = context;
  // The real kit, with the answers the test gives. The placeholder the
  // component shows while it waits is the real one.
  const real = realKit(context, answers, { register: !kit });
  if (kit) {
    // The test's own kit, with the real parts it did not write.
    for (const name of ['skeleton', 'skeletonRow', 'bar', 'busy', 'empty', 'changed',
      'shape', 'shapeOf']) {
      if (!(name in kit)) kit[name] = real[name];
    }
    window.embedKits[KIT_URL] = () => kit;
  }
  vm.runInContext(source, context, { filename: name + '.js' });
  return { context, document, window, defined };
}

// A new element of a tag name, in the page's own DOM.
export function element(tag, { classes = [] } = {}) {
  const node = new Node(tag);
  for (const one of classes) node.classList.add(one);
  return node;
}

// The page's `import()`, for the tests of a form whose rules could not be fetched.
// A script run in a VM context has no import() without a flag, so the component's
// one call to it is given another name, and `importing` puts the answer under it.
export const withImport = (source) => source.replace(/= import\(/g, '= importModule(');

// The first `failures` fetches of the rules fail, as on a bad network; the next give
// `schema`. The addresses that were asked for are returned.
export function importing(context, schema, failures = 1) {
  const asked = [];
  context.importModule = (url) => {
    asked.push(url);
    return asked.length <= failures
      ? Promise.reject(new TypeError('Failed to fetch dynamically imported module'))
      : Promise.resolve(schema);
  };
  return asked;
}

// --- a component in parts --------------------------------------------------

const STATIC = join(ROOT, 'dashboard/static');

// The source of a component whose file is only the door to ES modules, as one script:
// a script run in a VM context has no import. The parts are the ones element.mjs
// imports, each before the part that needs it, and the last line does what the door
// does. In one script two parts would share a name silently, so that is an error.
export function partsOf(name) {
  const texts = [];
  const seen = new Set();
  const owner = {};
  (function add(file) {
    if (seen.has(file)) return;
    seen.add(file);
    const text = readFileSync(join(STATIC, name, file), 'utf8');
    for (const [, needed] of text.matchAll(/^import .* from '\.\/(.+)';$/gm)) add(needed);
    for (const [, one] of text.matchAll(/^(?:export )?(?:var|function|class) (\w+)/gm)) {
      if (owner[one]) throw new Error(one + ' is in ' + owner[one] + ' and in ' + file);
      owner[one] = file;
    }
    texts.push(text.replace(/^import .*;$/gm, '').replace(/^export /gm, ''));
  })('element.mjs');
  return "(function () {\n'use strict';\n" + texts.join('\n') + '\nmount(document.currentScript.src);\n})();\n';
}
