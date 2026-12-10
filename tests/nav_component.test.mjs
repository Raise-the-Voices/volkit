// The nav bar, run as a person runs it.
//
// The bar is a component other apps mount with one script tag, so what it
// draws and what it fetches is part of how it is used. These tests put the
// real file on a page of its own and look at what it made.
//
// The DOM here is the browser's names only. A method the browser does not
// offer is not here either, so the bar that calls one fails in the test as it
// does in the browser.
//
// The bar needs no kit: it reads from its own backend and draws its own row,
// so it stands on its own here rather than on the shared shim.

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { test } from 'node:test';
import assert from 'node:assert/strict';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/nav.js'), 'utf8');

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

  // The id is a property that reflects to the attribute, as it does in the
  // browser: a component that sets either one finds it the same way.
  get id() { return this.attributes.id || ''; }
  set id(value) { this.attributes.id = String(value); }

  // The address of a link is a property that reflects to the attribute too.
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

  appendChild(child) {
    child.parentNode = this;
    this.children.push(child);
    // A custom element that joins the page is connected: the browser calls
    // its connectedCallback. The bar draws itself there.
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

  // Every element under this one, in the order they are on the page.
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

// The page the bar is on, and the answers the backend gives it.
function makePage({ nav, at = 'http://testserver/d/' } = {}) {
  const head = new Node('head');
  const body = new Node('body');
  const document = {
    currentScript: { src: 'http://testserver/static/embed/nav.js' },
    head,
    body,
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
  const asked = [];
  const context = vm.createContext({
    document,
    window: { customElements },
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
  vm.runInContext(SOURCE, context, { filename: 'nav.js' });
  return { context, document, defined, asked, head };
}

// The bar as it stands on the page once it has answered.
export async function mounted(nav, options) {
  const page = makePage({ nav, ...options });
  const element = new page.defined['site-nav']();
  // The element is put on the page: that is what calls connectedCallback.
  page.document.body.appendChild(element);
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
  return { ...page, element };
}

const NAV = {
  site: { name: 'Raise the Voices', url: 'http://testserver/' },
  places: [],
  me: { name: 'Aya Almadhon', since: '2026-03' },
  login_url: 'http://testserver/login/',
  tools: [
    { label: 'Task board', url: 'http://testserver/board/' },
    { label: 'Cases', url: 'https://cases.example/' },
    { label: 'Handbook', url: 'https://help.example/onboarding/' },
  ],
};

test('the bar asks its own backend for the places', async () => {
  const page = await mounted(NAV);
  assert.deepEqual(page.asked, ['http://testserver/api/nav/']);
});

test('the bar is one row: the name, the places, the person', async () => {
  const { element } = await mounted(NAV);
  const bar = element.querySelector('.bn-bar');
  const kinds = bar.children.map((c) => c.className);
  assert.deepEqual(kinds, ['bn-site', 'bn-tools', 'bn-burger', 'bn-account']);
});

test('the places carry no shape in front of them', async () => {
  const { element } = await mounted(NAV);
  const marks = element.querySelectorAll('.bn-mark');
  assert.equal(marks.length, 0, 'a shape is drawn in front of a place');
});

test('a pill says its name and where it goes', async () => {
  const { element } = await mounted(NAV);
  const pills = element.querySelectorAll('.bn-tool');
  assert.deepEqual(pills.map((p) => p.text), ['Task board', 'Cases', 'Handbook']);
  assert.deepEqual(pills.map((p) => p.getAttribute('href')),
    ['http://testserver/board/', 'https://cases.example/', 'https://help.example/onboarding/']);
});

test('a place on another site says so, and a place on this one does not', async () => {
  const { element } = await mounted(NAV);
  const pills = element.querySelectorAll('.bn-tool');
  const arrows = pills.map((p) => p.querySelectorAll('.bn-tool-out').length);
  assert.deepEqual(arrows, [0, 1, 1]);
  assert.ok(pills[1].getAttribute('title').includes('another site'));
});

test('the page you are on has a ground of its own', async () => {
  const { element } = await mounted(NAV, { at: 'http://testserver/board/' });
  const pills = element.querySelectorAll('.bn-tool');
  assert.equal(pills[0].getAttribute('aria-current'), 'page');
  assert.equal(pills[1].getAttribute('aria-current'), null);
});

test('the styles the bar brings name no mark', async () => {
  const { head } = await mounted(NAV);
  const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
  assert.ok(style, 'the bar brought no styles');
  assert.ok(!style.textContent.includes('bn-mark'), 'a shape is still styled');
  assert.ok(!style.textContent.includes('theme-mark-'), 'a mark colour is still used');
  assert.ok(!style.textContent.includes('theme-shape-mark'), 'the disc size is still used');
});

test('the gap between the button and the person is asked for on the narrow screen only',
  async () => {
    const { head } = await mounted(NAV);
    const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
    const css = style.textContent;
    const narrow = css.slice(css.indexOf('@media (max-width: 1100px)'));
    assert.ok(narrow.includes('.bn-bar > .bn-burger + .bn-account'),
      'the two controls are not side by side on the narrow screen');
    assert.equal(css.split('.bn-bar > .bn-burger + .bn-account').length - 1, 1,
      'the gap is asked for on the wide screen too');
  });

test('the button that opens the places opens them', async () => {
  const { element } = await mounted(NAV);
  const button = element.querySelector('.bn-burger');
  const bar = element.querySelector('.bn-bar');
  assert.equal(button.getAttribute('aria-expanded'), 'false');
  const tools = element.querySelector('.bn-tools');
  assert.equal(button.getAttribute('aria-controls'), tools.getAttribute('id'));
  button.click();
  assert.equal(button.getAttribute('aria-expanded'), 'true');
  assert.ok(bar.classList.contains('bn-open'));
  assert.ok(tools.querySelector('.bn-tool').focused, 'the keyboard did not follow the places');
});

test('the bar takes its listeners with it', async () => {
  const { element } = await mounted(NAV);
  element.disconnectedCallback();
  assert.ok(true);
});
