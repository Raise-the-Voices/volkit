// The "Upcoming events" component, exercised as a person would use it, and the
// form's rules, the real ones.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file with a small DOM and the real kit: the element is put on the
// page, and what it puts there is read back.
//
// Run it with: node --test tests/events_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage, element, importing, withImport } from './kit_shim.mjs';
import { eventRules, eventSchema, fieldErrors, LIMITS, PAST_START } from '../dashboard/static/events/schema.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/events.js'), 'utf8');
const PATH = '/api/events/';

const EVENT = {
  id: 7,
  title: 'Evidence workshop',
  starts_at: '2027-01-14T18:30:00Z',
  url: 'https://raisethevoices.org/events/evidence',
  speaker: 'Leyla A.',
  fundraiser_url: 'https://fund.example/leyla',
  active: true,
};

async function settle() {
  for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

// The element on a page, in the card's section. `answer` is what the server
// says: the list, or an Error for a read that failed.
async function mount(answer) {
  const page = makePage({ source: withImport(SOURCE), name: 'events', answers: { [PATH]: answer } });
  const host = new page.defined['volkit-events']();
  host.dataset.up = 'http://testserver';
  const section = element('section', { classes: ['events-section'] });
  section.appendChild(host);
  host.connectedCallback();
  await settle();
  return { host, section, page };
}

function words(node) {
  return [node.textContent, ...node.children.map(words)].join(' ');
}

function links(host) {
  return host.querySelectorAll('.events-link');
}

test('a volunteer sees what the event is, when it starts, who speaks and the two links', async () => {
  const { host, section } = await mount({ events: [EVENT], can_edit: false });
  assert.equal(host.hidden, false);
  assert.equal(section.hidden, false);
  assert.equal(host.querySelector('.events-title').textContent, 'Evidence workshop');
  assert.equal(host.querySelector('.events-speaker').textContent, 'Leyla A.');
  const found = links(host);
  assert.deepEqual(found.map((a) => a.textContent), ['Read about it', 'Support the speaker']);
  assert.equal(found[0].href, EVENT.url);
  assert.equal(found[1].href, EVENT.fundraiser_url);
  assert.equal(found[1].rel, 'noopener noreferrer');
});

test('the start is shown in the reader\'s own locale, from one instant', async () => {
  const { host } = await mount({ events: [EVENT], can_edit: false });
  const time = host.querySelector('.events-when');
  assert.equal(time.dateTime, EVENT.starts_at);
  const own = new Date(EVENT.starts_at).toLocaleString(undefined, {
    weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
  });
  assert.equal(time.textContent, own);
});

test('an event with no fundraiser has no "Support the speaker" link', async () => {
  const { host } = await mount({ events: [{ ...EVENT, fundraiser_url: '' }], can_edit: false });
  assert.deepEqual(links(host).map((a) => a.textContent), ['Read about it']);
});

test('a link that is not https is not shown', async () => {
  const bad = { ...EVENT, url: 'javascript:alert(1)', fundraiser_url: 'http://fund.example/leyla' };
  const { host } = await mount({ events: [bad], can_edit: false });
  assert.equal(links(host).length, 0);
});

test('an event with no speaker and no links is a title and a time', async () => {
  const bare = { id: 8, title: 'Vigil', starts_at: EVENT.starts_at, url: '', speaker: '', fundraiser_url: '' };
  const { host } = await mount({ events: [bare], can_edit: false });
  assert.equal(host.querySelector('.events-speaker'), null);
  assert.equal(host.querySelector('.events-links'), null);
  assert.equal(host.querySelector('.events-title').textContent, 'Vigil');
});

test('the events come in the order the server gives them', async () => {
  const second = { ...EVENT, id: 9, title: 'Second' };
  const { host } = await mount({ events: [EVENT, second], can_edit: false });
  assert.deepEqual(host.querySelectorAll('.events-title').map((n) => n.textContent),
    ['Evidence workshop', 'Second']);
});

test('a volunteer is given no editor controls', async () => {
  const { host } = await mount({ events: [EVENT], can_edit: false });
  assert.equal(host.querySelectorAll('.events-alt').length, 0);
});

test('an editor is given edit and delete on each event', async () => {
  const { host } = await mount({ events: [{ ...EVENT, has_steps: true }], can_edit: true });
  assert.deepEqual(host.querySelectorAll('.events-alt').map((n) => n.textContent),
    ['Edit this event', 'Delete this event']);
});

test('with no event to come the card stays and says so', async () => {
  const { host, section } = await mount({ events: [], can_edit: false });
  assert.equal(host.hidden, false);
  assert.equal(section.hidden, false);
  assert.equal(host.children[0].textContent, 'No events coming up.');
});

test('a read that failed leaves the section and says it could not be loaded', async () => {
  const { host, section } = await mount(new Error('404'));
  assert.equal(host.hidden, false);
  assert.equal(section.hidden, false);
  assert.equal(host.children[0].textContent, 'The events could not be loaded.');
});

test('an editor keeps the card with no event to come, to add the first one', async () => {
  const { host, section } = await mount({ events: [], can_edit: true });
  assert.equal(host.hidden, false);
  assert.equal(section.hidden, false);
  assert.match(words(host), /Add one/);
});

test('a second connect does not build the card or read again', async () => {
  const { host } = await mount({ events: [EVENT], can_edit: false });
  const list = host.children[0];
  host.connectedCallback();
  await settle();
  assert.equal(host.children[0], list);
});

// --- the steps of an event ----------------------------------------------

const STEPS = [
  { id: 11, title: 'Share the event: Evidence workshop', description: 'Share it.', order: 1, due_on: '2027-01-13', done: false, link: EVENT.url },
  { id: 12, title: 'Invite your friends: Evidence workshop', description: 'Invite.', order: 2, due_on: '2027-01-13', done: true, link: EVENT.url },
  { id: 13, title: 'Post about the event live: Evidence workshop', description: 'Post.', order: 3, due_on: '2027-01-14', done: false, link: EVENT.url },
  { id: 14, title: 'Support the speaker: Evidence workshop', description: 'Visit.', order: 4, due_on: '2027-01-14', done: false, link: EVENT.fundraiser_url },
];

// The fifth step comes only when the server has a Ghost address to give it.
const STEP_FIVE = { id: 15, title: 'Write about the speaker: Evidence workshop', description: 'Write.', order: 5, due_on: '2027-01-14', done: false, link: 'https://ghost.example/ghost/#/editor/post' };

// The element with a kit that writes down what was sent. `fail` is the path
// that answers with an error.
async function mountWriting(list, { fail = null } = {}) {
  const sent = [];
  const kit = {
    // A copy each time: the card changes the steps it is given, as the page does.
    getJSON: () => Promise.resolve(JSON.parse(JSON.stringify(list))),
    request: (host, method, path) => {
      sent.push(method + ' ' + path);
      return path === fail ? Promise.reject(new Error('no')) : Promise.resolve({});
    },
  };
  const page = makePage({ source: withImport(SOURCE), name: 'events', kit });
  const host = new page.defined['volkit-events']();
  host.dataset.up = 'http://testserver';
  const section = element('section', { classes: ['events-section'] });
  section.appendChild(host);
  host.connectedCallback();
  await settle();
  return { host, sent, page };
}

test('the steps are under their event, in the order the server gives them', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  assert.deepEqual(host.querySelectorAll('.events-step-title').map((n) => n.textContent),
    STEPS.map((s) => s.title));
});

test('the viewer\'s own done state is shown on each step', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  assert.deepEqual(host.querySelectorAll('.events-done').map((n) => n.textContent),
    ['Mark done', 'Done ✓', 'Mark done', 'Mark done']);
  assert.deepEqual(host.querySelectorAll('.events-done').map((n) => n.getAttribute('aria-pressed')),
    ['false', 'true', 'false', 'false']);
});

test('the first two steps share the event\'s link, the others are links', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  const shares = host.querySelectorAll('volkit-share');
  assert.equal(shares.length, 2);
  assert.equal(shares[0].dataset.url, EVENT.url);
  assert.equal(shares[0].dataset.title, 'Evidence workshop');
  const steps = host.querySelectorAll('.events-step');
  assert.equal(steps[2].querySelectorAll('.events-link')[0].href, EVENT.url);
  assert.equal(steps[3].querySelectorAll('.events-link')[0].href, EVENT.fundraiser_url);
});

test('a step the server left out is not on the card', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS.slice(0, 3) }], can_edit: false });
  assert.equal(host.querySelectorAll('.events-step').length, 3);
  assert.doesNotMatch(words(host), /Support the speaker: /);
});

test('the day a step is due is told, and no words to post are on the card', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  assert.equal(host.querySelectorAll('.events-step-due').length, 4);
  assert.match(host.querySelectorAll('.events-step-due')[0].textContent, /^Due /);
});

test('the steps are one closed line, "Your steps · N/M done", and open to the list', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  const boxes = host.querySelectorAll('details');
  assert.equal(boxes.length, 1);
  assert.ok(!boxes[0].open && !boxes[0].hasAttribute('open'), 'closed by default');
  const head = boxes[0].querySelector('summary');
  assert.equal(head.textContent, 'Your steps \u00b7 1/4 done');
  assert.equal(boxes[0].querySelectorAll('.events-step').length, 4);
});

test('the count follows the done state, both ways', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  const head = () => host.querySelector('summary').textContent;
  host.querySelectorAll('.events-done')[0].click();
  await settle();
  assert.equal(head(), 'Your steps \u00b7 2/4 done');
  host.querySelectorAll('.events-done')[0].click();
  await settle();
  assert.equal(head(), 'Your steps \u00b7 1/4 done');
});

test('the count is of the steps shown', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS.slice(0, 3) }], can_edit: false });
  assert.equal(host.querySelector('summary').textContent, 'Your steps \u00b7 1/3 done');
});

test('a failed press leaves the count as it was', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false },
    { fail: '/api/tasks/11/claim/' });
  host.querySelectorAll('.events-done')[0].click();
  await settle();
  assert.equal(host.querySelector('summary').textContent, 'Your steps \u00b7 1/4 done');
});

test('the fundraiser link is in the header only when the event has no steps', async () => {
  const without = await mountWriting({ events: [EVENT], can_edit: false });
  assert.deepEqual(without.host.querySelector('.events-links').querySelectorAll('.events-link').map((n) => n.textContent),
    ['Read about it', 'Support the speaker']);
  const withSteps = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  assert.deepEqual(withSteps.host.querySelector('.events-links').querySelectorAll('.events-link').map((n) => n.textContent),
    ['Read about it']);
  assert.equal(withSteps.host.querySelectorAll('.events-link')
    .filter((n) => n.href === EVENT.fundraiser_url).length, 1);
});

test('marking a step done takes it on, then finishes it, with the tasks\' own endpoints', async () => {
  const { host, sent } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  const button = host.querySelectorAll('.events-done')[0];
  button.click();
  await settle();
  assert.deepEqual(sent, ['POST /api/tasks/11/claim/', 'POST /api/tasks/11/complete/']);
  assert.equal(button.textContent, 'Done ✓');
  assert.equal(button.getAttribute('aria-pressed'), 'true');
});

test('a step that is done is taken back with the complete endpoint', async () => {
  const { host, sent } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  const button = host.querySelectorAll('.events-done')[1];
  button.click();
  await settle();
  assert.deepEqual(sent, ['DELETE /api/tasks/12/complete/']);
  assert.equal(button.textContent, 'Mark done');
});

test('a step that could not be saved stays as it was and says so', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false },
    { fail: '/api/tasks/11/claim/' });
  const button = host.querySelectorAll('.events-done')[0];
  button.click();
  await settle();
  await settle();
  assert.equal(button.textContent, 'Mark done');
  assert.match(host.querySelector('.events-status').textContent, /not saved/);
});

test('an editor is given "Create steps" on an event that has none', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: false, can_make_steps: true, steps: [] }], can_edit: true });
  assert.equal(host.querySelectorAll('[data-events-steps-make]').length, 1);
});

test('a volunteer is not given "Create steps"', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: false, can_make_steps: true, steps: [] }], can_edit: false });
  assert.equal(host.querySelectorAll('[data-events-steps-make]').length, 0);
});

test('an editor is not given "Create steps" once the steps are made', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, can_make_steps: false, steps: STEPS }], can_edit: true });
  assert.equal(host.querySelectorAll('[data-events-steps-make]').length, 0);
});

test('"Create steps" asks the server to make them, then reads the events again', async () => {
  const { host, sent } = await mountWriting({ events: [{ ...EVENT, has_steps: false, can_make_steps: true, steps: [] }], can_edit: true });
  host.querySelectorAll('[data-events-steps-make]')[0].click();
  await settle();
  assert.deepEqual(sent, ['POST /api/events/7/steps/']);
});

// --- the form's rules -----------------------------------------------------

const GOOD = {
  title: 'Evidence workshop',
  starts_at: new Date(Date.now() + 7 * 864e5).toISOString(),
  speaker: 'Leyla A.',
  url: 'https://raisethevoices.org/events/evidence',
  fundraiser_url: 'https://fund.example/leyla',
};

function refused(over) {
  const parsed = eventSchema.safeParse({ ...GOOD, ...over });
  if (parsed.success) return null;
  return fieldErrors(parsed.error);
}

test('a whole event passes', () => {
  assert.equal(refused({}), null);
});

test('only a title and a start are needed', () => {
  assert.equal(refused({ speaker: '', url: '', fundraiser_url: '' }), null);
});

test('a missing title or start is refused with its own words', () => {
  assert.equal(refused({ title: '   ' }).title, 'Say what the event is.');
  assert.equal(refused({ starts_at: '' }).starts_at, 'Choose when it starts.');
  assert.equal(refused({ starts_at: 'soon' }).starts_at, 'Choose when it starts.');
});

test('the limits are held', () => {
  assert.ok(refused({ title: 'x'.repeat(LIMITS.titleMax + 1) }).title);
  assert.ok(refused({ speaker: 'x'.repeat(LIMITS.speakerMax + 1) }).speaker);
  assert.ok(refused({ url: 'https://x.example/' + 'x'.repeat(LIMITS.urlMax) }).url);
  assert.equal(refused({ title: 'x'.repeat(LIMITS.titleMax) }), null);
});

test('both links must be https', () => {
  for (const link of ['http://x.example/e', 'javascript:alert(1)', 'ftp://x.example']) {
    assert.equal(refused({ url: link }).url, 'Use a link that starts with https://.');
    assert.equal(refused({ fundraiser_url: link }).fundraiser_url, 'Use a link that starts with https://.');
  }
});

test('a start in the past is refused with the message, on the start', () => {
  assert.equal(refused({ starts_at: '1999-06-09T10:00:00.000Z' }).starts_at, PAST_START);
});

test('a start a minute ahead passes, and one a second behind does not', () => {
  assert.equal(refused({ starts_at: new Date(Date.now() + 60000).toISOString() }), null);
  assert.equal(refused({ starts_at: new Date(Date.now() - 1000).toISOString() }).starts_at, PAST_START);
});

test('the form is judged against the clock at the moment it is checked', () => {
  const real = Date.now;
  try {
    const start = '2030-01-01T10:00:00.000Z';
    Date.now = () => Date.parse('2029-12-31T10:00:00Z');
    assert.equal(refused({ starts_at: start }), null);
    Date.now = () => Date.parse('2030-01-02T10:00:00Z');
    assert.equal(refused({ starts_at: start }).starts_at, PAST_START);
  } finally {
    Date.now = real;
  }
});

// --- the dialog: what the editor reads when the start is refused ---------------

// A form with the five fields and their error slots, enough for save().
function fakeForm(values) {
  const slots = {};
  const inputs = {};
  Object.keys(values).forEach((name) => {
    slots[name] = { hidden: true, textContent: '' };
    inputs[name] = { value: values[name], attrs: {}, focused: false,
      setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; },
      focus() { this.focused = true; } };
  });
  return {
    slots, inputs,
    querySelector(selector) {
      const error = /^\[data-error="(\w+)"\]$/.exec(selector);
      if (error) return slots[error[1]] || null;
      const name = /^\[name="(\w+)"\]$/.exec(selector);
      return name ? inputs[name[1]] || null : null;
    },
    querySelectorAll() { return []; },
  };
}

async function editorDialog(values, request) {
  const { host } = await mount({ events: [], can_edit: true });
  const calls = { closed: 0, said: [] };
  host.form = fakeForm(values);
  host.editing = null;
  host.schema = () => Promise.resolve({ eventRules, eventSchema, fieldErrors });
  host.kit = { request };
  host.closeForm = () => { calls.closed += 1; };
  host.say = (words, isError) => calls.said.push([words, !!isError]);
  host.reload = () => {};
  return { host, calls };
}

const TYPED = { title: 'Vigil', starts_at: '1999-06-09T10:00', speaker: 'Leyla A.', url: '', fundraiser_url: '' };

test('a past start typed in the form is refused on the date field, the dialog stays open and nothing is sent', async () => {
  let sent = 0;
  const { host, calls } = await editorDialog(TYPED, () => { sent += 1; return Promise.resolve({}); });
  host.save();
  await settle();
  assert.equal(sent, 0);
  assert.equal(calls.closed, 0);
  assert.equal(host.form.slots.starts_at.textContent, PAST_START);
  assert.equal(host.form.slots.starts_at.hidden, false);
  assert.equal(host.form.inputs.starts_at.focused, true);
  assert.equal(host.form.inputs.title.value, 'Vigil');
  assert.equal(host.form.inputs.speaker.value, 'Leyla A.');
});

// The start as the form's field shows it: the reader's own time, with no seconds.
function inField(iso) {
  const then = new Date(iso);
  return new Date(then.getTime() - then.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

test('an event that has begun can be put right while its start is left as it is', async () => {
  const begun = new Date(Date.now() - 3600000).toISOString().replace(/\d\d\.\d+Z$/, '42Z');
  const sent = [];
  const { host } = await editorDialog({ ...TYPED, starts_at: inField(begun) },
    (card, method, path, body) => { sent.push([method, body]); return Promise.resolve({}); });
  host.editing = { ...EVENT, starts_at: begun };
  host.save();
  await settle();
  assert.equal(sent.length, 1);
  assert.equal(sent[0][0], 'PUT');
  assert.equal(sent[0][1].starts_at, begun, 'the start is not the one the server has');
});

test('an event that has begun is still not moved to another moment in the past', async () => {
  const begun = new Date(Date.now() - 3600000).toISOString();
  const { host } = await editorDialog({ ...TYPED, starts_at: inField(new Date(Date.now() - 7200000)) },
    () => assert.fail('it was sent'));
  host.editing = { ...EVENT, starts_at: begun };
  host.save();
  await settle();
  assert.equal(host.form.slots.starts_at.textContent, PAST_START);
});

test('a 400 from the server is shown on its field, the dialog stays open and the typed values stay', async () => {
  const future = '2099-01-01T10:00';
  const refusal = Object.assign(new Error('http 400'), { status: 400, data: { starts_at: [PAST_START] } });
  const { host, calls } = await editorDialog({ ...TYPED, starts_at: future }, () => Promise.reject(refusal));
  host.save();
  await settle();
  assert.equal(calls.closed, 0);
  assert.deepEqual(calls.said, [['The event was not saved.', true]]);
  assert.equal(host.form.slots.starts_at.textContent, PAST_START);
  assert.equal(host.form.inputs.starts_at.value, future);
  assert.equal(host.form.inputs.title.value, 'Vigil');
});

test('the fifth step is a link to write in Ghost, and is counted with the others', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: [...STEPS, STEP_FIVE] }], can_edit: false });
  const steps = host.querySelectorAll('.events-step');
  assert.equal(steps.length, 5);
  const link = steps[4].querySelectorAll('.events-link')[0];
  assert.equal(link.textContent, 'Write in Ghost');
  assert.equal(link.href, STEP_FIVE.link);
  assert.equal(host.querySelector('summary').textContent, 'Your steps \u00b7 1/5 done');
});

test('an editor is given the button when the server says a step can be made', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, can_make_steps: true, steps: STEPS }], can_edit: true });
  assert.equal(host.querySelectorAll('[data-events-steps-make]').length, 1);
  assert.equal(host.querySelectorAll('.events-step').length, 4);
});

test('a volunteer is not given the button when a step can be made', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, can_make_steps: true, steps: STEPS }], can_edit: false });
  assert.equal(host.querySelectorAll('[data-events-steps-make]').length, 0);
});

test('an editor has no button when the server says no step can be made', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, can_make_steps: false, steps: STEPS }], can_edit: true });
  assert.equal(host.querySelectorAll('[data-events-steps-make]').length, 0);
});

test('five events show, and the rest open on one press', async () => {
  const events = Array.from({ length: 7 }, (_, i) => ({ ...EVENT, id: i + 1 }));
  const { host } = await mount({ events, can_edit: false });
  assert.equal(host.querySelectorAll('.events-item').length, 7);
  assert.equal(host.querySelector('.vk-list-rest').querySelectorAll('.events-item').length, 2);
  assert.equal(host.querySelector('.events-more').textContent, 'Read more (2 more)');
});

test('five or fewer have no button', async () => {
  const { host } = await mount({ events: [EVENT], can_edit: false });
  assert.equal(host.querySelectorAll('.events-more').length, 0);
});

test('where it is shows as words, or as a link to join', async () => {
  const events = [{ ...EVENT, id: 1, place: 'Room 2' }, { ...EVENT, id: 2, place: 'https://meet.example/x' }];
  const { host } = await mount({ events, can_edit: false });
  const places = host.querySelectorAll('.events-place');
  assert.equal(places[0].textContent, 'Room 2');
  assert.equal(places[1].querySelector('.events-link').textContent, 'Join the event');
});

test('a second Save or Delete while the first is on its way writes nothing more', async () => {
  const { host } = await mount({ events: [EVENT], can_edit: true });
  const written = [];
  host.kit.request = (card, method, path) => { written.push(method + ' ' + path); return new Promise(() => {}); };
  host.editing = EVENT;
  host.remove();
  host.remove();
  host.form = element('form');
  host.schemaPromise = Promise.resolve({ eventSchema: { safeParse: (data) => ({ success: true, data }) } });
  host.save();
  host.save();
  await settle();
  assert.deepEqual(written, ['DELETE /api/events/7/', 'PUT /api/events/7/']);
});


// --- The points in the nav bar ---------------------------------------------

const pointsSaid = (page) => page.document.said
  .filter((event) => /:changed$/.test(event.type) && event.detail.type === 'points')
  .map((event) => event.detail.id);

test('marking a step done says the points changed, so the bar reads them again', async () => {
  const { host, page } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  host.querySelectorAll('.events-done')[0].click();
  await settle();
  assert.deepEqual(pointsSaid(page), [11]);
});

test('taking a step back says the points changed', async () => {
  const { host, page } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  host.querySelectorAll('.events-done')[1].click();
  await settle();
  assert.deepEqual(pointsSaid(page), [12]);
});

test('a step that could not be saved says nothing of the points', async () => {
  const { host, page } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false },
    { fail: '/api/tasks/11/claim/' });
  host.querySelectorAll('.events-done')[0].click();
  await settle();
  await settle();
  assert.deepEqual(pointsSaid(page), []);
});

// --- the form's rules could not be fetched ----------------------------------

test('a save whose rules could not be fetched says so, and the next press saves', async () => {
  const { host, page } = await mount({ events: [], can_edit: true });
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
  host.form = form;
  const asked = importing(page.context, { eventSchema: { safeParse: (data) => ({ success: true, data }) } });

  host.save();
  await settle();
  const said = 'The event was not saved. What you wrote is still here. Try again.';
  assert.equal(slot.textContent, said, 'the form, which covers the card, says nothing');
  assert.equal(slot.hidden, false);
  assert.equal(host.status.textContent, said);
  assert.equal(input.value, 'What I typed');
  assert.deepEqual(written, []);

  host.save();
  await settle();
  assert.deepEqual(written, ['POST /api/events/']);
  assert.equal(slot.hidden, true, 'the old message stays on the form');
  // A browser may remember that an address failed, so the retry asks under another.
  assert.deepEqual(asked, ['http://testserver/static/events/schema.mjs', 'http://testserver/static/events/schema.mjs?retry=1']);
});

test('a save the server did not take says so in the form as well', async () => {
  const { host, page } = await mount({ events: [], can_edit: true });
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 500'), { status: 500 }));
  const form = page.document.createElement('form');
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  form.appendChild(slot);
  host.form = form;
  importing(page.context, { eventSchema: { safeParse: (data) => ({ success: true, data }) } }, 0);
  host.save();
  await settle();
  assert.equal(slot.textContent, 'The event was not saved.');
});

test('a delete the server did not take says so in the form as well', async () => {
  const { host, page } = await mount({ events: [], can_edit: true });
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 500'), { status: 500 }));
  const form = page.document.createElement('form');
  const slot = page.document.createElement('p');
  slot.setAttribute('data-error', 'form');
  form.appendChild(slot);
  host.form = form;
  host.editing = { id: 7 };
  host.remove();
  await settle();
  assert.equal(slot.textContent, 'The event was not deleted.');
});

test('an event that was kept is not said to be deleted', async () => {
  const { host } = await mount({ events: [], can_edit: true });
  host.kit.request = () => Promise.resolve({ status: 200, data: { id: 7, archived: true } });
  host.closeForm = () => {};
  const said = [];
  host.say = (text) => said.push(text);
  host.editing = { id: 7 };
  host.remove();
  await settle();
  assert.deepEqual(said, ['The event was taken off the board. What was finished stays on record.']);
});

test('a step of an event that is over says so, not to try again', async () => {
  const { host } = await mountWriting({ events: [{ ...EVENT, has_steps: true, steps: STEPS }], can_edit: false });
  const over = 'This event is over; the task is closed.';
  host.kit.request = () => Promise.reject(Object.assign(new Error('http 409'), { status: 409, data: { detail: over } }));
  host.querySelectorAll('.events-done')[0].click();
  await settle();
  assert.equal(host.querySelector('.events-status').textContent, over);
});
