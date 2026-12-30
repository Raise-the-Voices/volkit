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
//
// The kit is the test's own, so the test sees what the card wrote, and can say
// what the server says back. A test that wants the card to keep quiet can pass
// a `post` that never answers.
async function mount({ answer, post, mode, location }) {
  const writes = [];
  const kit = {
    getJSON: () => Promise.resolve(answer),
    post: (host, path, body) => {
      writes.push({ path, body });
      return post ? post(body) : Promise.resolve(answer);
    },
  };
  const page = makePage({
    source: SOURCE,
    name: 'embed/volkit',
    answers: { '/api/me/onboarding/': answer },
    kit,
    location,
  });
  // The component is defined once its kit has loaded, so wait for that.
  await settle();
  const Element = page.defined['volkit-getting-started'];
  assert.ok(Element, 'the component did not define itself');
  const host = new Element();
  host.dataset.up = 'http://testserver';
  // Which of the two renderings this is: a checklist to work through, or a
  // reference to read.
  if (mode) host.dataset.mode = mode;
  // The card the element sits in: its heading holds the count of steps done.
  const card = element('section', { classes: ['card'] });
  const head = element('div', { classes: ['card-header'] });
  card.appendChild(head);
  card.appendChild(host);
  host.connectedCallback();
  // Let the promises settle.
  await settle();
  return { host, card, head, writes };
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
    certificate: {
      ready: false,
      remaining: 1,
      words: 'One step remains.',
    },
    guide_url: 'https://help.raisethevoices.org/onboarding/',
  };
}

const FOUR_STEPS = anAnswer([
  aStep({ id: 'team-chat', label: 'Join the team chat' }),
  aStep({ id: 'meet-team', label: 'Meet your team' }),
  aStep({ id: 'case-tools', label: 'Learn the case tools' }),
  aStep({ id: 'first-tasks', label: 'First real tasks' }),
]);

// The answer of a list that is finished: every step done, and the certificate
// ready. The card shows this as a reference, not a checklist.
function aFinishedAnswer() {
  const answer = anAnswer([
    aStep({ id: 'team-chat', label: 'Join the team chat', done: true }),
    aStep({ id: 'meet-team', label: 'Meet your team', done: true }),
    aStep({ id: 'case-tools', label: 'Learn the case tools', done: true }),
    aStep({ id: 'first-tasks', label: 'First real tasks', done: true }),
  ]);
  answer.done = 4;
  answer.certificate = {
    ready: true,
    remaining: 0,
    words: "All steps are done. Well done!",
  };
  return answer;
}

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

// --- the plant -------------------------------------------------------------

test('a step that is not done carries a plant, and a step that is done carries a leaf', async () => {
  const { host } = await mount({
    answer: anAnswer([
      aStep({ id: 'team-chat', done: true }),
      aStep({ id: 'meet-team' }),
    ]),
  });
  const slots = host.querySelectorAll('.gs-tree-slot');
  const grown = slots[0].querySelector('.gs-tree-leaf');
  const bud = slots[1].querySelector('.gs-tree-leaf');
  assert.equal(grown.classList.contains('gs-sprout'), false,
    'a step that is done carries a plant');
  assert.equal(bud.classList.contains('gs-sprout'), true,
    'a step that is not done carries no plant');
});

test('every step that is not done carries the same plant', async () => {
  const { host } = await mount({
    answer: anAnswer([
      aStep({ id: 'team-chat' }),
      aStep({ id: 'meet-team' }),
      aStep({ id: 'case-tools' }),
    ]),
  });
  const slots = host.querySelectorAll('.gs-tree-slot');
  for (const slot of slots) {
    const plant = slot.querySelector('.gs-tree-leaf');
    assert.ok(plant, 'a branch has no mark of its own');
    assert.equal(plant.classList.contains('gs-sprout'), true,
      'a step that is not done carries no plant');
  }
});

test('the certificate carries the same plant as the tree', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  const seal = host.querySelector('.gs-seal');
  assert.ok(seal, 'the certificate carries no mark');
  assert.equal(seal.classList.contains('gs-sprout'), true,
    'the certificate carries no plant');
});

test('a certificate that is earned carries a tick and not a plant', async () => {
  const { host } = await mount({
    answer: Object.assign({}, FOUR_STEPS, {
      certificate: { ready: true, remaining: 0 },
    }),
  });
  const seal = host.querySelector('.gs-seal');
  assert.equal(seal.classList.contains('gs-done'), true,
    'an earned certificate carries no tick');
  assert.equal(seal.classList.contains('gs-sprout'), false,
    'an earned certificate carries a plant');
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

// --- a finished list is a reference, not a checklist -------------------------

test('a finished list has no box to tick', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  assert.equal(host.querySelectorAll('.gs-box').length, 0,
    'a finished list still has a box to press');
});

test('a finished list still shows its four steps', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  const steps = host.querySelectorAll('.gs-step');
  assert.equal(steps.length, 4, 'a finished list lost its steps');
});

test('a finished list keeps the links to the guide', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  const texts = host.querySelectorAll('.gs-text');
  assert.equal(texts.length, 4, 'a finished list lost the steps');
  const link = texts[0].querySelector('a');
  assert.ok(link, 'a step of a finished list has no link');
  assert.equal(link.textContent, 'Join the team chat');
  assert.equal(link.href,
    'https://help.raisethevoices.org/onboarding/#/start/get-connected');
});

test('a finished list carries no mark of its own', async () => {
  // The tree already draws a leaf on the row of every step that is done, so
  // the list does not draw one as well.
  const { host } = await mount({ answer: aFinishedAnswer() });
  assert.equal(host.querySelectorAll('.gs-mark').length, 0,
    'the list draws a mark the tree already draws');
  const slots = host.querySelectorAll('.gs-tree-slot-done');
  assert.equal(slots.length, 4, 'the tree does not show a leaf on every step');
});

test('a finished list is marked as settled', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  assert.ok(host.querySelector('.gs-list-settled'),
    'the list does not say it is settled');
});

test('a finished list says how many steps are done', async () => {
  const { host, head } = await mount({ answer: aFinishedAnswer() });
  const count = head.querySelector('.gs-count');
  assert.ok(count, 'the heading has no count');
  assert.equal(count.textContent, '4/4');
});

test('a finished list leaves out the count of each step', async () => {
  // Every step of a finished list is 1 of 1, so saying it on every row says
  // nothing. The count in the card's heading is the one that counts.
  const { host } = await mount({ answer: aFinishedAnswer() });
  const counts = host.querySelectorAll('.gs-count-step');
  for (const one of counts) {
    assert.equal(one.textContent, '', 'a finished row still counts its parts');
  }
});

test('a list that is not finished still has its boxes', async () => {
  const { host } = await mount({
    answer: anAnswer([aStep({ id: 'team-chat', done: true }), aStep({ id: 'meet-team' })]),
  });
  assert.equal(host.querySelectorAll('.gs-box').length, 2,
    'a list that is not finished lost its boxes');
  assert.ok(!host.querySelector('.gs-list-settled'),
    'a list that is not finished says it is settled');
});

test('the certificate shows its earned mark on a finished list', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  const seal = host.querySelector('.gs-seal');
  assert.equal(seal.classList.contains('gs-done'), true,
    'the certificate of a finished list has no earned mark');
});

test('a finished list says the certificate comes from the team', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  const hint = host.querySelector('.gs-hint');
  assert.equal(hint.textContent,
    "All steps are done. Well done!");
});

// --- the tick ---------------------------------------------------------------

// The server's answer after a write: the same steps, with the one that was
// written now done (or not).
// The server's answer after a write: the step that was written is ticked, and
// the certificate is ready when every step of the list is done. That is the
// rule the real server uses.
function afterWrite(answer, body) {
  const steps = answer.steps.map((step) => (
    step.id === body.step ? Object.assign({}, step, { done: body.done }) : step
  ));
  const done = steps.filter((step) => step.done).length;
  const ready = done === steps.length;
  return Object.assign({}, answer, {
    steps,
    done,
    certificate: {
      ready,
      remaining: steps.length - done,
      words: ready ? 'All done.' : 'Not done yet.',
    },
  });
}

test('the mark answers the tick at once, and not when the server says so', async () => {
  // A server that never answers: the mark must answer anyway.
  const { host } = await mount({
    answer: anAnswer([aStep({ id: 'team-chat' })]),
    post: () => new Promise(() => {}),
  });
  const slot = host.querySelector('.gs-tree-slot');
  const box = host.querySelector('.gs-box');
  box.tick();
  assert.equal(box.checked, true, 'the tick did not take');
  assert.equal(slot.classList.contains('gs-tree-slot-done'), true,
    'the tree does not answer the tick at once');
});

test('a save that fails puts the mark back where it was', async () => {
  const { host } = await mount({
    answer: anAnswer([aStep({ id: 'team-chat' })]),
    post: () => Promise.reject(new Error('the server said no')),
  });
  const slot = host.querySelector('.gs-tree-slot');
  const box = host.querySelector('.gs-box');
  box.tick();
  await settle();
  assert.equal(box.checked, false, 'the tick stayed on after the server said no');
  assert.equal(slot.classList.contains('gs-tree-slot-done'), false,
    'the tree kept the leaf after the server said no');
  assert.equal(host.querySelector('[role="alert"]').textContent,
    'That tick was not saved. Try again.');
});

test('a second tick unticks the step', async () => {
  const answer = anAnswer([aStep({ id: 'team-chat' })]);
  const { host, writes } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  const slot = host.querySelector('.gs-tree-slot');
  const box = host.querySelector('.gs-box');
  box.tick();
  await settle();
  assert.equal(slot.classList.contains('gs-tree-slot-done'), true,
    'the first tick did not take');
  box.tick();
  await settle();
  assert.equal(box.checked, false, 'the second tick did not untick');
  assert.equal(slot.classList.contains('gs-tree-slot-done'), false,
    'the tree kept the leaf after the second tick');
  assert.deepEqual(writes.map((w) => w.body.done), [true, false],
    'the card did not tell the server about the second tick');
});

test('a tick does not build the card again, so the tick keeps the focus', async () => {
  // Two steps, so the tick does not finish the list: the card stays a card.
  const answer = anAnswer([aStep({ id: 'team-chat' }), aStep({ id: 'meet-team' })]);
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  const box = host.querySelector('.gs-box');
  // The shim gives a new proxy for every lookup, so the node is marked rather
  // than compared.
  box.setAttribute('data-mark', 'mine');
  box.tick();
  await settle();
  const after = host.querySelector('.gs-box');
  assert.equal(after.getAttribute('data-mark'), 'mine',
    'the card was built again and the tick lost its focus');
});

test('the count in the heading follows the tick', async () => {
  const answer = anAnswer([aStep({ id: 'team-chat' }), aStep({ id: 'meet-team' })]);
  const { host, head } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  const count = head.querySelector('.gs-count');
  assert.equal(count.textContent, '0/2');
  host.querySelector('.gs-box').tick();
  assert.equal(count.textContent, '1/2', 'the count did not follow the tick');
});

test('the certificate follows the tick', async () => {
  const answer = anAnswer([aStep({ id: 'team-chat' })]);
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  const seal = host.querySelector('.gs-seal');
  assert.equal(seal.classList.contains('gs-sprout'), true,
    'the certificate carries no plant before the step is done');
  host.querySelector('.gs-box').tick();
  await settle();
  assert.equal(seal.classList.contains('gs-done'), true,
    'the certificate did not follow the tick');
});

// --- a reference on the dashboard, a checklist on the page ------------------

test('a reference shows the steps and nothing else', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'reference' });
  const steps = host.querySelectorAll('.gs-step');
  assert.equal(steps.length, 4, 'a reference lost its steps');
  assert.equal(host.querySelectorAll('.gs-tree-slot').length, 0,
    'a reference carries the tree, which is the checklist\'s mark');
  assert.equal(host.querySelectorAll('.gs-seal').length, 0,
    'a reference carries the certificate, which is the checklist\'s row');
});

test('a reference has no box to tick', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'reference' });
  assert.equal(host.querySelectorAll('.gs-box').length, 0,
    'a reference has a box to press');
});

test('a reference has no count on its steps', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'reference' });
  assert.equal(host.querySelectorAll('.gs-count-step').length, 0,
    'a reference counts the parts of a step it does not have');
});

test('a reference keeps the links to the steps', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'reference' });
  const texts = host.querySelectorAll('.gs-text');
  assert.equal(texts.length, 4, 'a reference lost the steps');
  const link = texts[0].querySelector('a');
  assert.ok(link, 'a step of a reference has no link');
  assert.equal(link.href,
    'https://help.raisethevoices.org/onboarding/#/start/get-connected');
});

test('a reference is marked as one', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'reference' });
  assert.ok(host.querySelector('.gs-list-reference'),
    'the list does not say it is a reference');
});

test('a checklist keeps the tree, the boxes and the certificate', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'checklist' });
  assert.equal(host.querySelectorAll('.gs-tree-slot').length, 4,
    'a checklist lost the tree');
  assert.equal(host.querySelectorAll('.gs-box').length, 4,
    'a checklist has no boxes to press');
  assert.equal(host.querySelectorAll('.gs-seal').length, 1,
    'a checklist lost the certificate');
});

test('a page that says neither keeps the checklist', async () => {
  const { host } = await mount({ answer: FOUR_STEPS });
  assert.equal(host.querySelectorAll('.gs-tree-slot').length, 4,
    'a page already loading this file sees a different card');
  assert.equal(host.querySelectorAll('.gs-box').length, 4,
    'a page already loading this file sees a different card');
});

test('the checklist starts open on the onboarding page', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'checklist' });
  assert.equal(host.classList.contains('gs-open'), true,
    'the list on the onboarding page does not start open');
});

test('a reference on the dashboard folds as it always did', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'reference' });
  assert.equal(host.classList.contains('gs-open'), false,
    'the card on the dashboard starts open');
});

test('a reference marks the steps that are done, and says it in words', async () => {
  const answer = anAnswer([aStep({ id: 'team-chat', done: true }), aStep({ id: 'meet-team' })]);
  const { host } = await mount({ answer, mode: 'reference' });
  const marks = host.querySelectorAll('.gs-check');
  assert.equal(marks.length, 2, 'a step has no mark');
  assert.deepEqual(marks.map((m) => m.classList.contains('gs-check-done')), [true, false]);
  assert.deepEqual(marks.map((m) => m.querySelector('.gs-said').textContent), ['Done: ', 'To do: ']);
  assert.ok(marks.every((m) => m.tagName.toLowerCase() === 'span'), 'the mark is a control');
});

test('a checklist carries no reference mark: its boxes and its tree say it', async () => {
  const { host } = await mount({ answer: FOUR_STEPS, mode: 'checklist' });
  assert.equal(host.querySelectorAll('.gs-check').length, 0);
});

test('a finished reference is folded at every width, and the button opens it', async () => {
  const { host, head } = await mount({ answer: aFinishedAnswer(), mode: 'reference' });
  const button = head.querySelector('.gs-toggle');
  assert.equal(host.classList.contains('gs-finished'), true);
  assert.equal(host.classList.contains('gs-open'), false);
  assert.equal(button.classList.contains('gs-toggle-always'), true, 'the button is on a phone only');
  assert.equal(button.getAttribute('aria-expanded'), 'false');
  assert.equal(button.textContent, 'Show');
  button.click();
  assert.equal(host.classList.contains('gs-open'), true);
  assert.equal(button.getAttribute('aria-expanded'), 'true');
  assert.equal(button.textContent, 'Hide');
});

test('an unfinished reference, and a finished checklist, do not fold on a wide screen', async () => {
  for (const [answer, mode] of [[FOUR_STEPS, 'reference'], [aFinishedAnswer(), 'checklist']]) {
    const { host, head } = await mount({ answer, mode });
    assert.equal(host.classList.contains('gs-finished'), false, mode);
    assert.equal(head.querySelector('.gs-toggle').classList.contains('gs-toggle-always'), false, mode);
  }
});

// --- the celebration --------------------------------------------------------

// The last step of a list of one, so the tick finishes it.
const ONE_STEP = anAnswer([aStep({ id: 'team-chat' })]);

test('the celebration says congratulations when the last step is done', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelector('.gs-box').tick();
  await settle();
  const said = host.querySelector('.gs-celebration');
  assert.ok(said, 'the list finished and nothing was said');
  assert.match(host.querySelector('.gs-celebration-title').textContent,
    /Congratulations/);
});

test('the celebration promises no certificate', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelector('.gs-box').tick();
  await settle();
  assert.doesNotMatch(host.querySelector('.gs-celebration').textContent, /certificate|Slack/i);
});

test('the celebration says where to go next', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelector('.gs-box').tick();
  await settle();
  assert.match(host.querySelector('.gs-celebration-said').textContent,
    /dashboard/);
});

test('the celebration has no seal and no date', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelector('.gs-box').tick();
  await settle();
  assert.equal(host.querySelectorAll('.gs-seal').length, 0,
    'the celebration shows a seal');
  assert.equal(host.querySelectorAll('.gs-cert').length, 0,
    'the celebration shows a certificate row');
});

test('the celebration has the button from the first moment', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelector('.gs-box').tick();
  await settle();
  const button = host.querySelector('.gs-celebration-go');
  assert.ok(button, 'the celebration has no way on');
  assert.equal(button.textContent, 'Go to the dashboard');
});

test('the celebration says the dashboard is coming', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelector('.gs-box').tick();
  await settle();
  assert.match(host.querySelector('.gs-countdown').textContent,
    /dashboard/);
  assert.equal(host.querySelectorAll('.gs-bar').length, 0,
    'the countdown is a bar');
});

test('the celebration does not come on a page load', async () => {
  const { host } = await mount({ answer: aFinishedAnswer() });
  assert.equal(host.querySelectorAll('.gs-celebration').length, 0,
    'a volunteer with a finished list is congratulated again on every load');
});

test('the celebration does not come on the dashboard', async () => {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
    mode: 'reference',
  });
  assert.equal(host.querySelectorAll('.gs-box').length, 0,
    'the reference has a box to press');
  assert.equal(host.querySelectorAll('.gs-celebration').length, 0,
    'the dashboard congratulates the volunteer');
});

// --- the timer --------------------------------------------------------------

// The page's own place, so a test can say where the volunteer was sent.
function aPage() {
  const went = [];
  return {
    went,
    location: {
      href: 'http://testserver/onboarding/',
      assign(to) { went.push(to); },
    },
  };
}

// A finished list, and the moment it was finished.
async function celebrateOn(page) {
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
    mode: 'checklist',
    location: page.location,
  });
  host.querySelector('.gs-box').tick();
  await settle();
  return host;
}

test('the timer navigates to the dashboard', async () => {
  const page = aPage();
  await celebrateOn(page);
  // The timer is five seconds. The test does not wait for it: it says what
  // the timer is worth, and the navigation is the timer's work.
  assert.match(SOURCE, /var CELEBRATION_MS = 5000;/,
    'the celebration is held for another time');
  assert.deepEqual(page.went, [], 'the dashboard came before the timer');
});

test('the button takes the volunteer to the dashboard at once', async () => {
  const page = aPage();
  const host = await celebrateOn(page);
  host.querySelector('.gs-celebration-go').click();
  assert.deepEqual(page.went, ['/'],
    'the button did not take the volunteer to the dashboard');
});

test('the button clears the timer, so the dashboard does not come twice', async () => {
  const page = aPage();
  const host = await celebrateOn(page);
  host.querySelector('.gs-celebration-go').click();
  assert.equal(host.celebrationTimer, null,
    'the timer is still running after the volunteer chose to go');
});

test('the timer is cleared when the element goes away', async () => {
  const page = aPage();
  const host = await celebrateOn(page);
  assert.ok(host.celebrationTimer, 'the celebration has no timer');
  // The grid re-connects a card when it rearranges the page, so an element
  // that goes away must not leave a timer behind it.
  host.disconnectedCallback();
  assert.equal(host.celebrationTimer, null,
    'the timer outlived the element it belonged to');
});

test('a re-connected element does not run the celebration again', async () => {
  const page = aPage();
  const host = await celebrateOn(page);
  const title = host.querySelector('.gs-celebration-title');
  // The grid re-connects the element; the flow must not start over.
  host.connectedCallback();
  await settle();
  const titles = host.querySelectorAll('.gs-celebration-title');
  assert.equal(titles.length, 1, 'the celebration ran a second time');
  assert.equal(host.querySelector('.gs-celebration-title').textContent,
    title.textContent);
});

test('the celebration does not come twice when the list is finished again', async () => {
  const page = aPage();
  const answer = ONE_STEP;
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
    mode: 'checklist',
    location: page.location,
  });
  host.querySelector('.gs-box').tick();
  await settle();
  assert.equal(host.querySelectorAll('.gs-celebration').length, 1);
  assert.equal(host.celebrationStarted, true,
    'the element does not know the celebration has run');
});

test('the timer brings the dashboard by itself', async () => {
  const page = aPage();
  await celebrateOn(page);
  assert.deepEqual(page.went, [], 'the dashboard came before the timer');
  // Wait past the five seconds the celebration is held for.
  await new Promise((resolve) => setTimeout(resolve, 5200));
  assert.deepEqual(page.went, ['/'],
    'the dashboard did not come by itself');
});

test('a volunteer who leaves does not get the dashboard afterwards', async () => {
  const page = aPage();
  const host = await celebrateOn(page);
  // The volunteer goes somewhere else of their own accord. The element goes
  // away with the page, and the timer goes with it.
  host.disconnectedCallback();
  await new Promise((resolve) => setTimeout(resolve, 5200));
  assert.deepEqual(page.went, [],
    'the dashboard came into a page the volunteer had left');
});

// --- where to start ----------------------------------------------------------

test('a reference says where to start: the first step not done, with its link', async () => {
  const answer = anAnswer([
    aStep({ id: 'team-chat', label: 'Join the team chat', done: true }),
    aStep({ id: 'meet-team', label: 'Meet your team', url: 'https://help.raisethevoices.org/meet' }),
    aStep({ id: 'case-tools', label: 'Learn the case tools' }),
  ]);
  const { host } = await mount({ answer, mode: 'reference' });
  const start = host.querySelectorAll('.gs-start');
  assert.equal(start.length, 1, 'the start line is not there');
  assert.ok(start[0].text.startsWith('Start here: '), start[0].text);
  assert.ok(start[0].text.includes('Meet your team'), 'it names a step that is done or a later one');
  assert.ok(!start[0].text.includes('Join the team chat'));
});

test('a person who has done every step gets no start line', async () => {
  const { host } = await mount({ answer: aFinishedAnswer(), mode: 'reference' });
  assert.equal(host.querySelectorAll('.gs-start').length, 0);
});

test('the celebration counts the steps the list has', async () => {
  const answer = anAnswer([
    aStep({ id: 'team-chat', done: true }),
    aStep({ id: 'meet-team', done: true }),
    aStep({ id: 'case-tools' }),
  ]);
  const { host } = await mount({
    answer,
    post: (body) => Promise.resolve(afterWrite(answer, body)),
  });
  host.querySelectorAll('.gs-box')[2].tick();
  await settle();
  assert.equal(host.querySelector('.gs-celebration-title').textContent,
    'Congratulations. All 3 steps are done.');
});

// --- two ticks close together ----------------------------------------------

// The answers wait until the test lets each go, in the order it wants.
async function mountHeld(answer) {
  const held = [];
  const mounted = await mount({
    answer, mode: 'checklist', post: () => new Promise((resolve, reject) => held.push({ resolve, reject })),
  });
  return { ...mounted, held, boxes: mounted.host.querySelectorAll('.gs-box') };
}

const THREE = anAnswer(['team-chat', 'meet-team', 'case-tools'].map((id) => aStep({ id })));

test('the answer to one tick does not take back the one after it', async () => {
  const { held, boxes, head } = await mountHeld(THREE);
  boxes[0].tick();
  boxes[1].tick();
  // The first answer was read before the second write.
  const first = afterWrite(THREE, { step: 'team-chat', done: true });
  held[0].resolve(first);
  await settle();
  assert.equal(boxes[1].checked, true, 'a tick on its way was taken back');
  assert.equal(head.querySelector('.gs-count').textContent, '2/3');
  held[1].resolve(afterWrite(first, { step: 'meet-team', done: true }));
  await settle();
  assert.equal(head.querySelector('.gs-count').textContent, '2/3');
});

test('an older answer that comes last does not take back a newer tick', async () => {
  const { held, boxes } = await mountHeld(THREE);
  boxes[0].tick();
  boxes[1].tick();
  const first = afterWrite(THREE, { step: 'team-chat', done: true });
  held[1].resolve(afterWrite(first, { step: 'meet-team', done: true }));
  await settle();
  held[0].resolve(first);
  await settle();
  assert.equal(boxes[1].checked, true, 'a saved tick was taken back');
});

test('the last two ticks close together still end in the congratulations', async () => {
  const two = anAnswer(['team-chat', 'meet-team'].map((id) => aStep({ id })));
  const { host, held, boxes } = await mountHeld(two);
  boxes[0].tick();
  boxes[1].tick();
  const first = afterWrite(two, { step: 'team-chat', done: true });
  held[0].resolve(first);
  await settle();
  held[1].resolve(afterWrite(first, { step: 'meet-team', done: true }));
  await settle();
  const title = host.querySelector('.gs-celebration-title');
  assert.ok(title);
  assert.equal(title.focused, true, 'the keyboard was left on a box that is gone');
});

test('a box pressed again while it is saved is sent once more after, and never taken from the keyboard', async () => {
  const { boxes, writes, held } = await mountHeld(THREE);
  boxes[0].tick();
  boxes[0].tick();
  assert.equal(writes.length, 1);
  assert.equal(boxes[0].checked, false);
  assert.ok(!boxes[0].disabled);
  held[0].resolve(afterWrite(THREE, { step: 'team-chat', done: true }));
  await settle();
  assert.deepEqual(writes.map((w) => w.body.done), [true, false]);
  held[1].resolve(THREE);
  await settle();
  assert.equal(boxes[0].checked, false);
});
