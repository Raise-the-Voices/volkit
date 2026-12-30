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
import { makePage, importing, partsOf, withImport } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DOOR = readFileSync(join(ROOT, 'dashboard/static/next.js'), 'utf8');
const SOURCE = partsOf('next');

// --- the kit the component calls ------------------------------------------
//
// The kit writes down what the component sent, so a test can say what the
// server answered.
function makeKit(answer, respond) {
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
      if (respond) return respond({ method, path, body });
      return Promise.resolve({ status: 200, data: body });
    },
  };
}

// Mount the card and let it finish its work.
//
// With `banded`, the card is in a grid with the band's own row above it, and
// the editor's button is on that row: the band names the card it heads, and
// the card finds its band that way.
async function mount({ answer, canEdit = false, banded = false, respond = null } = {}) {
  const kit = makeKit(answer, respond);
  const page = makePage({ source: withImport(SOURCE), name: 'next', kit });
  const Element = page.defined['volkit-do-this-next'];
  const host = new Element();
  host.dataset.up = 'http://testserver';

  // The section the card sits in, and the editor's dialog inside it. The
  // component looks for both.
  const section = page.document.createElement('section');
  section.className = 'next-section';
  section.setAttribute('data-card', 'do-this-next');
  const dialog = page.document.createElement('dialog');
  dialog.setAttribute('id', 'next-dialog');
  // The form inside the dialog, with the parts the editor's opening needs.
  const form = page.document.createElement('form');
  form.setAttribute('id', 'next-form');
  const fields = page.document.createElement('div');
  fields.className = 'next-fields';
  const actions = page.document.createElement('div');
  actions.className = 'next-dialog-actions';
  const remove = page.document.createElement('button');
  remove.setAttribute('data-next-delete', '');
  remove.hidden = true;
  const confirm = page.document.createElement('div');
  confirm.setAttribute('data-next-confirm', '');
  confirm.hidden = true;
  const title = page.document.createElement('input');
  title.setAttribute('name', 'title');
  fields.appendChild(title);
  const capacity = page.document.createElement('input');
  capacity.setAttribute('name', 'capacity');
  fields.appendChild(capacity);
  const points = page.document.createElement('input');
  points.setAttribute('name', 'points');
  fields.appendChild(points);
  const goodFirst = page.document.createElement('input');
  goodFirst.setAttribute('name', 'good_first');
  goodFirst.checked = false;
  fields.appendChild(goodFirst);
  const dueOn = page.document.createElement('input');
  dueOn.setAttribute('name', 'due_on');
  fields.appendChild(dueOn);
  actions.appendChild(remove);
  form.appendChild(fields);
  form.appendChild(actions);
  form.appendChild(confirm);
  dialog.appendChild(form);
  section.appendChild(dialog);
  section.appendChild(host);

  let band = null;
  if (banded) {
    // The grid, and the band's row above the section. The band's row holds no
    // button: the button is in the section, on the row that carries the
    // band's name.
    const grid = page.document.createElement('div');
    band = page.document.createElement('section');
    band.className = 'dash-band';
    grid.appendChild(band);
    grid.appendChild(section);
  }
  const add = page.document.createElement('button');
  add.setAttribute('data-next-add', '');
  add.textContent = '+ Add a task';
  section.appendChild(add);

  host.connectedCallback();

  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, kit, section, band, page };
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
    id: 'local:7',
    title: 'Write the report',
    description: 'His case has had no update since April.',
    team: 'Sudan team',
    tags: ['research'],
    minutes: 30,
    certificate: 'case-advocate',
    certificate_name: 'Case Advocate',
    url: 'https://board.example/tasks/7',
    order: 1,
    active: true,
    claimed: false,
    claimed_by: null,
    completed: false,
    completed_by: null,
    page_url: 'http://testserver/tasks/7/',
    capacity: 1,
    points: 1,
    due_on: null,
    overdue: false,
    past_due: false,
    taken: 0,
    done_count: 0,
    full: false,
  }, over);
}

// A task from the board: read here, acted on there.
function aBoardTask(over) {
  return Object.assign({
    id: 'board:sudan:task:4',
    source: 'board',
    kind: 'task',
    title: 'confirm with Jihad',
    description: '',
    status: 'New',
    is_closed: false,
    finished_date: '',
    assignee: { name: '', initials: '' },
    tags: [],
    story_ref: 1,
    story_subject: 'Create cal event',
    project_slug: 'sudan',
    project_name: 'Sudan',
    modified_date: '2026-05-17T20:50:08.929Z',
    url: 'https://tasks.example/project/sudan/task/4',
  }, over);
}

// What the server says when it refuses a write: the kit rejects with the status.
function refused(status, data) {
  return Promise.reject(Object.assign(new Error('http ' + status), { status, data }));
}

function anAnswer(tasks, over) {
  return Object.assign({
    tasks,
    board_tasks: [],
    can_edit: false,
    help: null,
    board_url: '',
  }, over);
}

// --- the help line ---------------------------------------------------------

test('the help line names who to ask and links the chat', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], {
      help: { name: 'amebo', chat_url: 'https://help.example/chat' },
    }),
  });
  const line = host.querySelector('.next-help');
  assert.ok(line, 'there is no help line');
  assert.ok(line.text.includes('@amebo'), 'the help line does not name who to ask');
  const link = linkNamed(line, '@amebo');
  assert.ok(link, 'the name is not linked');
  assert.equal(link.href, 'https://help.example/chat');
});

test('the help line is there with no chat to link', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { help: { name: 'amebo', chat_url: '' } }),
  });
  const line = host.querySelector('.next-help');
  assert.ok(line, 'there is no help line');
  assert.ok(line.text.includes('@amebo'), 'the help line does not name who to ask');
});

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
  const done = buttonNamed(host, 'I finished it');
  assert.ok(done, 'there is no done button');
});

test('marking the task as done asks the server', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/tasks/7/complete/');
});

test('a task that is done says so, with nothing more to press', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed: true, completed: true })]),
  });
  assert.equal(buttonNamed(host, 'I finished it'), null, 'there is a done button');
  const note = host.querySelector('.next-done-note');
  assert.ok(note, 'the row does not say the task is done');
  assert.equal(note.textContent, 'Done');
});

test('the holder of a task can let it go', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  const release = buttonNamed(host, 'Let it go');
  assert.ok(release, 'there is no release button');
  release.click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'DELETE');
  assert.equal(kit.written[0].path, '/api/tasks/7/claim/');
});

test('a task another volunteer finished says who did it, not who took it', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({
      claimed_by: { name: 'Sam Lee', is_you: false },
      completed: true,
      completed_by: { name: 'Sam Lee', is_you: false },
    })]),
  });
  const note = host.querySelector('.next-done-note');
  assert.ok(note, 'the row does not say the task is done');
  assert.equal(note.textContent, 'Done by Sam Lee');
  assert.equal(host.querySelector('.next-taken'), null, 'the row still says taken');
  assert.equal(buttonNamed(host, 'Claim this task'), null);
  assert.equal(buttonNamed(host, 'Let it go'), null);
});

test('a task another volunteer finished with no name says only done', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({
      claimed_by: { name: '', is_you: false },
      completed: true,
      completed_by: { name: '', is_you: false },
    })]),
  });
  assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
});

test('the holder of a done task has no release button and keeps the done note', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed: true, completed: true })]),
  });
  assert.equal(buttonNamed(host, 'Let it go'), null, 'there is a release button');
  assert.equal(host.querySelector('.next-release'), null);
  assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
});

test('after marking a task as done the release button goes', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  assert.ok(buttonNamed(host, 'Let it go'), 'there is no release button to begin with');
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(buttonNamed(host, 'Let it go'), null, 'the release button stayed');
  assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
});

test('a release the server refuses as done says so and keeps the state', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  kit.request = () => Promise.reject({ status: 409, data: { completed: 'True' } });
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(host.status.textContent, 'The task is done and stays done.');
  assert.ok(buttonNamed(host, 'I finished it'), 'the state changed in memory');
  assert.ok(buttonNamed(host, 'Claimed by you'));
});

test('the browser keeps the order it is given', async () => {
  const { host } = await mount({
    answer: anAnswer([
      aTask({ id: 'local:1', title: 'First done', claimed_by: { name: 'S', is_you: false },
              completed: true, completed_by: { name: 'S', is_you: false } }),
      aTask({ id: 'local:2', title: 'Second open' }),
    ]),
  });
  const titles = host.querySelectorAll('.next-task-title').map((t) => t.textContent);
  assert.deepEqual(titles, ['First done', 'Second open']);
});

test('the holder of a done task can take the done back', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([aTask({ claimed: true, completed: true, completed_by: { name: 'Me', is_you: true } })]),
  });
  assert.ok(buttonNamed(host, 'undo done'), 'there is no undo button');
  assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
  assert.equal(buttonNamed(host, 'Let it go'), null);
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'DELETE');
  assert.equal(kit.written[0].path, '/api/tasks/7/complete/');
  assert.equal(host.status.textContent, 'The task is not marked as done any more.');
  assert.ok(buttonNamed(host, 'Let it go'), 'no release after the undo');
  assert.ok(buttonNamed(host, 'I finished it'), 'no done button after the undo');
  assert.equal(buttonNamed(host, 'undo done'), null, 'the undo stayed');
});

test('an undo the server refuses says so and keeps the state', async () => {
  for (const [status, words] of [[403, 'You cannot undo this.'], [500, 'The task was not changed.']]) {
    const { host, kit } = await mount({ answer: anAnswer([aTask({ claimed: true, completed: true })]) });
    kit.request = () => Promise.reject({ status });
    buttonNamed(host, 'undo done').click();
    await settle();
    assert.equal(host.status.textContent, words);
    assert.ok(host.status.classList.contains('next-status-error'));
    assert.ok(buttonNamed(host, 'undo done') || host.querySelector('.next-undo'), 'the state changed');
    assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
  }
});

test('a row seen by someone else never has the undo button', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed_by: { name: 'Sam', is_you: false }, completed: true,
                              completed_by: { name: 'Sam', is_you: false } })]),
  });
  assert.equal(buttonNamed(host, 'undo done'), null);
});

// The chips of the first row's meta line, in order.
function chipsOf(host) {
  return host.querySelectorAll('.next-chip').map((c) => c.textContent);
}

test('a board row says its kind and its project first', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [
    aBoardTask({ kind: 'story', project_name: 'Speaker Series' }),
  ] }) });
  assert.equal(chipsOf(host)[0], 'Story · Speaker Series');
  const { host: other } = await mount({ answer: anAnswer([], { board_tasks: [
    aBoardTask({ kind: 'task', project_name: 'Sudan' }),
  ] }) });
  assert.equal(chipsOf(other)[0], 'Task · Sudan');
});

test('a board row with no project says only its kind', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [
    aBoardTask({ kind: 'story', project_name: '' }),
  ] }) });
  assert.equal(chipsOf(host)[0], 'Story');
});

test('a board row with no kind has no kind chip, even with a project', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [
    aBoardTask({ kind: '', project_name: 'Sudan', status: 'New' }),
  ] }) });
  const chips = chipsOf(host);
  assert.equal(chips[0], 'New');
  assert.ok(!chips.some((c) => c.includes('Sudan')), 'the project is alone in a chip');
});

test('a task of this app`s own has no kind or project chip', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]) });
  const chips = chipsOf(host);
  assert.ok(!chips.some((c) => c.includes('·')), 'a local row has a kind chip');
});

test('the kind and the project are written as text, never as markup', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [
    aBoardTask({ kind: 'story', project_name: '<b>x</b>' }),
  ] }) });
  const first = host.querySelectorAll('.next-chip')[0];
  assert.equal(first.textContent, 'Story · <b>x</b>');
  assert.equal(first.children.length, 0, 'the chip was built as markup');
});

test('the rows keep the order they are given, board and local alike', async () => {
  const { host } = await mount({ answer: anAnswer(
    [aTask({ id: 'local:1', title: 'L-one' }), aTask({ id: 'local:2', title: 'L-two' })],
    { board_tasks: [aBoardTask({ id: 'board:s:task:9', title: 'B-nine' }),
                    aBoardTask({ id: 'board:s:task:2', title: 'B-two' })] }) });
  const titles = host.querySelectorAll('.next-task-title').map((t) => t.textContent);
  assert.deepEqual(titles, ['B-nine', 'B-two', 'L-one', 'L-two']);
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

test('the file the page loads fetches the element and tells it where it was served from', async () => {
  const src = 'http://testserver/static/next.3f2a.js';
  const asked = [];
  const mounted = [];
  const load = (url) => { asked.push(url); return Promise.resolve({ mount: (here) => mounted.push(here) }); };
  new Function('document', 'URL', 'load', DOOR.replace('import(', 'load('))({ currentScript: { src } }, URL, load);
  await Promise.resolve();
  assert.deepEqual(asked, ['http://testserver/static/next/element.mjs']);
  assert.deepEqual(mounted, [src]);
});

test('the file names no host of its own', () => {
  assert.ok(!SOURCE.includes('http://'), 'the file names a host');
  assert.ok(!SOURCE.includes('https://'), 'the file names a host');
});

test('the file writes no markup', () => {
  assert.ok(!SOURCE.includes('innerHTML'), 'the file writes markup');
  assert.ok(!SOURCE.includes('insertAdjacentHTML'), 'the file writes markup');
});

// --- the two lists ---------------------------------------------------------

test('the two lists are under headings of their own', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { board_tasks: [aBoardTask()] }),
  });
  const headings = host.querySelectorAll('.next-group-label');
  assert.equal(headings.length, 2, 'the two lists are not under headings of their own');
  assert.equal(headings[0].textContent, 'From the task board');
  assert.equal(headings[1].textContent, 'Added here');
});

test('the board`s tasks are the first list, and this app`s own the second', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { board_tasks: [aBoardTask()] }),
  });
  const groups = host.querySelectorAll('.next-group');
  assert.ok(groups[0].classList.contains('next-group-board'), 'the board`s tasks are not first');
  assert.ok(groups[1].classList.contains('next-group-local'), 'this app`s own are not second');
  assert.equal(groups[0].querySelector('.next-task-title').textContent, 'confirm with Jihad');
  assert.equal(groups[1].querySelector('.next-task-title').textContent, 'Write the report');
});

test('a task from the board has nothing to press', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask()] }),
  });
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'there is a claim button');
  assert.equal(buttonNamed(host, 'I finished it'), null, 'there is a done button');
  assert.equal(buttonNamed(host, 'Edit this task'), null, 'there is an edit button');
  assert.equal(linkNamed(host, 'open the task'), null, 'there is a link to a task of this app`s own');
});

test('a task from the board says what the board says', async () => {
  const { host } = await mount({
    answer: anAnswer([], {
      board_tasks: [aBoardTask({
        status: 'In progress',
        assignee: { name: 'Aya Ahmad', initials: 'AA' },
        tags: ['writing'],
        story_subject: 'Create cal event',
      })],
    }),
  });
  const facts = host.querySelector('.next-meta');
  assert.ok(facts, 'the row does not say what the board says');
  const chips = facts.querySelectorAll('.next-chip').map((c) => c.textContent);
  assert.ok(chips.includes('In progress'), 'the status is not shown');
  assert.ok(chips.includes('With Aya Ahmad'), 'the holder is not shown');
  assert.ok(chips.includes('writing'), 'the tags are not shown');
  assert.ok(chips.includes('Part of: Create cal event'), 'the story is not shown');
});

test('a task nobody has yet says so', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask()] }),
  });
  const chips = host.querySelectorAll('.next-chip').map((c) => c.textContent);
  assert.ok(chips.includes('Nobody yet'), 'the row does not say that nobody has it');
});

test('a board row the reader has claimed here does not say nobody has it', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({
      claim: { id: 3, holder: 'Maya', mine: true, done: false }, points: 1 })] }),
  });
  const chips = host.querySelectorAll('.next-chip').map((c) => c.textContent);
  assert.equal(chips.includes('Nobody yet'), false, 'the row says nobody beside "Claimed by you"');
  assert.ok(buttonNamed(host, 'Claimed by you'));
});

test('a board row somebody else claimed here does not say nobody has it', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({
      claim: { id: null, holder: 'Omar', mine: false, done: false }, points: 1 })] }),
  });
  const chips = host.querySelectorAll('.next-chip').map((c) => c.textContent);
  assert.equal(chips.includes('Nobody yet'), false);
});

test('a claimed board row still names the person the board gives it to', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({
      assignee: { name: 'Maya', initials: 'M' },
      claim: { id: 3, holder: 'Maya', mine: true, done: false }, points: 1 })] }),
  });
  const chips = host.querySelectorAll('.next-chip').map((c) => c.textContent);
  assert.ok(chips.includes('With Maya'));
});

test('claiming a board row takes "Nobody yet" off it', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({ claim: null, points: 1 })] }),
    respond: () => Promise.resolve({ status: 201, data: { id: 9, holder: 'Maya', done: false } }),
  });
  assert.ok(host.querySelectorAll('.next-chip').map((c) => c.textContent).includes('Nobody yet'));
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(host.querySelectorAll('.next-chip').map((c) => c.textContent).includes('Nobody yet'), false);
});

test('a task from the board opens on the board', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask()], board_url: 'https://tasks.example' }),
  });
  const open = linkNamed(host, 'Open it on the task board');
  assert.ok(open, 'there is no link to the board');
  assert.equal(open.href, 'https://tasks.example/project/sudan/task/4');
});

test('a task from the board opens at its own page on the board', async () => {
  // The board holds the task, so the row points there: the work is done where
  // the task lives.
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask()] }),
  });
  const open = linkNamed(host, 'Open it on the task board');
  assert.ok(open, 'there is no link to the board');
  assert.equal(open.href, 'https://tasks.example/project/sudan/task/4');
});

test('a task from the board with no page of its own opens the board', async () => {
  const { host } = await mount({
    answer: anAnswer([], {
      board_tasks: [aBoardTask({ url: '' })],
      board_url: 'https://tasks.example',
    }),
  });
  const open = linkNamed(host, 'Open it on the task board');
  assert.ok(open, 'there is no link to the board');
  assert.equal(open.href, 'https://tasks.example');
});

test('a task from the board shows what the board says it is', async () => {
  const { host } = await mount({
    answer: anAnswer([], {
      board_tasks: [aBoardTask({ description: 'Ask the team what is needed.' })],
    }),
  });
  const why = host.querySelector('.next-task-why');
  assert.ok(why, 'the row does not say what the task is');
  assert.equal(why.textContent, 'Ask the team what is needed.');
});

test('an address in a description is a link in a tab of its own, and the words stay text', async () => {
  const words = 'Read <b>this</b>: https://example.org/brief. Then javascript:alert(1)';
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({ description: words })] }),
  });
  const why = host.querySelector('.next-task-why');
  const links = why.querySelectorAll('a');
  assert.equal(links.length, 1);
  assert.equal(links[0].href, 'https://example.org/brief');
  assert.equal(links[0].textContent, 'https://example.org/brief');
  assert.equal(links[0].target, '_blank');
  assert.equal(links[0].rel, 'noopener noreferrer');
  assert.equal(why.querySelector('b'), null, 'markup was made of the words');
});

test('a task from the board with nothing written about it says nothing', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({ description: '' })] }),
  });
  assert.equal(host.querySelector('.next-task-why'), null, 'the row says something');
});

test('a task from the board has no link when neither it nor the board has an address', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({ url: '' })], board_url: '' }),
  });
  assert.equal(linkNamed(host, 'Open it on the task board'), null, 'there is a link to the board');
});

test('a story from the board draws like a task and has nothing to press', async () => {
  const { host } = await mount({
    answer: anAnswer([], {
      board_tasks: [aBoardTask({
        id: 'board:sudan:story:1', kind: 'story', ref: 1, story_ref: null, story_subject: '',
        title: 'Create cal event', url: '',
      })],
    }),
  });
  const row = host.querySelector('[data-task="board:sudan:story:1"]');
  assert.ok(row, 'the story is not drawn');
  assert.equal(row.querySelector('.next-task-title').textContent, 'Create cal event');
  assert.equal(row.querySelector('.next-claim'), null, 'a story can be claimed here');
  assert.equal(row.querySelector('.next-done'), null);
  assert.equal(row.querySelector('.next-release'), null);
  assert.equal(host.querySelector('.next-empty'), null);
});

test('a task and a story with one number are two rows', async () => {
  const { host } = await mount({
    answer: anAnswer([], {
      board_tasks: [
        aBoardTask({ id: 'board:sudan:task:1', kind: 'task', ref: 1 }),
        aBoardTask({ id: 'board:sudan:story:1', kind: 'story', ref: 1, story_ref: null }),
      ],
    }),
  });
  assert.equal(host.querySelectorAll('.next-item-board').length, 2);
  assert.equal(host.querySelectorAll('.next-claim').length, 0);
});

test('a row from the board is never claimed, even with a number a local task has', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { board_tasks: [aBoardTask({ id: 'board:sudan:task:7', ref: 7 })] }),
  });
  const board = host.querySelector('[data-task="board:sudan:task:7"]');
  assert.equal(board.querySelector('button'), null, 'the board row has a button');
  assert.ok(host.querySelector('.next-claim'), 'the local task lost its claim');
});

test('a task of this app`s own is still claimed here', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([aTask()], { board_tasks: [aBoardTask()] }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(kit.written.length, 1);
  assert.equal(kit.written[0].method, 'POST');
  assert.equal(kit.written[0].path, '/api/tasks/7/claim/');
});

test('the board`s tasks are not on the board of this app`s own', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { board_tasks: [aBoardTask()] }),
  });
  const local = host.querySelector('.next-group-local');
  assert.equal(local.querySelectorAll('.next-item').length, 1, 'the board`s task is in this app`s own list');
  assert.equal(local.querySelector('.next-item').getAttribute('data-task'), 'local:7');
});

test('the board`s tasks are one to begin with, the rest one click away', async () => {
  const many = [];
  for (let i = 0; i < 7; i += 1) many.push(aBoardTask({ id: 'board:sudan:' + i, title: 'Task ' + i }));
  const { host } = await mount({ answer: anAnswer([], { board_tasks: many }) });
  const group = host.querySelector('.next-group-board');
  assert.equal(group.querySelectorAll('.next-item').length, 7);
  const more = buttonNamed(host, 'Read more (6 more)');
  assert.ok(more, 'there is no button that opens the rest');
});

test('this app`s own tasks are one to begin with, the rest one click away', async () => {
  const many = [];
  for (let i = 0; i < 7; i += 1) many.push(aTask({ id: 'local:' + i, title: 'Task ' + i }));
  const { host } = await mount({ answer: anAnswer(many) });
  const group = host.querySelector('.next-group-local');
  assert.equal(group.querySelectorAll('.next-item').length, 7);
  const more = buttonNamed(host, 'Read more (6 more)');
  assert.ok(more, 'there is no button that opens the rest');
});

test('one of each source is on show, and the rest is one click away', async () => {
  const board = [];
  for (let i = 0; i < 3; i += 1) board.push(aBoardTask({ id: 'board:sudan:' + i, title: 'Board ' + i }));
  const local = [];
  for (let i = 0; i < 3; i += 1) local.push(aTask({ id: 'local:' + i, title: 'Local ' + i }));
  const { host } = await mount({ answer: anAnswer(local, { board_tasks: board }) });
  // Two on show: one of the board's and one of this app's own. The rows that
  // are behind the button are in the rest of the list, not on show.
  const onShow = host.querySelectorAll('.vk-list-rows');
  let shown = 0;
  for (const block of onShow) {
    if (block.parentNode && block.parentNode.className === 'vk-list-rest') continue;
    shown += block.querySelectorAll('.next-item').length;
  }
  assert.equal(shown, 2, 'the number of tasks on show is wrong');
  const more = buttonNamed(host, 'Read more (4 more)');
  assert.ok(more, 'there is no button that opens the rest');
});

test('the rest is behind the button, and the button says how many are waiting', async () => {
  const many = [];
  for (let i = 0; i < 4; i += 1) many.push(aTask({ id: 'local:' + i, title: 'Task ' + i }));
  const { host } = await mount({ answer: anAnswer(many) });
  const more = buttonNamed(host, 'Read more (3 more)');
  assert.ok(more, 'there is no button that opens the rest');
  assert.equal(more.getAttribute('aria-expanded'), 'false');
  more.click();
  await settle();
  assert.equal(more.textContent, 'Show fewer');
  assert.equal(more.getAttribute('aria-expanded'), 'true');
});

test('there is no button when there is nothing behind it', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]) });
  assert.equal(buttonNamed(host, 'Read more (0 more)'), null, 'there is a button with nothing behind it');
  assert.equal(host.querySelector('.next-more'), null, 'there is a button with nothing behind it');
});

test('the count is the tasks that are hidden, across every group', async () => {
  // Three of the board's and three of this app's own: two are on show, one in
  // each group, and four are waiting. The headings are not tasks, and neither
  // is anything but a task row.
  const board = [];
  for (let i = 0; i < 3; i += 1) board.push(aBoardTask({ id: 'board:sudan:' + i, title: 'Board ' + i }));
  const local = [];
  for (let i = 0; i < 3; i += 1) local.push(aTask({ id: 'local:' + i, title: 'Local ' + i }));
  const { host } = await mount({ answer: anAnswer(local, { board_tasks: board }) });
  const more = buttonNamed(host, 'Read more (4 more)');
  assert.ok(more, 'the count is not the tasks that are waiting');
  // Every task row on the page, minus the ones on show.
  const rows = host.querySelectorAll('.next-item');
  let hidden = 0;
  for (const rest of host.querySelectorAll('.vk-list-rest')) {
    hidden += rest.querySelectorAll('.next-item').length;
  }
  assert.equal(rows.length - hidden, 2, 'the number of tasks on show is wrong');
  assert.equal(hidden, 4, 'the number of tasks behind the button is wrong');
});

test('the button opens every group, not only the first', async () => {
  // There are two groups, and each keeps some of its tasks back. One click
  // opens both: the button says the count of all of them.
  const board = [];
  for (let i = 0; i < 3; i += 1) board.push(aBoardTask({ id: 'board:sudan:' + i, title: 'Board ' + i }));
  const local = [];
  for (let i = 0; i < 3; i += 1) local.push(aTask({ id: 'local:' + i, title: 'Local ' + i }));
  const { host } = await mount({ answer: anAnswer(local, { board_tasks: board }) });
  const more = buttonNamed(host, 'Read more (4 more)');
  assert.ok(more, 'there is no button that opens the rest');
  more.click();
  await settle();
  const rests = host.querySelectorAll('.vk-list-rest');
  assert.equal(rests.length, 2, 'there is not a group for each source');
  for (const rest of rests) {
    assert.ok(rest.className.includes('vk-list-open'), 'a group did not open');
  }
  more.click();
  await settle();
  for (const rest of rests) {
    assert.ok(!rest.className.includes('vk-list-open'), 'a group did not close');
  }
});

test('the claim button sits beside the way to the board', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { board_url: 'https://tasks.example' }),
  });
  const claim = buttonNamed(host, 'Claim this task');
  assert.ok(claim, 'there is no claim button');
  const other = linkNamed(host, 'or pick another from the board');
  assert.ok(other, 'there is no way to the board');
  assert.equal(other.href, 'https://tasks.example');
  // The two sit on the same row: the button and the link beside it.
  assert.equal(claim.parentNode, other.parentNode, 'the link is not beside the button');
});

test('with no board there is no way to the board', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()], { board_url: '' }) });
  assert.equal(linkNamed(host, 'or pick another from the board'), null, 'there is a link to the board');
});

test('the editor`s own controls are on a row of their own', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], { can_edit: true }),
  });
  const edit = host.querySelector('.next-item-edit');
  assert.ok(edit, 'there are no editor`s controls');
  assert.equal(edit.parentNode.className, 'next-actions');
});

test('the button in the section opens the form', async () => {
  // The editor's button sits in the section, on the row that carries the
  // band's name, inside the section's own width. The band above the section
  // holds no button of its own.
  const { host, band, section } = await mount({
    answer: anAnswer([aTask()], { can_edit: true }),
    banded: true,
  });
  assert.ok(band, 'there is no band');
  assert.equal(band.querySelector('[data-next-add]'), null, 'the band has a button of its own');
  const add = section.querySelector('[data-next-add]');
  assert.ok(add, 'there is no button in the section');
  add.click();
  await settle();
  assert.equal(host.editor.dialog.open, true, 'the form did not open');
});

test('the button in the section opens the form when there is no band', async () => {
  const { host, section } = await mount({
    answer: anAnswer([aTask()], { can_edit: true }),
  });
  const add = section.querySelector('[data-next-add]');
  assert.ok(add, 'there is no button in the section');
  add.click();
  await settle();
  assert.equal(host.editor.dialog.open, true, 'the form did not open');
});


// --- A task of several places -------------------------------------------------

const placesOf = (host, id) => rowOf(host, id).querySelector('.next-chip-places');

test('a task of one place shows no count', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ taken: 1, full: true, claimed_by: { name: 'Sam', is_you: false } })]) });
  assert.equal(placesOf(host, 'local:7'), null);
});

test('a task of several places says how many are taken', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 5, taken: 3 })]) });
  assert.equal(placesOf(host, 'local:7').textContent, '3 of 5 taken');
  assert.ok(buttonNamed(host, 'Claim this task'), 'there is room, so there is a claim button');
});

test('the count says how many are done, when any are', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 5, taken: 3, done_count: 2 })]) });
  assert.equal(placesOf(host, 'local:7').textContent, '3 of 5 taken \u00b7 2 done');
});

test('a full task shows, with a disabled "Full" and no claim button', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 3, taken: 3, full: true })]) });
  assert.ok(rowOf(host, 'local:7'), 'a full task is still on the list');
  assert.equal(buttonNamed(host, 'Claim this task'), null);
  const full = buttonNamed(host, 'Full');
  assert.ok(full, 'there is no Full button');
  assert.equal(full.disabled, true);
  assert.equal(host.querySelector('.next-taken'), null, 'a group task names nobody');
});

test('a holder of a full group task keeps their own buttons', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ capacity: 3, taken: 3, full: false, claimed: true,
                              claimed_by: { name: 'Me', is_you: true } })]),
  });
  assert.equal(buttonNamed(host, 'Full'), null);
  assert.ok(buttonNamed(host, 'I finished it'));
  assert.ok(buttonNamed(host, 'Let it go'));
});

test('claiming the last place turns the count up and keeps the holder`s buttons', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 2, taken: 1 })]) });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(placesOf(host, 'local:7').textContent, '2 of 2 taken');
  assert.ok(buttonNamed(host, 'I finished it'));
  assert.equal(buttonNamed(host, 'Full'), null, 'the holder is not shut out');
});

test('a place that went while the page was open turns the button to Full', async () => {
  const { host, kit } = await mount({ answer: anAnswer([aTask({ capacity: 2, taken: 1 })]) });
  kit.request = () => Promise.reject({ status: 409, data: { full: true, taken: 2, capacity: 2 } });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(placesOf(host, 'local:7').textContent, '2 of 2 taken');
  assert.equal(buttonNamed(host, 'Full').disabled, true);
  assert.equal(host.querySelector('.next-taken'), null);
});

test('letting go and finishing move the counts', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ capacity: 3, taken: 2, claimed: true })]),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(placesOf(host, 'local:7').textContent, '2 of 3 taken \u00b7 1 done');
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.equal(placesOf(host, 'local:7').textContent, '2 of 3 taken');
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(placesOf(host, 'local:7').textContent, '1 of 3 taken');
});

test('"Read more" still counts a full task among the waiting ones', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ id: 'local:1' }), aTask({ id: 'local:2', capacity: 2, taken: 2, full: true })]),
  });
  assert.ok(buttonNamed(host, 'Read more (1 more)'));
  assert.ok(rowOf(host, 'local:2'));
});

test('the editor`s form carries the number of places', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 4 })], { can_edit: true }) });
  const input = host.editor.form.querySelector('[name="capacity"]');
  host.editor.openForm(null);
  assert.equal(input.value, 1, 'a new task starts with one place');
  host.editor.openForm(host.tasks[0]);
  assert.equal(input.value, 4);
});


// --- The deadline ---------------------------------------------------------------

const dueOf = (host, id) => rowOf(host, id).querySelector('.next-due');

test('a task with no date draws no deadline line', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]) });
  assert.equal(dueOf(host, 'local:7'), null);
  assert.equal(host.querySelector('.next-overdue'), null);
});

test('a task with a date says when it is due, in English, with no Overdue', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ due_on: '2027-01-14' })]) });
  assert.equal(dueOf(host, 'local:7').querySelector('.next-due-day').textContent, 'Due 14 Jan 2027');
  assert.equal(host.querySelector('.next-overdue'), null);
});

test('the deadline has a drawn clock before the day, hidden from a screen reader', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ due_on: '2027-01-14' })]) });
  const due = dueOf(host, 'local:7');
  assert.equal(due.children[0].className, 'next-due-clock');
  assert.equal(due.children[0].getAttribute('aria-hidden'), 'true');
  assert.equal(due.children[0].textContent, '');
  assert.equal(due.children[1].className, 'next-due-day');
});

test('the day is not moved by a clock: the first and the last of the year', async () => {
  const first = await mount({ answer: anAnswer([aTask({ due_on: '2027-01-01' })]) });
  assert.equal(dueOf(first.host, 'local:7').querySelector('.next-due-day').textContent, 'Due 1 Jan 2027');
  const last = await mount({ answer: anAnswer([aTask({ due_on: '2026-12-31' })]) });
  assert.equal(dueOf(last.host, 'local:7').querySelector('.next-due-day').textContent, 'Due 31 Dec 2026');
});

test('an overdue task says Overdue beside the day, and can still be claimed', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ due_on: '2026-12-01', overdue: true, past_due: true })]),
  });
  assert.equal(dueOf(host, 'local:7').querySelector('.next-overdue').textContent, 'Overdue');
  assert.ok(buttonNamed(host, 'Claim this task'));
});

test('finishing an overdue task drops the label, and undoing brings it back', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ claimed: true, due_on: '2026-12-01', overdue: true, past_due: true })]),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(host.querySelector('.next-overdue'), null);
  assert.equal(dueOf(host, 'local:7').querySelector('.next-due-day').textContent, 'Due 1 Dec 2026');
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.ok(host.querySelector('.next-overdue'));
});

test('a date that is not a date draws nothing', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ due_on: 'soon' })]) });
  assert.equal(dueOf(host, 'local:7'), null);
});

test('the editor`s form carries the deadline: empty for a new task, the date for an old one', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ due_on: '2027-01-14' })], { can_edit: true }),
  });
  const input = host.editor.form.querySelector('[name="due_on"]');
  host.editor.openForm(null);
  assert.equal(input.value, '');
  assert.match(input.min, /^\d{4}-\d{2}-\d{2}$/, 'the picker starts at today');
  host.editor.openForm(host.tasks[0]);
  assert.equal(input.value, '2027-01-14');
});

test('a dateless task opens the form with an empty deadline', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()], { can_edit: true }) });
  host.editor.openForm(host.tasks[0]);
  assert.equal(host.editor.form.querySelector('[name="due_on"]').value, '');
});


// --- Points ---------------------------------------------------------------------

const worthOf = (host, id) => rowOf(host, id).querySelectorAll('.next-chip').map((c) => c.textContent)
  .find((text) => text.startsWith('Worth '));

test('a task says what it is worth, one point in the singular', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ points: 1 })]) });
  assert.equal(worthOf(host, 'local:7'), 'Worth 1 point');
});

test('a task worth more says points', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ points: 12 })]) });
  assert.equal(worthOf(host, 'local:7'), 'Worth 12 points');
});

test('a task the server sent without points says nothing of them', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ points: undefined })]) });
  assert.equal(worthOf(host, 'local:7'), undefined);
});

test('a board row says nothing of points', async () => {
  const { host } = await mount({ answer: anAnswer([aBoardTask()]) });
  assert.ok(!chipsOf(host).some((text) => text.startsWith('Worth ')));
});

test('the editor`s form carries the points: one for a new task, the task`s own for an old one', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ points: 6 })], { can_edit: true }) });
  const input = host.editor.form.querySelector('[name="points"]');
  host.editor.openForm(null);
  assert.equal(input.value, 1);
  host.editor.openForm(host.tasks[0]);
  assert.equal(input.value, 6);
});

// --- a good first task -------------------------------------------------------

test('a task the editor marked says "Good first task", first among its chips', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ good_first: true, team: 'Sudan team' })]) });
  const chips = chipsOf(host);
  assert.equal(chips[0], 'Good first task');
  assert.ok(host.querySelector('.next-chip-first'));
});

test('a task that is not marked, or says nothing of it, has no such chip', async () => {
  for (const over of [{ good_first: false }, {}, { good_first: 'yes' }]) {
    const { host } = await mount({ answer: anAnswer([aTask(over)]) });
    assert.ok(!chipsOf(host).includes('Good first task'));
  }
});

test('the editor`s form carries the tick: off for a new task, the task`s own for an old one', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ good_first: true })], { can_edit: true }) });
  const box = host.editor.form.querySelector('[name="good_first"]');
  host.editor.openForm(null);
  assert.equal(box.checked, false);
  host.editor.openForm(host.tasks[0]);
  assert.equal(box.checked, true);
});

// --- claiming a task of the board ------------------------------------------

function claimable(claim, over) {
  return aBoardTask(Object.assign({ points: 2, claim }, over));
}

function boardRow(host) {
  return rowOf(host, 'board:sudan:task:4');
}

const mine = () => ({ id: 31, holder: 'Ann', mine: true, done: false });

test('a board row from a server that sends no claim has nothing to press', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [aBoardTask()] }) });
  assert.equal(host.querySelectorAll('button').length, 0);
  assert.equal(host.querySelector('.next-chip-points'), null);
});

test('an unclaimed board row offers Claim, says what it is worth and still links to the board', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [claimable(null)] }) });
  assert.ok(buttonNamed(boardRow(host), 'Claim this task'), 'there is no claim button');
  assert.equal(boardRow(host).querySelector('.next-chip-points').textContent, 'Worth 2 points');
  assert.ok(linkNamed(boardRow(host), 'Open it on the task board'), 'the link to the board is gone');
  assert.equal(buttonNamed(host, 'I finished it'), null);
});

test('one point is worth one point, in the singular', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [claimable(null, { points: 1 })] }) });
  assert.equal(host.querySelector('.next-chip-points').textContent, 'Worth 1 point');
});

test('claiming a board row sends its id and then the row is mine', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(null)] }),
    respond: () => Promise.resolve({ status: 201, data: { id: 31, holder: 'Ann', mine: true, done: false } }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.deepEqual(JSON.parse(JSON.stringify(kit.written)), [{ method: 'POST', path: '/api/board-claims/', body: { id: 'board:sudan:task:4' } }]);
  assert.ok(buttonNamed(boardRow(host), 'I finished it'), 'no finish button after the claim');
  assert.ok(buttonNamed(boardRow(host), 'Let it go'), 'no let-go button after the claim');
  assert.equal(buttonNamed(boardRow(host), 'Claim this task'), null);
});

test('claiming a row somebody took meanwhile says who holds it', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(null)] }),
    respond: () => refused(409, { detail: 'Taken by Sam Lee.', holder: 'Sam Lee' }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(boardRow(host).querySelector('.next-taken').textContent, 'Held by Sam Lee');
  assert.equal(buttonNamed(boardRow(host), 'Claim this task'), null);
});

test('claiming a row the board no longer shows open says so', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(null)] }),
    respond: () => refused(404, null),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(boardRow(host).querySelector('.next-note').textContent, 'The board does not show this as open any more.');
  assert.ok(buttonNamed(boardRow(host), 'Claim this task'), 'the button is gone');
});

test('a row I hold says so and offers I finished it and Let it go', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [claimable(mine())] }) });
  const row = boardRow(host);
  assert.equal(buttonNamed(row, 'Claimed by you').disabled, true);
  assert.ok(buttonNamed(row, 'I finished it'));
  assert.ok(buttonNamed(row, 'Let it go'));
  assert.equal(buttonNamed(row, 'Claim this task'), null);
  assert.ok(linkNamed(row, 'Open it on the task board'));
});

test('I finished it asks the server about my claim and shows the row as done', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(mine())] }),
    respond: () => Promise.resolve({ status: 200, data: { id: 31, done: true, points: 2 } }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.deepEqual(JSON.parse(JSON.stringify(kit.written)), [{ method: 'POST', path: '/api/board-claims/31/done/', body: {} }]);
  assert.equal(boardRow(host).querySelector('.next-done-note').textContent, 'Done');
  assert.equal(buttonNamed(boardRow(host), 'I finished it'), null);
  assert.equal(buttonNamed(boardRow(host), 'Let it go'), null);
  assert.equal(host.querySelector('.next-status').textContent, 'Done. You earned 2 points.');
});

// It says what to do about it, not only what is so.
const STILL_OPEN = 'The board still shows it open. Close it on the board, or ask the team to, then press "I finished it" again.';

test('the board still showing it open says so on the row and keeps it mine', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(mine())] }),
    respond: () => refused(409, { detail: 'The board still shows it open.' }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.equal(boardRow(host).querySelector('.next-note').textContent, STILL_OPEN);
  assert.ok(buttonNamed(boardRow(host), 'I finished it'), 'cannot press it again');
  assert.equal(boardRow(host).querySelector('.next-done-note'), null);
});

test('a board that cannot be read says nothing was awarded and lets me try again', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(mine())] }),
    respond: () => refused(503, { detail: 'x' }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.match(boardRow(host).querySelector('.next-note').textContent, /Nothing was awarded/);
  assert.ok(buttonNamed(boardRow(host), 'I finished it'));
  assert.equal(boardRow(host).querySelector('.next-done-note'), null);
});

test('Let it go deletes my claim and the row can be claimed again', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(mine())] }),
    respond: () => Promise.resolve({ status: 204, data: null }),
  });
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.deepEqual(JSON.parse(JSON.stringify(kit.written)), [{ method: 'DELETE', path: '/api/board-claims/31/', body: {} }]);
  assert.ok(buttonNamed(boardRow(host), 'Claim this task'));
});

test('a row somebody else holds says who, with nothing to press', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable({ id: null, holder: 'Sam Lee', mine: false, done: false })] }),
  });
  const row = boardRow(host);
  assert.equal(row.querySelector('.next-taken').textContent, 'Held by Sam Lee');
  assert.equal(row.querySelectorAll('button').length, 0);
  assert.ok(linkNamed(row, 'Open it on the task board'));
});

test('a row held by somebody with no name says another volunteer', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable({ id: null, holder: '', mine: false, done: false })] }),
  });
  assert.equal(boardRow(host).querySelector('.next-taken').textContent, 'Held by another volunteer');
});

test('a row somebody else finished says who', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable({ id: null, holder: 'Sam Lee', mine: false, done: true })] }),
  });
  assert.equal(boardRow(host).querySelector('.next-done-note').textContent, 'Done by Sam Lee');
});

test('a row I finished says done and nothing can undo it', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable({ id: 31, holder: 'Ann', mine: true, done: true })] }),
  });
  const row = boardRow(host);
  assert.equal(row.querySelector('.next-done-note').textContent, 'Done');
  assert.equal(row.querySelectorAll('button').length, 0);
});

test('a name is shown as text, never as markup', async () => {
  const name = '<img src=x onerror=alert(1)>';
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable({ id: null, holder: name, mine: false, done: false })] }),
  });
  assert.equal(boardRow(host).querySelector('.next-taken').textContent, 'Held by ' + name);
  assert.equal(host.querySelectorAll('img').length, 0);
});

test('next.js writes no markup into the page for the board claim', () => {
  assert.equal(/innerHTML|insertAdjacentHTML/.test(SOURCE), false);
});


// --- a claim whose item the board no longer lists as open -------------------

function unlistedRow(over) {
  return aBoardTask(Object.assign({
    id: 'board:sudan:task:9', title: 'Call the clinic', description: '', status: '', project_name: '',
    assignee: {}, tags: [], story_ref: null, story_subject: '', modified_date: '', url: '',
    points: 2, not_listed: true, claim: { id: 44, holder: 'Ann', mine: true, done: false },
  }, over));
}

test('a claim the board no longer lists says so and offers I finished it and Let it go', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [unlistedRow()] }) });
  const row = rowOf(host, 'board:sudan:task:9');
  assert.equal(row.querySelector('.next-task-title').textContent, 'Call the clinic');
  assert.equal(row.querySelector('.next-unlisted').textContent,
    'The board no longer lists this as open. Press "I finished it" and the board is checked.');
  assert.ok(buttonNamed(row, 'I finished it'));
  assert.ok(buttonNamed(row, 'Let it go'));
  assert.equal(buttonNamed(row, 'Claim this task'), null);
});

test('that row does not claim that nobody has the task', async () => {
  const { host } = await mount({ answer: anAnswer([], { board_tasks: [unlistedRow()] }) });
  const chips = host.querySelectorAll('.next-chip').map((c) => c.textContent);
  assert.equal(chips.includes('Nobody yet'), false);
  assert.ok(chips.includes('Worth 2 points'));
});

test('pressing I finished it on that row asks the server about the claim', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([], { board_tasks: [unlistedRow()] }),
    respond: () => Promise.resolve({ status: 200, data: { id: 44, done: true, points: 2 } }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.deepEqual(JSON.parse(JSON.stringify(kit.written)), [{ method: 'POST', path: '/api/board-claims/44/done/', body: {} }]);
  const row = rowOf(host, 'board:sudan:task:9');
  assert.equal(row.querySelector('.next-done-note').textContent, 'Done');
  assert.equal(row.querySelector('.next-unlisted'), null, 'the line about the list stays after the finish');
});

test('the board still showing it open says so and keeps the row', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [unlistedRow()] }),
    respond: () => refused(409, { detail: 'The board still shows it open.' }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  const row = rowOf(host, 'board:sudan:task:9');
  assert.equal(row.querySelector('.next-note').textContent !== '', true);
  assert.ok(row.querySelectorAll('.next-note').some((n) => n.textContent === STILL_OPEN));
  assert.ok(buttonNamed(row, 'I finished it'));
});

test('Let it go on that row frees it and the row leaves the list', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [unlistedRow()] }),
    respond: () => Promise.resolve({ status: 204, data: null }),
  });
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(rowOf(host, 'board:sudan:task:9'), null);
  assert.equal(buttonNamed(host, 'Claim this task'), null, 'a row the board does not list offers a claim');
});

test('the Read more count counts these rows with the others', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()], {
      board_tasks: [aBoardTask({ claim: null, points: 1 }), unlistedRow(), unlistedRow({ id: 'board:sudan:task:10', claim: { id: 45, holder: 'Ann', mine: true, done: false } })],
    }),
  });
  // Both rows are the reader's own, so both are on show; one board row waits.
  const more = buttonNamed(host, 'Read more (1 more)');
  assert.ok(more, 'the count does not match the rows held back: ' + host.querySelectorAll('button').map((b) => b.textContent).join(' / '));
  more.click();
  assert.equal(rows(host).length, 4);
});


test('the row the board no longer lists is the first board row, shown without Read more', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [unlistedRow(), aBoardTask({ claim: null, points: 1 })] }),
  });
  assert.equal(rows(host)[0].getAttribute('data-task'), 'board:sudan:task:9');
  const mine = rowOf(host, 'board:sudan:task:9');
  const other = rowOf(host, 'board:sudan:task:4');
  const behind = (row) => row.parentNode.parentNode.className.includes('vk-list-rest');
  assert.equal(behind(mine), false, 'the row is behind Read more');
  assert.equal(behind(other), true, 'the listed row is not behind Read more');
  assert.ok(buttonNamed(mine, 'I finished it'));
  assert.ok(buttonNamed(host, 'Read more (1 more)'));
});

test('a first read that failed says so and is not still busy', async () => {
  const { host } = await mount({ answer: new Error('down') });
  assert.equal(host.querySelector('.next-status').textContent, 'The tasks could not be loaded.');
  assert.equal(host.getAttribute('aria-busy'), null);
});

test('a second press while a claim, a save or a delete is on its way writes nothing more', async () => {
  const never = () => new Promise(() => {});
  const { host, kit } = await mount({
    answer: { tasks: [aTask()], board_tasks: [aBoardTask({ claim: null })], can_edit: true },
    respond: never,
  });
  const claims = host.querySelectorAll('.next-claim');
  for (const claim of claims) { claim.click(); claim.click(); }
  host.editor.editing = aTask();
  host.editor.remove();
  host.editor.remove();
  host.editor.schemaPromise = Promise.resolve({ taskSchema: { safeParse: (data) => ({ success: true, data }) } });
  host.editor.save();
  host.editor.save();
  await settle();
  assert.equal(claims.length, 2);
  assert.deepEqual(kit.written.map((w) => w.method + ' ' + w.path).sort(), [
    'DELETE /api/tasks/7/', 'POST /api/board-claims/', 'POST /api/tasks/7/claim/', 'PUT /api/tasks/7/',
  ]);
});

test('a second press while done, undo, release, finish or let go is on its way writes nothing more', async () => {
  const mine = () => aTask({ claimed: true });
  const done = () => aTask({ claimed: true, completed: true });
  const held = () => aBoardTask({ claim: { id: 3, mine: true, done: false } });
  for (const [words, tasks, boardTasks, wrote] of [
    ['I finished it', [mine()], [], 'POST /api/tasks/7/complete/'],
    ['undo done', [done()], [], 'DELETE /api/tasks/7/complete/'],
    ['Let it go', [mine()], [], 'DELETE /api/tasks/7/claim/'],
    ['I finished it', [], [held()], 'POST /api/board-claims/3/done/'],
    ['Let it go', [], [held()], 'DELETE /api/board-claims/3/'],
  ]) {
    const { host, kit } = await mount({
      answer: { tasks, board_tasks: boardTasks },
      respond: () => new Promise(() => {}),
    });
    const button = buttonNamed(host, words);
    button.click();
    button.click();
    assert.deepEqual(kit.written.map((w) => w.method + ' ' + w.path), [wrote]);
  }
});

test('only an editor is told to add a task to an empty list', async () => {
  for (const [canEdit, words] of [[false, 'There is no task yet.'], [true, 'There is no task yet. Add one.']]) {
    const { host } = await mount({ answer: { tasks: [], board_tasks: [], can_edit: canEdit }, canEdit });
    assert.equal(host.querySelector('.next-empty').textContent, words);
  }
});

test('the edit and delete buttons say which task they are for', async () => {
  const tasks = [{ id: 'local:1', title: 'Check the sources', minutes: 5, capacity: 1 }];
  const { host } = await mount({ answer: { tasks, board_tasks: [], can_edit: true }, canEdit: true });
  const labels = host.querySelectorAll('button').map((b) => b.getAttribute('aria-label')).filter(Boolean);
  assert.deepEqual(labels, ['Edit this task: Check the sources', 'Delete this task: Check the sources']);
});

// --- a claim the server refuses is said in the row that was pressed ---------

const LIMIT = 'You have taken your 1 task for today. Come back tomorrow.';

test('a claim refused for the day`s limit says why in the row that was pressed', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ id: 'local:1', title: 'One' }), aTask({ id: 'local:2', title: 'Two' })]),
    respond: () => refused(429, { detail: LIMIT }),
  });
  buttonNamed(rowOf(host, 'local:2'), 'Claim this task').click();
  await settle();
  assert.equal(rowOf(host, 'local:2').querySelector('.next-note').textContent, LIMIT);
  assert.equal(rowOf(host, 'local:1').querySelector('.next-note'), null, 'a row that was not pressed says it too');
  // The status line still says it, for a screen reader.
  assert.equal(host.querySelector('.next-status').textContent, LIMIT);
  assert.ok(buttonNamed(rowOf(host, 'local:2'), 'Claim this task'), 'the button is gone');
});

test('a board claim refused for the limit says why in its row', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(null)] }),
    respond: () => refused(429, { detail: LIMIT }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(boardRow(host).querySelector('.next-note').textContent, LIMIT);
  assert.equal(host.querySelector('.next-status').textContent, LIMIT);
});

test('a claim that failed for no reason the server gave says so in the row', async () => {
  const local = await mount({ answer: anAnswer([aTask()]), respond: () => refused(500, null) });
  buttonNamed(local.host, 'Claim this task').click();
  await settle();
  assert.match(rowOf(local.host, 'local:7').querySelector('.next-note').textContent, /was not claimed/);
  const board = await mount({
    answer: anAnswer([], { board_tasks: [claimable(null)] }), respond: () => refused(500, null),
  });
  buttonNamed(board.host, 'Claim this task').click();
  await settle();
  assert.match(boardRow(board.host).querySelector('.next-note').textContent, /was not claimed/);
});

test('a claim the person may not make says so in the row', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()]), respond: () => refused(403, null) });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(rowOf(host, 'local:7').querySelector('.next-note').textContent, 'You cannot claim this task.');
});

test('the row`s note goes once the claim goes through', async () => {
  let refuse = true;
  const { host } = await mount({
    answer: anAnswer([aTask()], { board_tasks: [claimable(null)] }),
    respond: ({ path }) => (refuse ? refused(429, { detail: LIMIT })
      : Promise.resolve({ status: 200, data: path.includes('board') ? { id: 31, mine: true, done: false } : {} })),
  });
  buttonNamed(rowOf(host, 'local:7'), 'Claim this task').click();
  buttonNamed(boardRow(host), 'Claim this task').click();
  await settle();
  assert.equal(host.querySelectorAll('.next-note').length, 2);
  refuse = false;
  buttonNamed(rowOf(host, 'local:7'), 'Claim this task').click();
  buttonNamed(boardRow(host), 'Claim this task').click();
  await settle();
  assert.equal(rowOf(host, 'local:7').querySelector('.next-note'), null);
  assert.equal(boardRow(host).querySelectorAll('.next-note').length, 0);
});

test('letting a task go takes the limit`s note off the other rows', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ id: 'local:1', claimed: true, claimed_by: { name: 'Ann', is_you: true } }),
      aTask({ id: 'local:2' })]),
    respond: ({ method }) => (method === 'POST' ? refused(429, { detail: LIMIT })
      : Promise.resolve({ status: 204, data: null })),
  });
  buttonNamed(rowOf(host, 'local:2'), 'Claim this task').click();
  await settle();
  assert.ok(rowOf(host, 'local:2').querySelector('.next-note'));
  buttonNamed(rowOf(host, 'local:1'), 'Let it go').click();
  await settle();
  assert.equal(rowOf(host, 'local:2').querySelector('.next-note'), null);
});

// --- a task the reader holds is never behind "Read more" ---------------------

function behindReadMore(row) {
  return row.parentNode.parentNode.className.includes('vk-list-rest');
}

const yours = { claimed: true, claimed_by: { name: 'Ann', is_you: true } };

test('a task I hold is on show, wherever it is in the list', async () => {
  const { host } = await mount({ answer: anAnswer([
    aTask({ id: 'local:1', title: 'One' }), aTask({ id: 'local:2', title: 'Two' }),
    aTask(Object.assign({ id: 'local:3', title: 'Mine' }, yours)),
  ]) });
  assert.equal(behindReadMore(rowOf(host, 'local:3')), false, 'my task is behind Read more');
  assert.equal(rows(host)[0].getAttribute('data-task'), 'local:3', 'my task is not the first row');
  assert.equal(behindReadMore(rowOf(host, 'local:1')), true);
  assert.ok(buttonNamed(host, 'Read more (2 more)'), 'the count is not the rows held back');
});

test('every task I hold is on show, and the count is only the hidden ones', async () => {
  const { host } = await mount({ answer: anAnswer([
    aTask({ id: 'local:1' }),
    aTask(Object.assign({ id: 'local:2' }, yours)),
    aTask({ id: 'local:3' }),
    aTask(Object.assign({ id: 'local:4' }, yours)),
  ], { board_tasks: [
    aBoardTask({ id: 'board:s:task:1', claim: null }),
    aBoardTask({ id: 'board:s:task:2', claim: { id: 5, holder: 'Ann', mine: true, done: false } }),
  ] }) });
  for (const id of ['local:2', 'local:4', 'board:s:task:2']) {
    assert.equal(behindReadMore(rowOf(host, id)), false, id + ' is behind Read more');
  }
  let hidden = 0;
  for (const rest of host.querySelectorAll('.vk-list-rest')) hidden += rest.querySelectorAll('.next-item').length;
  assert.equal(hidden, 3);
  assert.ok(buttonNamed(host, 'Read more (3 more)'));
});

test('a task I finished, or one somebody else holds, is folded like any other', async () => {
  const { host } = await mount({ answer: anAnswer([
    aTask({ id: 'local:1' }),
    aTask({ id: 'local:2', claimed_by: { name: 'Sam', is_you: false } }),
    aTask(Object.assign({ id: 'local:3', completed: true, completed_by: { name: 'Ann', is_you: true } }, yours)),
  ], { board_tasks: [
    aBoardTask({ id: 'board:s:task:1', claim: null }),
    aBoardTask({ id: 'board:s:task:2', claim: { id: null, holder: 'Sam', mine: false, done: false } }),
  ] }) });
  for (const id of ['local:2', 'local:3', 'board:s:task:2']) {
    assert.equal(behindReadMore(rowOf(host, id)), true, id + ' is on show');
  }
  assert.ok(buttonNamed(host, 'Read more (3 more)'));
});

test('a task taken from behind Read more stays on show when the list is closed', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ id: 'local:1' }), aTask({ id: 'local:2' }), aTask({ id: 'local:3' })]),
  });
  buttonNamed(host, 'Read more (2 more)').click();
  buttonNamed(rowOf(host, 'local:3'), 'Claim this task').click();
  await settle();
  assert.equal(behindReadMore(rowOf(host, 'local:3')), false);
  buttonNamed(host, 'Show fewer').click();
  assert.ok(buttonNamed(host, 'Read more (2 more)'), 'the count is not the rows held back');
  // Let go, it is one of the others again.
  buttonNamed(rowOf(host, 'local:3'), 'Let it go').click();
  await settle();
  assert.equal(behindReadMore(rowOf(host, 'local:3')), true);
  assert.equal(behindReadMore(rowOf(host, 'local:1')), false);
});

test('someone who holds nothing sees the list as it was: the first of each group', async () => {
  const { host } = await mount({ answer: anAnswer(
    [aTask({ id: 'local:1' }), aTask({ id: 'local:2' })],
    { board_tasks: [aBoardTask({ id: 'board:s:task:1', claim: null }), aBoardTask({ id: 'board:s:task:2', claim: null })] }) });
  assert.deepEqual(rows(host).map((r) => r.getAttribute('data-task') + ':' + behindReadMore(r)),
    ['board:s:task:1:false', 'board:s:task:2:true', 'local:1:false', 'local:2:true']);
});

// --- the claim limit is said before it is met --------------------------------

const open = (perDay = 1) => ({ per_day: perDay, can_claim: true, reason: '' });
const reached = (perDay = 1) => ({ per_day: perDay, can_claim: false, reason: LIMIT });

function limitLine(host) {
  const line = host.querySelector('.next-limit');
  return line ? line.textContent : null;
}

test('the card says how many tasks a day can be taken, one in the singular', async () => {
  const one = await mount({ answer: anAnswer([aTask()], { claim_limit: open(1) }) });
  assert.equal(limitLine(one.host), 'You can take 1 task a day.');
  const three = await mount({ answer: anAnswer([aTask()], { claim_limit: open(3) }) });
  assert.equal(limitLine(three.host), 'You can take 3 tasks a day.');
  // The line is above the lists, not under them.
  assert.equal(one.host.children[0].className, 'next-limit');
});

test('with no limit for the day nothing is said, and nothing is closed', async () => {
  for (const claim_limit of [open(0), undefined, null]) {
    const { host } = await mount({ answer: anAnswer([aTask()], { claim_limit, board_tasks: [claimable(null)] }) });
    assert.equal(limitLine(host), null);
    assert.equal(host.querySelectorAll('.next-claim').length, 2);
    assert.equal(host.querySelector('.next-note'), null);
  }
});

test('below the limit the claim buttons work as they did', async () => {
  const { host } = await mount({ answer: anAnswer([aTask()], { claim_limit: open(), board_tasks: [claimable(null)] }) });
  assert.equal(host.querySelectorAll('.next-claim').length, 2);
  assert.equal(host.querySelector('.next-limited'), null);
});

test('at the limit the claim buttons cannot be pressed and each row says why', async () => {
  const { host, kit } = await mount({
    answer: anAnswer([aTask()], { claim_limit: reached(), board_tasks: [claimable(null)] }),
  });
  for (const row of [rowOf(host, 'local:7'), boardRow(host)]) {
    const button = buttonNamed(row, 'Claim this task');
    assert.ok(button && button.disabled, 'the button can still be pressed');
    assert.deepEqual(row.querySelectorAll('.next-note').map((n) => n.textContent), [LIMIT]);
    button.click();
  }
  await settle();
  assert.equal(kit.written.length, 0, 'a closed button still asked the server');
});

test('at the limit an event`s step can still be taken', async () => {
  const { host, kit } = await mount({ answer: anAnswer([
    aTask({ id: 'local:1', claim_limited: false, title: 'Share the event: Vigil' }),
    aTask({ id: 'local:2', claim_limited: true }),
  ], { claim_limit: reached() }) });
  const step = buttonNamed(rowOf(host, 'local:1'), 'Claim this task');
  assert.equal(!!step.disabled, false, 'the step is closed by a limit that does not count it');
  assert.equal(rowOf(host, 'local:1').querySelector('.next-note'), null);
  assert.ok(buttonNamed(rowOf(host, 'local:2'), 'Claim this task').disabled);
  step.click();
  await settle();
  assert.equal(kit.written[0].path, '/api/tasks/1/claim/');
});

test('the limit closes nothing but the claim: my own task keeps its buttons, a full one says Full', async () => {
  const { host } = await mount({ answer: anAnswer([
    aTask(Object.assign({ id: 'local:1' }, yours)),
    aTask({ id: 'local:2', capacity: 2, taken: 2, full: true }),
    aTask({ id: 'local:3', claimed_by: { name: 'Sam', is_you: false } }),
  ], { claim_limit: reached(), board_tasks: [
    claimable(mine()), claimable(null, { id: 'board:sudan:task:5', assigned_elsewhere: true }),
  ] }) });
  assert.ok(buttonNamed(rowOf(host, 'local:1'), 'I finished it'));
  assert.ok(buttonNamed(rowOf(host, 'local:1'), 'Let it go'));
  assert.ok(buttonNamed(rowOf(host, 'local:2'), 'Full'));
  assert.ok(buttonNamed(boardRow(host), 'I finished it'));
  assert.equal(host.querySelectorAll('.next-limited').length, 0);
  assert.equal(host.querySelectorAll('.next-note').filter((n) => n.textContent === LIMIT).length, 0);
});

test('taking a task asks the server for the limit again and closes the other rows', async () => {
  let said = open();
  const { host } = await mount({
    answer: () => anAnswer([aTask({ id: 'local:1' }), aTask({ id: 'local:2' })], { claim_limit: said }),
  });
  said = reached();
  buttonNamed(rowOf(host, 'local:1'), 'Claim this task').click();
  await settle();
  await settle();
  // The row keeps what the press did; only the limit was taken from the answer.
  assert.ok(buttonNamed(rowOf(host, 'local:1'), 'I finished it'));
  const other = rowOf(host, 'local:2');
  assert.ok(buttonNamed(other, 'Claim this task').disabled);
  assert.equal(other.querySelector('.next-note').textContent, LIMIT);
  // Let go, and the server says the day is open again.
  said = open();
  buttonNamed(rowOf(host, 'local:1'), 'Let it go').click();
  await settle();
  await settle();
  assert.equal(host.querySelectorAll('.next-claim').length, 2);
  assert.equal(host.querySelector('.next-note'), null);
});

test('a refusal for the limit closes the other rows too, and says the reason once in the row', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask({ id: 'local:1' }), aTask({ id: 'local:2' })], { claim_limit: open() }),
    respond: () => refused(429, { detail: LIMIT }),
  });
  buttonNamed(rowOf(host, 'local:1'), 'Claim this task').click();
  await settle();
  for (const id of ['local:1', 'local:2']) {
    assert.ok(buttonNamed(rowOf(host, id), 'Claim this task').disabled);
    assert.deepEqual(rowOf(host, id).querySelectorAll('.next-note').map((n) => n.textContent), [LIMIT]);
  }
});

test('a server that says nothing of a limit is not asked again after a claim', async () => {
  let reads = 0;
  const { host } = await mount({ answer: () => { reads += 1; return anAnswer([aTask()]); } });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(reads, 1);
});


// --- The points in the nav bar ---------------------------------------------

// What the card said on the page about the points (the kit's `changed`).
const pointsSaid = (page) => page.document.said
  .filter((event) => /:changed$/.test(event.type) && event.detail.type === 'points')
  .map((event) => event.detail.id);

test('finishing a task says the points changed, so the bar reads them again', async () => {
  const { host, page } = await mount({ answer: anAnswer([aTask({ claimed: true })]) });
  assert.deepEqual(pointsSaid(page), []);
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.deepEqual(pointsSaid(page), ['local:7']);
});

test('taking a finish back says the points changed', async () => {
  const { host, page } = await mount({ answer: anAnswer([aTask({ claimed: true, completed: true })]) });
  buttonNamed(host, 'undo done').click();
  await settle();
  assert.deepEqual(pointsSaid(page), ['local:7']);
});

test('finishing a board task says the points changed', async () => {
  const { host, page } = await mount({
    answer: anAnswer([], { board_tasks: [aBoardTask({
      claim: { id: 3, holder: 'Maya', mine: true, done: false }, points: 1 })] }),
    respond: () => Promise.resolve({ status: 200, data: { points: 1 } }),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.deepEqual(pointsSaid(page), ['board:sudan:task:4']);
});

test('a finish the server refuses says nothing of the points', async () => {
  const { host, page } = await mount({
    answer: anAnswer([aTask({ claimed: true })]),
    respond: () => refused(500),
  });
  buttonNamed(host, 'I finished it').click();
  await settle();
  assert.deepEqual(pointsSaid(page), []);
});

test('claiming and letting go say nothing of the points', async () => {
  const { host, page } = await mount({ answer: anAnswer([aTask()]) });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.deepEqual(pointsSaid(page), []);
});


// --- An event's step: its link ------------------------------------------------

test('an event`s step offers its link, in a new tab, under the card`s own words', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({
    step_link: { url: 'https://fund.example/leyla', label: 'Support the speaker' } })]) });
  const link = linkNamed(host, 'Support the speaker');
  assert.ok(link, 'the row has no link for the step');
  assert.equal(link.href, 'https://fund.example/leyla');
  assert.equal(link.target, '_blank');
  assert.equal(link.rel, 'noopener noreferrer');
  assert.equal(link.getAttribute('aria-label'), 'Support the speaker: Write the report');
  assert.ok(linkNamed(host, 'open the task'), 'the way to the page is gone');
});

test('a task with no step link has none, and a server that says nothing of one too', async () => {
  for (const over of [{ step_link: null }, {}]) {
    const { host } = await mount({ answer: anAnswer([aTask(over)]) });
    assert.deepEqual(links(host).map((a) => a.textContent), ['open the task']);
  }
});

test('a step link that is not https is not a link', async () => {
  for (const url of ['javascript:alert(1)', 'http://fund.example/', '', 7]) {
    const { host } = await mount({ answer: anAnswer([aTask({ step_link: { url, label: 'Support the speaker' } })]) });
    assert.equal(linkNamed(host, 'Support the speaker'), null, String(url));
  }
});


// --- A task that is open to everyone -------------------------------------------

test('a task open to everyone shows no count of places', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 500, taken: 0, open_to_all: true })]) });
  assert.equal(placesOf(host, 'local:7'), null);
  assert.ok(buttonNamed(host, 'Claim this task'));
});

test('a task open to everyone still says Full if it ever fills', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 500, taken: 500, full: true, open_to_all: true })]) });
  assert.equal(placesOf(host, 'local:7'), null);
  assert.equal(buttonNamed(host, 'Full').disabled, true);
});

test('a server that says nothing of it keeps the count, whatever the number', async () => {
  // The rule is the server's: the card holds no number of its own for it.
  const { host } = await mount({ answer: anAnswer([aTask({ capacity: 500, taken: 2 })]) });
  assert.equal(placesOf(host, 'local:7').textContent, '2 of 500 taken');
});

// --- the form's rules could not be fetched ----------------------------------

test('a save whose rules could not be fetched says so, and the next press saves', async () => {
  const { host, page } = await mount({ answer: { tasks: [], board_tasks: [], can_edit: true }, canEdit: true });
  const written = [];
  host.kit.request = (card, method, path) => {
    written.push(method + ' ' + path);
    return Promise.resolve({ status: 200, data: {} });
  };
  const form = page.document.createElement('form');
  const input = page.document.createElement('input');
  input.setAttribute('name', 'title');
  input.value = 'What I typed';
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  slot.hidden = true;
  form.appendChild(input);
  form.appendChild(slot);
  host.editor.form = form;
  const asked = importing(page.context, { taskSchema: { safeParse: (data) => ({ success: true, data }) } });

  host.editor.save();
  await settle();
  const said = 'The task was not saved. What you wrote is still here. Try again.';
  assert.equal(slot.textContent, said, 'the form, which covers the card, says nothing');
  assert.equal(slot.hidden, false);
  assert.equal(host.status.textContent, said);
  assert.equal(input.value, 'What I typed');
  assert.deepEqual(written, []);

  host.editor.save();
  await settle();
  assert.deepEqual(written, ['POST /api/tasks/']);
  assert.equal(slot.hidden, true, 'the old message stays on the form');
  // A browser may remember that an address failed, so the retry asks under another.
  assert.deepEqual(asked, ['http://testserver/static/next/schema.mjs', 'http://testserver/static/next/schema.mjs?retry=1']);
});

test('a save the server did not take says so in the form as well', async () => {
  const { host, page } = await mount({ answer: { tasks: [], board_tasks: [], can_edit: true }, canEdit: true });
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 500'), { status: 500 }));
  const form = page.document.createElement('form');
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  form.appendChild(slot);
  host.editor.form = form;
  importing(page.context, { taskSchema: { safeParse: (data) => ({ success: true, data }) } }, 0);
  host.editor.save();
  await settle();
  assert.equal(slot.textContent, 'The task was not saved.');
});

test('a delete the server did not take says so in the form as well', async () => {
  const { host, page } = await mount({ answer: { tasks: [], board_tasks: [], can_edit: true }, canEdit: true });
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 500'), { status: 500 }));
  const form = page.document.createElement('form');
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  form.appendChild(slot);
  host.editor.form = form;
  host.editor.editing = aTask();
  host.editor.remove();
  await settle();
  assert.equal(slot.textContent, 'The task was not taken off the board.');
});

// --- the last day of a claim -------------------------------------------------

const LAST = 'Less than a day left to finish it. After that it is free for others.';
const untilOf = (host) => host.querySelector('.next-until');

test('a claim with days left says the day, quietly', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ claimed: true, held_until: '2027-01-04', last_day: false })]) });
  assert.equal(untilOf(host).textContent, 'Yours until 4 Jan 2027. After that it is free for others.');
  assert.equal(host.querySelector('.next-last-day'), null);
});

test('a claim on its last day says so, on both lists', async () => {
  const over = { held_until: '2027-01-04', last_day: true };
  const local = await mount({ answer: anAnswer([aTask({ claimed: true, ...over })]) });
  assert.equal(local.host.querySelector('.next-last-day').textContent, LAST);
  const board = await mount({ answer: anAnswer([], { board_tasks: [claimable(mine(), over)] }) });
  assert.equal(board.host.querySelector('.next-last-day').textContent, LAST);
});

test('a task let go and taken again does not carry the old last day', async () => {
  const { host } = await mount({ answer: anAnswer([aTask({ claimed: true, held_until: '2027-01-04', last_day: true })]) });
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(untilOf(host), null);
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.ok(buttonNamed(host, 'Let it go'));
  assert.equal(untilOf(host), null);
});

test('a board task let go and taken again does not carry the old last day', async () => {
  const { host } = await mount({
    answer: anAnswer([], { board_tasks: [claimable(mine(), { held_until: '2027-01-04', last_day: true })] }),
    respond: () => Promise.resolve({ status: 200, data: mine() }),
  });
  buttonNamed(host, 'Let it go').click();
  await settle();
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.ok(buttonNamed(host, 'I finished it'));
  assert.equal(untilOf(host), null);
});

// --- how long it is held, as soon as it is taken -----------------------------

test('a task taken here or on the board says at once how long it is held', async () => {
  let taken = false;
  const until = () => (taken ? { claimed: true, held_until: '2027-01-04', last_day: false } : {});
  const { host } = await mount({
    answer: () => anAnswer([aTask(until())], {
      board_tasks: [claimable(taken ? mine() : null, taken ? { held_until: '2027-01-05' } : {})], claim_limit: open(0),
    }),
    respond: () => { taken = true; return Promise.resolve({ status: 200, data: mine() }); },
  });
  buttonNamed(rowOf(host, 'local:7'), 'Claim this task').click();
  await settle();
  await settle();
  assert.match(rowOf(host, 'local:7').querySelector('.next-until').textContent, /^Yours until 4 Jan 2027/);
  buttonNamed(boardRow(host), 'Claim this task').click();
  await settle();
  await settle();
  assert.match(boardRow(host).querySelector('.next-until').textContent, /^Yours until 5 Jan 2027/);
});

test('an older word on the limit does not undo a newer one', async () => {
  const waiting = [];
  let first = true;
  const { host } = await mount({
    answer: () => {
      if (first) { first = false; return anAnswer([aTask()], { claim_limit: open() }); }
      return new Promise((resolve) => waiting.push(resolve));
    },
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  buttonNamed(host, 'Let it go').click();
  await settle();
  assert.equal(waiting.length, 2);
  waiting[1](anAnswer([aTask()], { claim_limit: open() }));
  await settle();
  waiting[0](anAnswer([aTask({ claimed: true })], { claim_limit: reached() }));
  await settle();
  assert.ok(!buttonNamed(host, 'Claim this task').disabled, 'the free task cannot be taken');
});

// --- a press the server refused ----------------------------------------------

test('a step whose event is over says that, and is not called full', async () => {
  const over = 'This event is over; the task is closed.';
  const { host } = await mount({
    answer: anAnswer([aTask({ capacity: 500, open_to_all: true })]),
    respond: () => refused(409, { detail: over, claimed: false }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(host.status.textContent, over);
  assert.equal(host.querySelector('.next-note').textContent, over);
  assert.equal(buttonNamed(host, 'Full'), null);
});

test('claiming a task already finished in another card shows it as done', async () => {
  const { host } = await mount({
    answer: anAnswer([aTask()]),
    respond: () => Promise.resolve({ status: 200, data: { claimed: true, completed: true, taken: 1 } }),
  });
  buttonNamed(host, 'Claim this task').click();
  await settle();
  assert.equal(host.status.textContent, 'You already finished this task.');
  assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
  assert.equal(buttonNamed(host, 'Let it go'), null);
});

test('a finish refused because the claim ran out says why in the row, and the row is brought up to date', async () => {
  let now = aTask({ claimed: true });
  const { host } = await mount({
    answer: () => anAnswer([now]),
    respond: () => refused(403, { detail: 'Claim the task before marking it done.' }),
  });
  now = aTask({ claimed_by: { name: 'Sam Lee', is_you: false } });
  buttonNamed(host, 'I finished it').click();
  await settle();
  await settle();
  assert.match(host.querySelector('.next-note').textContent, /^You no longer hold this task/);
  assert.equal(host.querySelector('.next-taken').textContent, 'Taken by Sam Lee');
  assert.equal(buttonNamed(host, 'I finished it'), null);
});

test('a letting go refused because it is done brings the row up to date', async () => {
  let now = aTask({ claimed: true });
  const { host } = await mount({
    answer: () => anAnswer([now]), respond: () => refused(409, { completed: 'True' }),
  });
  now = aTask({ claimed: true, completed: true });
  buttonNamed(host, 'Let it go').click();
  await settle();
  await settle();
  assert.equal(host.querySelector('.next-done-note').textContent, 'Done');
  assert.equal(host.querySelector('.next-note').textContent, 'The task is done and stays done.');
});

test('a reason said on a row that is folded away now opens the list', async () => {
  let rows = [aTask({ claimed: true }), aTask({ id: 'local:91' }), aTask({ id: 'local:92' }), aTask({ id: 'local:93' })];
  const { host } = await mount({
    answer: () => anAnswer(rows), respond: () => refused(409, { completed: 'True' }),
  });
  rows = [...rows.slice(1), aTask({ claimed: true, completed: true })];
  buttonNamed(host, 'Let it go').click();
  await settle();
  await settle();
  assert.equal(host.expanded, true);
  assert.equal(host.querySelector('.vk-list-open').querySelector('.next-note').textContent, 'The task is done and stays done.');
});

test('a finish, a letting go and an undo that fail say so in the row', async () => {
  for (const [words, task, board, said] of [
    ['I finished it', aTask({ claimed: true }), null, 'The task was not marked as done.'],
    ['Let it go', aTask({ claimed: true }), null, 'The task was not let go.'],
    ['undo done', aTask({ claimed: true, completed: true }), null, 'The task was not changed.'],
    ['I finished it', null, claimable(mine()), 'The task was not marked as done.'],
    ['Let it go', null, claimable(mine()), 'The task was not let go.'],
  ]) {
    const { host } = await mount({
      answer: anAnswer(task ? [task] : [], { board_tasks: board ? [board] : [] }), respond: () => refused(500, null),
    });
    buttonNamed(host, words).click();
    await settle();
    assert.equal(host.querySelector('.next-note').textContent, said);
    assert.equal(host.status.textContent, said);
  }
});

test('the line that says who to ask reads the same for a person and for the team', async () => {
  for (const [name, who] of [['sara', '@sara'], ['', 'the team']]) {
    const { host } = await mount({ answer: anAnswer([aTask()], { help: { name, chat_url: '' } }) });
    assert.equal(host.querySelector('.next-help').childNodes.map((n) => n.textContent).join(''),
      'Stuck or not sure? Ask ' + who + ' in the team chat, about a case, the board, or who does what.');
  }
});
