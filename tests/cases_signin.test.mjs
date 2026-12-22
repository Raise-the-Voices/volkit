// The lines that say why something from the cases app is missing.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const SOURCE = readFileSync(new URL('../dashboard/static/cases-signin.js', import.meta.url), 'utf8');
const REFUSAL = { detail: 'Authentication credentials were not provided.' };

async function run(status, body) {
  const attrs = { 'data-up': 'https://cases.example/', 'data-app': 'https://cases.example/testimonies/' };
  const make = () => {
    const added = [];
    const classes = [];
    return {
      added,
      classes,
      getAttribute: (name) => attrs[name],
      parentNode: { appendChild: (n) => added.push(n), classList: { add: (c) => classes.push(c) } },
    };
  };
  const follows = make();
  const news = make();
  const document = {
    querySelector: (name) => ({ 'rtv-my-cases': follows, 'rtv-activity': news })[name],
    createElement: () => ({ append() { this.children = [...arguments]; } }),
  };
  const asked = [];
  const fetch = async (url) => {
    asked.push(url);
    if (status === null) throw new Error('down');
    return { status, ok: status === 200, json: async () => body };
  };
  vm.runInNewContext(SOURCE, { document, fetch });
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(asked, ['https://cases.example/api/activity/']);
  return { follows, news };
}

test('signed out: both say to sign in, with a link to the cases app', async () => {
  const { follows, news } = await run(403, REFUSAL);
  assert.equal(follows.added[0].children[0].href, 'https://cases.example/testimonies/');
  assert.deepEqual(follows.classes, ['cases-signed-out']);
  assert.equal(news.added[0].children[1], ' to see case news.');
});

test('a dead app or another refusal: the news says it cannot be loaded', async () => {
  for (const [status, body] of [[403, { detail: 'No.' }], [500, {}], [null]]) {
    const { follows, news } = await run(status, body);
    assert.equal(follows.added.length, 0);
    assert.match(news.added[0].textContent, /can\u2019t be loaded/);
  }
});

test('signed in: nothing is added', async () => {
  const { follows, news } = await run(200, { entries: [] });
  assert.equal(follows.added.length + news.added.length, 0);
});
