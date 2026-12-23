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

// A page with some cards on it. `gone` lists the cards that are hidden.
async function mount({ seen, cards, gone = [] }) {
  const posted = [];
  const kit = {
    getJSON: () => Promise.resolve({ seen }),
    post: (host, path) => { posted.push(path); return Promise.resolve({ seen: true }); },
  };
  const page = makePage({ source: SOURCE, name: 'tour', kit });
  const nodes = {};
  for (const id of cards) {
    const n = element('section');
    n.hidden = gone.includes(id);
    n.scrollIntoView = () => {};
    nodes[id] = n;
  }
  page.document.querySelector = (sel) => nodes[/"(.+)"/.exec(sel)[1]] || null;
  const body = element('body');
  page.document.body = body;
  page.document.removeEventListener = () => {};
  const host = new page.defined['volkit-tour']();
  host.dataset.up = 'http://testserver';
  host.connectedCallback();
  await settle();
  return { host, body, nodes, posted, page };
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

test('a first visit opens with a welcome, and "Not now" counts as seen', async () => {
  const { host, body, posted } = await mount({ seen: false, cards: ['getting-started'] });
  host.start(true);
  assert.match(text(body.children[0]), /Take a quick tour/);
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
