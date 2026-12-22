// The two lists of articles, "From the team" and "My articles", when the grid
// moves them.
//
// The grid moves a card when it arranges the page, and a card that moves is
// connected again. A card that did its work again on every connect built its
// skeleton and asked for its list once more each time, and the change of height
// made the grid move it again: the page never settled. These tests drive the
// real file with a small DOM and connect the element a second time, as the
// grid does.
//
// Run it with: node --test tests/list_cards_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage, element } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/volkit.js'), 'utf8');

const CARDS = [
  { tag: 'volkit-team-articles', path: '/api/articles/team/', post: { title: 'A post', url: 'https://example.org/a', published_at: '2026-12-01T10:00:00Z' } },
  { tag: 'volkit-my-articles', path: '/api/articles/mine/', post: { title: 'My draft', edit_url: 'https://example.org/e', status: 'draft' } },
];

async function settle() {
  for (let i = 0; i < 4; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

// The element on a page, connected once. `answer` is what the server says: a
// list, or an Error for a read that failed. `asked` counts the reads.
async function mount(card, answer) {
  const asked = [];
  const kit = {
    getJSON: (host, path) => {
      asked.push(path);
      return answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer);
    },
  };
  const page = makePage({ source: SOURCE, name: 'embed/volkit', kit });
  await settle();
  const Element = page.defined[card.tag];
  assert.ok(Element, card.tag + ' was not defined');
  const host = new Element();
  host.dataset.up = 'http://testserver';
  const section = element('section', { classes: ['card'] });
  section.appendChild(host);
  return { host, asked, connect: () => host.connectedCallback() };
}

for (const card of CARDS) {
  test(card.tag + ': a second connect does not build the card again or ask again', async () => {
    const { host, asked, connect } = await mount(card, [card.post]);
    connect();
    await settle();
    const list = host.children[0];
    assert.equal(list.tagName, 'UL', 'the list did not arrive');
    assert.equal(asked.length, 1);
    // The grid moves the card.
    connect();
    await settle();
    assert.equal(asked.length, 1, 'the list was asked for again');
    assert.equal(host.children[0], list, 'the list was built again');
    assert.equal(host.children.length, 1);
  });

  test(card.tag + ': a connect while the answer is on its way does not start a second read', async () => {
    const { host, asked, connect } = await mount(card, [card.post]);
    connect();
    const skeleton = host.children[0];
    connect();
    assert.equal(host.children[0], skeleton, 'the skeleton was built again');
    await settle();
    assert.equal(asked.length, 1, 'two reads were started');
  });

  test(card.tag + ': a card with no posts says so, and stays so when it is connected again', async () => {
    const { host, asked, connect } = await mount(card, []);
    connect();
    await settle();
    assert.equal(host.hidden, false);
    assert.equal(host.children.length, 1);
    const line = host.children[0];
    assert.equal(line.textContent, 'Nothing here yet.');
    connect();
    await settle();
    assert.equal(host.children[0], line, 'the reconnect drew the card again');
    assert.equal(asked.length, 1);
  });

  test(card.tag + ': a card whose read failed says so, and stays so when it is connected again', async () => {
    const { host, asked, connect } = await mount(card, new Error('http 503'));
    connect();
    await settle();
    assert.equal(host.hidden, false);
    const line = host.children[0];
    assert.equal(line.textContent, 'This list can\u2019t be loaded right now.');
    connect();
    await settle();
    assert.equal(host.children[0], line, 'the reconnect drew the card again');
    assert.equal(asked.length, 1, 'a failed read was asked for again');
  });

  test(card.tag + ': a card with posts shows them as before', async () => {
    const { host, connect } = await mount(card, [card.post]);
    connect();
    await settle();
    assert.equal(host.hidden, false);
    const rows = host.children[0].children;
    assert.equal(rows.length, 1);
    assert.equal(rows[0].children[0].textContent, card.post.title);
  });
}
