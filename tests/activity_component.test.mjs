// The "What happened" lists: a card cuts each group short, the whole feed does not.
//
// Run it with: node --test tests/activity_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makePage, element } from './kit_shim.mjs';

const SOURCE = readFileSync(new URL('../dashboard/static/activity.js', import.meta.url), 'utf8');
const ENTRIES = Array.from({ length: 9 }, (_, n) => (
  { kind: 'claimed', title: 'Task ' + n, url: '', occurred_at: new Date().toISOString() }
));

async function rows(section, path) {
  const page = makePage({ source: SOURCE, name: 'activity', answers: { [path]: { entries: ENTRIES } } });
  await new Promise((resolve) => setTimeout(resolve, 0));
  const host = new page.defined['volkit-my-activity']();
  host.dataset.up = 'http://testserver';
  element('section', { classes: [section] }).appendChild(host);
  host.connectedCallback();
  for (let i = 0; i < 3; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
  return host.querySelectorAll('.act-row').length;
}

test('a card shows six of a group', async () => {
  assert.equal(await rows('activity-mine', '/api/activity/mine/'), 6);
});

test('the whole feed asks for more and shows every entry', async () => {
  assert.equal(await rows('activity-all', '/api/activity/mine/?limit=100'), 9);
});
