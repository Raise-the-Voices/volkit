// The staff's list of certificate requests, exercised as the staff use it: the button
// says what pressing it will do, and an answer from the server is shown as text.
//
// Run it with: node --test tests/certificate_requests.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = readFileSync(join(ROOT, 'dashboard/static/certificate_requests.js'), 'utf8');

// A form with the parts the script reads. `publish`: the form carries data-publish.
function page({ publish, label, answer, agree = true }) {
  const listeners = {};
  const sent = [];
  const input = {
    name: 'link', value: '',
    addEventListener(type, fn) { input.on = fn; },
  };
  const button = { className: 'creq-submit', textContent: label, disabled: false };
  const error = { textContent: '', hidden: true };
  const why = {
    name: 'reason', value: '', focus() {},
    addEventListener(type, fn) { why[type] = fn; },
  };
  const turnDown = { disabled: false, addEventListener(type, fn) { turnDown[type] = fn; } };
  const form = {
    getAttribute: (name) => (name === 'data-issue' ? '7' : null),
    hasAttribute: (name) => name === 'data-publish' && publish,
    addEventListener(type, fn) { listeners[type] = fn; },
    querySelector(selector) {
      if (selector === '.creq-submit') return button;
      if (selector === 'input[name="link"]') return input;
      if (selector === '.creq-error') return error;
      if (selector === 'input[name="reason"]') return why;
      if (selector === '.creq-reject') return turnDown;
      return null;
    },
  };
  const context = {
    document: { querySelectorAll: () => [form] },
    window: {
      location: { reload() { context.reloaded = true; } },
      confirm(words) { context.asked = words; return agree; },
    },
    reloaded: false,
    JSON,
    encodeURIComponent,
    fetch(url, options) {
      sent.push({ url, options });
      return Promise.resolve({
        ok: answer.status < 400, status: answer.status,
        text: () => Promise.resolve(JSON.stringify(answer.body)),
      });
    },
  };
  vm.runInNewContext(SOURCE, context);
  return { form, input, why, turnDown, button, error, listeners, sent, context };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

test('with LinkedTrust on, an empty link says Issue and publish and a pasted one says Issue', () => {
  const p = page({ publish: true, label: 'Issue and publish', answer: { status: 200, body: {} } });
  p.input.value = 'https://certs.example/a';
  p.input.on();
  assert.equal(p.button.textContent, 'Issue');
  p.input.value = '   ';
  p.input.on();
  assert.equal(p.button.textContent, 'Issue and publish');
});

test('with LinkedTrust off, the button keeps its words and nothing listens to the input', () => {
  const p = page({ publish: false, label: 'Issue', answer: { status: 200, body: {} } });
  assert.equal(p.input.on, undefined);
  assert.equal(p.button.textContent, 'Issue');
});

test('an empty link is sent as empty, so the server publishes', async () => {
  const p = page({ publish: true, label: 'Issue and publish', answer: { status: 200, body: {} } });
  p.listeners.submit({ preventDefault() {} });
  await settle();
  assert.equal(p.sent[0].url, '/api/certificates/requests/7/issue/');
  assert.deepEqual(JSON.parse(p.sent[0].options.body), { link: '' });
  assert.equal(p.context.reloaded, true);
});

for (const [status, body, words] of [
  [502, { detail: 'LinkedTrust did not sign the claim' }, 'LinkedTrust did not sign the claim'],
  [409, { detail: 'This certificate was already issued.' }, 'This certificate was already issued.'],
  [400, { link: 'Use a link that starts with http:// or https://.' }, 'Use a link that starts with http:// or https://.'],
  [401, { detail: 'Authentication credentials were not provided.' }, 'You are signed out. Sign in in another tab, then try again.'],
  [500, null, 'It was not issued. Try again.'],
]) {
  test(`a ${status} answer is shown as words and the button works again`, async () => {
    const p = page({ publish: true, label: 'Issue and publish', answer: { status, body } });
    p.listeners.submit({ preventDefault() {} });
    await settle();
    assert.equal(p.error.textContent, words);
    assert.equal(p.error.hidden, false);
    assert.equal(p.button.disabled, false);
    assert.equal(p.context.reloaded, false);
  });
}

test('a reject after the session ended says so, and the button works again', async () => {
  const p = page({ publish: true, label: 'Issue and publish', answer: { status: 401, body: {} } });
  p.why.value = 'Add the link.';
  p.turnDown.click();
  await settle();
  assert.equal(p.error.textContent, 'You are signed out. Sign in in another tab, then try again.');
  assert.equal(p.turnDown.disabled, false);
});

test('Enter in the reason rejects, and never offers to issue', async () => {
  const p = page({ publish: true, label: 'Issue and publish', answer: { status: 200, body: {} } });
  p.why.value = 'Add the link.';
  let held = false;
  p.why.keydown({ key: 'a', preventDefault() { held = true; } });
  assert.equal(held, false);
  // The Enter that ends a word in an input method is not a press.
  p.why.keydown({ key: 'Enter', isComposing: true, preventDefault() { held = true; } });
  assert.equal(held, false);
  p.why.keydown({ key: 'Enter', preventDefault() { held = true; } });
  await settle();
  assert.equal(held, true);
  assert.equal(p.context.asked, undefined);
  assert.equal(p.sent.length, 1);
  assert.equal(p.sent[0].url, '/api/certificates/requests/7/reject/');
});

test('Issue asks first, and No sends nothing', async () => {
  const p = page({ publish: true, label: 'Issue and publish', agree: false, answer: { status: 200, body: {} } });
  p.listeners.submit({ preventDefault() {} });
  await settle();
  assert.match(p.context.asked, /publish it on LinkedTrust/);
  assert.equal(p.sent.length, 0);
  p.input.value = 'https://certs.example/a';
  p.listeners.submit({ preventDefault() {} });
  assert.equal(p.context.asked, 'Issue this certificate?');
});

test('the answer is written as text, never as markup', () => {
  assert.equal(/innerHTML|insertAdjacentHTML|outerHTML/.test(SOURCE), false);
});
