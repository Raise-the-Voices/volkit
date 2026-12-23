// Reset asks before it throws an arrangement away.
//
// The row of controls is loaded from the real file; the document is the small
// stand-in in grid_dom_shim.mjs, and the question is answered by the test.
//
// Run it with: node --test tests/grid_reset.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { withDocument } from './grid_dom_shim.mjs';
import { Toolbar, RESET_QUESTION } from '../dashboard/static/embed/grid/toolbar.js';

// A row of controls whose question is answered with `answer`. Says what was
// asked and what was called.
function setUp(t, answer) {
  t.after(withDocument());
  const saved = globalThis.window;
  const seen = { asked: [], called: [] };
  globalThis.window = { confirm(question) { seen.asked.push(question); return answer; } };
  t.after(() => {
    if (saved === undefined) delete globalThis.window;
    else globalThis.window = saved;
  });
  const record = (name) => (...args) => { seen.called.push([name, ...args]); };
  seen.toolbar = new Toolbar({ view: record('view'), reset: record('reset'), show: record('show') });
  return seen;
}

test('the button says what it resets', (t) => {
  assert.equal(setUp(t, false).toolbar.reset.textContent, 'Reset layout');
});

test('Reset asks first, and says what will be lost', (t) => {
  const seen = setUp(t, false);
  seen.toolbar.reset.click();
  assert.deepEqual(seen.asked, [RESET_QUESTION]);
  assert.match(RESET_QUESTION, /\?/);
  assert.match(RESET_QUESTION, /moved or hid/);
});

test('declined: nothing is called, so nothing changes and nothing is saved', (t) => {
  const seen = setUp(t, false);
  seen.toolbar.reset.click();
  assert.deepEqual(seen.called, []);
  assert.equal(seen.toolbar.note.textContent, '');
});

test('accepted: the reset is called, once', (t) => {
  const seen = setUp(t, true);
  seen.toolbar.reset.click();
  assert.deepEqual(seen.called, [['reset']]);
});

test('the other controls ask nothing', (t) => {
  const seen = setUp(t, true);
  seen.toolbar.grid.click();
  seen.toolbar.one.click();
  assert.deepEqual(seen.asked, []);
  assert.deepEqual(seen.called, [['view', 'grid', true], ['view', 'one', true]]);
});
