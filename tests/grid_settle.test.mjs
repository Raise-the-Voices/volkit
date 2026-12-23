// When the dashboard comes in: this page's own cards are waited for, another app's
// missing script is not.
//
// Run it with: node --test tests/grid_settle.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { whenSettled, OUTSIDE_MAX } from '../dashboard/static/embed/grid/settle.js';

const LIMIT = 3500;

// A page of undefined elements and busy cards. The two selectors are told apart by the
// part that lets another app's elements out.
function page({ own = false, outside = false, busy = false }) {
  return {
    querySelector(selector) {
      if (selector.includes('aria-busy')) return busy || null;
      const ownOnly = selector.includes(':not([data-app])') && selector.includes(':not([data-outside] *)');
      return (own || (outside && !ownOnly)) || null;
    },
  };
}

// A clock the test moves: a frame is 16 ms. Says when the page settled.
async function settledAfter(root, change) {
  const saved = [globalThis.window, globalThis.performance];
  let now = 0;
  globalThis.window = {
    requestAnimationFrame(fn) { setImmediate(() => { now += 16; if (change) change(now); fn(); }); },
  };
  Object.defineProperty(globalThis, 'performance', { value: { now: () => now }, configurable: true, writable: true });
  try {
    await whenSettled(root, LIMIT);
    return now;
  } finally {
    globalThis.window = saved[0];
    Object.defineProperty(globalThis, 'performance', { value: saved[1], configurable: true, writable: true });
  }
}

test('a page that has answered comes in at once', async () => {
  assert.ok(await settledAfter(page({})) < 100);
});

test('another app\'s script that never comes holds the page a short while only', async () => {
  const waited = await settledAfter(page({ outside: true }));
  assert.ok(waited > OUTSIDE_MAX && waited < OUTSIDE_MAX + 100, `${waited} ms`);
});

test('another app\'s script that comes in time is waited for', async () => {
  const state = { outside: true };
  const root = { querySelector: (s) => page(state).querySelector(s) };
  const waited = await settledAfter(root, (now) => { if (now > 200) state.outside = false; });
  assert.ok(waited > 200 && waited < OUTSIDE_MAX, `${waited} ms`);
});

test('this page\'s own card is waited for, to the limit', async () => {
  assert.ok(await settledAfter(page({ own: true })) > LIMIT);
  assert.ok(await settledAfter(page({ busy: true })) > LIMIT);
});
