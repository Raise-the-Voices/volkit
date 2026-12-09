// The "Getting started" card, and the tree that grows with the person's own
// steps.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/getting_started_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage, element } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/volkit.js'), 'utf8');

// --- the page the component runs on ---------------------------------------

// Mount the element and let it finish its work.
async function mount({ answer }) {
  const page = makePage({
    source: SOURCE,
    name: 'embed/volkit',
    answers: { '/api/me/onboarding/': answer },
  });
  // The component is defined once its kit has loaded, so wait for that.
  await settle();
  const Element = page.defined['volkit-getting-started'];
  assert.ok(Element, 'the component did not define itself');
  const host = new Element();
  host.dataset.up = 'http://testserver';
  // The card the element sits in: its heading holds the count of steps done.
  const card = element('section', { classes: ['card'] });
  const head = element('div', { classes: ['card-header'] });
  card.appendChild(head);
  card.appendChild(host);
  host.connectedCallback();
  // Let the promises settle.
  await settle();
  return { host, card, head };
}

// Let the promises settle.
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

function aStep(over) {
  return Object.assign({
    id: 'team-chat',
    label: 'Join the team chat',
    url: 'https://help.raisethevoices.org/onboarding/#/start/get-connected',
    done: false,
  }, over);
}

function anAnswer(steps) {
  return {
    steps,
    done: steps.filter((s) => s.done).length,
    total: steps.length,
    certificate: { ready: false, remaining: 1 },
    guide_url: 'https://help.raisethevoices.org/onboarding/',
  };
}

const FOUR_STEPS = anAnswer([
  aStep({ id: 'team-chat', label: 'Join the team chat' }),
  aStep({ id: 'meet-team', label: 'Meet your team' }),
  aStep({ id: 'case-tools', label: 'Learn the case tools' }),
  aStep({ id: 'first-tasks', label: 'First real tasks' }),
]);

// --- the tree -------------------------------------------------------------

test('the tree has a branch for every step of the list', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  const slots = host.querySelectorAll('.gs-tree-slot');
  assert.equal(slots.length, 4, 'the tree does not have a branch for every step');
});

test('a step that is done has a leaf on its branch', async () => {
  const { host } = await mount({
    answer: anAnswer([
      aStep({ id: 'team-chat', done: true }),
      aStep({ id: 'meet-team' }),
    ]),
  });
  const slots = host.querySelectorAll('.gs-tree-slot');
  assert.equal(slots[0].classList.contains('gs-tree-slot-done'), true,
    'the step that is done has no leaf');
  assert.equal(slots[1].classList.contains('gs-tree-slot-done'), false,
    'the step that is not done has a leaf');
});

test('every branch of the tree has a leaf of its own', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  const slots = host.querySelectorAll('.gs-tree-slot');
  for (const slot of slots) {
    assert.ok(slot.querySelector('.gs-tree-leaf'), 'a branch has no leaf');
    assert.ok(slot.querySelector('.gs-tree-branch'), 'a slot has no branch');
  }
});

test('the tree is not read out: the list below it is the structure', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  const tree = host.querySelector('.gs-tree');
  assert.equal(tree.getAttribute('aria-hidden'), 'true');
});

test('the tree comes before the list it echoes', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  const order = host.children.map((c) => c.className);
  const treeAt = order.findIndex((name) => name.includes('gs-tree'));
  const listAt = order.findIndex((name) => name.includes('gs-list'));
  assert.ok(treeAt !== -1, 'the card has no tree');
  assert.ok(listAt !== -1, 'the card has no list');
  assert.ok(treeAt < listAt, 'the tree is not above the list');
});

test('the tree is one branch per step and no more', async () => {
  const { host } = await mount({
    answer: anAnswer([aStep({ id: 'only-one', done: true })]),
  });
  assert.equal(host.querySelectorAll('.gs-tree-slot').length, 1);
});

// --- the list is still the list -------------------------------------------

test('the list of steps is still there', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  const steps = host.querySelectorAll('.gs-step');
  assert.equal(steps.length, 4);
  // The step's words are in a link: the guide the step leads to.
  const link = host.querySelector('.gs-text').querySelector('a');
  assert.equal(link.textContent, 'Join the team chat');
});

test('a step that is done is still ticked in the list', async () => {
  const { host } = await mount({
    answer: anAnswer([aStep({ id: 'team-chat', done: true }), aStep({ id: 'meet-team' })]),
  });
  const boxes = host.querySelectorAll('.gs-box');
  assert.equal(boxes[0].checked, true, 'the tick of a done step is not there');
  assert.equal(boxes[1].checked, false);
});

test('the count of steps done is still in the card`s heading', async () => {
  const { host, head } = await mount({
    answer: anAnswer([aStep({ id: 'team-chat', done: true }), aStep({ id: 'meet-team' })]),
  });
  const count = head.querySelector('.gs-count');
  assert.ok(count, 'the heading has no count');
  assert.equal(count.textContent, '1/2');
});
