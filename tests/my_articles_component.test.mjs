// "Your articles": the person's own posts in Ghost. The server sends the order
// and the words for each state; the card draws what it is given.
//
// Run it with: node --test tests/my_articles_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage, element } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/volkit.js'), 'utf8');

const POSTS = [
  { title: 'A draft', status: 'draft', label: 'Draft', updated_at: '2026-12-01T10:00:00Z', edit_url: 'https://ghost.example/ghost/#/editor/post/1' },
  { title: 'Later', status: 'scheduled', label: 'Scheduled', updated_at: '2026-12-02T10:00:00Z', edit_url: 'https://ghost.example/ghost/#/editor/post/2' },
  { title: 'Out', status: 'published', label: 'Published', updated_at: '2026-12-03T10:00:00Z', edit_url: 'https://ghost.example/ghost/#/editor/post/3', url: 'https://ghost.example/out/' },
];

async function settle() {
  for (let i = 0; i < 4; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

async function mount(answer) {
  const kit = {
    getJSON: () => (answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer)),
  };
  const page = makePage({ source: SOURCE, name: 'embed/volkit', kit });
  await settle();
  const host = new page.defined['volkit-my-articles']();
  host.dataset.up = 'http://testserver';
  const section = element('section', { classes: ['card', 'articles-section'] });
  section.appendChild(host);
  host.connectedCallback();
  await settle();
  return { host, section };
}

test('a row is the title, a way to see it, the server\'s word for its state and the time', async () => {
  const { host, section } = await mount(POSTS);
  const rows = host.children[0].children;
  assert.equal(rows.length, 3);
  const [title, ...rest] = rows[0].children;
  assert.equal(title.textContent, 'A draft');
  assert.equal(title.href, POSTS[0].edit_url);
  assert.deepEqual(rest.map((n) => n.textContent.length > 0), [true, true]);
  assert.equal(rows[0].children[1].textContent, 'Draft');
  assert.equal(rows[0].children[2].tagName, 'TIME');
  assert.equal(section.hidden, false);
});

test('the rows are in the order the server gives them', async () => {
  const { host } = await mount(POSTS);
  assert.deepEqual(host.children[0].children.map((li) => li.children[0].textContent), ['A draft', 'Later', 'Out']);
});

test('only a published post shows its public link, and the title still opens the editor', async () => {
  const { host } = await mount(POSTS);
  const [draft, , published] = host.children[0].children;
  assert.equal(draft.children.some((n) => n.className === 'view'), false);
  const view = published.children.find((n) => n.className === 'view');
  assert.equal(view.href, 'https://ghost.example/out/');
  assert.equal(published.children[0].href, POSTS[2].edit_url);
});

test('a link that is not http(s) is not shown', async () => {
  const bad = [{ ...POSTS[2], url: 'javascript:alert(1)' }, { ...POSTS[0], edit_url: 'javascript:alert(1)' }];
  const { host } = await mount(bad);
  const rows = host.children[0].children;
  assert.equal(rows.length, 1);
  assert.equal(rows[0].children.some((n) => n.className === 'view'), false);
});

test('with nothing to show the card and its heading stay, with one quiet line', async () => {
  const { host, section } = await mount([]);
  assert.equal(host.hidden, false);
  assert.equal(host.children.length, 1);
  assert.equal(host.children[0].textContent, 'Nothing here yet.');
  assert.equal(section.hidden, false);
});

test('when Ghost cannot be read the section stays and says so', async () => {
  const { host, section } = await mount(new Error('http 503'));
  assert.equal(host.hidden, false);
  assert.equal(host.children[0].textContent, 'This list can\u2019t be loaded right now.');
  assert.equal(section.hidden, false);
});

test('no Ghost author and Ghost not set up are each said', async () => {
  const none = await mount({ no_author: true });
  assert.match(none.host.children[0].textContent, /No Ghost author uses your email/);
  const unset = await mount(new Error('http 404'));
  assert.equal(unset.host.children[0].textContent, 'Ghost is not set up on this site yet.');
});

test('a link under the list opens all the posts in Ghost', async () => {
  const { host } = await mount(POSTS);
  assert.equal(host.children[1].children[0].href, 'https://ghost.example/ghost/#/posts');
});

test('the file builds nothing from strings', () => {
  assert.equal(/innerHTML|insertAdjacentHTML|document\.write/.test(SOURCE), false);
});
