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
import { makePage, element } from './kit_shim.mjs';
import { eventSchema, fieldErrors, LIMITS } from '../dashboard/static/events/schema.mjs';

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
  const page = makePage({ source: SOURCE, name: 'events', answers: { [PATH]: answer } });
  const host = new page.defined['volkit-events']();
  host.dataset.up = 'http://testserver';
  const section = element('section', { classes: ['events-section'] });
  section.appendChild(host);
  host.connectedCallback();
  await settle();
  return { host, section };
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
    weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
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
  const { host } = await mount({ events: [EVENT], can_edit: true });
  assert.deepEqual(host.querySelectorAll('.events-alt').map((n) => n.textContent),
    ['Edit this event', 'Delete this event']);
});

test('with no event to come the card leaves the page', async () => {
  const { host, section } = await mount({ events: [], can_edit: false });
  assert.equal(host.hidden, true);
  assert.equal(section.hidden, true);
  assert.equal(host.children.length, 0);
});

test('a read that failed leaves the card off the page', async () => {
  const { host, section } = await mount(new Error('404'));
  assert.equal(host.hidden, true);
  assert.equal(section.hidden, true);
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

// --- the form's rules -----------------------------------------------------

const GOOD = {
  title: 'Evidence workshop',
  starts_at: '2027-01-14T18:30:00.000Z',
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
