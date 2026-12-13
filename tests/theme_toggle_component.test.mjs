// The button that switches the page between the light and the dark.
//
// The button is part of the nav bar, so it is tested here on the bar's own
// page: the same shim, the same bar, the same button.
//
// The page's theme is two things: what the page looks like now, and what the
// person chose. The button changes both, and the choice is kept.

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { test } from 'node:test';
import assert from 'node:assert/strict';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const NAV_SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/nav.js'), 'utf8');
const THEME_SOURCE = readFileSync(join(ROOT, 'dashboard/static/theme.js'), 'utf8');

// The DOM here is the browser's names only. A method the browser does not
// offer is not here either, so the button that calls one fails in the test as
// it does in the browser.

class Node {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attributes = {};
    this.dataset = {};
    this.classList = new ClassList(this);
    this.listeners = {};
    this.hidden = false;
    this.textContent = '';
    this.style = {};
  }

  get id() { return this.attributes.id || ''; }
  set id(value) { this.attributes.id = String(value); }

  get href() { return this.attributes.href || ''; }
  set href(value) { this.attributes.href = String(value); }

  get className() { return this.attributes.class || ''; }
  set className(value) {
    this.attributes.class = value;
    this.classList.names = new Set(String(value).split(/\s+/).filter(Boolean));
  }

  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] === undefined ? null : this.attributes[name]; }
  hasAttribute(name) { return name in this.attributes; }
  removeAttribute(name) { delete this.attributes[name]; }

  // The type of a button, as the browser offers it: a property that says
  // what the button is, so a form does not take it for a submit.
  get type() { return this.attributes.type || ''; }
  set type(value) { this.attributes.type = String(value); }

  appendChild(child) {
    child.parentNode = this;
    this.children.push(child);
    if (typeof child.connectedCallback === 'function') child.connectedCallback();
    return child;
  }

  append(...nodes) { for (const node of nodes) this.appendChild(node); }

  replaceChildren(...nodes) {
    this.children = [];
    for (const node of nodes) this.appendChild(node);
  }

  addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); }
  click() { for (const fn of this.listeners.click || []) fn({ stopPropagation() {} }); }

  focus() { this.focused = true; }

  get text() {
    if (this.children.length) return this.children.map((c) => c.text).join('');
    return this.textContent;
  }

  all() { return this.children.flatMap((c) => [c, ...c.all()]); }

  querySelector(selector) {
    const found = this.all().find((n) => matches(n, selector));
    return found || null;
  }

  querySelectorAll(selector) { return this.all().filter((n) => matches(n, selector)); }
}

function matches(node, selector) {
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
  throw new Error('the test knows only tag, class, id and attribute selectors: ' + selector);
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

// A page with the theme's own file on it, and the nav bar, and a place to
// keep what the person chose.
function makePage({ nav, at = 'http://testserver/d/', withThemeFile = true, kept = new Map() } = {}) {
  const head = new Node('head');
  const body = new Node('body');
  const root = new Node('html');
  const document = {
    currentScript: { src: 'http://testserver/static/embed/nav.js' },
    head,
    body,
    documentElement: root,
    createElement: (tag) => new Node(tag),
    createTextNode: (text) => {
      const node = new Node('#text');
      node.textContent = text;
      return node;
    },
    getElementById: (id) => head.all().find((n) => n.getAttribute('id') === id) || null,
    addEventListener() {},
    dispatchEvent() { return true; },
    querySelector: () => null,
  };
  class HTMLElement extends Node {
    constructor() { super('div'); }
  }
  const defined = {};
  const customElements = {
    define(tag, klass) { defined[tag] = klass; },
    get(tag) { defined[tag]; },
  };
  const localStorage = {
    getItem: (key) => (kept.has(key) ? kept.get(key) : null),
    setItem: (key, value) => { kept.set(key, String(value)); },
    removeItem: (key) => { kept.delete(key); },
  };
  const asked = [];
  const context = vm.createContext({
    document,
    window: { customElements, localStorage },
    console,
    customElements,
    HTMLElement,
    URL,
    Promise,
    Error,
    Array,
    Object,
    Math,
    String,
    Number,
    JSON,
    Date,
    location: { href: at, pathname: new URL(at).pathname, origin: new URL(at).origin },
    AbortController,
    fetch(url) {
      asked.push(url);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(nav) });
    },
    setTimeout,
    clearTimeout,
  });
  context.globalThis = context;
  // The page's theme file comes first: it is loaded in the head, before the
  // page is drawn.
  if (withThemeFile) vm.runInContext(THEME_SOURCE, context, { filename: 'theme.js' });
  vm.runInContext(NAV_SOURCE, context, { filename: 'nav.js' });
  return { context, document, defined, asked, head, kept };
}

// The bar as it stands on the page once it has answered.
export async function mounted(nav, options) {
  const page = makePage({ nav, ...options });
  const element = new page.defined['site-nav']();
  page.document.body.appendChild(element);
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
  return { ...page, element };
}

const NAV = {
  site: { name: 'Raise the Voices', url: 'http://testserver/' },
  places: [],
  me: { name: 'Aya Almadhon', since: '2026-03', team: 'Sudan team' },
  login_url: 'http://testserver/login/',
  tools: [],
};

const SIGNED_OUT = { ...NAV, me: null };

test('the button that switches the page is in the bar', async () => {
  const { element } = await mounted(NAV);
  const button = element.querySelector('.bn-theme');
  assert.ok(button, 'the bar has no button that switches the page');
  // It stands at the right of the bar, with the other controls.
  assert.equal(button.parentNode.className, 'bn-right', 'the button is not in the bar');
  assert.equal(button.parentNode.parentNode.className, 'bn-bar');
});

test('the button is there for everyone, signed in or out', async () => {
  const signedIn = await mounted(NAV);
  const signedOut = await mounted(SIGNED_OUT);
  assert.ok(signedIn.element.querySelector('.bn-theme'), 'no button when signed in');
  assert.ok(signedOut.element.querySelector('.bn-theme'), 'no button when signed out');
});

test('the button is a button, and it says what it does', async () => {
  const { element } = await mounted(NAV);
  const button = element.querySelector('.bn-theme');
  assert.equal(button.getAttribute('type'), 'button');
  // The mark is drawn, so a reader who cannot see it is told in words what
  // the button will do.
  assert.equal(button.getAttribute('aria-label'), 'Switch to the dark page');
});

test('the button shows the sun on the light page and the moon on the dark one',
  async () => {
    const { element, document } = await mounted(NAV);
    const button = element.querySelector('.bn-theme');
    assert.equal(button.getAttribute('data-theme'), 'light');
    assert.ok(button.querySelector('.bn-theme-sun'), 'the sun is not drawn');
    assert.ok(button.querySelector('.bn-theme-moon'), 'the moon is not drawn');
    // One mark at a time: the styles say which one shows on which page.
    const { head } = await mounted(NAV);
    const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
    const css = style.textContent;
    assert.ok(css.includes('site-nav .bn-theme[data-theme="light"] .bn-theme-sun { display: block; }'),
      'the sun is not shown on the light page');
    assert.ok(css.includes('site-nav .bn-theme[data-theme="dark"] .bn-theme-moon { display: block; }'),
      'the moon is not shown on the dark page');
    assert.ok(css.includes('site-nav .bn-theme-sun, site-nav .bn-theme-moon { display: none; }'),
      'the marks are not held back');
    assert.ok(document.documentElement);
  });

test('the button switches the page', async () => {
  const { element, document } = await mounted(NAV);
  const button = element.querySelector('.bn-theme');
  button.click();
  assert.equal(document.documentElement.getAttribute('data-theme'), 'dark');
  assert.equal(button.getAttribute('data-theme'), 'dark');
  assert.equal(button.getAttribute('aria-label'), 'Switch to the light page');
  button.click();
  assert.equal(document.documentElement.getAttribute('data-theme'), 'light');
  assert.equal(button.getAttribute('aria-label'), 'Switch to the dark page');
});

test('the choice is kept, so the page is the same one next time', async () => {
  const { element, kept } = await mounted(NAV);
  element.querySelector('.bn-theme').click();
  assert.equal(kept.get('volkit-theme'), 'dark');
});

test('the page opens on the choice the person made', async () => {
  // A page whose choice was made on another page of this app: the choice is
  // in the browser's own storage before the page is drawn.
  const kept = new Map([['volkit-theme', 'dark']]);
  const page = makePage({ nav: NAV, kept });
  assert.equal(page.document.documentElement.getAttribute('data-theme'), 'dark');
});

test('the page opens on the light page when nothing has been chosen', async () => {
  const { document } = await mounted(NAV);
  assert.equal(document.documentElement.getAttribute('data-theme'), 'light');
});

test('the button works on a page that does not bring the theme file', async () => {
  // Another app may mount the bar without the theme's own file. The button
  // still switches the page.
  const { element, document } = await mounted(NAV, { withThemeFile: false });
  const button = element.querySelector('.bn-theme');
  assert.ok(button, 'the button is not there');
  button.click();
  assert.equal(document.documentElement.getAttribute('data-theme'), 'dark');
  button.click();
  assert.equal(document.documentElement.getAttribute('data-theme'), 'light');
});

test('the button has a mark of its own, and the mark is drawn', async () => {
  const { head } = await mounted(NAV);
  const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
  const css = style.textContent;
  // The mark is drawn by the bar's own styles, so the reader's fonts need
  // not have a sun or a moon in them.
  assert.ok(css.includes('site-nav .bn-theme-sun {'), 'the sun is not drawn');
  assert.ok(css.includes('site-nav .bn-theme-moon {'), 'the moon is not drawn');
  // The sun is a disc with its rays; the moon is a disc with a bite out of it.
  assert.ok(css.includes('border-radius: 50%'), 'the marks are not round');
});

test('the button takes the focus when the keyboard is on it', async () => {
  const { head } = await mounted(NAV);
  const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
  const css = style.textContent;
  assert.ok(css.includes('site-nav .bn-theme:focus-visible {'), 'the button shows no focus ring');
});
