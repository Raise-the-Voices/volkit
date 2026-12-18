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
    note: '3 tasks remain. Finish it to receive your certificate.',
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
  assert.equal(host.querySelector('.cert-note').textContent, '3 tasks remain. Finish it to receive your certificate.');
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

test('the card hides when there is nothing to show', async () => {
  const { host, card } = await mount({ answer: anAnswer([]) });
  assert.equal(card.hidden, true);
  assert.equal(host.hidden, true);
  assert.equal(host.querySelectorAll('.cert-item').length, 0);
});

test('the card hides when the answer cannot be read', async () => {
  const { host, card } = await mount({ answer: new Error('down') });
  assert.equal(card.hidden, true);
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
async function mountAsking({ rows, answer }) {
  const sent = [];
  let release;
  const kit = {
    getJSON: () => Promise.resolve({ certificates: rows }),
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
