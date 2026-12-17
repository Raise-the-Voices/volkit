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

// The element that has the keyboard, as the page would say.
let focused = null;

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
    this.disabled = false;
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
  // A disabled button does not answer a press, as in a browser.
  click() {
    if (this.disabled) return;
    for (const fn of this.listeners.click || []) fn({});
  }
  focus() { focused = this; }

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
  assert.equal(host.query('.cases-why').textContent, 'Detained \u00b7 Port Sudan');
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
  assert.ok(!host.query('.cases-why').textContent.includes('\u00b7'), 'there is an empty place');
});

test('a part that is missing leaves no separator', async () => {
  const noStatus = aCase({ id: 1 });
  noStatus.status_label = '';
  noStatus.status = '';
  const emptyPlace = aCase({ id: 2 });
  emptyPlace.location = { country: '', display: '' };
  const none = aCase({ id: 3 });
  none.status_label = '';
  none.status = '';
  delete none.location;
  const { host } = await mount({ cases: { cases: [noStatus, emptyPlace, none], total: 3 }, guide: GUIDE });
  const why = host.queryAll('.cases-why').map((el) => el.textContent);
  assert.deepEqual(why, ['Port Sudan', 'Detained', '']);
});

test('the days and the action are the two parts of one footer', async () => {
  const { host } = await mount({ cases: { cases: [aCase()], total: 1 }, guide: GUIDE });
  const row = host.query('.cases-row');
  const names = row.children.map((c) => c.className.split(' ')[0]);
  assert.deepEqual(names, ['cases-dot', 'cases-name', 'cases-why', 'cases-foot']);
  const foot = host.query('.cases-foot');
  assert.deepEqual(foot.children.map((c) => c.className.split(' ')[0]), ['cases-stale', 'cases-actions']);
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

// --- the pager --------------------------------------------------------------

function nCases(n) {
  return { cases: Array.from({ length: n }, (_, i) => aCase({ id: i + 1, display_name: 'Case ' + (i + 1) })), total: n };
}

function range(host) { return host.query('.cases-range').textContent; }

function buttons(host) {
  const all = host.queryAll('.cases-page-btn');
  return { prev: all.find((b) => b.textContent === 'Previous'), next: all.find((b) => b.textContent === 'Next') };
}

test('the first page shows six cases and the range', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  assert.equal(host.queryAll('.cases-row').length, 6);
  assert.equal(range(host), '1\u20136 of 25');
  assert.equal(host.queryAll('.cases-name')[0].textContent, 'Case 1');
});

test('Next shows the following six', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  buttons(host).next.click();
  assert.equal(range(host), '7\u201312 of 25');
  const names = host.queryAll('.cases-name').map((n) => n.textContent);
  assert.equal(names.length, 6);
  assert.equal(names[0], 'Case 7');
  assert.equal(names[5], 'Case 12');
});

test('the last page shows what is left, and Next is disabled', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  const { next } = buttons(host);
  for (let i = 0; i < 4; i += 1) next.click();
  assert.equal(host.queryAll('.cases-row').length, 1);
  assert.equal(range(host), '25\u201325 of 25');
  assert.equal(next.disabled, true);
  next.click();
  assert.equal(range(host), '25\u201325 of 25', 'Next went past the last page');
});

test('Previous is disabled on the first page and goes back', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  const { prev, next } = buttons(host);
  assert.equal(prev.disabled, true);
  assert.equal(next.disabled, false);
  next.click();
  assert.equal(prev.disabled, false);
  prev.click();
  assert.equal(range(host), '1\u20136 of 25');
  assert.equal(prev.disabled, true);
});

test('with six cases or fewer there is no pager', async () => {
  for (const n of [1, 4, 6]) {
    const { host } = await mount({ cases: nCases(n), guide: GUIDE });
    assert.equal(host.queryAll('.cases-row').length, n);
    assert.equal(host.queryAll('.cases-page-btn').length, 0, 'a pager for ' + n);
    assert.equal(host.query('.cases-pager'), null);
    assert.equal(host.query('.cases-range'), null);
  }
});

test('with seven cases there is a pager, and the second page holds one', async () => {
  const { host } = await mount({ cases: nCases(7), guide: GUIDE });
  assert.ok(host.query('.cases-pager'), 'there is no pager');
  assert.equal(range(host), '1\u20136 of 7');
  buttons(host).next.click();
  assert.equal(host.queryAll('.cases-row').length, 1);
  assert.equal(range(host), '7\u20137 of 7');
});

test('only the rows of the page are in the DOM', async () => {
  const { host } = await mount({ cases: nCases(165), guide: GUIDE });
  assert.equal(host.queryAll('.cases-row').length, 6);
  const { next } = buttons(host);
  // 165 cases are 28 pages: 27 presses reach the last one.
  for (let i = 0; i < 27; i += 1) next.click();
  assert.equal(host.queryAll('.cases-row').length, 3);
  assert.equal(range(host), '163\u2013165 of 165');
  assert.equal(host.queryAll('.cases-name').length, 3);
});

test('the buttons are real buttons with their words, and come before the rows in the tab order', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  const all = host.all();
  const order = all.filter((n) => n.classList.contains('cases-name') || n.classList.contains('cases-act') || n.classList.contains('cases-page-btn'));
  const labels = order.map((n) => n.classList.contains('cases-page-btn') ? n.textContent : 'link');
  assert.deepEqual(labels.slice(0, 2), ['Previous', 'Next'], 'the buttons come after the links');
  host.queryAll('.cases-page-btn').forEach((b) => {
    assert.equal(b.tagName, 'BUTTON');
    assert.equal(b.type, 'button');
  });
});

test('the range is read out when it changes', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  assert.equal(host.query('.cases-range').getAttribute('aria-live'), 'polite');
});

test('the buttons point at the list they turn', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  const list = host.query('.cases-list');
  assert.ok(list.id, 'the list has no id to point at');
  host.queryAll('.cases-page-btn').forEach((b) => assert.equal(b.getAttribute('aria-controls'), list.id));
});

test('the page is kept on the element only, and starts again on a new one', async () => {
  const first = await mount({ cases: nCases(25), guide: GUIDE });
  buttons(first.host).next.click();
  assert.equal(range(first.host), '7\u201312 of 25');
  const again = await mount({ cases: nCases(25), guide: GUIDE });
  assert.equal(range(again.host), '1\u20136 of 25');
});

test('focus goes to the other button when the pressed one is disabled', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  const { prev, next } = buttons(host);
  focused = next;
  for (let i = 0; i < 3; i += 1) next.click();
  assert.equal(next.disabled, false);
  next.click();
  assert.equal(next.disabled, true);
  assert.equal(focused, prev, 'focus was lost with the button that became disabled');
  prev.click();
  assert.equal(focused, prev, 'focus moved though the button was still live');
  for (let i = 0; i < 3; i += 1) prev.click();
  assert.equal(prev.disabled, true);
  assert.equal(focused, next);
});

test('a turn never scrolls the page', async () => {
  const { host, card } = await mount({ cases: nCases(25), guide: GUIDE });
  let scrolled = 0;
  const heading = new Node('h2');
  heading.classList.add('cases-heading');
  heading.scrollIntoView = () => { scrolled += 1; };
  card.appendChild(heading);
  card.scrollIntoView = () => { scrolled += 1; };
  // Even with the top of the card above the window: the pager is over the list,
  // so the page that follows starts right under the pointer.
  card.getBoundingClientRect = () => ({ top: -300 });
  buttons(host).next.click();
  buttons(host).prev.click();
  assert.equal(scrolled, 0);
});

// --- the pager stays where the pointer is -------------------------------------
//
// What these hold, and what they do not: the browser's layout is not here, so a
// small model of it stands in. A row is as high as its name says, the list is as
// high as its rows or its min-height, whichever is more, and the pager's top is
// the sum of what is over it. That is the part of the layout the component
// decides: the order of the pager and the list, and the height the list keeps.
// Whether the grid then leaves the card alone was measured in a browser, with a
// real mouse, on the real dashboard (the pull request says how).

// The height a row has in the model, from the number in the case's name.
let scale = 1;
const rowHeight = (li) => scale * (60 + 40 * (Number(li.query('.cases-name').textContent.replace(/\D/g, '')) % 13));

function withLayout(width, fn) {
  const saved = Node.prototype.getBoundingClientRect;
  const state = { width };
  scale = 1;
  Object.defineProperty(state, 'scale', { set(v) { scale = v; } });
  Node.prototype.getBoundingClientRect = function () {
    // The list is as high as its rows; its box is that or its min-height.
    const rowsOf = (list) => list.children.reduce((sum, li) => sum + rowHeight(li), 0);
    if (this.classList.contains('cases-list')) return { top: 0, height: rowsOf(this), width: state.width };
    if (this.classList.contains('cases-body')) {
      const min = parseFloat(this.style.minHeight || '0') || 0;
      return { top: 0, height: Math.max(this.children.reduce((sum, list) => sum + rowsOf(list), 0), min), width: state.width };
    }
    return { top: 0, height: 0, width: state.width };
  };
  return Promise.resolve(fn(state)).finally(() => {
    if (saved) Node.prototype.getBoundingClientRect = saved;
    else delete Node.prototype.getBoundingClientRect;
  });
}

// What the card holds over the pager, and what it holds in the list.
const listHeight = (host) => host.query('.cases-body').getBoundingClientRect().height;
const aboveThePager = (host) => host.all().slice(0, host.all().indexOf(host.query('.cases-pager'))).filter((n) => n.parentNode === host);

test('the pager is over the list, so no row can move it', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  assert.equal(host.children[0].classList.contains('cases-pager'), true, 'the pager is not the first thing in the card');
  assert.equal(host.children[1].classList.contains('cases-body'), true);
  assert.equal(host.children[1].children[0].classList.contains('cases-list'), true);
  assert.equal(aboveThePager(host).length, 0, 'something stands over the pager');
});

test('the list is as high as its tallest page from the first paint, so no turn changes the card', () => withLayout(600, async () => {
  const { host } = await mount({ cases: nCases(165), guide: GUIDE });
  const { next, prev } = buttons(host);
  const first = listHeight(host);
  const seen = [first];
  for (let i = 0; i < 27; i += 1) { next.click(); seen.push(listHeight(host)); }
  for (let i = 0; i < 27; i += 1) { prev.click(); seen.push(listHeight(host)); }
  assert.deepEqual([...new Set(seen)], [first], 'a turn changed the height of the card');
  assert.ok(first > 0);
}));

test('the held height is the tallest page, not the first one', () => withLayout(600, async () => {
  const { host } = await mount({ cases: nCases(165), guide: GUIDE });
  // Page heights in the model, worked out by hand from the rows' own heights.
  const heights = [];
  const names = nCases(165).cases.map((c) => c.display_name);
  for (let p = 0; p < 28; p += 1) {
    heights.push(names.slice(p * 6, p * 6 + 6).reduce((sum, n) => sum + 60 + 40 * (Number(n.replace(/\D/g, '')) % 13), 0));
  }
  assert.ok(Math.max(...heights) > heights[0], 'the model has no page taller than the first');
  assert.equal(listHeight(host), Math.max(...heights));
}));

test('a card of another width measures its pages again', () => withLayout(600, async (state) => {
  const { host } = await mount({ cases: nCases(165), guide: GUIDE });
  const held = parseFloat(host.query('.cases-body').style.minHeight);
  assert.ok(held > 0);
  // The card's width changes, and the rows with it: the model's rows are shorter.
  state.width = 300;
  state.scale = 0.5;
  host.settle();
  const now = parseFloat(host.query('.cases-body').style.minHeight);
  assert.ok(now < held, 'the old width\'s height is still held');
  assert.equal(host.page, 0, 'measuring moved the page the person is on');
  assert.equal(range(host), '1\u20136 of 165', 'measuring changed what the pager says');
}));

test('a list that is shorter than the page the person was on shows the last page', async () => {
  const { host } = await mount({ cases: nCases(25), guide: GUIDE });
  for (let i = 0; i < 4; i += 1) buttons(host).next.click();
  assert.equal(range(host), '25\u201325 of 25');
  host.cases = host.cases.slice(0, 8);
  host.fill();
  assert.equal(range(host), '7\u20138 of 8');
  assert.equal(host.queryAll('.cases-row').length, 2);
});

test('there is no Read more on the cases card, and no markup is built from text', async () => {
  assert.ok(!SOURCE.includes('cases-more'), 'the old button is still in the file');
  assert.ok(!SOURCE.includes('Read more'), 'the old words are still in the file');
  assert.ok(!SOURCE.includes('innerHTML'), 'the file builds markup from text');
  assert.ok(!SOURCE.includes('insertAdjacentHTML'), 'the file builds markup from text');
  assert.match(SOURCE, /var PAGE = 6;/);
});

test('the row offers the one thing a volunteer can do', async () => {
  const { host } = await mount({ cases: { cases: [aCase()], total: 1 }, guide: GUIDE });
  const acts = host.queryAll('.cases-act').map((a) => a.textContent);
  assert.deepEqual(acts, ['Search for news']);
});

test('the search link is a page of the guide this app names', async () => {
  const { host } = await mount({
    cases: { cases: [aCase()], total: 1 },
    guide: { guide_url: 'https://help.raisethevoices.org/onboarding/' },
  });
  const news = host.queryAll('.cases-act').find((a) => a.textContent === 'Search for news');
  assert.equal(news.href, 'https://help.raisethevoices.org/onboarding/#/work/active-cases');
});

test('with no guide the cases still show, and the link to it is left out', async () => {
  const { host, card } = await mount({
    cases: { cases: [aCase()], total: 1 }, guide: new Error('no guide'),
  });
  assert.equal(card.hidden, false);
  assert.equal(host.queryAll('.cases-row').length, 1);
  assert.deepEqual(host.queryAll('.cases-act').map((a) => a.textContent), []);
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
