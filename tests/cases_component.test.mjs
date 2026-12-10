// The "Cases that need a voice" component, exercised as a person would use it.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/cases_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { realKit } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/cases.js'), 'utf8');

// --- a small DOM ----------------------------------------------------------
//
// What the component uses: an element that holds children, a class list, a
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
    this._text = '';
    this.href = '';
    this.type = '';
    this.listeners = {};
    // A style of its own: the page's own elements have one, and a component
    // that sets a width needs it.
    this.style = {};
  }

  // The text of the node, as a browser reads it: what is written on it, and
  // what is written under it.
  get textContent() {
    if (this.children.length) return this.children.map((c) => c.textContent).join('');
    return this._text;
  }
  set textContent(value) {
    this._text = String(value);
    this.children = [];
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

// --- the page the component runs on ---------------------------------------

function makePage({ cases, guide }) {
  const document = {
    currentScript: { src: 'http://testserver/static/cases.js' },
    head: { appendChild() {} },
    createElement: (tag) => new Node(tag),
  };
  const window = { embedKits: {} };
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
  });
  context.globalThis = context;
  // The real kit, with the answers the test gives. The placeholder the
  // component shows while it waits is the real one.
  realKit(context, { '/api/cases/': cases, '/api/me/onboarding/': guide });
  vm.runInContext(SOURCE, context, { filename: 'cases.js' });
  return { context, document, window, defined };
}

// Mount the element and let it finish its work.
async function mount({ cases, guide }) {
  const page = makePage({ cases, guide });
  const Element = page.defined['volkit-cases'];
  const host = new Element();
  host.dataset.up = 'http://testserver';
  // The card the element sits in: the section hides with it.
  const card = new Node('section');
  card.classList.add('card');
  card.appendChild(host);
  host.connectedCallback();
  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, card };
}

const GUIDE = { guide_url: 'https://help.raisethevoices.org/onboarding/' };

function aCase(over) {
  return Object.assign({
    id: 12,
    display_name: 'Khalid M.',
    status: 'detained',
    status_label: 'Detained',
    location: { country: 'Sudan', display: 'Port Sudan' },
    days_since_last_report: 94,
    href: 'https://cases.example/persons/12/',
  }, over);
}

// --- the tests ------------------------------------------------------------

test('the section shows the cases it is given', async () => {
  const { host } = await mount({ cases: { cases: [aCase()], total: 1 }, guide: GUIDE });
  const rows = host.queryAll('.cases-row');
  assert.equal(rows.length, 1);
  assert.equal(host.query('.cases-name').textContent, 'Khalid M.');
  assert.equal(host.query('.cases-why').textContent, 'Detained, Port Sudan');
  assert.equal(host.query('.cases-stale').textContent, '94 days since last report');
  assert.equal(host.query('.cases-name').href, 'https://cases.example/persons/12/');
});

test('the card hides when there is nothing to show', async () => {
  const { host, card } = await mount({ cases: { cases: [], total: 0 }, guide: GUIDE });
  assert.equal(card.hidden, true);
  assert.equal(host.hidden, true);
  assert.equal(host.queryAll('.cases-row').length, 0);
});

test('the card hides when the cases app cannot be read', async () => {
  const { host, card } = await mount({ cases: new Error('down'), guide: GUIDE });
  assert.equal(card.hidden, true);
  assert.equal(host.queryAll('.cases-row').length, 0);
});

test('a case that withholds its location shows no place', async () => {
  const one = aCase();
  delete one.location;
  const { host } = await mount({ cases: { cases: [one], total: 1 }, guide: GUIDE });
  assert.equal(host.query('.cases-why').textContent, 'Detained');
  assert.ok(!host.query('.cases-why').textContent.includes(','), 'there is an empty place');
});

test('a case with no days says so, and does not guess', async () => {
  const { host } = await mount({
    cases: { cases: [aCase({ days_since_last_report: null })], total: 1 }, guide: GUIDE,
  });
  assert.equal(host.query('.cases-stale').textContent, 'No report yet');
});

test('a case reported on today says so', async () => {
  const { host } = await mount({
    cases: { cases: [aCase({ days_since_last_report: 0 })], total: 1 }, guide: GUIDE,
  });
  assert.equal(host.query('.cases-stale').textContent, 'Reported today');
});

test('the list shows three to begin with, and the rest behind a button', async () => {
  const many = { cases: [1, 2, 3, 4, 5].map((n) => aCase({ id: n })), total: 5 };
  const { host } = await mount({ cases: many, guide: GUIDE });
  // The rows that are on show are in a group of their own; the rest are in a
  // group that is closed until the button opens it.
  assert.equal(host.query('.vk-list-rows').children.length, 3);
  const button = host.query('.cases-more');
  assert.ok(button, 'there is no button to open the list');
  assert.equal(button.textContent, 'Read more (2 more)');
  assert.equal(button.getAttribute('aria-expanded'), 'false');
  assert.equal(button.type, 'button');
});

test('with three or fewer there is no button to open the list', async () => {
  const { host } = await mount({
    cases: { cases: [1, 2, 3].map((n) => aCase({ id: n })), total: 3 }, guide: GUIDE,
  });
  assert.equal(host.queryAll('.cases-row').length, 3);
  assert.equal(host.query('.cases-more'), null);
});

test('the button opens the list and closes it again', async () => {
  const many = { cases: [1, 2, 3, 4, 5].map((n) => aCase({ id: n })), total: 5 };
  const { host } = await mount({ cases: many, guide: GUIDE });
  const button = host.query('.cases-more');
  const group = host.query('.vk-list-rest');
  button.click();
  assert.equal(group.query('.vk-list-rows').children.length, 2);
  assert.equal(group.classList.contains('vk-list-open'), true, 'the list did not open');
  assert.equal(host.query('.cases-more').textContent, 'Show fewer');
  assert.equal(host.query('.cases-more').getAttribute('aria-expanded'), 'true');
  host.query('.cases-more').click();
  assert.equal(group.classList.contains('vk-list-open'), false, 'the list did not close');
  assert.equal(host.query('.cases-more').textContent, 'Read more (2 more)');
  assert.equal(host.query('.cases-more').getAttribute('aria-expanded'), 'false');
});

test('the button points at the list it opens', async () => {
  const many = { cases: [1, 2, 3, 4].map((n) => aCase({ id: n })), total: 4 };
  const { host } = await mount({ cases: many, guide: GUIDE });
  const button = host.query('.cases-more');
  const list = host.query('.cases-list');
  assert.ok(list.id, 'the list has no id to point at');
  assert.equal(button.getAttribute('aria-controls'), list.id);
});

test('the row offers the three things a volunteer can do', async () => {
  const { host } = await mount({ cases: { cases: [aCase()], total: 1 }, guide: GUIDE });
  const acts = host.queryAll('.cases-act').map((a) => a.textContent);
  assert.deepEqual(acts, ['Search for news', 'Share case', 'Draft a question']);
});

test('the share link is the case\'s own page', async () => {
  const { host } = await mount({
    cases: { cases: [aCase({ href: 'https://cases.example/persons/7/' })], total: 1 }, guide: GUIDE,
  });
  const share = host.queryAll('.cases-act').find((a) => a.textContent === 'Share case');
  assert.equal(share.href, 'https://cases.example/persons/7/');
});

test('the share link is there when the cases app is not on https', async () => {
  // A cases app on plain http is a development address, not a broken one: the
  // link to the case's own page is still the link to it.
  const { host } = await mount({
    cases: { cases: [aCase({ href: 'http://cases.local/persons/7/' })], total: 1 }, guide: GUIDE,
  });
  const share = host.queryAll('.cases-act').find((a) => a.textContent === 'Share case');
  assert.ok(share, 'the share link was left out');
  assert.equal(share.href, 'http://cases.local/persons/7/');
});

test('a case with no page of its own gets no share link', async () => {
  const { host } = await mount({
    cases: { cases: [aCase({ href: '' })], total: 1 }, guide: GUIDE,
  });
  const share = host.queryAll('.cases-act').find((a) => a.textContent === 'Share case');
  assert.equal(share, undefined, 'a link with no address was made');
});

test('the two guide links are pages of the guide this app names', async () => {
  const { host } = await mount({
    cases: { cases: [aCase()], total: 1 },
    guide: { guide_url: 'https://help.raisethevoices.org/onboarding/' },
  });
  const news = host.queryAll('.cases-act').find((a) => a.textContent === 'Search for news');
  const question = host.queryAll('.cases-act').find((a) => a.textContent === 'Draft a question');
  assert.equal(news.href, 'https://help.raisethevoices.org/onboarding/#/work/active-cases');
  assert.equal(question.href, 'https://help.raisethevoices.org/onboarding/#/outreach/raise-a-case');
});

test('with no guide the cases still show, and the links to it are left out', async () => {
  const { host, card } = await mount({
    cases: { cases: [aCase()], total: 1 }, guide: new Error('no guide'),
  });
  assert.equal(card.hidden, false);
  assert.equal(host.queryAll('.cases-row').length, 1);
  assert.deepEqual(host.queryAll('.cases-act').map((a) => a.textContent), ['Share case']);
});

test('the text of a case is written as text, never as markup', async () => {
  const { host } = await mount({
    cases: {
      cases: [aCase({ display_name: '<img src=x onerror=alert(1)>' })],
      total: 1,
    },
    guide: GUIDE,
  });
  const name = host.query('.cases-name');
  assert.equal(name.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(name.children.length, 0, 'the name was built as markup');
});

test('a case that has gone a long time without a report says so in colour', async () => {
  const { host } = await mount({
    cases: {
      cases: [
        aCase({ id: 1, days_since_last_report: 5 }),
        aCase({ id: 2, days_since_last_report: 45 }),
        aCase({ id: 3, days_since_last_report: 120 }),
      ],
      total: 3,
    },
    guide: GUIDE,
  });
  const stale = host.queryAll('.cases-stale');
  assert.ok(!stale[0].classList.contains('cases-stale-warn'), 'a fresh case is marked stale');
  assert.ok(stale[1].classList.contains('cases-stale-warn'), 'a stale case is not marked');
  assert.ok(stale[2].classList.contains('cases-stale-urgent'), 'an urgent case is not marked');
});
