// The "Ask a company to help" component, exercised as a person would use it.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/asks_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { realKit, importing, withImport } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/asks.js'), 'utf8');

// --- a small DOM ----------------------------------------------------------
//
// What the component uses: an element that holds children, a class list, a
// dataset, attributes, and a way to make an element of a tag name.
//
// The element answers the DOM's names and refuses the rest, so a component
// that calls a method the browser does not have fails here as well.

const DOM_METHODS = new Set([
  'setAttribute', 'getAttribute', 'hasAttribute', 'removeAttribute',
  'appendChild', 'replaceChildren', 'addEventListener', 'removeEventListener',
  'click', 'closest', 'querySelector', 'querySelectorAll',
  'contains', 'remove', 'replaceWith', 'focus', 'insertBefore', 'setProperty',
]);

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
    const mine = raw(this);
    this.parentNode.children = this.parentNode.children.filter((c) => c !== mine && raw(c) !== mine);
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

  // The nearest element up the tree that carries the class.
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

  // Every element under this one, in the order they are on the page.
  all() {
    return this.children.flatMap((c) => [c, ...c.all()]);
  }

  // The names the browser has, which the component uses. The browser has no
  // `query`: a component that calls one is broken in the page, so the shim
  // does not answer to it either.
  querySelector(selector) {
    const found = this.all().find((n) => matches(n, selector));
    return found ? guard(found) : null;
  }

  querySelectorAll(selector) {
    return this.all().filter((n) => matches(n, selector)).map(guard);
  }
}

// Does an element answer to the selector? The shim knows the two kinds the
// component uses: a class, and an attribute with a value.
function matches(node, selector) {
  let match = /^\.([\w-]+)$/.exec(selector);
  if (match) return node.classList.contains(match[1]);
  match = /^\[([\w-]+)="([^"]*)"\]$/.exec(selector);
  if (match) return node.getAttribute(match[1]) === match[2];
  throw new Error('the shim knows only class and attribute selectors: ' + selector);
}

// The element answers the DOM's names and refuses the rest, so a component
// that calls a method the browser does not have fails here as well.
const RAW = Symbol('raw');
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

// The node itself, without the guard: the tree holds these.
const raw = (node) => (node && node[RAW]) || node;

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

// --- the page the component runs on ---------------------------------------

function makePage({ asks, kit }) {
  const document = {
    currentScript: { src: 'http://testserver/static/asks.js' },
    head: { appendChild() {} },
    createElement: (tag) => guard(new Node(tag)),
  };
  // The page the elements are on: a component builds its placeholder in the
  // host's own document.
  Node.prototype.ownerDocument = document;
  const window = {
    embedKits: {
      'http://testserver/static/embed/kit.js': () => kit,
    },
    // Where the page is: a link back to this page carries it.
    location: { href: 'http://testserver/d/home/' },
  };
  // The element the component defines: it extends HTMLElement, and the page
  // keeps it so a test can put it on the page.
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
    // In the browser `location` is a global of its own.
    location: window.location,
  });
  context.globalThis = context;
  // The real kit, for the placeholder the component shows while it waits. The
  // page keeps the test's own kit, so the answers and the writes stay the
  // test's own.
  const real = realKit(context, { '/api/asks/': asks }, { register: false });
  kit.skeleton = real.skeleton;
  kit.skeletonRow = real.skeletonRow;
  kit.bar = real.bar;
  kit.shape = real.shape;
  kit.shapeOf = real.shapeOf;
  kit.busy = real.busy;
  vm.runInContext(withImport(SOURCE), context, { filename: 'asks.js' });
  return { context, document, window, defined };
}

// The rules of the form, as the browser would fetch them. The component keeps
// them in one place, so the shim puts them there: the file itself is checked
// against the model in tests/test_ask.py.
const SCHEMA = {
  LIMITS: { draftMax: 1200 },
  draftSchema: {
    safeParse(values) {
      const text = String(values.text || '').trim();
      if (!text) {
        return { success: false, error: { issues: [{ path: ['text'], message: 'Write your own words.' }] } };
      }
      if (text.length > 1200) {
        return { success: false, error: { issues: [{ path: ['text'], message: 'At most 1200 characters.' }] } };
      }
      return { success: true, data: { text } };
    },
  },
  fieldErrors(error) {
    const messages = {};
    (error.issues || []).forEach((issue) => {
      const field = issue.path.length ? String(issue.path[0]) : '';
      if (field && !(field in messages)) messages[field] = issue.message;
    });
    return messages;
  },
};

// The kit the component calls: it answers the list, and writes down the draft.
// It is the real kit, so the placeholder the component shows while it waits is
// the real one; only the answers and the writes are the test's own.
//
// `refuse` is what the server says to a write: an error with the status on it,
// the way the real kit refuses.
function makeKit(asks, { refuse } = {}) {
  const written = [];
  const kit = {
    written,
    getJSON(host, path) {
      if (path === '/api/asks/') {
        if (asks instanceof Error) return Promise.reject(asks);
        return Promise.resolve(asks);
      }
      throw new Error('the component asked for something else: ' + path);
    },
    request(host, method, path, body) {
      written.push({ method, path, body });
      if (refuse) {
        const error = new Error('refused');
        error.status = refuse;
        error.data = {};
        return Promise.reject(error);
      }
      return Promise.resolve({ status: 200, data: body });
    },
    empty(host, message) {
      const line = host.ownerDocument.createElement('p');
      line.className = 'vk-empty';
      line.textContent = message;
      host.replaceChildren(line);
      host.hidden = false;
    },
  };
  return kit;
}

// Mount the element and let it finish its work.
async function mount({ asks, refuse, delay }) {
  const kit = makeKit(asks, { refuse });
  const page = makePage({ asks, kit });
  const Element = page.defined['volkit-company-ask'];
  const host = new Element();
  host.dataset.up = 'http://testserver';
  // The card the element sits in: the section hides with it.
  const card = new Node('section');
  card.classList.add('card');
  card.classList.add('amplify-section');
  card.appendChild(host);
  host.connectedCallback();
  // The rules of the form, put where the component keeps them: it fetches
  // them the first time it needs them, and keeps them for after.
  host.schemaPromise = Promise.resolve(SCHEMA);
  // How long the message stays on the page. The tests that wait for it to go
  // ask for it to go at once.
  if (delay !== undefined) host.statusDelay = delay;
  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, card, kit, context: page.context };
}

function anAsk(over) {
  return Object.assign({
    id: 1,
    company: 'A company with business in the region',
    facts: ['Regional operations'],
    quote: 'We are asking, politely and publicly, for your help.',
    link: 'https://example.org/where',
    draft: '',
  }, over);
}

// The links on the card, in the order they are on the page.
function links(host) {
  return host.querySelectorAll('.ask-btn').filter((n) => n.href);
}

// --- the tests ------------------------------------------------------------

test('the card shows the ask it is given', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  assert.equal(host.querySelector('.ask-company').textContent, 'A company with business in the region');
  assert.equal(host.querySelector('.ask-fact').textContent, 'Regional operations');
  assert.equal(host.querySelector('.ask-quote').textContent,
    'We are asking, politely and publicly, for your help.');
});

test('the card stays and says so when there is no ask', async () => {
  const { host, card } = await mount({ asks: { asks: [] } });
  assert.equal(card.hidden, false);
  assert.equal(host.hidden, false);
  assert.equal(host.querySelector('.vk-empty').textContent, 'No companies to ask right now.');
  assert.equal(host.querySelectorAll('.ask-item').length, 0);
});

test('the card stays and says so when the asks cannot be read', async () => {
  const { host, card } = await mount({ asks: new Error('down') });
  assert.equal(card.hidden, false);
  assert.equal(host.querySelector('.vk-empty').textContent, 'The asks could not be loaded.');
  assert.equal(host.querySelectorAll('.ask-item').length, 0);
});

test('the three buttons are there', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  const names = host.querySelectorAll('.ask-btn').map((n) => n.textContent);
  assert.deepEqual(names, ['Post to Bluesky', 'Post to X', 'Copy text', 'Edit the draft']);
});

test('the bluesky link carries the quote', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  const [bluesky] = links(host);
  assert.ok(bluesky.href.startsWith('https://bsky.app/intent/compose?text='));
  assert.equal(decodeURIComponent(bluesky.href.split('?text=')[1]),
    'We are asking, politely and publicly, for your help.');
});

test('the way back to the suggested words is there only with words of your own', async () => {
  const none = await mount({ asks: { asks: [anAsk()] } });
  assert.equal(none.host.querySelectorAll('.ask-back').length, 0);
  const mine = await mount({ asks: { asks: [anAsk({ draft: 'Mine.' })] } });
  assert.equal(mine.host.querySelectorAll('.ask-back').length, 1);
});

test('a handle is mentioned under the words, once, and the card says so', async () => {
  const ask = anAsk({ x_handle: 'acme', bluesky_handle: '@acme.com', quote: 'Hello @acme.com' });
  const { host } = await mount({ asks: { asks: [ask] } });
  const [bluesky, x] = links(host);
  assert.equal(decodeURIComponent(bluesky.href.split('?text=')[1]), 'Hello @acme.com');
  assert.equal(decodeURIComponent(x.href.split('?text=')[1]), 'Hello @acme.com\n\n@acme');
  assert.match(host.querySelector('.ask-mentions').textContent, /@acme on X and @acme\.com on Bluesky/);
});

test('the x link carries the quote', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  const x = links(host)[1];
  assert.ok(x.href.startsWith('https://x.com/intent/post?text='));
  assert.equal(decodeURIComponent(x.href.split('?text=')[1]),
    'We are asking, politely and publicly, for your help.');
});

test('the links carry the volunteers own words when there are some', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk({ draft: 'My own words about this.' })] },
  });
  for (const link of links(host)) {
    assert.equal(decodeURIComponent(link.href.split('?text=')[1]),
      'My own words about this.');
  }
});

test('the link is escaped', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk({ quote: 'A & B, #1 ask' })] },
  });
  const [bluesky] = links(host);
  assert.ok(!bluesky.href.includes('#'), 'the # broke the link');
  assert.equal(decodeURIComponent(bluesky.href.split('?text=')[1]), 'A & B, #1 ask');
});

test('the quote is marked as a starting point', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  assert.equal(host.querySelector('.ask-note').textContent,
    'A starting point. Change it in your own words.');
});

test('a draft of their own says so', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk({ draft: 'My own words about this.' })] },
  });
  assert.equal(host.querySelector('.ask-note').textContent,
    'Your own words. Other volunteers and editors do not see them.');
});

test('the editor opens in the place of the quote', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  assert.equal(host.querySelector('.ask-quote'), null, 'the quote is still there');
  const editor = host.querySelector('.ask-editor');
  assert.ok(editor, 'there is no editor');
  assert.equal(editor.querySelector('.ask-editor-field').value,
    'We are asking, politely and publicly, for your help.');
});

test('the editor writes the words to the server', async () => {
  const { host, kit } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-editor-field').value = 'My own words about this.';
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/asks/1/draft/');
  assert.equal(kit.written[0].body.text, 'My own words about this.');
});

test('cancel leaves the quote as it was', async () => {
  const { host, kit } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-editor-field').value = 'Something else.';
  host.querySelector('.ask-quiet').click();
  assert.equal(host.querySelector('.ask-editor'), null, 'the editor is still there');
  assert.equal(kit.written.length, 0, 'something was written to the server');
});

test('the text of an ask is written as text, never as markup', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk({ company: '<img src=x onerror=alert(1)>' })] },
  });
  const company = host.querySelector('.ask-company');
  assert.equal(company.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(company.children.length, 0, 'the company was built as markup');
});

// --- the session ends -------------------------------------------------------

test('a session that has ended says so and keeps the words', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk()] },
    refuse: 401,
  });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-editor-field').value = 'My own words about this.';
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));

  const editor = host.querySelector('.ask-editor');
  assert.ok(editor, 'the editor went away');
  assert.equal(host.querySelector('.ask-editor-field').value, 'My own words about this.',
    'the words were lost');
  const session = host.querySelector('.ask-session');
  assert.equal(session.hidden, false, 'the session was not said');
  assert.equal(session.textContent, 'Your session has ended. Sign in to save your words.');
  assert.equal(host.querySelector('.ask-status').textContent, 'Your words were not saved.');
});

test('a session that has ended offers a way to sign in', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk()], login_url: 'http://testserver/auth/login/' },
    refuse: 401,
  });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));

  const signin = host.querySelector('.ask-signin');
  assert.equal(signin.hidden, false, 'there is no way to sign in');
  assert.equal(signin.href, 'http://testserver/auth/login/?next=' +
    encodeURIComponent('http://testserver/d/home/'));
  // The words are only in this tab, so the sign-in does not take its place.
  assert.equal(signin.target, '_blank');
  assert.equal(signin.rel, 'noopener noreferrer');
});

test('removing the words for one company does not throw away unsaved words for another', async () => {
  const { host, kit } = await mount({
    asks: { asks: [anAsk({ id: 1 }), anAsk({ id: 2, draft: 'What I wrote before.' })] },
  });
  host.querySelectorAll('.ask-edit')[0].click();
  const field = host.querySelector('.ask-editor-field');
  field.value = 'Not saved yet.';
  const back = host.querySelector('.ask-back');
  back.click();
  back.click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(kit.written, []);
  assert.equal(host.querySelector('.ask-editor-field').value, 'Not saved yet.');
  assert.equal(host.querySelector('.ask-status').textContent,
    'Save or cancel the draft you are writing first.');
  // Let go, the words are removed as they were asked to be.
  host.querySelector('.ask-quiet').click();
  back.click();
  back.click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(kit.written.map((w) => w.method + ' ' + w.path), ['DELETE /api/asks/2/draft/']);
});

test('the way to sign in is out of the way until it is needed', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  assert.equal(host.querySelector('.ask-signin').hidden, true, 'the sign in is showing');
  assert.equal(host.querySelector('.ask-session').hidden, true, 'the session line is showing');
});

// --- the message does not stay ----------------------------------------------

test('the message goes on its own', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] }, refuse: 500, delay: 20 });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.notEqual(host.querySelector('.ask-status').textContent, '', 'there is no message');

  await new Promise((resolve) => setTimeout(resolve, 40));
  assert.equal(host.querySelector('.ask-status').textContent, '', 'the message stayed');
});

test('the message goes when the person writes again', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] }, refuse: 500 });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.notEqual(host.querySelector('.ask-status').textContent, '', 'there is no message');

  host.querySelector('.ask-editor-field').listeners.input[0]();
  assert.equal(host.querySelector('.ask-status').textContent, '', 'the message stayed');
});

test('the message goes when the person cancels', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] }, refuse: 500 });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.notEqual(host.querySelector('.ask-status').textContent, '', 'there is no message');

  host.querySelector('.ask-quiet').click();
  assert.equal(host.querySelector('.ask-status').textContent, '', 'the message stayed');
});

test('the message after a save is that the words are saved', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-editor-field').value = 'My own words about this.';
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(host.querySelector('.ask-status').textContent, 'Your words are saved.');
});

test('the quote is back after a save', async () => {
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-editor-field').value = 'My own words about this.';
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));

  assert.equal(host.querySelector('.ask-editor'), null, 'the editor is still there');
  assert.ok(host.querySelector('.ask-quote'), 'the quote did not come back');
});

test('letting go of an editor that is already gone does nothing', async () => {
  // The card is read again after a save, which takes the editor out of the
  // page. Letting go of it then must not reach for a node that is not there.
  const { host } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-editor-field').value = 'My own words about this.';
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));

  assert.doesNotThrow(() => host.closeEditor(), 'the editor was reached for');
  assert.ok(host.querySelector('.ask-quote'), 'the quote did not come back');
});

// --- what the editor adds: where, why, when and the source -----------------

const EVERY = {
  region: 'Port Sudan',
  reason: 'It runs the port the aid goes through.',
  facts_checked_on: '2026-12-01',
  link: 'https://example.org/where',
};

const names = (li) => li.children.map((c) => c.className);

test('an ask with none of the new fields draws exactly what it drew before', async () => {
  const { host } = await mount({ asks: { asks: [anAsk({ link: '' })] } });
  const li = host.querySelector('.ask-item');
  assert.deepEqual(names(li),
    ['ask-company', 'ask-facts', 'ask-quote', 'ask-note', 'ask-actions']);
  for (const cls of ['.ask-region', '.ask-proof', '.ask-reason', '.ask-source']) {
    assert.equal(host.querySelector(cls), null, cls + ' was drawn for nothing');
  }
});

test('empty strings and a null date draw nothing and leave no gap', async () => {
  const ask = anAsk({ link: '', region: '', reason: '', facts_checked_on: null });
  const { host } = await mount({ asks: { asks: [ask] } });
  assert.deepEqual(names(host.querySelector('.ask-item')),
    ['ask-company', 'ask-facts', 'ask-quote', 'ask-note', 'ask-actions']);
});

test('every field is drawn once, with its own text, in the order a person reads', async () => {
  const { host } = await mount({ asks: { asks: [anAsk(EVERY)] } });
  const li = host.querySelector('.ask-item');
  assert.deepEqual(names(li), ['ask-company', 'ask-region', 'ask-facts', 'ask-proof',
    'ask-reason', 'ask-quote', 'ask-note', 'ask-actions']);
  assert.equal(host.querySelectorAll('.ask-region').length, 1);
  assert.equal(host.querySelector('.ask-region').textContent, 'Port Sudan');
  assert.equal(host.querySelector('.ask-reason').textContent, EVERY.reason);
  assert.match(host.querySelector('.ask-checked').textContent, /^Facts checked (1 Dec|Dec 1)$/);
});

test('the reason sits above the quote and is not in the quote', async () => {
  const { host } = await mount({ asks: { asks: [anAsk(EVERY)] } });
  const li = host.querySelector('.ask-item');
  const kids = names(li);
  assert.ok(kids.indexOf('ask-reason') < kids.indexOf('ask-quote'));
  assert.ok(!host.querySelector('.ask-quote').textContent.includes(EVERY.reason));
});

test('the date is read as the day it was written, and a year shows when it is not this year', async () => {
  const thisYear = new Date().getFullYear();
  const old = await mount({ asks: { asks: [anAsk({ facts_checked_on: '2020-03-05' })] } });
  assert.match(old.host.querySelector('.ask-checked').textContent, /5/);
  assert.match(old.host.querySelector('.ask-checked').textContent, /2020/);
  const now = await mount({ asks: { asks: [anAsk({ facts_checked_on: `${thisYear}-03-05` })] } });
  assert.ok(!now.host.querySelector('.ask-checked').textContent.includes(String(thisYear)));
});

test('a date that is not a date draws nothing', async () => {
  const { host } = await mount({ asks: { asks: [anAsk({ link: '', facts_checked_on: 'soon' })] } });
  assert.equal(host.querySelector('.ask-proof'), null);
});

test('Source is an https link in a new tab and says exactly Source', async () => {
  const { host } = await mount({ asks: { asks: [anAsk(EVERY)] } });
  const a = host.querySelector('.ask-source');
  assert.equal(a.tagName, 'A');
  assert.equal(a.textContent, 'Source');
  assert.equal(a.href, 'https://example.org/where');
  assert.equal(a.target, '_blank');
  assert.equal(a.rel, 'noopener noreferrer');
});

test('a link that is not https is not drawn', async () => {
  for (const link of ['http://example.org/x', 'javascript:alert(1)', '//example.org']) {
    const { host } = await mount({ asks: { asks: [anAsk({ link })] } });
    assert.equal(host.querySelector('.ask-source'), null, link);
    assert.equal(host.querySelector('.ask-proof'), null, link);
  }
});

test('only the source, or only the date, is drawn alone', async () => {
  const one = await mount({ asks: { asks: [anAsk({ link: 'https://example.org/x' })] } });
  assert.equal(one.host.querySelector('.ask-checked'), null);
  assert.ok(one.host.querySelector('.ask-source'));
  const two = await mount({ asks: { asks: [anAsk({ link: '', facts_checked_on: '2026-12-01' })] } });
  assert.equal(two.host.querySelector('.ask-source'), null);
  assert.ok(two.host.querySelector('.ask-checked'));
});

test('an ask with only a region draws the region and nothing else new', async () => {
  const { host } = await mount({ asks: { asks: [anAsk({ link: '', region: 'Port Sudan' })] } });
  assert.deepEqual(names(host.querySelector('.ask-item')),
    ['ask-company', 'ask-region', 'ask-facts', 'ask-quote', 'ask-note', 'ask-actions']);
});

test('the share links carry the words and nothing the editor added', async () => {
  for (const draft of ['', 'My own words.']) {
    const { host } = await mount({ asks: { asks: [anAsk({ ...EVERY, draft })] } });
    const sent = links(host).map((a) => decodeURIComponent(a.href.split('?text=')[1]));
    const words = draft || 'We are asking, politely and publicly, for your help.';
    assert.deepEqual(sent, [words, words]);
    for (const a of links(host)) {
      const whole = decodeURIComponent(a.href);
      for (const leak of [EVERY.reason, EVERY.region, 'example.org', 'Facts checked']) {
        assert.ok(!whole.includes(leak), 'a share link carries ' + leak);
      }
    }
  }
});

test('the editor of the draft still opens in the place of the quote', async () => {
  const { host } = await mount({ asks: { asks: [anAsk(EVERY)] } });
  host.querySelector('.ask-edit').click();
  assert.ok(host.querySelector('.ask-editor'));
  assert.equal(host.querySelector('.ask-quote'), null);
  assert.ok(host.querySelector('.ask-reason'), 'the reason stays while the person writes');
});

test('the component is built without innerHTML', () => {
  assert.ok(!/innerHTML|insertAdjacentHTML/.test(SOURCE));
});

test('the new fields are written as text, never as markup', async () => {
  const ask = anAsk({ region: '<b>x</b>', reason: '<img src=x onerror=1>', link: '' });
  const { host } = await mount({ asks: { asks: [ask] } });
  assert.equal(host.querySelector('.ask-region').textContent, '<b>x</b>');
  assert.equal(host.querySelector('.ask-reason').children.length, 0);
});

test('the editor opens in the place of the pressed ask, and only one is open', async () => {
  const { host } = await mount({
    asks: { asks: [anAsk(), anAsk({ id: 2, quote: 'The second quote.' })] },
  });
  const edits = () => host.querySelectorAll('.ask-edit');
  edits()[1].click();
  let items = host.querySelectorAll('.ask-item');
  assert.equal(items[0].querySelector('.ask-editor'), null);
  assert.equal(items[1].querySelector('.ask-editor-field').value, 'The second quote.');

  // Nothing written yet: the other ask's editor takes over, and the quote is back.
  edits()[0].click();
  items = host.querySelectorAll('.ask-item');
  assert.equal(host.querySelectorAll('.ask-editor').length, 1);
  assert.ok(items[0].querySelector('.ask-editor'));
  assert.equal(items[1].querySelector('.ask-quote').textContent, 'The second quote.');

  // Words not saved are kept, and no second editor opens.
  items[0].querySelector('.ask-editor-field').value = 'My own words.';
  edits()[1].click();
  assert.equal(host.querySelectorAll('.ask-editor').length, 1);
  assert.equal(host.querySelector('.ask-editor-field').value, 'My own words.');
});

test('a second press on Save while the first is on its way writes nothing more', async () => {
  const { host, kit } = await mount({ asks: { asks: [anAsk()] } });
  host.querySelector('.ask-edit').click();
  host.querySelector('.ask-save').click();
  host.querySelector('.ask-save').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(kit.written.length, 1);
});

test('a draft whose rules could not be fetched says so, and the next press saves', async () => {
  const { host, kit, context } = await mount({ asks: { asks: [anAsk()] } });
  host.schemaPromise = null;
  const asked = importing(context, SCHEMA);
  const settle = async () => { for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0)); };
  host.querySelector('.ask-edit').click();
  const field = host.querySelector('.ask-editor-field');
  field.value = 'My own words';
  host.querySelector('.ask-save').click();
  await settle();
  assert.equal(host.querySelector('.ask-status').textContent,
    'Your words were not saved. They are still in the box. Try again.');
  assert.equal(host.querySelector('.ask-editor-field').value, 'My own words');
  assert.equal(kit.written.length, 0);
  host.querySelector('.ask-save').click();
  await settle();
  assert.deepEqual(kit.written.map((one) => one.path), ['/api/asks/1/draft/']);
  // A browser may remember that an address failed, so the retry asks under another.
  assert.deepEqual(asked, ['http://testserver/static/ask/schema.mjs', 'http://testserver/static/ask/schema.mjs?retry=1']);
});
