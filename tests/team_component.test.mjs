// The "Your team" component, exercised as a person would use it.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/team_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
import { realKit } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/team.js'), 'utf8');

// --- a small DOM ----------------------------------------------------------
//
// What the component uses: an element that holds children, a class list, a
// dataset, attributes, and a way to make an element of a tag name.
//
// The element answers only the names the DOM has. A method the browser does
// not offer is not here either, so a component that calls one fails here as it
// does in the browser — instead of passing here and failing there.

const DOM_METHODS = new Set([
  'setAttribute', 'getAttribute', 'hasAttribute', 'removeAttribute',
  'appendChild', 'replaceChildren', 'addEventListener', 'removeEventListener',
  'click', 'closest', 'querySelector', 'querySelectorAll',
  'contains', 'remove', 'insertBefore', 'setProperty',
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
    this.href = '';
    this.type = '';
    this.listeners = {};
    // A style of its own: the page's own elements have one, and a component
    // that sets a width needs it.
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

  addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); }
  click() { for (const fn of this.listeners.click || []) fn({}); }

  // The nearest element up the tree that carries the class.
  closest(selector) {
    const match = /^\.([\w-]+)$/.exec(selector);
    if (!match) throw new Error('the shim knows only class selectors: ' + selector);
    let node = this;
    while (node) {
      if (node.classList.contains(match[1])) return guard(node);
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

  // The names are the DOM's own: a component that calls a method the browser
  // does not have fails in the browser and not here, so the shim offers no
  // method the page does not.
  querySelector(selector) {
    const match = /^\.([\w-]+)$/.exec(selector);
    if (!match) throw new Error('the shim knows only class selectors: ' + selector);
    const found = this.all().find((n) => n.classList.contains(match[1]));
    return found ? guard(found) : null;
  }

  querySelectorAll(selector) {
    const match = /^\.([\w-]+)$/.exec(selector);
    if (!match) throw new Error('the shim knows only class selectors: ' + selector);
    return this.all().filter((n) => n.classList.contains(match[1])).map(guard);
  }
}

// The element answers the DOM's names and refuses the rest, so a component
// that calls a method the browser does not have fails here as well.
const guard = (node) => new Proxy(node, {
  get(target, prop, receiver) {
    if (prop in target) return Reflect.get(target, prop, receiver);
    if (typeof prop === 'string' && DOM_METHODS.has(prop)) {
      throw new Error('the page has no method "' + prop + '"');
    }
    return undefined;
  },
});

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

function makePage({ team }) {
  const document = {
    currentScript: { src: 'http://testserver/static/team.js' },
    head: { appendChild() {} },
    createElement: (tag) => guard(new Node(tag)),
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
  // The real kit, with the answer the test gives. The placeholder the
  // component shows while it waits is the real one.
  realKit(context, { '/api/team/': team });
  vm.runInContext(SOURCE, context, { filename: 'team.js' });
  return { context, document, window, defined };
}

// Mount the element and let it finish its work.
async function mount({ team }) {
  const page = makePage({ team });
  const Element = page.defined['volkit-team'];
  const host = new Element();
  host.dataset.up = 'http://testserver';
  // The card the element sits in: the section hides with it. It holds the
  // heading, which names the team.
  const card = new Node('section');
  card.classList.add('card');
  card.classList.add('team-section');
  const slot = new Node('span');
  slot.classList.add('team-sub');
  card.appendChild(slot);
  card.appendChild(host);
  host.connectedCallback();
  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, card, slot };
}

function aMember(over) {
  return Object.assign({
    name: 'Golda',
    role_name: 'Product Owner',
    initials: 'G',
    is_owner: false,
    is_you: false,
  }, over);
}

function aTeam(members) {
  return {
    team: {
      name: 'Sudan',
      slug: 'sudan',
      members: members || [aMember()],
    },
  };
}

function aTeamWithACall(label) {
  const team = aTeam();
  team.team.next_call = { label };
  return team;
}

// --- the tests ------------------------------------------------------------

test('the section shows the team it is given', async () => {
  const { host } = await mount({ team: aTeam() });
  const rows = host.querySelectorAll('.team-row');
  assert.equal(rows.length, 1);
  assert.equal(host.querySelector('.team-name').textContent, 'Golda');
  assert.equal(host.querySelector('.team-role').textContent, 'Product Owner');
  assert.equal(host.querySelector('.team-badge').textContent, 'G');
});

test('the heading names the team', async () => {
  const { slot } = await mount({ team: aTeam() });
  assert.equal(slot.textContent, 'Sudan');
});

test('the component calls only methods a browser has', async () => {
  // The shim offers the DOM's own names and no others, so a component that
  // calls a method the browser does not have fails here too, and not only in
  // the browser. A missing method is a TypeError, and the component catches
  // it and hides the card, which looks like there was nothing to show.
  const { host } = await mount({ team: aTeam() });
  assert.ok(host.querySelectorAll('.team-row').length > 0,
    'the card stayed empty, so the component called something the page does not have');
});

test('the card hides when there is no team', async () => {
  const { host, card } = await mount({ team: { team: null } });
  assert.equal(card.hidden, true);
  assert.equal(host.hidden, true);
  assert.equal(host.querySelectorAll('.team-row').length, 0);
});

test('the card hides when the task board cannot be read', async () => {
  const { host, card } = await mount({ team: new Error('down') });
  assert.equal(card.hidden, true);
  assert.equal(host.querySelectorAll('.team-row').length, 0);
});

test('the person reading the card is marked "You"', async () => {
  const { host } = await mount({
    team: aTeam([aMember({ name: 'Golda', is_you: true })]),
  });
  assert.equal(host.querySelector('.team-you').textContent, 'You');
});

test('nobody else is marked "You"', async () => {
  const { host } = await mount({
    team: aTeam([aMember({ name: 'Golda' }), aMember({ name: 'Muthoni' })]),
  });
  assert.equal(host.querySelector('.team-you'), null);
});

test('the list shows four to begin with, and the rest behind a button', async () => {
  const many = aTeam([1, 2, 3, 4, 5].map((n) => aMember({ name: 'Person ' + n })));
  const { host } = await mount({ team: many });
  // The rows that are on show are in a group of their own; the rest are in a
  // group that is closed until the button opens it.
  assert.equal(host.querySelector('.vk-list-rows').children.length, 4);
  const button = host.querySelector('.team-more');
  assert.ok(button, 'there is no button to open the list');
  assert.equal(button.textContent, 'See the rest of the people (1 more)');
  assert.equal(button.getAttribute('aria-expanded'), 'false');
  assert.equal(button.type, 'button');
});

test('with four or fewer there is no button to open the list', async () => {
  const { host } = await mount({
    team: aTeam([1, 2, 3, 4].map((n) => aMember({ name: 'Person ' + n }))),
  });
  assert.equal(host.querySelectorAll('.team-row').length, 4);
  assert.equal(host.querySelector('.team-more'), null);
});

test('the button opens the list and closes it again', async () => {
  const many = aTeam([1, 2, 3, 4, 5].map((n) => aMember({ name: 'Person ' + n })));
  const { host } = await mount({ team: many });
  const group = host.querySelector('.vk-list-rest');
  host.querySelector('.team-more').click();
  assert.equal(group.querySelector('.vk-list-rows').children.length, 1);
  assert.equal(group.classList.contains('vk-list-open'), true, 'the list did not open');
  assert.equal(host.querySelector('.team-more').textContent, 'Show fewer');
  assert.equal(host.querySelector('.team-more').getAttribute('aria-expanded'), 'true');
  host.querySelector('.team-more').click();
  assert.equal(group.classList.contains('vk-list-open'), false, 'the list did not close');
  assert.equal(host.querySelector('.team-more').textContent, 'See the rest of the people (1 more)');
  assert.equal(host.querySelector('.team-more').getAttribute('aria-expanded'), 'false');
});

test('the button points at the list it opens', async () => {
  const many = aTeam([1, 2, 3, 4, 5].map((n) => aMember({ name: 'Person ' + n })));
  const { host } = await mount({ team: many });
  const button = host.querySelector('.team-more');
  const list = host.querySelector('.team-list');
  assert.ok(list.id, 'the list has no id to point at');
  assert.equal(button.getAttribute('aria-controls'), list.id);
});

test('a member with no role shows no role', async () => {
  const { host } = await mount({ team: aTeam([aMember({ role_name: '' })]) });
  assert.equal(host.querySelector('.team-role').textContent, '');
});

test('the text of a member is written as text, never as markup', async () => {
  const { host } = await mount({
    team: aTeam([aMember({ name: '<img src=x onerror=alert(1)>' })]),
  });
  const name = host.querySelector('.team-name');
  assert.equal(name.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(name.children.length, 0, 'the name was built as markup');
});

test('the card shows no call time, because there is none to show', async () => {
  const { host } = await mount({ team: aTeam() });
  assert.equal(host.querySelector('.team-call'), null);
});

test('the call the task board sent is shown as a chip', async () => {
  const { host } = await mount({ team: aTeamWithACall('Thursday, 14:00') });
  const chip = host.querySelector('.team-call');
  assert.ok(chip, 'the call is not on the page');
  assert.equal(chip.textContent, 'Thursday, 14:00');
});

test('the text of the call is written as text, never as markup', async () => {
  const { host } = await mount({
    team: aTeamWithACall('<img src=x onerror=alert(1)>'),
  });
  const chip = host.querySelector('.team-call');
  assert.equal(chip.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(chip.children.length, 0, 'the call was built as markup');
});
