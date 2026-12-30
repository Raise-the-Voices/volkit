// The task's own page: the row of actions under the facts.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/task_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { partsOf, makePage, element } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/task.js'), 'utf8');

// --- the kit the component calls ------------------------------------------
//
// The kit writes down what the component sent, so a test can say what the
// server answered.
function makeKit(answer) {
  const written = [];
  return {
    written,
    request(host, method, path, body) {
      written.push({ method, path, body });
      if (typeof answer === 'function') return answer(method, path, body);
      if (answer instanceof Error) return Promise.reject(answer);
      return Promise.resolve({ status: 200, data: answer || {} });
    },
    getJSON(host, path) {
      throw new Error('the component asked for something else: ' + path);
    },
  };
}

// --- the task's page, read again after a press ------------------------------
//
// After a press the component reads the task's own page again. The test says
// what that page holds now: the text of each part marked data-task-live, and
// the data-* attributes of the element on it (`facts`; null: the page offers
// no actions any more). The page is a tree of the same DOM the component
// builds in, so what the component asks of it is what a browser answers.
function freshPage({ live = { status: '' }, facts = {} } = {}) {
  const doc = element('html');
  for (const [name, text] of Object.entries(live)) {
    const slot = element('p');
    slot.setAttribute('data-task-live', name);
    slot.textContent = text;
    doc.appendChild(slot);
  }
  if (facts) {
    const actions = element('volkit-task-actions');
    Object.assign(actions.dataset, facts);
    doc.appendChild(actions);
  }
  return doc;
}

// The page the element stands on: the card, the parts a press changes, each a
// fact row or a line of its own, and the element under them.
function standOn(host, live) {
  const card = element('article', { classes: ['card', 'task-page'] });
  const slots = {};
  for (const [name, text] of Object.entries(live)) {
    const slot = element(name === 'status' || name === 'until' ? 'p' : 'dd');
    slot.setAttribute('data-task-live', name);
    slot.textContent = text;
    if (slot.tagName === 'DD') {
      const fact = element('div', { classes: ['task-fact'] });
      fact.hidden = !text;
      fact.appendChild(slot);
      card.appendChild(fact);
    } else {
      slot.hidden = !text;
      card.appendChild(slot);
    }
    slots[name] = slot;
  }
  card.appendChild(host);
  return slots;
}

// Mount the element and let it finish its work. `fresh` is what the task's page
// says when it is read again: a page, an Error, or a function that answers with
// one. Left out, the read never answers, and the test sees the press alone.
async function mount({ claimed = false, completed = false, holder = '', answer, capacity = 1, taken = 0, doneCount = 0, full = false, openToAll = false, due = '', overdue = false, pastDue = false, fresh, live } = {}) {
  const kit = makeKit(answer);
  const page = makePage({ source: SOURCE, name: 'task', kit });
  const read = [];
  page.context.fetch = (url, options) => {
    read.push({ url, options });
    if (fresh === undefined) return new Promise(() => {});
    const now = typeof fresh === 'function' ? fresh(read.length) : fresh;
    if (now instanceof Error) return Promise.reject(now);
    if (typeof now === 'number') return Promise.resolve({ ok: false, status: now });
    return Promise.resolve({ ok: true, status: 200, text: () => Promise.resolve(now) });
  };
  // The parser stands in for the browser's: the test's page is already a tree.
  page.context.DOMParser = class { parseFromString(text) { return text; } };
  const Element = page.defined['volkit-task-actions'];
  const host = new Element();
  const slots = live ? standOn(host, live) : {};
  host.dataset.up = 'http://testserver';
  host.dataset.taskId = '7';
  host.dataset.claimed = claimed ? '1' : '0';
  host.dataset.held = (claimed || holder) ? '1' : '0';
  host.dataset.completed = completed ? '1' : '0';
  host.dataset.holder = holder;
  host.dataset.capacity = String(capacity);
  host.dataset.taken = String(taken);
  host.dataset.doneCount = String(doneCount);
  host.dataset.full = full ? '1' : '0';
  if (openToAll) host.dataset.openToAll = '1';
  if (due) {
    host.dataset.due = due;
    host.dataset.overdue = overdue ? '1' : '0';
    host.dataset.pastDue = pastDue ? '1' : '0';
  }
  host.connectedCallback();
  // The kit arrives on its own promise.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, kit, read, slots, page };
}

// The row of buttons: the first child of the element.
function row(host) {
  return host.children[0];
}

function buttonNamed(host, text) {
  return row(host).children.find((b) => b.textContent === text) || null;
}

// Let the promises settle.
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
}

// --- the tests ------------------------------------------------------------

test('a free task offers the claim button', async () => {
  const { host } = await mount({});
  const claim = buttonNamed(host, 'Claim this task');
  assert.ok(claim, 'there is no claim button');
  assert.equal(claim.className, 'btn');
});

test('a task somebody else holds says who has it', async () => {
  const { host } = await mount({ holder: 'Sam Lee' });
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'there is a claim button');
  const taken = row(host).children[0];
  assert.equal(taken.className, 'next-taken');
  assert.equal(taken.textContent, 'Taken by Sam Lee');
});

test('claiming the task asks the server', async () => {
  const { host, kit } = await mount({});
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/tasks/7/claim/');
});

test('a claimed task is the holder`s, with a way to let it go', async () => {
  const { host } = await mount({ claimed: true });
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'there is a claim button');
  const release = buttonNamed(host, 'Let it go');
  assert.ok(release, 'there is no release button');
  assert.ok(release.className.includes('next-alt'), 'the release button is not a quiet button');
});

test('a task that is done has no way to let it go', async () => {
  const { host } = await mount({ claimed: true, completed: true });
  assert.equal(buttonNamed(host, 'Let it go'), null, 'there is a release button');
  assert.equal(row(host).children[0].textContent, 'Done');
});

test('a task another volunteer finished says who did it', async () => {
  const { host } = await mount({ holder: 'Sam Lee', completed: true });
  assert.equal(row(host).children[0].textContent, 'Done by Sam Lee');
});

test('the holder of a done task can take the done back', async () => {
  const { host, kit } = await mount({ claimed: true, completed: true });
  assert.equal(row(host).children[0].textContent, 'Done');
  assert.equal(buttonNamed(host, 'Let it go'), null);
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'DELETE');
  assert.equal(kit.written[0].path, '/api/tasks/7/complete/');
  assert.equal(host.children[1].textContent, 'The task is not marked as done any more.');
  assert.ok(buttonNamed(host, 'Let it go'));
  assert.ok(buttonNamed(host, 'I finished it'));
  assert.equal(buttonNamed(host, 'undo done'), null);
});

test('an undo the server refuses says so and keeps the state', async () => {
  for (const [status, words] of [[403, 'You cannot undo this.'], [500, 'The task was not changed.']]) {
    const { host, kit } = await mount({ claimed: true, completed: true });
    kit.request = () => Promise.reject({ status });
    buttonNamed(host, 'undo done').click();
    await settle();
    assert.equal(host.children[1].textContent, words);
    assert.ok(buttonNamed(host, 'undo done'), 'the state changed');
  }
});

test('a task another volunteer finished has no undo button', async () => {
  const { host } = await mount({ holder: 'Sam Lee', completed: true });
  assert.equal(buttonNamed(host, 'undo done'), null);
});

test('letting the task go asks the server', async () => {
  const { host, kit } = await mount({ claimed: true });
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'DELETE');
  assert.equal(kit.written[0].path, '/api/tasks/7/claim/');
});

test('the holder can mark the task as done', async () => {
  const { host } = await mount({ claimed: true });
  const done = buttonNamed(host, 'I finished it');
  assert.ok(done, 'there is no done button');
  assert.equal(done.className, 'btn next-done');
});

test('marking the task as done asks the server', async () => {
  const { host, kit } = await mount({ claimed: true });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/tasks/7/complete/');
});

test('a task that is done says so, and offers nothing more', async () => {
  const { host } = await mount({ claimed: true, completed: true });
  assert.equal(buttonNamed(host, 'I finished it'), null, 'there is a done button');
  const note = row(host).children.find((n) => n.className === 'next-done-note');
  assert.ok(note, 'there is no note');
  assert.equal(note.textContent, 'Done');
});

test('a task that is taken says who has it and drops the claim button', async () => {
  const { host } = await mount({
    answer: () => Promise.reject({
      status: 409,
      data: { detail: 'This task is taken by another volunteer.', claimed_by: { name: 'Sam Lee' } },
    }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'the claim button is still there');
  const taken = row(host).children[0];
  assert.equal(taken.className, 'next-taken');
  assert.equal(taken.textContent, 'Taken by Sam Lee');
});

test('a task that is taken by somebody with no name says another volunteer', async () => {
  const { host } = await mount({
    answer: () => Promise.reject({
      status: 409,
      data: { claimed_by: { name: '' } },
    }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  const taken = row(host).children[0];
  assert.equal(taken.textContent, 'Taken by another volunteer');
});

test('the holder`s name is written as text, never as markup', async () => {
  const { host } = await mount({ holder: '<img src=x onerror=alert(1)>' });
  const taken = row(host).children[0];
  assert.equal(taken.textContent, 'Taken by <img src=x onerror=alert(1)>');
  assert.equal(taken.children.length, 0, 'the name was built as markup');
});

test('the file names no host of its own', () => {
  assert.ok(!SOURCE.includes('http://'), 'the file names a host');
  assert.ok(!SOURCE.includes('https://'), 'the file names a host');
});

test('the file writes no markup', () => {
  assert.ok(!SOURCE.includes('innerHTML'), 'the file writes markup');
  assert.ok(!SOURCE.includes('insertAdjacentHTML'), 'the file writes markup');
});

test('connecting the element a second time keeps what the volunteer has done since the page was written', async () => {
  const { host } = await mount({ answer: { claimed: true } });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  const before = row(host).children.map((b) => b.textContent).join('|');
  assert.ok(!before.includes('Claim this task'), 'the claim was not taken');
  // A node that moves on the page is connected again; the data-* attributes
  // still say the task is free.
  host.connectedCallback();
  await settle();
  assert.equal(row(host).children.map((b) => b.textContent).join('|'), before, 'a reconnect put the old buttons back');
});


// --- A task of several places -------------------------------------------------

const note = (host) => row(host).children.find((n) => n.className === 'task-places') || null;

test('a task of one place has no count', async () => {
  const { host } = await mount({ taken: 1, holder: 'Sam Lee' });
  assert.equal(note(host), null);
});

test('a task of several places says how many are taken and done', async () => {
  const { host } = await mount({ capacity: 5, taken: 3, doneCount: 2 });
  assert.equal(note(host).textContent, '3 of 5 taken \u00b7 2 done');
  assert.ok(buttonNamed(host, 'Claim this task'));
});

test('a full group task has a disabled Full and names nobody', async () => {
  const { host } = await mount({ capacity: 3, taken: 3, full: true });
  assert.equal(buttonNamed(host, 'Claim this task'), null);
  assert.equal(buttonNamed(host, 'Full').disabled, true);
  assert.equal(row(host).children.find((n) => n.className === 'next-taken'), undefined);
});

test('taking a place moves the count, and letting go moves it back', async () => {
  const { host } = await mount({ capacity: 2, taken: 1 });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(note(host).textContent, '2 of 2 taken');
  assert.ok(buttonNamed(host, 'I finished it'));
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(note(host).textContent, '1 of 2 taken');
  assert.ok(buttonNamed(host, 'Claim this task'));
});

test('a place that went meanwhile turns the button to Full', async () => {
  const { host } = await mount({
    capacity: 2, taken: 1,
    answer: () => Promise.reject({ status: 409, data: { full: true, taken: 2, capacity: 2 } }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(note(host).textContent, '2 of 2 taken');
  assert.equal(buttonNamed(host, 'Full').disabled, true);
});


// --- The deadline ---------------------------------------------------------------

const dueNote = (host) => row(host).children.find((n) => n.className === 'task-due') || null;

test('a task with no date draws no deadline', async () => {
  const { host } = await mount({});
  assert.equal(dueNote(host), null);
});

test('a task with a day says when it is due', async () => {
  const { host } = await mount({ due: '2027-01-14' });
  assert.equal(dueNote(host).children[0].textContent, 'Due 14 Jan 2027');
  assert.equal(dueNote(host).children.length, 1, 'no Overdue label');
});

test('an overdue task says Overdue beside the day and keeps its claim button', async () => {
  const { host } = await mount({ due: '2026-12-01', overdue: true, pastDue: true });
  assert.equal(dueNote(host).children[1].textContent, 'Overdue');
  assert.ok(buttonNamed(host, 'Claim this task'));
});

test('finishing drops Overdue and undoing brings it back', async () => {
  const { host } = await mount({ claimed: true, due: '2026-12-01', overdue: true, pastDue: true });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(dueNote(host).children.length, 1);
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.equal(dueNote(host).children[1].textContent, 'Overdue');
});

test('a task finished by another volunteer is not overdue', async () => {
  const { host } = await mount({ holder: 'Sam Lee', completed: true, due: '2026-12-01', overdue: false, pastDue: true });
  assert.equal(dueNote(host).children.length, 1);
});


// --- The page after a press -------------------------------------------------------
//
// The sentences above the buttons are the server's. After a press the element
// reads the task's page again and copies them, so the page is true without a
// reload.

const FREE = { status: 'Free. Nobody has taken this task on.', until: '', took: '', finished: '', certificate: 'Counts toward your Case Advocate certificate — 2 points to Silver' };

test('claiming reads the page again and copies what it says now', async () => {
  const { host, read, slots } = await mount({
    live: FREE,
    fresh: freshPage({
      live: { status: 'You have this task.', until: 'Yours until 27 Dec 2026. After that it is free for others.', took: '22 Dec 2026, 14:05', finished: '', certificate: FREE.certificate },
      facts: { claimed: '1', held: '1', completed: '0', capacity: '1', taken: '1', doneCount: '0', full: '0' },
    }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(read.length, 1);
  assert.equal(read[0].url, 'http://testserver/tasks/7/');
  assert.equal(read[0].options.credentials, 'include');
  assert.equal(slots.status.textContent, 'You have this task.');
  assert.equal(slots.until.textContent, 'Yours until 27 Dec 2026. After that it is free for others.');
  assert.equal(slots.until.hidden, false);
  assert.equal(slots.took.textContent, '22 Dec 2026, 14:05');
  assert.equal(slots.took.parentNode.hidden, false, 'the row of the fact stayed hidden');
  assert.equal(slots.finished.parentNode.hidden, true);
  // The message of the press is still said.
  assert.equal(host.children[1].textContent, 'The task is yours.');
  assert.equal(host.children[1].getAttribute('role'), 'status');
});

test('marking it done brings the finish and the certificate`s count', async () => {
  const { host, slots } = await mount({
    claimed: true,
    live: { ...FREE, status: 'You have this task.', took: '22 Dec 2026, 14:05' },
    fresh: freshPage({
      live: { status: 'You finished this task.', until: '', took: '22 Dec 2026, 14:05', finished: '22 Dec 2026, 14:09', certificate: 'Counts toward your Case Advocate certificate — 1 point to Silver' },
      facts: { claimed: '1', held: '1', completed: '1', capacity: '1', taken: '1', doneCount: '1', full: '0' },
    }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(slots.status.textContent, 'You finished this task.');
  assert.equal(slots.finished.textContent, '22 Dec 2026, 14:09');
  assert.equal(slots.finished.parentNode.hidden, false);
  assert.equal(slots.certificate.textContent, 'Counts toward your Case Advocate certificate — 1 point to Silver');
  assert.ok(buttonNamed(host, 'undo done'));
});

test('undoing a done takes the finish off the page', async () => {
  const { host, slots } = await mount({
    claimed: true, completed: true,
    live: { ...FREE, status: 'You finished this task.', took: '22 Dec 2026, 14:05', finished: '22 Dec 2026, 14:09' },
    fresh: freshPage({
      live: { status: 'You have this task.', until: 'Yours until 27 Dec 2026. After that it is free for others.', took: '22 Dec 2026, 14:05', finished: '', certificate: FREE.certificate },
      facts: { claimed: '1', held: '1', completed: '0', capacity: '1', taken: '1', doneCount: '0', full: '0' },
    }),
  });
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.equal(slots.status.textContent, 'You have this task.');
  assert.equal(slots.finished.textContent, '');
  assert.equal(slots.finished.parentNode.hidden, true, 'the finish is still on the page');
  assert.equal(slots.took.parentNode.hidden, false);
  assert.ok(buttonNamed(host, 'I finished it'));
});

test('letting go clears the reader`s own facts', async () => {
  const { host, slots } = await mount({
    claimed: true,
    live: { ...FREE, status: 'You have this task.', until: 'Yours until 27 Dec 2026. After that it is free for others.', took: '22 Dec 2026, 14:05' },
    fresh: freshPage({ live: FREE, facts: { claimed: '0', held: '0', completed: '0', capacity: '1', taken: '0', doneCount: '0', full: '0' } }),
  });
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(slots.status.textContent, FREE.status);
  assert.equal(slots.until.hidden, true);
  assert.equal(slots.took.parentNode.hidden, true);
});

test('the counts of a task of several places follow the page, not the press', async () => {
  // Two others took a place while this page was open.
  const { host } = await mount({
    capacity: 5, taken: 1,
    live: { status: 'There is room: you can take this task.' },
    fresh: freshPage({
      live: { status: 'You have this task.' },
      facts: { claimed: '1', held: '0', completed: '0', capacity: '5', taken: '4', doneCount: '1', full: '0' },
    }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(note(host).textContent, '4 of 5 taken \u00b7 1 done');
});

test('a claim somebody else won brings their name to the page`s own sentence', async () => {
  const { host, slots } = await mount({
    live: FREE,
    answer: () => Promise.reject({ status: 409, data: { claimed_by: { name: 'Sam Lee' } } }),
    fresh: freshPage({
      live: { ...FREE, status: 'Taken by Sam Lee.' },
      facts: { claimed: '0', held: '1', holder: 'Sam Lee', completed: '0', capacity: '1', taken: '1', doneCount: '0', full: '0' },
    }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(slots.status.textContent, 'Taken by Sam Lee.');
  assert.equal(row(host).children[0].textContent, 'Taken by Sam Lee');
});

test('a refusal that changed nothing reads nothing again', async () => {
  const { host, read } = await mount({
    live: FREE,
    answer: () => Promise.reject({ status: 429, data: { detail: 'You have taken your 1 task for today.' } }),
    fresh: freshPage({ live: FREE }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(read.length, 0);
  assert.equal(host.children[1].textContent, 'You have taken your 1 task for today.');
});

test('a page that offers no actions any more takes the buttons away', async () => {
  const { host, slots } = await mount({
    claimed: true,
    live: { status: 'You have this task.' },
    fresh: freshPage({ live: { status: 'This task is archived. You finished this task.' }, facts: null }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(slots.status.textContent, 'This task is archived. You finished this task.');
  assert.equal(row(host).children.length, 0);
});

test('a page that cannot be read again keeps the buttons true and says to reload', async () => {
  for (const fresh of [new Error('offline'), 500, freshPage({ live: {} })]) {
    const { host, slots } = await mount({ live: FREE, fresh });
    buttonNamed(host, 'Claim this task').click();
    await settle();
    assert.ok(buttonNamed(host, 'I finished it'), 'the press was lost');
    assert.equal(host.children[1].textContent, 'The task is yours. Reload the page to see it above.');
    assert.equal(slots.status.textContent, FREE.status);
  }
});

test('only the newest read of the page counts', async () => {
  let late;
  const { host, slots } = await mount({
    claimed: true,
    live: { status: 'You have this task.' },
    fresh: (turn) => (turn === 1
      ? new Promise((resolve) => { late = resolve; })
      : freshPage({ live: { status: 'You have this task.' }, facts: { claimed: '1', held: '1', completed: '0', capacity: '1' } })),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  buttonNamed(host, 'undo done').click();
  await settle();
  late(freshPage({ live: { status: 'You finished this task.' }, facts: { claimed: '1', held: '1', completed: '1', capacity: '1' } }));
  await settle();
  assert.equal(slots.status.textContent, 'You have this task.');
  assert.ok(buttonNamed(host, 'I finished it'));
});

test('the page`s words are copied as text, never as markup', async () => {
  const { host, slots } = await mount({
    live: FREE,
    fresh: freshPage({ live: { ...FREE, status: 'Taken by <img src=x onerror=alert(1)>.' }, facts: {} }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(slots.status.textContent, 'Taken by <img src=x onerror=alert(1)>.');
  assert.equal(slots.status.children.length, 0);
  assert.ok(!/importNode|adoptNode|cloneNode|outerHTML/.test(SOURCE), 'a node of the read page was put on this one');
});


// --- One name for one act ---------------------------------------------------------
//
// The list on the dashboard and the task's own page offer the same acts, so a
// volunteer reads the same words on both.

const LIST = partsOf('next');

test('the page names its actions with the list`s own words', async () => {
  const open = await mount({ claimed: true });
  const done = await mount({ claimed: true, completed: true });
  const free = await mount({});
  const full = await mount({ capacity: 2, taken: 2, full: true });
  const words = [open, done, free, full]
    .flatMap(({ host }) => row(host).children.filter((n) => n.tagName === 'BUTTON'))
    .map((button) => button.textContent);
  assert.deepEqual(words, ['I finished it', 'Let it go', 'undo done', 'Claim this task', 'Full']);
  for (const word of words) {
    assert.ok(LIST.includes("'" + word + "'"), 'the list has no "' + word + '"');
  }
});

test('the old names are gone from the page', () => {
  assert.ok(!SOURCE.includes("'Mark as done'"));
  assert.ok(!SOURCE.includes("'release it'"));
});


// --- The points in the nav bar ---------------------------------------------

const pointsSaid = (page) => page.document.said
  .filter((event) => /:changed$/.test(event.type) && event.detail.type === 'points').length;

test('finishing the task says the points changed, so the bar reads them again', async () => {
  const { host, page } = await mount({ claimed: true });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(pointsSaid(page), 1);
});

test('taking the finish back says the points changed', async () => {
  const { host, page } = await mount({ claimed: true, completed: true });
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.equal(pointsSaid(page), 1);
});

test('a claim says nothing of the points', async () => {
  const { host, page } = await mount({});
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(pointsSaid(page), 0);
});


// --- A task that is open to everyone -------------------------------------------

test('a task open to everyone says nothing of places', async () => {
  const { host } = await mount({ capacity: 500, taken: 0, openToAll: true });
  assert.equal(note(host), null);
  assert.ok(buttonNamed(host, 'Claim this task'));
});

test('a task open to everyone says nothing of places once it is taken and done', async () => {
  const { host } = await mount({ capacity: 500, taken: 3, doneCount: 1, claimed: true, completed: true, openToAll: true });
  assert.equal(note(host), null);
});

test('a task open to everyone still says Full if it ever fills', async () => {
  const { host } = await mount({ capacity: 500, taken: 500, full: true, openToAll: true });
  assert.equal(buttonNamed(host, 'Full').disabled, true);
  assert.equal(note(host), null);
});

test('a page that says nothing of it keeps the count, whatever the number', async () => {
  // The rule is the server's: no number is written in this file.
  const { host } = await mount({ capacity: 500, taken: 2 });
  assert.equal(note(host).textContent, '2 of 500 taken');
  assert.equal(/\b500\b/.test(SOURCE), false, 'the file holds a number of its own');
});

test('a step whose event is over says that, and is not called full', async () => {
  const over = 'This event is over; the task is closed.';
  const { host } = await mount({
    capacity: 500, openToAll: true, answer: () => Promise.reject({ status: 409, data: { detail: over } }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(host.children[1].textContent, over);
  assert.equal(buttonNamed(host, 'Full'), null);
});

test('a finish refused because the claim ran out says why, and the page is read again', async () => {
  const { host, read } = await mount({
    claimed: true, answer: () => Promise.reject({ status: 403, data: {} }),
    fresh: freshPage({ facts: { claimed: '0', held: '0', completed: '0' } }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  await settle();
  assert.match(host.children[1].textContent, /^You no longer hold this task/);
  assert.equal(read.length, 1);
  assert.ok(buttonNamed(host, 'Claim this task'));
});
