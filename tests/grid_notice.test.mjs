// The line that says a card was hidden, and the way back.
//
// The part is loaded from the real file; the document is the small stand-in
// in grid_dom_shim.mjs, and the clock is the test's own.
//
// Run it with: node --test tests/grid_notice.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { withDocument } from './grid_dom_shim.mjs';
import { Notice, NOTICE_MS } from '../dashboard/static/embed/grid/notice.js';

const HINT = 'Hidden cards wait under “Add a card”, at the top of the page.';

function setUp(t) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  t.after(withDocument());
  return new Notice();
}

test('the line is a status, and it is there before it says anything', (t) => {
  const notice = setUp(t);
  assert.equal(notice.el.getAttribute('role'), 'status');
  assert.equal(notice.el.textContent, '');
  assert.equal(notice.shown, false);
});

test('it names what was done and offers one button, Undo', (t) => {
  const notice = setUp(t);
  const undo = notice.say('“Your team” is hidden.', HINT, () => {});
  assert.equal(notice.shown, true);
  assert.match(notice.el.textContent, /“Your team” is hidden\./);
  const buttons = notice.el.all('button');
  assert.equal(buttons.length, 1);
  assert.equal(buttons[0], undo);
  assert.equal(undo.textContent, 'Undo');
  assert.equal(undo.type, 'button');
});

test('where the hidden cards wait is said once', (t) => {
  const notice = setUp(t);
  notice.say('“Your team” is hidden.', HINT, () => {});
  assert.ok(notice.el.textContent.includes(HINT));
  notice.say('“News” is hidden.', HINT, () => {});
  assert.match(notice.el.textContent, /“News” is hidden\./);
  assert.ok(!notice.el.textContent.includes('Your team'), 'the line before is still there');
  assert.ok(!notice.el.textContent.includes(HINT), 'the hint was said twice');
});

test('Undo takes the line away and calls the way back, once', (t) => {
  const notice = setUp(t);
  let undone = 0;
  const undo = notice.say('“Your team” is hidden.', HINT, () => { undone += 1; });
  undo.click();
  assert.equal(undone, 1);
  assert.equal(notice.shown, false);
  t.mock.timers.tick(NOTICE_MS);
  assert.equal(undone, 1);
});

test('the line never takes the keyboard', (t) => {
  const notice = setUp(t);
  notice.say('“Your team” is hidden.', HINT, () => {});
  assert.equal(document.activeElement, null);
});

test('the line goes away by itself after a while', (t) => {
  const notice = setUp(t);
  notice.say('“Your team” is hidden.', HINT, () => {});
  t.mock.timers.tick(NOTICE_MS - 1);
  assert.equal(notice.shown, true, 'the line left early');
  t.mock.timers.tick(1);
  assert.equal(notice.shown, false);
  assert.equal(notice.el.textContent, '');
});

test('a second line starts its own wait', (t) => {
  const notice = setUp(t);
  notice.say('“Your team” is hidden.', HINT, () => {});
  t.mock.timers.tick(NOTICE_MS - 1);
  notice.say('“News” is hidden.', HINT, () => {});
  t.mock.timers.tick(NOTICE_MS - 1);
  assert.equal(notice.shown, true, 'the first wait took the second line away');
});

test('the line does not leave from under the pointer or the keyboard', (t) => {
  const notice = setUp(t);
  notice.say('“Your team” is hidden.', HINT, () => {});
  notice.el.fire('focusin');
  notice.el.fire('mouseenter');
  t.mock.timers.tick(NOTICE_MS * 3);
  assert.equal(notice.shown, true, 'the line left while it was held');
  notice.el.fire('mouseleave');
  t.mock.timers.tick(NOTICE_MS * 3);
  assert.equal(notice.shown, true, 'the line left while the keyboard was on it');
  notice.el.fire('focusout');
  t.mock.timers.tick(NOTICE_MS);
  assert.equal(notice.shown, false);
});

test('another change takes the line away, and its Undo with it', (t) => {
  const notice = setUp(t);
  notice.say('“Your team” is hidden.', HINT, () => {});
  notice.clear();
  assert.equal(notice.shown, false);
  assert.equal(notice.el.all('button').length, 0);
});
