// The guided tour, exercised as a person would use it.
// Run it with: node --test tests/tour_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage, element } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/tour.js'), 'utf8');
const HOME = JSON.parse(readFileSync(join(ROOT, 'dashboards/home.json'), 'utf8'));

const settle = async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); };

// A page with some cards on it. `gone` lists the cards that are hidden, and
// `bare` the ones whose component said it has nothing to show.
// `tools` are the names of the grid's controls on the page.
async function mount({ seen, cards, gone = [], bare = [], tools = ['All cards', 'One at a time'], storage }) {
  const posted = [];
  const kit = {
    getJSON: () => Promise.resolve({ seen }),
    post: (host, path) => { posted.push(path); return Promise.resolve({ seen: true }); },
  };
  const page = makePage({ source: SOURCE, name: 'tour', kit });
  // The tab's own storage, when the test gives one: a plain map behind the two calls.
  if (storage) {
    page.window.sessionStorage = {
      getItem: (key) => (storage.has(key) ? storage.get(key) : null),
      setItem: (key, value) => { storage.set(key, String(value)); },
    };
  }
  const nodes = {};
  for (const id of cards) {
    const n = element('section');
    n.hidden = gone.includes(id);
    n.scrollIntoView = () => {};
    nodes[id] = n;
    // The card's heading, and its component with something in it.
    n.appendChild(element('h2'));
    const part = n.appendChild(element('volkit-' + id));
    part.appendChild(element('ul'));
  }
  page.document.querySelector = (sel) => nodes[/"(.+)"/.exec(sel)[1]] || null;
  const controls = tools.map((name) => { const b = element('button'); b.textContent = name; return b; });
  page.document.querySelectorAll = (sel) => (sel === '.bg-tools button' ? controls : []);
  const body = element('body');
  page.document.body = body;
  page.document.removeEventListener = () => {};
  const host = new page.defined['volkit-tour']();
  host.dataset.up = 'http://testserver';
  host.connectedCallback();
  await settle();
  // The real kit draws the quiet line, so the tour is held to what it leaves.
  for (const id of bare) kit.empty(nodes[id].children[1], 'Nothing to show yet.');
  return { host, body, nodes, posted, page, controls };
}

const text = (n) => n.text;

test('the tour names only cards the dashboard file has', () => {
  const ids = new Set(HOME.cards.map((c) => c.id));
  const steps = [...SOURCE.matchAll(/card: '([\w-]+)'/g)].map((m) => m[1]);
  assert.ok(steps.length > 3);
  for (const id of steps) assert.ok(ids.has(id), `${id} is not a card of home.json`);
});

test('a person who has seen it gets the button and no tour', async () => {
  const { host, body } = await mount({ seen: true, cards: ['do-this-next'] });
  assert.equal(host.children.length, 1);
  assert.equal(text(host.children[0]), 'Take the tour');
  assert.equal(body.children.length, 0);
});

test('the button walks the visible cards and counts only them', async () => {
  const { host, body, nodes } = await mount({
    seen: true, cards: ['getting-started', 'do-this-next', 'cases'], gone: ['do-this-next'] });
  host.children[0].click();
  const panel = body.children[0];
  assert.match(text(panel), /Step 1 of 2/);
  assert.match(text(panel), /Start here/);
  assert.ok(nodes['getting-started'].classList.contains('tour-on'));
  // Next goes to the next card that is on the page, over the hidden one.
  panel.querySelector('.tour-next').click();
  const second = body.children[0];
  assert.match(text(second), /Step 2 of 2/);
  assert.match(text(second), /Cases that need a voice/);
  assert.ok(!nodes['getting-started'].classList.contains('tour-on'));
  assert.equal(text(second.querySelector('.tour-next')), 'Done');
});

test('finishing writes it down and leaves the page as it was', async () => {
  const { host, body, nodes, posted } = await mount({ seen: true, cards: ['getting-started'] });
  host.children[0].click();
  body.children[0].querySelector('.tour-next').click();
  await settle();
  assert.equal(body.children.length, 0);
  assert.ok(!nodes['getting-started'].classList.contains('tour-on'));
  assert.equal(posted.length, 1);
});

test('skipping counts as seen', async () => {
  const { host, body, posted } = await mount({ seen: true, cards: ['getting-started', 'cases'] });
  host.children[0].click();
  body.children[0].querySelector('.tour-skip').click();
  await settle();
  assert.equal(body.children.length, 0);
  assert.equal(posted.length, 1);
});

test('with no card on the page there is nothing to walk', async () => {
  const { host, body } = await mount({ seen: true, cards: [] });
  host.children[0].click();
  assert.equal(body.children.length, 0);
});

test('a first visit opens with a welcome, and "Not now" is not written down as seen', async () => {
  const storage = new Map();
  const { host, body, posted } = await mount({ seen: false, cards: ['getting-started'], storage });
  host.start(true);
  assert.match(text(body.children[0]), /Take a quick tour/);
  body.children[0].querySelector('.tour-skip').click();
  await settle();
  assert.equal(body.children.length, 0);
  // Nothing goes to the server: the person has not taken the tour.
  assert.equal(posted.length, 0);
  // It is put off for this visit, in the tab's own storage.
  assert.equal(storage.get('volkit-tour-later'), '1');
});

const opens = () => new Promise((r) => setTimeout(r, 1700));

test('a person who has not taken the tour gets the welcome on a new visit', async () => {
  const { body } = await mount({ seen: false, cards: ['getting-started'], storage: new Map() });
  await opens();
  assert.match(text(body.children[0]), /Take a quick tour/);
});

test('after "Not now" the welcome does not come back during the same visit', async () => {
  const storage = new Map([['volkit-tour-later', '1']]);
  const { host, body } = await mount({ seen: false, cards: ['getting-started'], storage });
  await opens();
  assert.equal(body.children.length, 0);
  // The button still opens the walk.
  host.children[0].click();
  assert.match(text(body.children[0]), /Step 1 of 1/);
});

test('with no storage to keep it in, "Not now" still closes the welcome and writes nothing', async () => {
  const { host, body, posted } = await mount({ seen: false, cards: ['getting-started'] });
  host.start(true);
  body.children[0].querySelector('.tour-skip').click();
  await settle();
  assert.equal(body.children.length, 0);
  assert.equal(posted.length, 0);
});

test('skipping the walk itself, after it has started, is written down as seen', async () => {
  const { host, body, posted } = await mount({ seen: false, cards: ['getting-started', 'cases'], storage: new Map() });
  host.start(true);
  body.children[0].querySelector('.tour-next').click();
  body.children[0].querySelector('.tour-skip').click();
  await settle();
  assert.equal(body.children.length, 0);
  assert.equal(posted.length, 1);
});

test('a step scrolls without motion when less of it is asked for', async () => {
  const { host, nodes, page } = await mount({ seen: true, cards: ['getting-started'] });
  const asked = [];
  nodes['getting-started'].scrollIntoView = (how) => asked.push(how.behavior);
  page.window.matchMedia = () => ({ matches: true });
  host.children[0].click();
  assert.deepEqual(asked, ['auto']);
});

test('the walk ends at the first task when that card is on the page', async () => {
  const { host, body, nodes, posted } = await mount({
    seen: true, cards: ['getting-started', 'do-this-next'] });
  const asked = [];
  nodes['do-this-next'].scrollIntoView = (how) => asked.push(how.behavior);
  host.children[0].click();
  body.children[0].querySelector('.tour-next').click();
  const last = body.children[0].querySelector('.tour-next');
  assert.equal(text(last), 'Take your first task');
  asked.length = 0;
  last.click();
  await settle();
  // It finishes as "Done" does: the panel goes, and it is written down once.
  assert.equal(body.children.length, 0);
  assert.deepEqual(posted, ['/api/me/tour/']);
  // And the person is at the card: in view, and holding the keyboard.
  const card = nodes['do-this-next'];
  assert.deepEqual(asked, ['smooth']);
  assert.equal(card.getAttribute('tabindex'), '-1');
  assert.equal(card.focused, true);
  assert.ok(!card.classList.contains('tour-on'));
});

test('the walk to the first task does not glide when less motion is asked for', async () => {
  const { host, body, nodes, page } = await mount({ seen: true, cards: ['do-this-next'] });
  const asked = [];
  page.window.matchMedia = () => ({ matches: true });
  host.children[0].click();
  nodes['do-this-next'].scrollIntoView = (how) => asked.push(how.behavior);
  body.children[0].querySelector('.tour-next').click();
  assert.deepEqual(asked, ['auto']);
});

test('without the task card the last step is "Done" and nothing takes the keyboard', async () => {
  const { host, body, nodes, posted } = await mount({
    seen: true, cards: ['getting-started', 'do-this-next', 'cases'], gone: ['do-this-next'] });
  host.children[0].click();
  body.children[0].querySelector('.tour-next').click();
  const last = body.children[0].querySelector('.tour-next');
  assert.equal(text(last), 'Done');
  last.click();
  await settle();
  assert.equal(posted.length, 1);
  for (const id of Object.keys(nodes)) assert.ok(!nodes[id].focused, id);
});

test('a card with nothing to show is left out of the walk and the count', async () => {
  const { host, body } = await mount({
    seen: true, cards: ['getting-started', 'team', 'cases', 'events'], bare: ['team', 'events'] });
  host.children[0].click();
  assert.match(text(body.children[0]), /Step 1 of 2/);
  body.children[0].querySelector('.tour-next').click();
  const second = body.children[0];
  assert.match(text(second), /Step 2 of 2/);
  assert.match(text(second), /Cases that need a voice/);
  assert.equal(text(second.querySelector('.tour-next')), 'Done');
});

test('a card that is still coming is kept in the walk', async () => {
  const { host, body, nodes } = await mount({
    seen: true, cards: ['team', 'cases'], bare: ['team', 'cases'] });
  // One is busy again, and the other holds its placeholder beside the line.
  nodes.team.children[1].setAttribute('aria-busy', 'true');
  nodes.cases.children[1].appendChild(element('div'));
  host.children[0].click();
  assert.match(text(body.children[0]), /Step 1 of 2/);
});

test('a card is bare only when every component on show in it is', async () => {
  const { host, body, nodes } = await mount({
    seen: true, cards: ['activity-news', 'events', 'team'], bare: ['activity-news', 'events', 'team'] });
  // A second component with rows keeps the card; a hidden one does not count.
  nodes['activity-news'].appendChild(element('rtv-activity')).appendChild(element('ul'));
  nodes.events.appendChild(element('rtv-other')).hidden = true;
  // A line of the card's own that is not the kit's is not taken for it.
  const own = element('p', { classes: ['source-note'] });
  nodes.team.children[1].replaceChildren(own);
  host.children[0].click();
  const panel = body.children[0];
  assert.match(text(panel), /Step 1 of 2/);
  assert.match(text(panel), /Your team/);
  panel.querySelector('.tour-next').click();
  assert.match(text(body.children[0]), /What happened/);
});

test('with every card bare there is nothing to walk', async () => {
  const { host, body } = await mount({ seen: true, cards: ['team'], bare: ['team'] });
  host.children[0].click();
  assert.equal(body.children.length, 0);
});

test('the step on the tasks says the card tells the day\'s limit, and names no number', async () => {
  const { host, body } = await mount({ seen: true, cards: ['do-this-next', 'cases'] });
  host.children[0].click();
  const words = text(body.children[0].querySelector('.tour-body'));
  assert.match(words, /When there is a limit on how many you can take in a day, the card says so\./);
  // The number is the admin's, and it can be none at all.
  assert.doesNotMatch(words, /\d/);
});

test('the last step says where "One at a time" is, and only the last', async () => {
  const { host, body } = await mount({ seen: true, cards: ['getting-started', 'cases'] });
  host.children[0].click();
  assert.doesNotMatch(text(body.children[0]), /One at a time/);
  body.children[0].querySelector('.tour-next').click();
  assert.match(text(body.children[0]),
    /"One at a time", at the top of the page, shows one card at a time\./);
});

test('the tour does not point at "One at a time" when the page does not offer it', async () => {
  const none = await mount({ seen: true, cards: ['cases'], tools: [] });
  none.host.children[0].click();
  assert.doesNotMatch(text(none.body.children[0]), /One at a time/);
  const hidden = await mount({ seen: true, cards: ['cases'] });
  hidden.controls[1].hidden = true;
  hidden.host.children[0].click();
  assert.doesNotMatch(text(hidden.body.children[0]), /One at a time/);
});

test('the tour calls the control what the grid calls it', () => {
  const toolbar = readFileSync(join(ROOT, 'dashboard/static/embed/grid/toolbar.js'), 'utf8');
  const name = /var ONE = '([^']+)'/.exec(SOURCE)[1];
  assert.ok(toolbar.includes("button('" + name + "'"), name);
});

test('the walk that opens by itself holds only the first cards', async () => {
  const cards = ['getting-started', 'do-this-next', 'certificates', 'cases', 'team', 'ask'];
  const { host, body } = await mount({ seen: false, cards });
  host.start(true);
  body.children[0].querySelector('.tour-next').click();
  assert.match(text(body.children[0]), /Step 1 of 3/);
  assert.match(text(body.children[0]), /Do this next/);
  body.children[0].querySelector('.tour-next').click();
  assert.match(text(body.children[0]), /Your certificates/);
  body.children[0].querySelector('.tour-next').click();
  assert.match(text(body.children[0]), /Step 3 of 3/);
  assert.match(text(body.children[0]), /Cases that need a voice/);
  assert.equal(text(body.children[0].querySelector('.tour-next')), 'Take your first task');
});

test('the button still walks the whole page', async () => {
  const cards = ['getting-started', 'do-this-next', 'certificates', 'cases', 'team', 'ask'];
  const { host, body } = await mount({ seen: true, cards });
  host.children[0].click();
  assert.match(text(body.children[0]), /Step 1 of 6/);
  assert.match(text(body.children[0]), /Start here/);
});

test('with none of the first cards on the page, the first walk is the whole one', async () => {
  const { host, body } = await mount({ seen: false, cards: ['getting-started', 'team'] });
  host.start(true);
  body.children[0].querySelector('.tour-next').click();
  assert.match(text(body.children[0]), /Step 1 of 2/);
  assert.match(text(body.children[0]), /Start here/);
});

test('the welcome says the first walk is the short one', async () => {
  const { host, body } = await mount({ seen: false, cards: ['do-this-next'] });
  host.start(true);
  assert.match(text(body.children[0]), /the parts of this page you will use first/);
  assert.match(text(body.children[0]), /"Take the tour" walks the whole page/);
});
