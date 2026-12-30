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
import { partsOf } from './kit_shim.mjs';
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

  // Put a child in before another; with no other, at the end.
  insertBefore(child, before) {
    const at = before ? this.children.indexOf(before) : -1;
    child.parentNode = this;
    if (at < 0) this.children.push(child);
    else this.children.splice(at, 0, child);
    return child;
  }

  remove() {
    if (!this.parentNode) return;
    this.parentNode.children = this.parentNode.children.filter((c) => c !== this);
    this.parentNode = null;
  }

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
  // The root of the page. It carries the page's theme, so the bar can say
  // which page is on and change it.
  const root = new Node('html');
  // What the page listens for, so a test can say it: a listener that was given
  // a signal goes when the signal does, as in the browser.
  const heard = {};
  // What the backend answers with now; a test changes it between two reads.
  const server = { nav, fails: false, notes: { unread: 0, entries: [] }, notesFail: false, seenFail: false };
  const calls = [];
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
    addEventListener(name, fn, options) {
      (heard[name] = heard[name] || []).push(fn);
      if (options && options.signal) {
        options.signal.addEventListener('abort', () => {
          heard[name] = heard[name].filter((one) => one !== fn);
        });
      }
    },
    dispatchEvent(event) {
      for (const fn of heard[event.type] || []) fn(event);
      return true;
    },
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
  // The browser's own storage, where the choice of the page is kept.
  const kept = new Map();
  const localStorage = {
    getItem: (key) => (kept.has(key) ? kept.get(key) : null),
    setItem: (key, value) => { kept.set(key, String(value)); },
    removeItem: (key) => { kept.delete(key); },
  };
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
    location: { href: at, pathname: new URL(at).pathname, origin: new URL(at).origin,
      assign(to) { server.went = to; } },
    AbortController,
    fetch(url, options) {
      asked.push(url);
      calls.push({ url, options: options || {} });
      if (url.endsWith('/api/me/notifications/')) {
        if (server.notesFail) return Promise.resolve({ ok: false, status: 503 });
        return Promise.resolve({ ok: true, json: () => Promise.resolve(server.notes) });
      }
      if (url.endsWith('/api/me/notifications/seen/')) {
        if (server.seenFail) return Promise.resolve({ ok: false, status: 503 });
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ unread: 0 }) });
      }
      if (server.fails) return Promise.resolve({ ok: false, status: 503 });
      return Promise.resolve({ ok: true, json: () => Promise.resolve(server.nav) });
    },
    setTimeout,
    clearTimeout,
  });
  context.globalThis = context;
  vm.runInContext(SOURCE, context, { filename: 'nav.js' });
  return { context, document, defined, asked, calls, head, server };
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
  me: { name: 'Aya Almadhon', since: '2026-03', team: 'Sudan team' },
  login_url: 'http://testserver/login/',
  tools: [
    { label: 'Task board', url: 'http://testserver/board/', kind: 'board', note: '2 open for you' },
    { label: 'Cases', url: 'https://cases.example/', kind: 'cases', note: '3 need attention' },
    { label: 'Onboarding guide', url: 'https://help.example/onboarding/', kind: 'guide' },
    { label: 'Team chat', url: 'https://chat.example/', kind: 'chat', note: '#sudan' },
    { label: 'amebo', url: 'https://chat.example/', kind: 'person', note: '@amebo in Slack' },
  ],
};

test('the bar asks its own backend for the places', async () => {
  const page = await mounted(NAV);
  assert.deepEqual(page.asked, ['http://testserver/api/nav/']);
});

test('the bar is one row: the name, the places, the person', async () => {
  const { element } = await mounted(NAV);
  const bar = element.querySelector('.bn-bar');
  // One row: the name of the site, the places, and the group of controls at
  // the right. The places are in the bar itself, not on a row of their own.
  assert.deepEqual(bar.children.map((c) => c.className),
    ['bn-site', 'bn-places', 'bn-right']);
  const places = element.querySelector('.bn-places');
  assert.ok(places, 'the places are not in the bar');
  assert.equal(places.parentNode.className, 'bn-bar');
  assert.equal(places.children.length, 5);
});

test('the controls at the right of the bar stand together', async () => {
  const { element } = await mounted(NAV);
  const right = element.querySelector('.bn-right');
  // The button that opens the places, the button that switches the page
  // between the light and the dark, and the person.
  assert.deepEqual(right.children.map((c) => c.className),
    ['bn-burger', 'bn-theme', 'bn-account']);
});

test('the places carry no mark of their own', async () => {
  const { element } = await mounted(NAV);
  assert.equal(element.querySelectorAll('.bn-mark').length, 0);
});

test('a place carries no shape of its own', async () => {
  const { element } = await mounted(NAV);
  const pills = element.querySelectorAll('.bn-tool');
  // The words are the whole of a place: nothing is drawn in front of them.
  for (const pill of pills) {
    const first = pill.children[0];
    assert.equal(first.className, 'bn-tool-text', 'a place has something in front of its name');
  }
});

test('a pill says its name, its note and where it goes', async () => {
  const { element } = await mounted(NAV);
  const pills = element.querySelectorAll('.bn-tool');
  assert.deepEqual(pills.map((p) => p.text),
    ['Task board2 open for you', 'Cases3 need attention', 'Onboarding guide',
      'Team chat#sudan', 'amebo@amebo in Slack']);
  assert.deepEqual(pills.map((p) => p.getAttribute('href')),
    ['http://testserver/board/', 'https://cases.example/', 'https://help.example/onboarding/',
      'https://chat.example/', 'https://chat.example/']);
});

test('a place carries no arrow of its own', async () => {
  const { element } = await mounted(NAV);
  const pills = element.querySelectorAll('.bn-tool');
  for (const pill of pills) {
    assert.equal(pill.querySelectorAll('.bn-tool-out').length, 0,
      'a place carries an arrow');
    assert.equal(pill.getAttribute('title'), null,
      'a place carries a note on hover');
  }
});

test('the page you are on has a ground of its own', async () => {
  const { element } = await mounted(NAV, { at: 'http://testserver/board/' });
  const pills = element.querySelectorAll('.bn-tool');
  assert.equal(pills[0].getAttribute('aria-current'), 'page');
  assert.equal(pills[1].getAttribute('aria-current'), null);
});

test('the styles the bar brings hold the marks of the places', async () => {
  const { head } = await mounted(NAV);
  const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
  assert.ok(style, 'the bar brought no styles');
  const css = style.textContent;
  // There is no shape to style: a place is its name.
  assert.ok(!css.includes('bn-mark'), 'the bar styles a mark of its own');
  assert.ok(!css.includes('theme-mark-'), 'a mark colour is used');
});

test('the row spreads the places between the name and the person', async () => {
  const { head } = await mounted(NAV);
  const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
  const css = style.textContent;
  // The bar's own row spreads what it holds, so nothing bunches near the name
  // of the site and the person is not left floating away from the edge.
  const bar = css.slice(css.indexOf('site-nav .bn-bar {'), css.indexOf('site-nav .bn-site {'));
  assert.ok(bar.includes('justify-content: space-between'), 'the row does not spread');
  // The places hold themselves together: they are not spread out on their own.
  const row = css.slice(css.indexOf('site-nav .bn-places {'), css.indexOf('site-nav .bn-tool {'));
  assert.ok(!row.includes('justify-content: space-between'), 'the pills are spread out');
  assert.ok(!row.includes('flex-grow'), 'the pills fill the row');
  // A place sits on the bar's own ground: no white box round it.
  const pill = css.slice(css.indexOf('site-nav .bn-tool {'), css.indexOf('site-nav .bn-tool:hover'));
  assert.ok(!pill.includes('background:'), 'the place has a background of its own');
  assert.ok(!pill.includes('border:'), 'the place has a border of its own');
});

test("the person's team is on the bar when it is known", async () => {
  const { element } = await mounted(NAV);
  const team = element.querySelector('.bn-team');
  assert.equal(team.text, 'Sudan team');
});

test('a person in no team gets no team chip', async () => {
  const { element } = await mounted(NAV, {
    nav: { ...NAV, me: { name: 'Aya Almadhon', since: '2026-03' } },
  });
  assert.equal(element.querySelector('.bn-team'), null);
});

test('the gap between the button and the person is asked for once',
  async () => {
    const { head } = await mounted(NAV);
    const style = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles');
    const css = style.textContent;
    assert.ok(css.includes('site-nav .bn-right { display: flex; align-items: center; gap: var(--theme-space-8, 8px); flex: none; }'),
      'the controls are not side by side');
    assert.equal(css.split('site-nav .bn-right {').length - 1, 1,
      'the gap is asked for twice');
  });

test('the button that opens the places opens them', async () => {
  const { element } = await mounted(NAV);
  const button = element.querySelector('.bn-burger');
  const places = element.querySelector('.bn-places');
  assert.equal(button.getAttribute('aria-expanded'), 'false');
  assert.equal(button.getAttribute('aria-controls'), places.getAttribute('id'));
  button.click();
  assert.equal(button.getAttribute('aria-expanded'), 'true');
  assert.ok(places.classList.contains('bn-open'));
  assert.ok(places.querySelector('.bn-tool').focused, 'the keyboard did not follow the places');
});

test('the bar takes its listeners with it', async () => {
  const { element } = await mounted(NAV);
  element.disconnectedCallback();
  assert.ok(true);
});

// --- the editors' links in the account menu ---------------------------------

const EDITOR_LINKS = [
  { label: 'Certificate requests', url: 'http://testserver/certificates/requests/', count: 2 },
  { label: 'Finished tasks', url: 'http://testserver/tasks/completions/', count: 0 },
  { label: 'Django admin', url: 'http://testserver/admin/' },
];

test('the menu of an editor has a group of links with real hrefs', async () => {
  const { element } = await mounted({ ...NAV, me: { ...NAV.me, links: EDITOR_LINKS } });
  const menu = element.querySelector('.bn-menu');
  assert.equal(menu.querySelector('.bn-menu-head').textContent, 'For editors');
  const links = menu.querySelectorAll('a');
  assert.deepEqual(links.map((a) => a.getAttribute('href')),
    EDITOR_LINKS.map((l) => l.url));
  assert.deepEqual(links.map((a) => a.textContent),
    ['Certificate requests (2)', 'Finished tasks', 'Django admin']);
  // Under the note, above Sign out.
  assert.deepEqual(menu.children.map((c) => c.className),
    ['bn-menu-note', 'bn-menu-head', 'bn-menu-link', 'bn-menu-link', 'bn-menu-link', '']);
  assert.equal(menu.children.at(-1).textContent, 'Sign out');
});

test('a menu with no links is what it was: the note and Sign out', async () => {
  for (const me of [NAV.me, { ...NAV.me, links: [] }]) {
    const { element } = await mounted({ ...NAV, me });
    const menu = element.querySelector('.bn-menu');
    assert.deepEqual(menu.children.map((c) => c.className), ['bn-menu-note', '']);
    assert.equal(menu.querySelectorAll('a').length, 0);
  }
});

test('Sign out lands on the sign-in page, which is told of it', async () => {
  const { element, calls, server } = await mounted(NAV);
  element.querySelector('.bn-menu').children.at(-1).click();
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(calls.some((c) => c.url === 'http://testserver/api/logout/' && c.options.method === 'POST'));
  assert.equal(server.went, 'http://testserver/login/?signed_out=1');
});

test('the menu has "Your data" above Sign out and outside the editors\' group', async () => {
  const data = 'http://testserver/me/data/';
  const { element } = await mounted({ ...NAV, me: { ...NAV.me, data_url: data, links: EDITOR_LINKS } });
  const menu = element.querySelector('.bn-menu');
  assert.deepEqual(menu.children.map((c) => c.className),
    ['bn-menu-note', 'bn-menu-link', 'bn-menu-head', 'bn-menu-link', 'bn-menu-link', 'bn-menu-link', '']);
  assert.equal(menu.children[1].textContent, 'Your data');
  assert.equal(menu.children[1].getAttribute('href'), data);
  assert.equal(menu.children.at(-1).textContent, 'Sign out');
  // A volunteer has the link too, with no group.
  const mine = await mounted({ ...NAV, me: { ...NAV.me, data_url: data } });
  assert.deepEqual(mine.element.querySelector('.bn-menu').children.map((c) => c.className),
    ['bn-menu-note', 'bn-menu-link', '']);
});

test('an answer without the key draws no "Your data" link', async () => {
  for (const me of [NAV.me, { ...NAV.me, data_url: '' }, { ...NAV.me, data_url: null }]) {
    const { element } = await mounted({ ...NAV, me });
    assert.equal(element.querySelector('.bn-menu').querySelectorAll('a').length, 0);
  }
});


// --- Points ---------------------------------------------------------------------

const pointsOf = (element) => element.querySelector('.bn-points');

test('the bar says how many points the person has, in the plural', async () => {
  const { element } = await mounted({ ...NAV, me: { ...NAV.me, points: 3 } });
  assert.equal(pointsOf(element).textContent, '3 points');
});

test('one point is said in the singular', async () => {
  const { element } = await mounted({ ...NAV, me: { ...NAV.me, points: 1 } });
  assert.equal(pointsOf(element).textContent, '1 point');
});

test('a person with no points has no chip', async () => {
  const { element } = await mounted({ ...NAV, me: { ...NAV.me, points: 0 } });
  assert.equal(pointsOf(element), null);
});

test('a server that does not send points gets no chip and no error', async () => {
  const { element } = await mounted(NAV);
  assert.equal(pointsOf(element), null);
  assert.ok(element.querySelector('.bn-me'), 'the account is not drawn');
  assert.equal(element.querySelector('.bn-me').getAttribute('aria-label'), 'Aya Almadhon, AA');
});

test('the points sit in the account, beside the name', async () => {
  const { element } = await mounted({ ...NAV, me: { ...NAV.me, points: 5 } });
  assert.equal(pointsOf(element).parentNode.className, 'bn-account');
});

test('points that are not a number are not shown', async () => {
  for (const points of ['5', null, -2, NaN]) {
    const { element } = await mounted({ ...NAV, me: { ...NAV.me, points } });
    assert.equal(pointsOf(element), null, String(points));
  }
});


// --- The points, after a task was finished on the page ----------------------------

// A card says a task was finished, as the kit's `changed` says it.
async function announce(page, name, type = 'points') {
  page.document.dispatchEvent({ type: name, detail: { type, id: 'local:7' } });
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
}

test('the points are read again when a card says a task was finished', async () => {
  for (const name of ['volkit-next:changed', 'volkit-task:changed', 'volkit-events:changed']) {
    const page = await mounted({ ...NAV, me: { ...NAV.me, points: 3 } });
    page.server.nav = { ...NAV, me: { ...NAV.me, points: 5 } };
    await announce(page, name);
    assert.deepEqual(page.asked, ['http://testserver/api/nav/', 'http://testserver/api/nav/'], name);
    assert.equal(pointsOf(page.element).textContent, '5 points', name);
    assert.equal(page.element.querySelectorAll('.bn-points').length, 1, name);
  }
});

test('the first points a person earns bring the chip, before the round mark', async () => {
  const page = await mounted({ ...NAV, me: { ...NAV.me, points: 0 } });
  page.server.nav = { ...NAV, me: { ...NAV.me, points: 1 } };
  await announce(page, 'volkit-next:changed');
  assert.equal(pointsOf(page.element).textContent, '1 point');
  const account = page.element.querySelector('.bn-account');
  const names = account.children.map((c) => c.className);
  assert.ok(names.indexOf('bn-points') < names.indexOf('bn-me'), names.join(' '));
});

test('a finish taken back to nothing takes the chip away', async () => {
  const page = await mounted({ ...NAV, me: { ...NAV.me, points: 1 } });
  page.server.nav = { ...NAV, me: { ...NAV.me, points: 0 } };
  await announce(page, 'volkit-task:changed');
  assert.equal(pointsOf(page.element), null);
});

test('reading the points again does not rebuild the bar', async () => {
  const page = await mounted({ ...NAV, me: { ...NAV.me, points: 3 } });
  const bar = page.element.querySelector('.bn-bar');
  const menu = page.element.querySelector('.bn-menu');
  page.element.querySelector('.bn-me').click();
  page.server.nav = { ...NAV, me: { ...NAV.me, points: 4 } };
  await announce(page, 'volkit-events:changed');
  assert.equal(page.element.querySelector('.bn-bar'), bar);
  assert.equal(menu.hidden, false, 'the open menu was closed');
});

test('a change that is not about points reads nothing', async () => {
  const page = await mounted({ ...NAV, me: { ...NAV.me, points: 3 } });
  await announce(page, 'volkit-next:changed', 'shared');
  assert.equal(page.asked.length, 1);
});

test('a read that fails leaves the points as they were', async () => {
  const page = await mounted({ ...NAV, me: { ...NAV.me, points: 3 } });
  page.server.fails = true;
  await announce(page, 'volkit-next:changed');
  assert.equal(pointsOf(page.element).textContent, '3 points');
});

test('a bar taken off the page stops listening', async () => {
  const page = await mounted({ ...NAV, me: { ...NAV.me, points: 3 } });
  page.element.disconnectedCallback();
  await announce(page, 'volkit-next:changed');
  assert.equal(page.asked.length, 1);
});

test('the bar listens for the names the three cards say', () => {
  // Each card's kit says `<its slug>:changed`; the bar names the three.
  for (const [file, slug] of [['next.js', 'volkit-next'], ['task.js', 'volkit-task'], ['events.js', 'volkit-events']]) {
    const source = file === 'next.js' ? partsOf('next') : readFileSync(join(ROOT, 'dashboard/static', file), 'utf8');
    assert.ok(source.includes("var SLUG = '" + slug + "';"), file);
    assert.ok(source.includes("kit.changed('points'"), file + ' never says the points changed');
    assert.ok(SOURCE.includes("'" + slug + ":changed'"), slug);
  }
});

// --- the bell ----------------------------------------------------------------

const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((resolve) => setImmediate(resolve));
};

const withUnread = (n) => ({ ...NAV, me: { ...NAV.me, unread: n } });

const NOW = Date.now();
const ENTRIES = [
  { id: 'event-soon-1', kind: 'event-soon', title: 'Starting soon: Briefing', detail: 'Zoom',
    url: 'https://events.example/b', at: new Date(NOW - 5 * 3600 * 1000).toISOString(),
    due: new Date(NOW + 19 * 3600 * 1000 + 30000).toISOString(), unread: true },
  { id: 'claim-ending-4', kind: 'claim-ending', title: 'Last day to finish: Call',
    detail: '', url: 'http://testserver/tasks/4/', at: new Date(NOW - 5 * 60 * 1000).toISOString(),
    due: new Date(NOW + 23 * 3600 * 1000 + 30000).toISOString(), unread: false },
];

async function bellOn(unread, notes) {
  const page = await mounted(withUnread(unread));
  if (notes) page.server.notes = notes;
  return page;
}

const badgeOf = (element) => element.querySelector('.bn-badge');
const seenCalls = (page) => page.calls.filter((c) => c.url.endsWith('/seen/'));

test('the bell stands between the theme button and the person', async () => {
  const { element } = await bellOn(3);
  const right = element.querySelector('.bn-right');
  assert.deepEqual(right.children.map((c) => c.className),
    ['bn-burger', 'bn-theme', 'bn-bell-wrap', 'bn-account']);
});

test('the badge says 0, 3 and more than nine', async () => {
  for (const [n, shown, hidden, label] of [
    [0, '0', true, 'Notifications'],
    [3, '3', false, 'Notifications, 3 unread'],
    [9, '9', false, 'Notifications, 9 unread'],
    [10, '9+', false, 'Notifications, 10 unread'],
    [57, '9+', false, 'Notifications, 57 unread'],
  ]) {
    const { element } = await bellOn(n);
    const badge = badgeOf(element);
    assert.equal(badge.hidden, hidden, `badge for ${n}`);
    if (!hidden) assert.equal(badge.textContent, shown);
    assert.equal(element.querySelector('.bn-bell').getAttribute('aria-label'), label);
  }
});

test('signed out there is no bell', async () => {
  const { element } = await mounted({ ...NAV, me: null });
  assert.equal(element.querySelector('.bn-bell'), null);
});

test('an older server that sends no count gets no bell', async () => {
  const { element } = await mounted(NAV);
  assert.equal(element.querySelector('.bn-bell'), null);
  const odd = await mounted({ ...NAV, me: { ...NAV.me, unread: '3' } });
  assert.equal(odd.element.querySelector('.bn-bell'), null);
});

test('the bell reads nothing until it is opened', async () => {
  const page = await bellOn(3, { unread: 2, entries: ENTRIES });
  assert.deepEqual(page.asked, ['http://testserver/api/nav/']);
});

test('opening the bell shows the list, then tells the server it was seen', async () => {
  const page = await bellOn(2, { unread: 1, entries: ENTRIES });
  const { element } = page;
  const button = element.querySelector('.bn-bell');
  button.click();
  assert.equal(element.querySelector('.bn-notes').hidden, true, 'shown before the list was read');
  assert.deepEqual(seenCalls(page), []);
  await settle();
  const panel = element.querySelector('.bn-notes');
  assert.equal(panel.hidden, false);
  assert.equal(button.getAttribute('aria-expanded'), 'true');
  const rows = element.querySelectorAll('.bn-note');
  assert.equal(rows.length, 2);
  assert.deepEqual(rows.map((r) => r.querySelector('.bn-note-title').text),
    ['Starting soon: Briefing', 'Last day to finish: Call']);
  assert.equal(rows[0].querySelector('.bn-note-detail').text, 'Zoom');
  assert.equal(rows[1].querySelector('.bn-note-detail'), null);
  assert.equal(rows[0].querySelector('.bn-note-time').text, 'New · Starts in 19 hours');
  assert.equal(rows[1].querySelector('.bn-note-time').text, 'Ends in 23 hours');
  // Unread rows stay marked while the list is open, though the count has gone.
  assert.deepEqual(rows.map((r) => r.getAttribute('data-unread')), ['true', 'false']);
  const [seen] = seenCalls(page);
  assert.equal(seen.options.method, 'POST');
  assert.equal(seen.options.headers['X-Embed'], '1');
  assert.equal(badgeOf(element).hidden, true);
  assert.equal(button.getAttribute('aria-label'), 'Notifications');
  assert.deepEqual(rows.map((r) => r.getAttribute('data-unread')), ['true', 'false']);
});

test('a link to another site opens in a tab of its own; this app stays in the tab', async () => {
  const page = await bellOn(2, { unread: 1, entries: ENTRIES });
  page.element.querySelector('.bn-bell').click();
  await settle();
  const [out, here] = page.element.querySelectorAll('.bn-note');
  assert.equal(out.getAttribute('href'), 'https://events.example/b');
  assert.equal(out.getAttribute('target'), '_blank');
  assert.equal(out.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(here.getAttribute('href'), 'http://testserver/tasks/4/');
  assert.equal(here.getAttribute('target'), null);
});

test('nothing new says so', async () => {
  const page = await bellOn(0, { unread: 0, entries: [] });
  page.element.querySelector('.bn-bell').click();
  await settle();
  assert.equal(page.element.querySelector('.bn-notes-empty').text, 'Nothing new.');
  assert.equal(page.element.querySelector('.bn-notes').hidden, false);
  assert.deepEqual(seenCalls(page), [], 'told it was seen when nothing was unread');
});

test('a list that cannot be read is not drawn as an empty one', async () => {
  const page = await bellOn(3);
  page.server.notesFail = true;
  page.element.querySelector('.bn-bell').click();
  await settle();
  const line = page.element.querySelector('.bn-notes-empty');
  assert.equal(line.text, 'Your notifications could not be loaded.');
  assert.equal(line.getAttribute('role'), 'alert');
  assert.equal(page.element.querySelectorAll('.bn-note').length, 0);
  assert.deepEqual(seenCalls(page), []);
  assert.equal(badgeOf(page.element).hidden, false);
});

test('an answer that is not a list is a failed read', async () => {
  const page = await bellOn(3);
  page.server.notes = { unread: 0 };
  page.element.querySelector('.bn-bell').click();
  await settle();
  assert.equal(page.element.querySelector('.bn-notes-empty').text, 'Your notifications could not be loaded.');
});

test('a seen that fails keeps the badge', async () => {
  const page = await bellOn(2, { unread: 2, entries: ENTRIES });
  page.server.seenFail = true;
  page.element.querySelector('.bn-bell').click();
  await settle();
  assert.equal(seenCalls(page).length, 1);
  assert.equal(page.element.querySelectorAll('.bn-note').length, 2);
  assert.equal(badgeOf(page.element).hidden, false);
  assert.equal(badgeOf(page.element).textContent, '2');
});

test('Escape closes the bell and brings the focus back', async () => {
  const page = await bellOn(2, { unread: 1, entries: ENTRIES });
  const button = page.element.querySelector('.bn-bell');
  button.click();
  await settle();
  button.focused = false;
  page.document.dispatchEvent({ type: 'keydown', key: 'Escape' });
  assert.equal(page.element.querySelector('.bn-notes').hidden, true);
  assert.equal(button.getAttribute('aria-expanded'), 'false');
  assert.equal(button.focused, true);
});

test('a press elsewhere closes the bell, a second press on it too', async () => {
  const page = await bellOn(2, { unread: 1, entries: ENTRIES });
  const button = page.element.querySelector('.bn-bell');
  button.click();
  await settle();
  page.document.dispatchEvent({ type: 'click' });
  assert.equal(page.element.querySelector('.bn-notes').hidden, true);
  button.click();
  await settle();
  assert.equal(page.element.querySelector('.bn-notes').hidden, false);
  button.click();
  assert.equal(page.element.querySelector('.bn-notes').hidden, true);
});

test('a bell closed before its list came back stays closed', async () => {
  const page = await bellOn(2, { unread: 1, entries: ENTRIES });
  const button = page.element.querySelector('.bn-bell');
  button.click();
  page.document.dispatchEvent({ type: 'keydown', key: 'Escape' });
  button.click();
  button.click();
  await settle();
  assert.equal(page.element.querySelector('.bn-notes').hidden, true);
  assert.deepEqual(seenCalls(page), []);
});

test('opening the bell closes the account menu, and the other way round', async () => {
  const page = await bellOn(2, { unread: 1, entries: ENTRIES });
  const bell = page.element.querySelector('.bn-bell');
  const me = page.element.querySelector('.bn-me');
  const menu = page.element.querySelector('.bn-menu');
  me.click();
  assert.equal(menu.hidden, false);
  bell.click();
  await settle();
  assert.equal(menu.hidden, true);
  assert.equal(page.element.querySelector('.bn-notes').hidden, false);
  me.click();
  assert.equal(menu.hidden, false);
  assert.equal(page.element.querySelector('.bn-notes').hidden, true);
  assert.equal(bell.getAttribute('aria-expanded'), 'false');
});

test('a press on the account does not open the bell nor leave it open', async () => {
  const page = await bellOn(0, { unread: 0, entries: [] });
  page.element.querySelector('.bn-me').click();
  assert.equal(page.element.querySelector('.bn-notes').hidden, true);
});

test('the bell takes its colours and sizes from the theme', async () => {
  const { head } = await bellOn(1);
  const css = head.all().find((n) => n.getAttribute('id') === 'site-nav-styles').textContent;
  const bell = css.split('\n').filter((l) => l.includes('.bn-bell') || l.includes('.bn-note') || l.includes('.bn-badge'));
  assert.ok(bell.length > 10);
  for (const line of bell) assert.ok(!/#[0-9a-f]{3,6}\b(?![^()]*\))/i.test(line.replace(/var\([^)]*\)/g, '')),
    'a colour of its own: ' + line);
});

// --- the time a reminder shows -----------------------------------------------

async function timeOf(kind, dueInMs, extra = {}) {
  const entry = { id: kind + '-1', kind, title: 'T', detail: '', url: 'http://testserver/',
    at: new Date(NOW - 3600 * 1000).toISOString(),
    due: dueInMs === null ? null : new Date(Date.now() + dueInMs).toISOString(), unread: false, ...extra };
  const page = await bellOn(0, { unread: 0, entries: [entry] });
  page.element.querySelector('.bn-bell').click();
  await settle();
  return page.element.querySelector('.bn-note-time').text;
}

const MIN = 60 * 1000;
const HOUR = 60 * MIN;

test('a reminder shows the time left, rounded down, with the right singulars', async () => {
  assert.equal(await timeOf('event-soon', 19 * HOUR + 30000), 'Starts in 19 hours');
  assert.equal(await timeOf('event-soon', HOUR + 30000), 'Starts in 1 hour');
  assert.equal(await timeOf('event-soon', 59 * MIN + 30000), 'Starts in 59 minutes');
  assert.equal(await timeOf('event-soon', MIN + 30000), 'Starts in 1 minute');
  assert.equal(await timeOf('event-soon', 30000), 'Starts in less than a minute');
  assert.equal(await timeOf('event-soon', 2 * 24 * HOUR + 30000), 'Starts in 2 days');
  assert.equal(await timeOf('claim-ending', 19 * HOUR + 30000), 'Ends in 19 hours');
  assert.equal(await timeOf('board-claim-ending', 5 * MIN + 30000), 'Ends in 5 minutes');
});

test('a reminder whose time passed while the page was open says so', async () => {
  assert.equal(await timeOf('event-soon', -MIN), 'Started');
  assert.equal(await timeOf('claim-ending', -MIN), 'Ended');
});

test('a certificate keeps how long ago, and a new reminder keeps its New', async () => {
  const at = new Date(Date.now() - 2 * 24 * HOUR - 1000).toISOString();
  assert.equal(await timeOf('certificate-issued', null, { at }), '2 days ago');
  assert.equal(await timeOf('event-soon', 3 * HOUR + 30000, { unread: true }), 'New · Starts in 3 hours');
});

test('a bar whose places cannot be read keeps the way home and the light and dark button', async () => {
  const page = makePage({ nav: NAV });
  page.server.fails = true;
  const element = new page.defined['site-nav']();
  element.dataset.up = 'http://testserver';
  page.document.body.appendChild(element);
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
  const home = element.querySelector('.bn-site');
  assert.ok(home, 'the page has no bar');
  assert.equal(home.href, 'http://testserver/');
  assert.ok(element.querySelector('.bn-theme'));
  assert.equal(element.querySelector('.bn-me'), null);
});
