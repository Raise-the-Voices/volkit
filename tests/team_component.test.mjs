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
import { realKit, importing, withImport } from './kit_shim.mjs';
// The rules of the form, the real ones. The component fetches them the first
// time it needs them; here they are put where it keeps them.
import * as SCHEMA from '../dashboard/static/team/schema.mjs';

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
  'focus', 'replaceWith', 'scrollIntoView',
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
    // What the person typed in it: the page's own elements have a value.
    this.value = '';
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
    // A node that is put back on the page is on the page.
    child.inThePage = true;
    return child;
  }

  replaceChildren(...nodes) {
    // What was here leaves the page, and what comes takes its place. A node
    // that comes back is on the page again: the browser does not keep a
    // removed node out of the document.
    for (const node of this.children) node.inThePage = false;
    this.children = [];
    for (const node of nodes) this.appendChild(node);
  }

  // The element takes this one's place: it goes where this one was, and this
  // one leaves the page.
  replaceWith(other) {
    const parent = this.parentNode;
    if (!parent) return;
    const at = parent.children.indexOf(this);
    parent.children[at] = other;
    other.parentNode = parent;
    this.parentNode = null;
  }

  // The keyboard goes here: the person is writing in this one.
  focus() { this.focused = true; }

  // The page is moved so this element is in view. The browser does it when
  // the element is put where the person can see it; here it is only
  // remembered, so a test can say the form was brought into view.
  scrollIntoView() { this.scrolledIntoView = true; }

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

function makePage({ team, write }) {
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
  const kit = realKit(context, { '/api/team/': team });
  // What the component wrote, and what the server said about it. The write
  // is the component's own: the test reads it.
  const written = [];
  kit.post = (host, path, body) => {
    written.push({ path, body });
    const answer = write ? write(body) : null;
    // The real kit rejects on anything but a success, and carries the status
    // and what the server said.
    if (answer && answer.status && answer.status >= 400) {
      const failure = new Error('http ' + answer.status);
      failure.status = answer.status;
      failure.data = answer.error;
      return Promise.reject(failure);
    }
    if (answer && answer.error) {
      const failure = new Error('http ' + (answer.status || 400));
      failure.status = answer.status || 400;
      failure.data = answer.error;
      return Promise.reject(failure);
    }
    return Promise.resolve(answer);
  };
  vm.runInContext(withImport(SOURCE), context, { filename: 'team.js' });
  return { context, document, window, defined, written, kit };
}

// Mount the element and let it finish its work.
async function mount({ team, write }) {
  const page = makePage({ team, write });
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
  // The rules of the form, put where the component keeps them: it fetches
  // them the first time it needs them, and keeps them for after.
  host.schemaPromise = Promise.resolve(SCHEMA);
  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, card, slot, written: page.written, context: page.context };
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

function aTeam(members, canEdit) {
  return {
    can_edit: !!canEdit,
    team: {
      name: 'Sudan',
      slug: 'sudan',
      members: members || [aMember()],
    },
  };
}

// A call, as the backend sends it: the date it falls on, the time of it, and
// the day the card was read on.
function aTeamWithACall(call) {
  const team = aTeam();
  team.team.next_call = call || {
    date: '2026-12-17',
    time: '18:00',
    today: '2026-12-11',
  };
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

test('the card stays and says so when there is no team', async () => {
  const { host, card } = await mount({ team: { team: null } });
  assert.equal(card.hidden, false);
  assert.equal(host.hidden, false);
  assert.equal(host.querySelector('.vk-empty').textContent, 'No team to show yet.');
  assert.equal(host.querySelectorAll('.team-row').length, 0);
});

test('the card stays and says so when the task board cannot be read', async () => {
  const { host, card } = await mount({ team: new Error('down') });
  assert.equal(card.hidden, false);
  assert.equal(host.querySelector('.vk-empty').textContent, 'Your team could not be loaded.');
  assert.equal(host.querySelectorAll('.team-row').length, 0);
});

test('an unverified email is said, not shown as having no team', async () => {
  const { host } = await mount({ team: { team: null, unverified: true } });
  assert.match(host.querySelector('.vk-empty').textContent, /not verified yet/);
});

test('an editor with adding closed is told why there is no button', async () => {
  const { host } = await mount({ team: { team: null, can_edit: false, add_closed: true } });
  const notes = host.querySelectorAll('.team-note').map((n) => n.textContent);
  assert.deepEqual(notes, ['Adding members from this card is not set up on this site yet.']);
});

test('the person reading the card is marked "You"', async () => {
  const { host } = await mount({
    team: aTeam([aMember({ name: 'Golda', is_you: true })]),
  });
  assert.equal(host.querySelector('.team-badge-you').textContent, 'You');
});

test('nobody else is marked "You"', async () => {
  const { host } = await mount({
    team: aTeam([aMember({ name: 'Golda' }), aMember({ name: 'Muthoni' })]),
  });
  assert.equal(host.querySelector('.team-badge-you'), null);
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

test('the call the task board sent is shown under the list', async () => {
  const { host } = await mount({ team: aTeamWithACall() });
  const chip = host.querySelector('.team-call');
  assert.ok(chip, 'the call is not on the page');
  assert.equal(host.querySelector('.team-call-words').textContent,
    'Team call Thursday 6pm UTC');
});

test('the call names the day it is on', async () => {
  const { host } = await mount({
    team: aTeamWithACall({ date: '2026-12-14', time: '09:30', today: '2026-12-11' }),
  });
  assert.equal(host.querySelector('.team-call-words').textContent,
    'Team call Monday 9:30am UTC');
});

test('a call today is said to be today', async () => {
  // The date is the day the card was read on.
  const { host } = await mount({
    team: aTeamWithACall({ date: '2026-12-11', time: '18:00', today: '2026-12-11' }),
  });
  assert.equal(host.querySelector('.team-call-words').textContent,
    'Team call today 6pm UTC');
});

test('the call has a calendar beside it', async () => {
  const { host } = await mount({ team: aTeamWithACall() });
  const calendar = host.querySelector('.team-calendar');
  assert.ok(calendar, 'the calendar is not on the page');
  // The mark is decoration: the words carry the meaning on their own.
  assert.equal(calendar.getAttribute('aria-hidden'), 'true');
});

test('the call is at the bottom of the card, under the list', async () => {
  const { host } = await mount({ team: aTeamWithACall() });
  const onPage = host.all();
  const at = (name) => onPage.findIndex((n) => n.classList.contains(name));
  assert.ok(at('team-list') >= 0, 'the list is not on the page');
  assert.ok(at('team-call') >= 0, 'the call is not on the page');
  assert.ok(at('team-call') > at('team-list'), 'the call is not under the list');
});

test('a call with no date is no call', async () => {
  const { host } = await mount({
    team: aTeamWithACall({ time: '18:00', today: '2026-12-11' }),
  });
  assert.equal(host.querySelector('.team-call'), null);
});

test('a call with no time is no call', async () => {
  const { host } = await mount({
    team: aTeamWithACall({ date: '2026-12-17', today: '2026-12-11' }),
  });
  assert.equal(host.querySelector('.team-call'), null);
});

test('a call at midnight is said to be at midnight', async () => {
  const { host } = await mount({
    team: aTeamWithACall({ date: '2026-12-17', time: '00:00', today: '2026-12-11' }),
  });
  assert.equal(host.querySelector('.team-call-words').textContent,
    'Team call Thursday 12am UTC');
});

test('a call at noon is said to be at noon', async () => {
  const { host } = await mount({
    team: aTeamWithACall({ date: '2026-12-17', time: '12:00', today: '2026-12-11' }),
  });
  assert.equal(host.querySelector('.team-call-words').textContent,
    'Team call Thursday 12pm UTC');
});

test('the text of the call is written as text, never as markup', async () => {
  // The time is the one word of the call that comes from the board as a
  // string, and it is put on the page as text.
  const { host } = await mount({
    team: aTeamWithACall({ date: '2026-12-17', time: '18:00',
                           today: '2026-12-11' }),
  });
  const words = host.querySelector('.team-call-words');
  assert.equal(words.textContent, 'Team call Thursday 6pm UTC');
  assert.equal(words.children.length, 0, 'the call was built as markup');
});

test('the name of the team is written as text, never as markup', async () => {
  const team = aTeam();
  team.team.name = '<img src=x onerror=alert(1)>';
  const { host, slot } = await mount({ team });
  assert.equal(slot.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(slot.children.length, 0, 'the name of the team was built as markup');
});

// --- putting someone on the team -------------------------------------------

test('a volunteer is not offered the form', async () => {
  const { host } = await mount({ team: aTeam() });
  assert.equal(host.querySelector('.team-add'), null);
  assert.equal(host.querySelector('.team-editor'), null);
});

test('with the write closed the server says so and there is no button', async () => {
  // The server says can_edit false when the board, the secret or the
  // volunteer role is unset, even for an editor: the card follows the flag.
  const { host } = await mount({ team: aTeam([aMember()], false) });
  assert.equal(host.querySelector('.team-add'), null);
});

test('an editor is offered the button', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  const button = host.querySelector('.team-add');
  assert.ok(button, 'there is no button to add a member');
  assert.equal(button.type, 'button');
  assert.equal(button.textContent, 'Add a member');
});

test('the button is still on the page when the form opens', async () => {
  // The button the person pressed must not be taken out of the page while
  // their finger is still on it. A browser that sees the pressed control
  // disappear mid-press can drop the tap, so the form opens on some presses
  // and not on others: the button people miss.
  const { host } = await mount({ team: aTeam([], true) });
  const button = host.querySelector('.team-add');
  button.click();
  assert.ok(host.querySelector('.team-editor'), 'the form did not open');
  const still = host.querySelector('.team-add');
  assert.ok(still, 'the button was taken out of the page while it was pressed');
  assert.equal(raw(still), raw(button), 'the button was replaced by a new one');
  // It is out of the way, not gone: the person can see the form.
  assert.equal(still.hidden, true);
  // And it is still on the page: a node that is put back is on the page, and
  // a node that is not put back has left it.
  assert.equal(still.inThePage, true, 'the button left the page under the finger');
});

test('one press opens the form once', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  let opened = 0;
  const open = host.openEditor.bind(host);
  host.openEditor = function () { opened++; return open(); };
  host.querySelector('.team-add').click();
  assert.equal(opened, 1, 'one press opened the form more than once');
  assert.equal(host.querySelectorAll('.team-editor').length, 1);
});

test('the form is brought into view, and not before the press is over', async () => {
  // The page scrolls and the keyboard opens while the finger is down, and the
  // form the person has not read yet is under the keyboard. The form is
  // brought into view after the press is finished.
  const { host } = await mount({ team: aTeam([], true) });
  const button = host.querySelector('.team-add');
  button.click();
  const editor = host.querySelector('.team-editor');
  assert.equal(editor.scrolledIntoView, undefined, 'the page moved during the press');
  // The press is over; now the form is shown.
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(editor.scrolledIntoView, true, 'the form was not brought into view');
  assert.equal(host.fields.email.focused, true, 'the keyboard was not given to the field');
});

test('the button comes back when the form is cancelled', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  assert.equal(host.querySelector('.team-add').hidden, true);
  host.querySelector('.team-editor-row').children[1].click();
  const button = host.querySelector('.team-add');
  assert.ok(button, 'the button did not come back');
  assert.equal(button.hidden, false, 'the button came back out of sight');
  // And it opens the form again.
  button.click();
  assert.ok(host.querySelector('.team-editor'), 'the button did not work the second time');
});

test('the button opens the form, with the email and the name and no role', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  const editor = host.querySelector('.team-editor');
  assert.ok(editor, 'the form did not open');
  assert.equal(host.querySelectorAll('.team-editor-field').length, 2);
  // The address is needed; the name is not. The card adds volunteers only, so
  // there is no field for a role.
  assert.equal(host.fields.email.getAttribute('required'), '');
  assert.equal(host.fields.name.getAttribute('required'), null);
  assert.equal(host.fields.role, undefined);
  assert.deepEqual(Object.keys(host.fields).sort(), ['email', 'name']);
  assert.equal(host.querySelector('.team-editor-hint'), null);
});

test('the form is in the card, not over it', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  // The form is a part of the card: it stands under the list.
  const onPage = host.all();
  const at = (name) => onPage.findIndex((n) => n.classList.contains(name));
  assert.ok(at('team-list') >= 0, 'the list is not on the page');
  assert.ok(at('team-editor') >= 0, 'the form is not on the page');
  assert.ok(at('team-editor') > at('team-list'), 'the form is not under the list');
});

test('cancel closes the form and the button comes back', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  assert.ok(host.querySelector('.team-editor'));
  // The button that saves is the one in the form's own row.
  const row = host.querySelector('.team-editor-row');
  const cancel = row.children[1];
  assert.equal(cancel.textContent, 'Cancel');
  cancel.click();
  assert.equal(host.querySelector('.team-editor'), null);
  assert.ok(host.querySelector('.team-add'), 'the button did not come back');
});

test('a wrong address is refused before anything is sent', async () => {
  const { host, written } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'not-an-address';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(written.length, 0, 'the write went out anyway');
  const error = host.querySelector('.team-editor-error');
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, 'That is not an email address.');
});

test('the address is typed in an email field, the name in a text field', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  assert.equal(host.fields.email.type, 'email');
  assert.equal(host.fields.name.type, 'text');
});

test('a good address is written, with the name and no role', async () => {
  const { host, written } = await mount({
    team: aTeam([], true),
    write: () => ({ members: [aMember({ name: 'Muthoni' })], added: {} }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.fields.name.value = 'Muthoni';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(written.length, 1);
  assert.equal(written[0].path, '/api/members/');
  assert.equal(written[0].body.email, 'muthoni@example.org');
  assert.equal(written[0].body.name, 'Muthoni');
  assert.equal('role' in written[0].body, false, 'the card sent a role');
  assert.deepEqual(Object.keys(written[0].body).sort(), ['email', 'name']);
});

test('the person is on the list at once, from the answer', async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({
      members: [aMember({ name: 'Muthoni', role_name: 'UX' })],
      added: { name: 'Muthoni', role_name: 'UX' },
    }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(host.querySelectorAll('.team-row').length, 1);
  assert.equal(host.querySelector('.team-name').textContent, 'Muthoni');
  assert.equal(host.querySelector('.team-role').textContent, 'UX');
});

test('the card says who was added and as what', async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({
      members: [aMember({ name: 'Muthoni' })],
      added: { name: 'Muthoni', role_name: 'UX' },
      account: { ok: true, said: 'added' },
    }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const message = host.querySelector('.team-message');
  assert.ok(message, 'the card said nothing');
  assert.equal(message.textContent, 'Muthoni is on the team as UX and can sign in here.');
});

test('the card says when the person cannot sign in here yet', async () => {
  // The person is on the team, but the account was not made: that is said
  // plainly, because an add that did not finish is not a quiet success.
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({
      members: [aMember({ name: 'Muthoni' })],
      added: { name: 'Muthoni', role_name: 'UX' },
      account: { ok: false, said: 'two accounts have this email' },
    }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const message = host.querySelector('.team-message');
  assert.ok(message, 'the card said nothing');
  assert.equal(
    message.textContent,
    'Muthoni is on the team as UX, but they cannot sign in here yet: two accounts have this email.'
  );
});

test("the board's own message is shown when it refuses", async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({ status: 400, error: { error: 'There is no role called Nonsense.' } }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const error = host.querySelector('.team-editor-error');
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, 'There is no role called Nonsense.');
});

test('the message of a refused write is written as text', async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({ status: 400, error: { error: '<img src=x onerror=alert(1)>' } }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const error = host.querySelector('.team-editor-error');
  assert.equal(error.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(error.children.length, 0, 'the message was built as markup');
});

test('a person already on the team is said to be there already', async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({ status: 409, error: { error: 'That person is already on this team.' } }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const error = host.querySelector('.team-editor-error');
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, 'That person is already on this team.');
});

test('a board that cannot be reached says so, in the server\'s own words', async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({ status: 503, error: { error: 'Nobody may be added to the team yet.' } }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const error = host.querySelector('.team-editor-error');
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, 'Nobody may be added to the team yet.');
});

test('a write that fails without a message still says something', async () => {
  const { host } = await mount({
    team: aTeam([], true),
    write: () => ({ status: 500 }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const error = host.querySelector('.team-editor-error');
  assert.equal(error.hidden, false);
  assert.ok(error.textContent.length, 'the card said nothing');
});

// --- the way to the page where people are added ----------------------------

test('an editor is offered the link to Add people, beside the button', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  const link = host.querySelector('.team-people');
  assert.ok(link, 'there is no link to the page where people are added');
  assert.equal(link.tagName, 'A');
  assert.equal(link.textContent, 'Add people');
  // VolKit's own origin, the one the card reads its team from.
  assert.equal(link.href, 'http://testserver/people/');
  assert.equal(link.parentNode, host.querySelector('.team-add').parentNode);
});

test('a volunteer is not offered the link to Add people', async () => {
  const { host } = await mount({ team: aTeam() });
  assert.equal(host.querySelector('.team-people'), null);
});

test('with the write closed there is no link either', async () => {
  const { host } = await mount({ team: aTeam([aMember()], false) });
  assert.equal(host.querySelector('.team-people'), null);
});

test('an editor with no team still has the card, and the link', async () => {
  const { host } = await mount({ team: { can_edit: true, team: null } });
  assert.ok(host.querySelector('.team-people'));
});

test('the link is built, never written as markup', () => {
  const body = SOURCE.slice(SOURCE.indexOf('peopleLink()'));
  assert.ok(/createElement\('a'\)/.test(body));
  assert.ok(/link\.textContent = 'Add people'/.test(body));
  assert.ok(!/innerHTML/.test(SOURCE));
});

test('the link is put away while the form is open', async () => {
  const { host } = await mount({ team: aTeam([], true) });
  host.querySelector('.team-add').click();
  assert.equal(host.querySelector('.team-people').hidden, true);
});

test('a second press on "Add them" while the first is on its way writes nothing more', async () => {
  const { host, written } = await mount({
    team: aTeam([], true),
    write: () => ({ members: [], added: {} }),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'muthoni@example.org';
  const save = host.querySelector('.team-editor-row').children[0];
  save.click();
  save.click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(written.length, 1);
});

test('an add whose rules could not be fetched says so, and the next press adds', async () => {
  const { host, written, context } = await mount({
    team: aTeam(null, true),
    write: () => ({ added: { name: 'Sam', role_name: 'Volunteer' }, members: [aMember()] }),
  });
  host.schemaPromise = null;
  const asked = importing(context, SCHEMA);
  const settle = async () => { for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0)); };
  host.querySelector('.team-add').click();
  host.fields.email.value = 'sam@example.org';
  const save = host.querySelector('.team-editor-row').children[0];
  save.click();
  await settle();
  assert.equal(host.errorEl.textContent, 'They were not added. Try again in a moment.');
  assert.equal(host.errorEl.hidden, false);
  assert.equal(host.fields.email.value, 'sam@example.org');
  assert.equal(written.length, 0);
  save.click();
  await settle();
  assert.deepEqual(written.map((one) => one.path), ['/api/members/']);
  // A browser may remember that an address failed, so the retry asks under another.
  assert.deepEqual(asked, ['http://testserver/static/team/schema.mjs', 'http://testserver/static/team/schema.mjs?retry=1']);
});

test('an add by somebody who is signed out says that, and keeps the form', async () => {
  const signedOut = 'You are signed out.';
  const { host } = await mount({
    team: aTeam(null, true),
    write: () => Promise.reject(Object.assign(new Error('http 401'), { status: 401, signedOut })),
  });
  host.querySelector('.team-add').click();
  host.fields.email.value = 'sam@example.org';
  host.querySelector('.team-editor-row').children[0].click();
  for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(host.errorEl.textContent, signedOut);
  assert.equal(host.fields.email.value, 'sam@example.org');
});
