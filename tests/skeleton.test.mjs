// The placeholders that stand in for a thing that is still coming.
//
// A card's body arrives from a backend. While it is on its way the card holds
// the shape of what is coming, so the page does not jump when it lands; and a
// card that turns out to have nothing to show leaves the page entirely.
//
// These tests drive the real components: a small DOM stands in for the
// browser, the component is put on the page, and what it puts there is read
// back.
//
// Run it with: node --test tests/skeleton.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { realKit } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCES = {
  team: readFileSync(join(ROOT, 'dashboard/static/team.js'), 'utf8'),
  cases: readFileSync(join(ROOT, 'dashboard/static/cases.js'), 'utf8'),
  next: readFileSync(join(ROOT, 'dashboard/static/next.js'), 'utf8'),
  amplify: readFileSync(join(ROOT, 'dashboard/static/amplify.js'), 'utf8'),
  asks: readFileSync(join(ROOT, 'dashboard/static/asks.js'), 'utf8'),
  certificates: readFileSync(join(ROOT, 'dashboard/static/certificates.js'), 'utf8'),
  activity: readFileSync(join(ROOT, 'dashboard/static/activity.js'), 'utf8'),
};

// --- a small DOM ----------------------------------------------------------
//
// What the components use: an element that holds children, a class list, a
// dataset, attributes, and a way to make an element of a tag name.

class Node {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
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
    child.parentNode = this;
    this.children.push(child);
    return child;
  }

  replaceChildren(...nodes) {
    this.children = [];
    for (const node of nodes) this.appendChild(node);
  }

  remove() {
    if (!this.parentNode) return;
    this.parentNode.children = this.parentNode.children.filter((c) => c !== this);
    this.parentNode = null;
  }

  addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); }
  click() { for (const fn of this.listeners.click || []) fn({}); }

  closest(selector) {
    const match = /^\.([\w-]+)$/.exec(selector);
    if (!match) throw new Error('the shim knows only class selectors: ' + selector);
    let node = this;
    while (node) {
      if (node.classList.contains(match[1])) return node;
      node = node.parentNode;
    }
    return null;
  }

  get text() {
    if (this.children.length) return this.children.map((c) => c.text).join('');
    return this.textContent;
  }

  all() {
    return this.children.flatMap((c) => [c, ...c.all()]);
  }

  query(selector) {
    const match = /^\.([\w-]+)$/.exec(selector);
    if (!match) throw new Error('the shim knows only class selectors: ' + selector);
    return this.all().find((n) => n.classList.contains(match[1])) || null;
  }

  queryAll(selector) {
    const match = /^\.([\w-]+)$/.exec(selector);
    if (!match) throw new Error('the shim knows only class selectors: ' + selector);
    return this.all().filter((n) => n.classList.contains(match[1]));
  }

  // The name the browser gives it.
  querySelector(selector) { return this.query(selector); }
  querySelectorAll(selector) { return this.queryAll(selector); }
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

// --- the page a component runs on -----------------------------------------

// The component, its file's address, and the tag it defines.
const COMPONENTS = {
  team: { file: 'team.js', tag: 'volkit-team', path: '/api/team/' },
  cases: { file: 'cases.js', tag: 'volkit-cases', path: '/api/cases/' },
  next: { file: 'next.js', tag: 'volkit-do-this-next', path: '/api/tasks/' },
  amplify: { file: 'amplify.js', tag: 'volkit-amplify', path: '/api/amplify/' },
  asks: { file: 'asks.js', tag: 'volkit-company-ask', path: '/api/asks/' },
  certificates: { file: 'certificates.js', tag: 'volkit-certificates', path: '/api/me/certificates/' },
  activity: { file: 'activity.js', tag: 'volkit-news', path: '/api/news/' },
};

function makePage(which, answers) {
  const spec = COMPONENTS[which];
  const document = {
    currentScript: { src: 'http://testserver/static/' + spec.file },
    head: { appendChild() {} },
    createElement: (tag) => new Node(tag),
    // The page's own events: a component says what it found, another listens.
    addEventListener() {},
    dispatchEvent() { return true; },
    querySelector: () => null,
  };
  // The page the elements are on: a component builds its placeholder in the
  // host's own document.
  Node.prototype.ownerDocument = document;
  const window = { embedKits: {} };
  class HTMLElement extends Node {
    constructor() { super('div'); this.listeners = {}; }
  }
  const defined = {};
  const customElements = {
    define(name, klass) { defined[name] = klass; },
    get(name) { return defined[name]; },
  };
  const context = vm.createContext({
    document, window, console, customElements, HTMLElement,
    URL, Promise, Error, Array, Object, Math, isFinite, String, Number, JSON,
    setTimeout, clearTimeout,
  });
  context.globalThis = context;
  // The real kit, with the answers the test gives. The placeholder a component
  // shows while it waits is the real one.
  realKit(context, answers);
  vm.runInContext(SOURCES[which], context, { filename: spec.file });
  return { context, document, window, defined, spec };
}

// Mount the element and let it finish its work.
//
// `skeleton` is the shape the card names: the dashboard file puts it on the
// element, and the card holds that shape while it waits.
async function mount(which, answers, { skeleton } = {}) {
  const page = makePage(which, answers);
  const Element = page.defined[page.spec.tag];
  const host = new Element();
  host.dataset.up = 'http://testserver';
  if (skeleton) host.dataset.skeleton = skeleton;
  // The card the element sits in: the section hides with it.
  const card = new Node('section');
  card.classList.add('card');
  card.appendChild(host);
  host.connectedCallback();
  const settle = async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
    await new Promise((resolve) => setTimeout(resolve, 0));
    await new Promise((resolve) => setTimeout(resolve, 0));
  };
  return { host, card, page, settle };
}

// --- the placeholders -----------------------------------------------------

test('the placeholder holds the shape of what is coming', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) });
  await settle();
  const placeholder = host.query('.vk-skeleton');
  assert.ok(placeholder, 'there is no placeholder on the page');
  assert.equal(host.queryAll('.vk-skeleton-row').length, 3, 'the placeholder has no rows');
  assert.ok(host.query('.vk-bar'), 'the placeholder has no bars');
});

test('the placeholder says nothing to a screen reader', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) });
  await settle();
  assert.equal(host.query('.vk-skeleton').getAttribute('aria-hidden'), 'true');
  assert.equal(host.query('.vk-bar').getAttribute('aria-hidden'), 'true');
});

test('the card says it is busy while it waits', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) });
  await settle();
  assert.equal(host.getAttribute('aria-busy'), 'true');
});

test('the placeholder goes when the answer comes', async () => {
  const { host, settle } = await mount('team', {
    '/api/team/': { team: { name: 'Sudan', slug: 'sudan', members: [] } },
  });
  await settle();
  assert.equal(host.query('.vk-skeleton'), null, 'the placeholder is still there');
  assert.equal(host.hasAttribute('aria-busy'), false, 'the card is still busy');
});

test('a card with nothing to show leaves no placeholder behind', async () => {
  const { host, card, settle } = await mount('cases', { '/api/cases/': { cases: [], total: 0 } });
  await settle();
  assert.equal(card.hidden, true, 'the card is still on the page');
  assert.equal(host.hidden, true, 'the element is still on the page');
  assert.equal(host.query('.vk-skeleton'), null, 'the placeholder is still there');
  assert.equal(host.hasAttribute('aria-busy'), false, 'the card is still busy');
});

test('a card that cannot be read leaves no placeholder behind', async () => {
  const { host, card, settle } = await mount('asks', { '/api/asks/': new Error('down') });
  await settle();
  assert.equal(card.hidden, true);
  assert.equal(host.query('.vk-skeleton'), null);
  assert.equal(host.hasAttribute('aria-busy'), false);
});

test('every component that waits shows a placeholder', async () => {
  for (const which of Object.keys(COMPONENTS)) {
    const { host, settle } = await mount(which, { [COMPONENTS[which].path]: new Promise(() => {}) });
    await settle();
    assert.ok(host.query('.vk-skeleton'), which + ' shows no placeholder');
    assert.equal(host.getAttribute('aria-busy'), 'true', which + ' does not say it is busy');
  }
});

// --- the shape the card names ---------------------------------------------
//
// A card's body arrives from a backend, and while it is on its way the card
// holds the shape of the rows that are coming. The dashboard file names the
// shape, so a card can be added, removed or moved without the shapes
// changing.

test('the card holds the shape the card names', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) },
    { skeleton: 'cases' });
  await settle();
  const rows = host.queryAll('.vk-skeleton-row');
  assert.equal(rows.length, 2, 'the named shape has not the rows it names');
  // The shape of a case: a name, a line under it. Two lines in a row.
  assert.equal(rows[0].queryAll('.vk-bars').length, 2, 'the row is not the shape of a case');
});

test('a card that names a shape the page does not know holds its own', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) },
    { skeleton: 'nothing-like-this' });
  await settle();
  const rows = host.queryAll('.vk-skeleton-row');
  assert.equal(rows.length, 3, 'the card does not hold the shape of its own rows');
});

test('a card that names no shape holds the shape of its own rows', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) });
  await settle();
  assert.equal(host.queryAll('.vk-skeleton-row').length, 3);
});

test('every shape the dashboard file names is one the kit knows', async () => {
  // The shape a card holds, and the component that holds it.
  const shapeOf = {
    tasks: 'next', certificates: 'certificates', cases: 'cases', team: 'team',
    posts: 'amplify', asks: 'asks', activity: 'activity',
  };
  for (const file of ['home.json', 'activity.json']) {
    const spec = JSON.parse(readFileSync(join(ROOT, 'dashboards', file), 'utf8'));
    for (const card of spec.cards) {
      if (!card.skeleton) continue;
      const which = shapeOf[card.skeleton];
      assert.ok(which, card.skeleton + ' is a shape no component holds');
      // The answer never comes: the card is still holding its shape.
      const { host, settle } = await mount(which,
        { [COMPONENTS[which].path]: new Promise(() => {}) }, { skeleton: card.skeleton });
      await settle();
      assert.ok(host.query('.vk-skeleton'), card.skeleton + ' holds no placeholder');
    }
  }
});

// --- the height the card holds ---------------------------------------------
//
// A card holds the height of the rows that are coming, so the page does not
// move when they arrive. The row says what kind of row it stands in for, and
// the stylesheet gives each kind its height.

test('the row says what kind of row it stands in for', async () => {
  const { host, settle } = await mount('team', { '/api/team/': new Promise(() => {}) },
    { skeleton: 'team' });
  await settle();
  const rows = host.queryAll('.vk-skeleton-row');
  assert.ok(rows.length, 'the card holds no rows');
  for (const row of rows) {
    assert.ok(row.classList.contains('vk-skeleton-kind-row'), 'the row names no kind');
  }
});

test('a bar that stands for a title is a title, and one for the text is text', async () => {
  const { host, settle } = await mount('next', { '/api/tasks/': new Promise(() => {}) },
    { skeleton: 'tasks' });
  await settle();
  const title = host.query('.vk-bar-title');
  assert.ok(title, 'the title has no bar of its own');
  const row = host.query('.vk-skeleton-kind-task');
  assert.ok(row, 'the task has no row of its own');
  // The bar that stands for the facts under the title is a line of text.
  const text = row.queryAll('.vk-bar').filter((b) => !b.classList.contains('vk-bar-title'));
  assert.ok(text.length, 'the row holds no bar of text');
  for (const bar of text) {
    assert.equal(bar.classList.contains('vk-bar-title'), false, 'a line of text is a title');
  }
});

// The theme says how tall each shape is, and the stylesheet gives the card
// that height. The shape holds rows, and each row has a height: the height of
// the shape is the rows, and the room between them.

test('the theme holds the height of every shape the kit knows', async () => {
  const theme = readFileSync(join(ROOT, 'dashboard/static/embed/theme.css'), 'utf8');
  const heights = {};
  for (const match of theme.matchAll(/--theme-height-skeleton-([a-z-]+):\s*([\d.]+)px/g)) {
    heights[match[1]] = parseFloat(match[2]);
  }
  const shapeOf = {
    tasks: 'next', certificates: 'certificates', cases: 'cases', team: 'team',
    posts: 'amplify', asks: 'asks', activity: 'activity',
  };
  for (const name of Object.keys(shapeOf)) {
    assert.ok(heights[name], 'the theme holds no height for the shape ' + name);
  }
});

test('the stylesheet gives every card the height of its own shape', async () => {
  const css = readFileSync(join(ROOT, 'dashboard/static/dashboard.css'), 'utf8');
  for (const name of ['tasks', 'cases', 'certificates', 'team', 'posts', 'asks', 'activity']) {
    assert.ok(css.includes(`.card[data-skeleton="${name}"]`),
      'the card that holds the shape ' + name + ' has no height');
  }
});

// --- the lists that open and close ----------------------------------------

test('the list is closed until it is opened', async () => {
  const many = { cases: [1, 2, 3, 4].map((n) => ({ id: n })), total: 4 };
  const { host, settle } = await mount('cases', { '/api/cases/': many });
  await settle();
  const rest = host.query('.vk-list-rest');
  assert.ok(rest, 'there is no group of the rows that are behind the button');
  assert.equal(rest.classList.contains('vk-list-open'), false, 'the list is open');
});

test('the list opens and closes', async () => {
  const many = { cases: [1, 2, 3, 4].map((n) => ({ id: n })), total: 4 };
  const { host, settle } = await mount('cases', { '/api/cases/': many });
  await settle();
  host.query('.cases-more').click();
  assert.equal(host.query('.vk-list-rest').classList.contains('vk-list-open'), true, 'the list did not open');
  host.query('.cases-more').click();
  assert.equal(host.query('.vk-list-rest').classList.contains('vk-list-open'), false, 'the list did not close');
});

test('the list is the same group of rows before and after it opens', async () => {
  // The group is not built again when the list opens: it opens where it
  // stands, so it can grow smoothly instead of snapping to a new height.
  const many = { cases: [1, 2, 3, 4].map((n) => ({ id: n })), total: 4 };
  const { host, settle } = await mount('cases', { '/api/cases/': many });
  await settle();
  const before = host.query('.vk-list-rest');
  host.query('.cases-more').click();
  assert.equal(host.query('.vk-list-rest'), before, 'the group of rows was built again');
  assert.equal(host.query('.cases-more').getAttribute('aria-expanded'), 'true',
    'the button does not say that the list is open');
  assert.equal(host.query('.cases-more').textContent, 'Show fewer',
    'the button does not say that the list is open');
});

test('the rows are in one group, so the list can grow', async () => {
  const many = { cases: [1, 2, 3, 4].map((n) => ({ id: n })), total: 4 };
  const { host, settle } = await mount('cases', { '/api/cases/': many });
  await settle();
  const rows = host.query('.vk-list-rows');
  assert.ok(rows, 'the rows are not in a group of their own');
  assert.equal(rows.children.length, 3, 'the group holds the wrong number of rows');
});

test('the rows that are on show stay on show', async () => {
  const many = { cases: [1, 2, 3, 4].map((n) => ({ id: n })), total: 4 };
  const { host, settle } = await mount('cases', { '/api/cases/': many });
  await settle();
  assert.equal(host.queryAll('.cases-row').length, 4, 'the cases are not on the page');
  assert.equal(host.query('.vk-list-rows').children.length, 3, 'the wrong number are on show');
});
