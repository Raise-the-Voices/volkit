// The sign-in line on "Cases you follow": shown only on a clear signed-out answer.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const SOURCE = readFileSync(new URL('../dashboard/static/my-cases-signin.js', import.meta.url), 'utf8');
const REFUSAL = { detail: 'Authentication credentials were not provided.' };

async function run(status, body) {
  const added = [];
  const classes = [];
  const attrs = { 'data-up': 'https://cases.example/', 'data-app': 'https://cases.example/testimonies/' };
  const element = {
    getAttribute: (name) => attrs[name],
    parentNode: { appendChild: (n) => added.push(n), classList: { add: (c) => classes.push(c) } },
  };
  const document = {
    querySelector: () => element,
    createElement: () => ({ append() { this.children = [...arguments]; } }),
  };
  const asked = [];
  const fetch = async (url) => {
    asked.push(url);
    if (status === null) throw new Error('down');
    return { status, json: async () => body };
  };
  vm.runInNewContext(SOURCE, { document, fetch });
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(asked, ['https://cases.example/api/activity/']);
  return { added, classes };
}

test('signed out: the line links to the cases app', async () => {
  const { added, classes } = await run(403, REFUSAL);
  assert.equal(added[0].children[0].href, 'https://cases.example/testimonies/');
  assert.deepEqual(classes, ['cases-signed-out']);
});

test('signed in, another refusal or a dead app: the component is left alone', async () => {
  for (const [status, body] of [[200, { entries: [] }], [403, { detail: 'No.' }], [500, {}], [null]]) {
    assert.equal((await run(status, body)).added.length, 0);
  }
});
