// The "Do this next" card, exercised as a person would use it.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/next_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/next.js'), 'utf8');

// --- the kit the component calls ------------------------------------------
//
// The kit writes down what the component sent, so a test can say what the
// server answered.
function makeKit(answer) {
  const written = [];
  return {
    written,
    getJSON(host, path) {
      if (path !== '/api/tasks/') {
        throw new Error('the component asked for something else: ' + path);
      }
      if (typeof answer === 'function') return Promise.resolve(answer(path));
      if (answer instanceof Error) return Promise.reject(answer);
      return Promise.resolve(answer);
    },
    request(host, method, path, body) {
      written.push({ method, path, body });
      return Promise.resolve({ status: 200, data: body });
    },
  };
}

// Mount the card and let it finish its work.
async function mount({ answer, canEdit = false } = {}) {
  const kit = makeKit(answer);
  const page = makePage({ source: SOURCE, name: 'next', kit });
  const Element = page.defined['volkit-do-this-next'];
  const host = new Element();
  host.dataset.up = 'http://testserver';

  // The section the card sits in, and the editor's dialog inside it. The
  // component looks for both.
  const section = page.document.createElement('section');
  section.className = 'next-section';
  const dialog = page.document.createElement('dialog');
  dialog.setAttribute('id', 'next-dialog');
  section.appendChild(dialog);
  section.appendChild(host);
  host.connectedCallback();

  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, kit, section };
}

// The rows of the list.
function rows(host) {
  return host.querySelectorAll('.next-item');
}

function rowOf(host, id) {
  return rows(host).find((r) => r.getAttribute('data-task') === String(id)) || null;
}

function buttonNamed(node, text) {
  return node.querySelectorAll('button').find((b) => b.textContent === text) || null;
}

function links(node) {
  return node.querySelectorAll('a');
}

function linkNamed(node, text) {
  return links(node).find((a) => a.textContent === text) || null;
}

async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

// --- the tasks the server sends -------------------------------------------

function aTask(over) {
  return Object.assign({
    id: 7,
    title: 'Write the report',
    description: 'His case has had no update since April.',
    team: 'Sudan team',
    tags: ['research'],
    minutes: 30,
    counts_toward_certificate: true,
    url: 'https://board.example/tasks/7',
    order: 1,
    active: true,
    claimed: false,
    claimed_by: null,
    completed: false,
    completed_by: null,
    page_url: 'http://testserver/tasks/7/',
  }, over);
}

function anAnswer(tasks, over) {
  return Object.assign({
    tasks,
    can_edit: false,
    help: null,
    board_url: '',
  }, over);
}

// --- the tests ------------------------------------------------------------

test('the card shows the tasks it is given', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]) });
  assert.equal(rows(host).length, 1);
  assert.equal(host.querySelector('.next-task-title').textContent, 'Write the report');
});

test('the task row links to the task`s own page', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]) });
  const open = linkNamed(host, 'open the task');
  assert.ok(open, 'there is no link to the task');
  assert.equal(open.href, 'http://testserver/tasks/7/');
});

test('a task with no page of its own has no link to open', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ page_url: '' })]) });
  assert.equal(linkNamed(host, 'open the task'), null, 'there is a link to the task');
});

test('a free task offers the claim button', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]) });
  const claim = buttonNamed(host, 'Claim this task');
  assert.ok(claim, 'there is no claim button');
});

test('claiming the task asks the server', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask()]) });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/tasks/7/claim/');
});

test('a task somebody else holds says who has it, with nothing to press', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed_by: { name: 'Sam Lee', is_you: false } })]),
  });
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'there is a claim button');
  const taken = host.querySelector('.next-taken');
  assert.ok(taken, 'the row does not say who has the task');
  assert.equal(taken.textContent, 'Taken by Sam Lee');
});

test('a task held by somebody with no name says another volunteer', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed_by: { name: '', is_you: false } })]),
  });
  const taken = host.querySelector('.next-taken');
  assert.ok(taken, 'the row does not say who has the task');
  assert.equal(taken.textContent, 'Taken by another volunteer');
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'there is a claim button');
});

test('the holder of a task can mark it as done', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  const done = buttonNamed(host, 'Mark as done');
  assert.ok(done, 'there is no done button');
});

test('marking the task as done asks the server', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  buttonNamed(host, 'Mark as done').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/tasks/7/complete/');
});

test('a task that is done says so, with nothing more to press', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed: true, completed: true })]),
  });
  assert.equal(buttonNamed(host, 'Mark as done'), null, 'there is a done button');
  const note = host.querySelector('.next-done-note');
  assert.ok(note, 'the row does not say the task is done');
  assert.equal(note.textContent, 'Done');
});

test('the holder of a task can let it go', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  const release = buttonNamed(host, 'release it');
  assert.ok(release, 'there is no release button');
  release.click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'DELETE');
  assert.equal(kit.written[0].path, '/api/tasks/7/claim/');
});

test('a task that is taken says so after the server refuses the claim', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask()]) });
  // The server refuses: somebody else got there first.
  kit.request = (h, method, path, body) => Promise.reject({
    status: 409,
    data: { claimed_by: { name: 'Sam Lee', is_you: false } },
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  const taken = host.querySelector('.next-taken');
  assert.ok(taken, 'the row does not say who has the task');
  assert.equal(taken.textContent, 'Taken by Sam Lee');
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'the claim button is still there');
});

test('the title of a task is written as text, never as markup', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ title: '<img src=x onerror=alert(1)>' })]),
  });
  const title = host.querySelector('.next-task-title');
  assert.equal(title.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(title.children.length, 0, 'the title was built as markup');
});

test('the file names no host of its own', () => {
  assert.ok(!SOURCE.includes('http://'), 'the file names a host');
  assert.ok(!SOURCE.includes('https://'), 'the file names a host');
});

test('the file writes no markup', () => {
  assert.ok(!SOURCE.includes('innerHTML'), 'the file writes markup');
  assert.ok(!SOURCE.includes('insertAdjacentHTML'), 'the file writes markup');
});
