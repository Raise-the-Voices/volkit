// The Amplify card, on the real kit and the small DOM.
//
// Run it with: node --test tests/amplify_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makePage } from './kit_shim.mjs';

const SOURCE = readFileSync(new URL('../dashboard/static/amplify.js', import.meta.url), 'utf8');

async function settle() {
  for (let i = 0; i < 3; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

async function mount(answer) {
  const page = makePage({ source: SOURCE, name: 'amplify', answers: { '/api/amplify/': answer } });
  const host = new page.defined['volkit-amplify']();
  host.dataset.up = 'http://testserver';
  host.connectedCallback();
  await settle();
  return { host, page };
}

test('a first read that failed says so and is not still busy', async () => {
  const { host } = await mount(new Error('down'));
  assert.equal(host.querySelector('.amp-status').textContent, 'The posts could not be loaded.');
  assert.equal(host.getAttribute('aria-busy'), null);
});

test('a second Save while the first is on its way writes nothing more', async () => {
  const { host, page } = await mount({ posts: [], can_edit: true });
  const written = [];
  host.kit.request = (card, method, path) => { written.push(method + ' ' + path); return new Promise(() => {}); };
  host.form = page.document.createElement('form');
  host.schemaPromise = Promise.resolve({ postSchema: { safeParse: (data) => ({ success: true, data }) } });
  host.save();
  host.save();
  await settle();
  assert.deepEqual(written, ['POST /api/amplify/']);
});
