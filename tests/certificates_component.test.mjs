// The "Your certificates" component, exercised as a person would use it.
//
// The component is a custom element that builds its own DOM, so the tests drive
// the real file: a small DOM stands in for the browser, the component is put on
// the page, and what it puts there is read back.
//
// Run it with: node --test tests/certificates_component.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { makePage, element } from './kit_shim.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/certificates.js'), 'utf8');

// --- the page the component runs on ---------------------------------------

// Mount the element and let it finish its work.
async function mount({ answer }) {
  const page = makePage({
    source: SOURCE,
    name: 'certificates',
    answers: { '/api/me/certificates/': answer },
  });
  const Element = page.defined['volkit-certificates'];
  const host = new Element();
  host.dataset.up = 'http://testserver';
  // The card the element sits in: the section hides with it.
  const card = element('section', { classes: ['card', 'cert-section'] });
  card.appendChild(host);
  host.connectedCallback();
  // Let the promises settle.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, card };
}

function aCertificate(over) {
  return Object.assign({
    id: 'volunteer',
    name: 'Volunteer, Raise the Voices',
    state: 'in_progress',
    note: '3 steps remain.',
    earned_at: null,
    progress: 1,
    target: 4,
  }, over);
}

function anAnswer(rows) {
  return { certificates: rows };
}

// --- the tests ------------------------------------------------------------

test('the card shows the certificates it is given', async () => {
  const { host } = await mount({ answer: anAnswer([aCertificate()]) });
  const rows = host.querySelectorAll('.cert-item');
  assert.equal(rows.length, 1);
  assert.equal(host.querySelector('.cert-name').textContent, 'Volunteer, Raise the Voices');
  assert.equal(host.querySelector('.cert-note').textContent, '3 steps remain.');
});

test('a certificate that is not earned has a hollow seal', async () => {
  const { host } = await mount({ answer: anAnswer([aCertificate()]) });
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), true);
});

test('a certificate that is earned has a filled seal', async () => {
  const { host } = await mount({
    answer: anAnswer([aCertificate({ state: 'earned', earned_at: '2026-03-04T10:00:00Z' })]),
  });
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), false);
});

test('a certificate that is earned says when', async () => {
  const { host } = await mount({
    answer: anAnswer([aCertificate({ state: 'earned', earned_at: '2026-03-04T10:00:00Z' })]),
  });
  assert.equal(host.querySelector('.cert-when').textContent, 'Finished March 2026');
});

test('a certificate that is not earned says no date', async () => {
  const { host } = await mount({ answer: anAnswer([aCertificate()]) });
  assert.equal(host.querySelector('.cert-when'), null);
});

test('the meter shows how much of the certificate is done', async () => {
  const { host } = await mount({ answer: anAnswer([aCertificate({ progress: 1, target: 4 })]) });
  assert.equal(host.querySelector('.cert-meter-fill').style.width, '25%');
  assert.equal(host.querySelector('.cert-progress').textContent, '1 of 4 done');
});

test('a certificate that is earned has no meter', async () => {
  const { host } = await mount({
    answer: anAnswer([aCertificate({ state: 'earned', earned_at: '2026-03-04T10:00:00Z' })]),
  });
  assert.equal(host.querySelector('.cert-meter'), null);
});

test('the card stays and says so when there is nothing to show', async () => {
  const { host, card } = await mount({ answer: anAnswer([]) });
  assert.equal(card.hidden, false);
  assert.equal(host.hidden, false);
  assert.equal(host.querySelector('.vk-empty').textContent, 'No certificates started yet.');
  assert.equal(host.querySelectorAll('.cert-item').length, 0);
});

test('the card stays and says so when the answer cannot be read', async () => {
  const { host, card } = await mount({ answer: new Error('down') });
  assert.equal(card.hidden, false);
  assert.equal(host.querySelector('.vk-empty').textContent, 'Your certificates could not be loaded.');
  assert.equal(host.querySelectorAll('.cert-item').length, 0);
});

test('the text of a certificate is written as text, never as markup', async () => {
  const { host } = await mount({
    answer: anAnswer([aCertificate({ name: '<img src=x onerror=alert(1)>' })]),
  });
  const name = host.querySelector('.cert-name');
  assert.equal(name.textContent, '<img src=x onerror=alert(1)>');
  assert.equal(name.children.length, 0, 'the name was built as markup');
});

test('a date that cannot be read is no date', async () => {
  const { host } = await mount({
    answer: anAnswer([aCertificate({ state: 'earned', earned_at: 'not a date' })]),
  });
  assert.equal(host.querySelector('.cert-when'), null);
});

// --- asking for a certificate ---------------------------------------------

// Mount with a kit of the test's own, so what the card sends is written down
// and the server's answer is the test's to give.
async function mountAsking({ rows, answer, linkedtrust }) {
  const sent = [];
  let release;
  const kit = {
    getJSON: () => Promise.resolve({ certificates: rows, ...(linkedtrust === undefined ? {} : { linkedtrust }) }),
    post: (host, path, body) => {
      sent.push({ path, body });
      return new Promise((resolve, reject) => {
        release = () => (answer instanceof Error ? reject(answer) : resolve(answer));
      });
    },
  };
  const page = makePage({ source: SOURCE, name: 'certificates', kit });
  const Element = page.defined['volkit-certificates'];
  const host = new Element();
  host.dataset.up = 'http://testserver';
  const card = element('section', { classes: ['card', 'cert-section'] });
  card.appendChild(host);
  host.connectedCallback();
  for (let n = 0; n < 4; n++) await new Promise((resolve) => setTimeout(resolve, 0));
  return { host, card, sent, answerNow: async () => { release(); for (let n = 0; n < 4; n++) await new Promise((r) => setTimeout(r, 0)); } };
}

const TASKS = { id: 'case-advocate', name: 'Case Advocate', note: 'x', earned_at: null, progress: 5, target: 5 };

function inThePage(node) {
  for (let up = node; up; up = up.parentNode) if (up.tagName === 'UL') return true;
  return false;
}

test('a certificate that is ready has a button to ask for it', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }] });
  const button = host.querySelector('.cert-request');
  assert.equal(button.textContent, 'Request certificate');
});

test('no button before the tasks are done, or after the ask', async () => {
  for (const state of ['in_progress', 'requested', 'issued']) {
    const { host } = await mountAsking({ rows: [{ ...TASKS, state, link: 'https://certs.example/a', issued_at: '2026-03-04T10:00:00Z' }] });
    assert.equal(host.querySelector('.cert-request'), null, state);
  }
});

test('the onboarding certificate has no button, even when it is earned', async () => {
  const { host } = await mountAsking({ rows: [aCertificate({ state: 'earned', earned_at: '2026-03-04T10:00:00Z' })] });
  assert.equal(host.querySelector('.cert-request'), null);
});

test('pressing the button asks the server for that certificate and disables it', async () => {
  const { host, sent } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }], answer: { state: 'requested' } });
  const button = host.querySelector('.cert-request');
  button.click();
  button.click();
  assert.equal(sent.length, 1, 'a second press sent a second ask');
  assert.equal(sent[0].path, '/api/me/certificates/case-advocate/request/');
  assert.equal(button.disabled, true);
});

test('the pressed button stays on the page until the server has answered', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }], answer: { state: 'requested' } });
  const button = host.querySelector('.cert-request');
  button.click();
  assert.equal(inThePage(button), true, 'the button left the page under the finger');
});

test('after the ask the row says Requested and the button is gone, with no reload', async () => {
  const { host, answerNow } = await mountAsking({
    rows: [{ ...TASKS, state: 'ready' }],
    answer: { ...TASKS, state: 'requested', note: 'Asked for.' },
  });
  host.querySelector('.cert-request').click();
  await answerNow();
  assert.equal(host.querySelector('.cert-request'), null);
  assert.equal(host.querySelector('.cert-status').textContent, 'Requested');
  assert.equal(host.querySelectorAll('.cert-item').length, 1);
});

test('a refused ask says so in the row and the button comes back', async () => {
  const failure = Object.assign(new Error('http 409'), { status: 409, data: { detail: 'You have already asked for this certificate.' } });
  const { host, answerNow } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }], answer: failure });
  const button = host.querySelector('.cert-request');
  button.click();
  await answerNow();
  assert.equal(button.disabled, false);
  const problem = host.querySelector('.cert-problem');
  assert.equal(problem.hidden, false);
  assert.equal(problem.textContent, 'You have already asked for this certificate.');
});

test('an ask that failed to arrive says so, never nothing', async () => {
  const { host, answerNow } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }], answer: new Error('down') });
  host.querySelector('.cert-request').click();
  await answerNow();
  const problem = host.querySelector('.cert-problem');
  assert.equal(problem.hidden, false);
  assert.equal(problem.textContent, 'The request was not sent. Try again.');
});

test('an issued certificate links to where it is, in a new tab', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'issued', link: 'https://certs.example/a', issued_at: '2026-03-04T10:00:00Z' }] });
  const link = host.querySelector('.cert-link');
  assert.equal(link.textContent, 'View certificate');
  assert.equal(link.getAttribute('href'), 'https://certs.example/a');
  assert.equal(link.getAttribute('target'), '_blank');
  assert.equal(link.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(host.querySelector('.cert-when').textContent, 'Issued March 2026');
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), false);
});

test('a link that is not http or https is not a link', async () => {
  for (const link of ['javascript:alert(1)', 'ftp://certs.example/a', 'data:text/html,x', '']) {
    const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'issued', link, issued_at: '2026-03-04T10:00:00Z' }] });
    assert.equal(host.querySelector('.cert-link'), null, link);
  }
});

test('a certificate that has been asked for has no meter and a hollow seal', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'requested' }] });
  assert.equal(host.querySelector('.cert-meter'), null);
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), true);
});

// --- a certificate with levels ---------------------------------------------

// The row the server sends for one: the keys of a plain row, and the level's own.
function aLevelled(over) {
  return Object.assign({
    id: 'storyteller', name: 'Storyteller', state: 'in_progress', note: 'Earn 5 points to reach Silver.',
    earned_at: null, progress: 3, target: 5, level: null, level_label: null, next_level: 'silver', history: [],
  }, over);
}

const text = (host, selector) => {
  const node = host.querySelector(selector);
  return node ? node.textContent : null;
};

test('below Silver the card says how many points are left, and has no level and no button', async () => {
  const { host } = await mountAsking({ rows: [aLevelled()] });
  assert.equal(text(host, '.cert-progress'), '2 points to Silver');
  assert.equal(host.querySelector('.cert-level'), null);
  assert.equal(host.querySelector('.cert-request'), null);
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), true);
});

test('one point away is said in the singular', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({ progress: 4 })] });
  assert.equal(text(host, '.cert-progress'), '1 point to Silver');
});

test('at Silver the level is written out beside the name and the button names it', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'silver', level_label: 'Silver', next_level: 'gold', progress: 6, target: 12,
    note: 'You have reached Silver. You can ask for it now.' })] });
  assert.equal(text(host, '.cert-level'), 'Silver');
  assert.ok(host.querySelector('.cert-level').classList.contains('cert-level-silver'));
  assert.equal(text(host, '.cert-name'), 'Storyteller');
  assert.equal(text(host, '.cert-request'), 'Request Silver certificate');
  assert.equal(text(host, '.cert-progress'), '6 points to Gold');
});

test('at Gold and at Platinum the card names that level', async () => {
  const gold = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'gold', level_label: 'Gold', next_level: 'platinum', progress: 13, target: 30 })] });
  assert.equal(text(gold.host, '.cert-level'), 'Gold');
  assert.ok(gold.host.querySelector('.cert-level').classList.contains('cert-level-gold'));
  assert.equal(text(gold.host, '.cert-request'), 'Request Gold certificate');
  assert.equal(text(gold.host, '.cert-progress'), '17 points to Platinum');
  const top = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'platinum', level_label: 'Platinum', next_level: null, progress: 45, target: 30 })] });
  assert.equal(text(top.host, '.cert-level'), 'Platinum');
  assert.ok(top.host.querySelector('.cert-level').classList.contains('cert-level-platinum'));
  assert.equal(text(top.host, '.cert-request'), 'Request Platinum certificate');
});

test('at the top there is no way to a next level', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'platinum', level_label: 'Platinum', next_level: null, progress: 45, target: 30 })] });
  assert.equal(host.querySelector('.cert-meter'), null);
  assert.equal(host.querySelector('.cert-progress'), null);
});

test('pressing the level button asks the server once and shows Requested', async () => {
  const row = aLevelled({ state: 'ready', level: 'silver', level_label: 'Silver', next_level: 'gold', progress: 6, target: 12 });
  const { host, sent, answerNow } = await mountAsking({
    rows: [row], answer: { ...row, state: 'requested', note: 'Asked for. The team will issue it.' } });
  const button = host.querySelector('.cert-request');
  button.click();
  button.click();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].path, '/api/me/certificates/storyteller/request/');
  assert.equal(sent[0].body, undefined, 'the body names a level');
  await answerNow();
  assert.equal(text(host, '.cert-status'), 'Requested');
  assert.equal(text(host, '.cert-level'), 'Silver');
  assert.equal(host.querySelector('.cert-request'), null);
});

test('a level that was asked for says Requested and keeps its name', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'requested', level: 'gold', level_label: 'Gold', next_level: 'platinum', progress: 14, target: 30 })] });
  assert.equal(text(host, '.cert-status'), 'Requested');
  assert.equal(text(host, '.cert-level'), 'Gold');
  assert.equal(host.querySelector('.cert-request'), null);
});

test('an issued level links to its certificate, and the next level can be asked for later', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'issued', level: 'silver', level_label: 'Silver', next_level: 'gold', progress: 6, target: 12,
    issued_at: '2026-03-04T10:00:00Z', link: 'https://certs.example/silver' })] });
  assert.equal(text(host, '.cert-link'), 'View certificate');
  assert.equal(host.querySelector('.cert-link').getAttribute('href'), 'https://certs.example/silver');
  assert.equal(text(host, '.cert-when'), 'Issued March 2026');
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), false);
});

test('the levels issued before are links, each named by its level', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'gold', level_label: 'Gold', next_level: 'platinum', progress: 14, target: 30,
    history: [{ level: 'silver', level_label: 'Silver', issued_at: '2026-03-04T10:00:00Z', link: 'https://certs.example/silver' }] })] });
  const items = host.querySelectorAll('.cert-history-item');
  assert.equal(items.length, 1);
  assert.equal(items[0].querySelector('.cert-link').textContent, 'Silver certificate');
  assert.equal(items[0].querySelector('.cert-link').getAttribute('href'), 'https://certs.example/silver');
  assert.match(items[0].querySelector('.cert-when').textContent, /Issued March 2026/);
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), false, 'an earlier level is earned');
});

test('an earlier level with a link that is not http or https is named but not a link', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'gold', level_label: 'Gold', next_level: 'platinum', progress: 14, target: 30,
    history: [{ level: 'silver', level_label: 'Silver', issued_at: '2026-03-04T10:00:00Z', link: 'javascript:alert(1)' }] })] });
  assert.equal(host.querySelector('.cert-history-item').querySelector('.cert-link'), null);
  assert.equal(host.querySelector('.cert-history-label').textContent, 'Silver certificate');
});

test('a plain certificate looks as it did: no level, no history, "of" count', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'in_progress', progress: 2 }] });
  assert.equal(host.querySelector('.cert-level'), null);
  assert.equal(host.querySelector('.cert-history'), null);
  assert.equal(text(host, '.cert-progress'), '2 of 5 done');
});

test('a plain certificate that is ready still says Request certificate', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }] });
  assert.equal(text(host, '.cert-request'), 'Request certificate');
});

test('a level the card does not know is written as text with no class of its own', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({
    state: 'ready', level: 'bronze<b>', level_label: 'Bronze <b>x</b>', next_level: null, progress: 6, target: 12 })] });
  const badge = host.querySelector('.cert-level');
  assert.equal(badge.textContent, 'Bronze <b>x</b>');
  assert.equal(badge.className.trim(), 'cert-level');
  assert.equal(host.querySelectorAll('b').length, 0);
});

test('a next level the card does not know draws no meter', async () => {
  const { host } = await mountAsking({ rows: [aLevelled({ next_level: 'diamond' })] });
  assert.equal(host.querySelector('.cert-meter'), null);
});

test('the level names the card writes are the server`s', async () => {
  const { readFileSync: read } = await import('node:fs');
  const models = read(join(ROOT, 'dashboard/models.py'), 'utf8');
  for (const [slug, label] of [['silver', 'Silver'], ['gold', 'Gold'], ['platinum', 'Platinum']]) {
    assert.ok(models.includes(`"${slug}": "${label}"`), slug);
    assert.ok(SOURCE.includes(`${slug}: '${label}'`), slug);
  }
});

// --- The line about LinkedTrust, before the person asks --------------------------

const CONSENT = 'When issued, this will be verified publicly on LinkedTrust: your LinkedTrust ID, the level and the date. No name, no email.';

test('with LinkedTrust on, a level request is followed by the line that says what is published', async () => {
  const { host } = await mountAsking({ linkedtrust: true, rows: [aLevelled({
    state: 'ready', level: 'gold', level_label: 'Gold', next_level: 'platinum', progress: 13, target: 30 })] });
  assert.equal(text(host, '.cert-consent'), CONSENT);
  const order = host.querySelector('.cert-action').children.map((child) => child.className);
  assert.deepEqual(order.slice(0, 2), ['btn cert-request', 'cert-consent']);
});

test('a certificate with no level gets the line without the level', async () => {
  const { host } = await mountAsking({ linkedtrust: true, rows: [{ ...TASKS, state: 'ready' }] });
  assert.equal(text(host, '.cert-consent'),
    'When issued, this will be verified publicly on LinkedTrust: your LinkedTrust ID, the certificate\'s name and the date. No name, no email.');
});

test('the line is not there when the server does not say LinkedTrust is on', async () => {
  for (const linkedtrust of [undefined, false, 'yes', 1, null]) {
    const { host } = await mountAsking({ linkedtrust, rows: [{ ...TASKS, state: 'ready' }] });
    assert.equal(host.querySelector('.cert-consent'), null, String(linkedtrust));
    assert.ok(host.querySelector('.cert-request'));
  }
});

test('the line is not there where there is no button to press', async () => {
  for (const state of ['in_progress', 'requested', 'issued']) {
    const { host } = await mountAsking({ linkedtrust: true, rows: [{ ...TASKS, state, link: 'https://certs.example/a', issued_at: '2026-03-04T10:00:00Z' }] });
    assert.equal(host.querySelector('.cert-consent'), null, state);
  }
});

test('the line is written as text', async () => {
  assert.equal(/innerHTML|insertAdjacentHTML|outerHTML/.test(SOURCE), false);
});

// --- each level on its own ---------------------------------------------------

const LVL = (state, over) => Object.assign({ state }, over);
function withLevels(silver, gold, platinum, over) {
  return aLevelled(Object.assign({
    state: 'ready', level: 'gold', level_label: 'Gold', next_level: 'platinum', progress: 14, target: 30,
    levels: [
      { level: 'silver', level_label: 'Silver', points: 5, ...silver },
      { level: 'gold', level_label: 'Gold', points: 12, ...gold },
      { level: 'platinum', level_label: 'Platinum', points: 30, ...platinum },
    ],
  }, over));
}

test('a ready level has its own button, and every ready level has one', async () => {
  const { host } = await mountAsking({ rows: [withLevels(LVL('ready'), LVL('ready'), LVL('locked'))] });
  const buttons = host.querySelectorAll('.cert-request');
  assert.deepEqual(buttons.map((b) => b.textContent), ['Request Silver certificate', 'Request Gold certificate']);
  assert.equal(host.querySelectorAll('.cert-levels-item').length, 2);
});

test('pressing a level button posts that level, once, and draws the row from the answer', async () => {
  const row = withLevels(LVL('ready'), LVL('ready'), LVL('locked'));
  const answer = withLevels(LVL('ready'), LVL('requested'), LVL('locked'));
  const { host, sent, answerNow } = await mountAsking({ rows: [row], answer });
  const gold = host.querySelectorAll('.cert-request')[1];
  gold.click();
  gold.click();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].path, '/api/me/certificates/storyteller/request/');
  assert.equal(JSON.stringify(sent[0].body), '{"level":"gold"}');
  await answerNow();
  assert.deepEqual(host.querySelectorAll('.cert-request').map((b) => b.textContent), ['Request Silver certificate']);
  assert.equal(text(host, '.cert-status'), 'Asked for. The team will issue it.');
  assert.equal(host.querySelectorAll('.cert-levels-item').find((i) => i.getAttribute('data-level') === 'gold').querySelector('.cert-status').textContent, 'Asked for. The team will issue it.');
});

test('a requested level says Asked for, with its name', async () => {
  const { host } = await mountAsking({ rows: [withLevels(LVL('locked'), LVL('requested'), LVL('locked'), { state: 'requested' })] });
  assert.equal(host.querySelectorAll('.cert-levels-item').length, 1);
  assert.equal(text(host, '.cert-levels-label'), 'Gold: ');
  assert.equal(text(host, '.cert-status'), 'Asked for. The team will issue it.');
  assert.equal(host.querySelector('.cert-request'), null);
});

test('an ask whose points went back down stays on the card and says what it waits for', async () => {
  const row = withLevels(LVL('ready'), LVL('locked', { asked: true }), LVL('locked'), { state: 'ready' });
  const { host } = await mountAsking({ rows: [row] });
  const items = [...host.querySelectorAll('.cert-levels-item')];
  const gold = items.find((i) => i.getAttribute('data-level') === 'gold');
  assert.equal(gold.querySelector('.cert-levels-label').textContent, 'Gold: ');
  assert.equal(gold.querySelector('.cert-status').textContent,
    'Asked for. It needs 12 points again before the team can issue it.');
  assert.equal(gold.querySelector('.cert-request'), null);
  // A locked level nobody asked for still has no line.
  assert.equal(items.some((i) => i.getAttribute('data-level') === 'platinum'), false);
});

test('an issued level is a link named by its level, even when a lower level is locked', async () => {
  const { host } = await mountAsking({ rows: [withLevels(
    LVL('locked'), LVL('issued', { issued_at: '2026-03-04T10:00:00Z', link: 'https://certs.example/gold' }),
    LVL('locked'), { state: 'issued', progress: 0, target: 5, next_level: 'silver' })] });
  assert.equal(text(host, '.cert-level'), 'Gold');
  assert.equal(text(host, '.cert-link'), 'Gold certificate');
  assert.equal(host.querySelector('.cert-link').getAttribute('href'), 'https://certs.example/gold');
  assert.match(text(host, '.cert-when'), /Issued March 2026/);
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), false);
  assert.equal(text(host, '.cert-progress'), '5 points to Silver');
});

test('a link that is not http or https is named but not a link', async () => {
  const { host } = await mountAsking({ rows: [withLevels(
    LVL('locked'), LVL('issued', { issued_at: '2026-03-04T10:00:00Z', link: 'javascript:alert(1)' }), LVL('locked'))] });
  assert.equal(host.querySelector('.cert-link'), null);
  assert.equal(text(host, '.cert-history-label'), 'Gold certificate');
});

test('locked levels have no line, only the counter to the next', async () => {
  const { host } = await mountAsking({ rows: [withLevels(LVL('locked'), LVL('locked'), LVL('locked'),
    { state: 'in_progress', level: null, level_label: null, next_level: 'silver', progress: 3, target: 5 })] });
  assert.equal(host.querySelector('.cert-levels'), null);
  assert.equal(host.querySelector('.cert-request'), null);
  assert.equal(text(host, '.cert-progress'), '2 points to Silver');
  assert.equal(host.querySelector('.cert-seal').classList.contains('cert-seal-pending'), true);
});

test('the history list is not drawn for a row with levels', async () => {
  const { host } = await mountAsking({ rows: [withLevels(LVL('issued', { issued_at: '2026-03-04T10:00:00Z', link: 'https://certs.example/s' }),
    LVL('ready'), LVL('locked'), { history: [{ level: 'silver', level_label: 'Silver', issued_at: '2026-03-04T10:00:00Z', link: 'https://certs.example/s' }] })] });
  assert.equal(host.querySelector('.cert-history'), null);
  assert.equal(host.querySelectorAll('.cert-link').length, 1);
});

test('the LinkedTrust line follows each level button', async () => {
  const { host } = await mountAsking({ linkedtrust: true, rows: [withLevels(LVL('ready'), LVL('ready'), LVL('locked'))] });
  assert.equal(host.querySelectorAll('.cert-consent').length, 2);
  assert.equal(text(host, '.cert-consent'), CONSENT);
});

test('a refused level ask says so in its own line and its button comes back', async () => {
  const err = Object.assign(new Error('x'), { status: 409, data: { detail: 'Earn the points for Gold before you ask for it.' } });
  const { host, answerNow } = await mountAsking({ rows: [withLevels(LVL('ready'), LVL('ready'), LVL('locked'))], answer: err });
  host.querySelectorAll('.cert-request')[1].click();
  await answerNow();
  assert.equal(host.querySelectorAll('.cert-levels-item').find((i) => i.getAttribute('data-level') === 'gold').querySelector('.cert-problem').textContent, 'Earn the points for Gold before you ask for it.');
  assert.equal(host.querySelectorAll('.cert-request')[1].disabled, false);
});

test('a plain row and a row without levels are drawn as before', async () => {
  const { host } = await mountAsking({ rows: [{ ...TASKS, state: 'ready' }, aLevelled({
    state: 'ready', level: 'silver', level_label: 'Silver', next_level: 'gold', progress: 6, target: 12 })] });
  assert.equal(host.querySelector('.cert-levels'), null);
  assert.deepEqual(host.querySelectorAll('.cert-request').map((b) => b.textContent),
    ['Request certificate', 'Request Silver certificate']);
});

test('the badge is the highest issued level: none while a level is only reached or asked for', async () => {
  const reached = await mountAsking({ rows: [withLevels(LVL('ready'), LVL('ready'), LVL('locked'))] });
  assert.equal(reached.host.querySelector('.cert-level'), null);
  const asked = await mountAsking({ rows: [withLevels(LVL('locked'), LVL('requested'), LVL('locked'), { state: 'requested' })] });
  assert.equal(asked.host.querySelector('.cert-level'), null);
  const held = await mountAsking({ rows: [withLevels(
    LVL('issued', { issued_at: '2026-03-04T10:00:00Z', link: 'https://certs.example/silver' }),
    LVL('issued', { issued_at: '2026-03-05T10:00:00Z', link: 'https://certs.example/gold' }),
    LVL('ready'), { state: 'ready' })] });
  assert.equal(held.host.querySelectorAll('.cert-level').length, 1);
  assert.equal(text(held.host, '.cert-level'), 'Gold');
});

test('a turned down request says why, beside the button that asks again', async () => {
  const { host } = await mount({
    answer: anAnswer([aCertificate({ state: 'ready', rejected: { reason: 'The call was not made.' } })]),
  });
  assert.equal(host.querySelector('.cert-rejected').textContent, 'Not approved: The call was not made.');
  assert.ok(host.querySelector('.cert-request'), 'there is no way to ask again');
});

test('an ask by somebody who is signed out says that, not to try again', async () => {
  const signedOut = 'You are signed out.';
  const { host, answerNow } = await mountAsking({
    rows: [{ ...TASKS, state: 'ready' }], answer: Object.assign(new Error('http 401'), { status: 401, signedOut }),
  });
  host.querySelector('.cert-request').click();
  await answerNow();
  assert.equal(host.querySelector('.cert-problem').textContent, signedOut);
});

// --- two asks close together, and a read beside them ------------------------

// Every answer waits until the test gives it.
async function mountHeld(rows) {
  const asks = [];
  const reads = [];
  const kit = {
    getJSON: () => new Promise((resolve, reject) => reads.push({ resolve, reject })),
    post: (host, path, body) => new Promise((resolve, reject) => asks.push({ body, resolve, reject })),
  };
  const page = makePage({ source: SOURCE, name: 'certificates', kit });
  const host = new (page.defined['volkit-certificates'])();
  host.dataset.up = 'http://testserver';
  element('section', { classes: ['card'] }).appendChild(host);
  host.connectedCallback();
  const settle = async () => { for (let n = 0; n < 5; n++) await new Promise((r) => setTimeout(r, 0)); };
  await settle();
  reads[0].resolve({ certificates: rows });
  await settle();
  return { host, asks, reads, settle };
}

const twoLevels = (silver, gold) => ({
  ...TASKS, state: 'ready', level: 'gold', level_label: 'Gold', next_level: 'platinum',
  levels: [
    { level: 'silver', level_label: 'Silver', points: 2, state: silver },
    { level: 'gold', level_label: 'Gold', points: 3, state: gold },
    { level: 'platinum', level_label: 'Platinum', points: 5, state: 'locked' },
  ],
});
const askButton = (host, words) => host.querySelectorAll('.cert-request').filter((b) => b.textContent.includes(words))[0];

test('two levels asked for close together both end as asked for, whichever answer comes last', async () => {
  for (const order of [[0, 1], [1, 0]]) {
    const { host, asks, settle } = await mountHeld([twoLevels('ready', 'ready')]);
    askButton(host, 'Silver').click();
    askButton(host, 'Gold').click();
    const answers = [twoLevels('requested', 'ready'), twoLevels('requested', 'requested')];
    asks[order[0]].resolve(answers[order[0]]);
    await settle();
    // The other ask is still on its way: its button is there and cannot be pressed again.
    const other = askButton(host, order[0] === 0 ? 'Gold' : 'Silver');
    if (other) assert.equal(other.disabled, true);
    asks[order[1]].resolve(answers[order[1]]);
    await settle();
    assert.equal(host.querySelectorAll('.cert-request').length, 0, 'a level went back to its button');
    assert.equal(host.querySelectorAll('.cert-status').length, 2);
  }
});

test('an ask refused after its row was drawn again is said in the row on the page', async () => {
  const { host, asks, settle } = await mountHeld([twoLevels('ready', 'ready')]);
  askButton(host, 'Silver').click();
  askButton(host, 'Gold').click();
  asks[0].resolve(twoLevels('requested', 'ready'));
  await settle();
  asks[1].reject(new Error('down'));
  await settle();
  const said = host.querySelectorAll('.cert-problem').filter((p) => !p.hidden);
  assert.equal(said.length, 1);
  assert.equal(said[0].textContent, 'The request was not sent. Try again.');
  assert.ok(!askButton(host, 'Gold').disabled);
});

test('an ask that was taken is said, not only drawn', async () => {
  const { host, asks, settle } = await mountHeld([twoLevels('ready', 'ready')]);
  askButton(host, 'Silver').click();
  asks[0].resolve(twoLevels('requested', 'ready'));
  await settle();
  const said = host.querySelector('[role="status"]');
  assert.equal(said.textContent, 'You asked for the Silver certificate. The team will issue it.');
});

test('a read from before an ask was taken does not bring its button back', async () => {
  const { host, asks, reads, settle } = await mountHeld([twoLevels('ready', 'locked')]);
  host.reread();
  askButton(host, 'Silver').click();
  asks[0].resolve(twoLevels('requested', 'locked'));
  await settle();
  reads[1].resolve({ certificates: [twoLevels('ready', 'locked')] });
  await settle();
  assert.equal(askButton(host, 'Silver'), undefined);
  assert.equal(reads.length, 3, 'the read was not made again after the ask');
});

test('a read again that fails leaves the certificates as they are', async () => {
  const { host, reads, settle } = await mountHeld([twoLevels('ready', 'locked')]);
  host.reread();
  reads[1].reject(new Error('down'));
  await settle();
  assert.ok(askButton(host, 'Silver'));
});
