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
