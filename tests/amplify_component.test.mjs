// The Amplify card, on the real kit and the small DOM.
//
// Run it with: node --test tests/amplify_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makePage, importing, withImport } from './kit_shim.mjs';

const SOURCE = readFileSync(new URL('../dashboard/static/amplify.js', import.meta.url), 'utf8');

async function settle() {
  for (let i = 0; i < 3; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

async function mount(answer) {
  const page = makePage({ source: withImport(SOURCE), name: 'amplify', answers: { '/api/amplify/': answer } });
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

// --- the form's rules could not be fetched ----------------------------------

test('a save whose rules could not be fetched says so, and the next press saves', async () => {
  const { host, page } = await mount({ posts: [], can_edit: true });
  const written = [];
  host.kit.request = (card, method, path) => {
    written.push(method + ' ' + path);
    return Promise.resolve({ status: 200, data: {} });
  };
  const form = page.document.createElement('form');
  const input = page.document.createElement('input');
  input.setAttribute('name', 'author');
  input.value = 'What I typed';
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  slot.hidden = true;
  form.appendChild(input);
  form.appendChild(slot);
  host.form = form;
  const asked = importing(page.context, { postSchema: { safeParse: (data) => ({ success: true, data }) } });

  host.save();
  await settle();
  const said = 'The post was not saved. What you wrote is still here. Try again.';
  assert.equal(slot.textContent, said, 'the form, which covers the card, says nothing');
  assert.equal(slot.hidden, false);
  assert.equal(host.status.textContent, said);
  assert.equal(input.value, 'What I typed');
  assert.deepEqual(written, []);

  host.save();
  await settle();
  assert.deepEqual(written, ['POST /api/amplify/']);
  assert.equal(slot.hidden, true, 'the old message stays on the form');
  // A browser may remember that an address failed, so the retry asks under another.
  assert.deepEqual(asked, ['http://testserver/static/amplify/schema.mjs', 'http://testserver/static/amplify/schema.mjs?retry=1']);
});

test('a save the server did not take says so in the form as well', async () => {
  const { host, page } = await mount({ posts: [], can_edit: true });
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 500'), { status: 500 }));
  const form = page.document.createElement('form');
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  form.appendChild(slot);
  host.form = form;
  importing(page.context, { postSchema: { safeParse: (data) => ({ success: true, data }) } }, 0);
  host.save();
  await settle();
  assert.equal(slot.textContent, 'The post was not saved.');
});

test('a delete the server did not take says so in the form as well', async () => {
  const { host, page } = await mount({ posts: [], can_edit: true });
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 500'), { status: 500 }));
  const form = page.document.createElement('form');
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  form.appendChild(slot);
  host.form = form;
  host.editing = { id: 7 };
  host.remove();
  await settle();
  assert.equal(slot.textContent, 'The post was not deleted.');
});
