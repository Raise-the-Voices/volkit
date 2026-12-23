// The page coming in: when the cards have settled, and how they come in.
//
// The two parts are loaded from the real files. The window, the document and
// the observer are the small stand-ins the parts ask for.
//
// Run it with: node --test tests/grid_entrance.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { isCalm, whenSettled, whenFonts } from '../dashboard/static/embed/grid/settle.js';
import { Entrance } from '../dashboard/static/embed/grid/entrance.js';

// A root that says which selectors have a match.
function rootWith(matches) {
  return { querySelector(selector) { return matches[selector] ? {} : null; } };
}

function withWindow(extra) {
  const saved = { window: globalThis.window, getComputedStyle: globalThis.getComputedStyle };
  const frames = [];
  globalThis.window = Object.assign({
    innerHeight: 800,
    requestAnimationFrame(fn) { frames.push(fn); return frames.length; },
  }, extra);
  globalThis.getComputedStyle = () => ({ getPropertyValue: () => ' 70' });
  const run = () => { const now = frames.splice(0); now.forEach((fn) => fn()); };
  const restore = () => { Object.assign(globalThis, saved); if (saved.window === undefined) delete globalThis.window; };
  return { frames, run, restore };
}

function item(top, left) {
  const content = { style: {} };
  return {
    dataset: {},
    content,
    getBoundingClientRect: () => ({ top, left }),
    querySelector: (selector) => (selector === '.grid-stack-item-content' ? content : null),
  };
}

test('a page is calm when nothing is busy and every element is defined', () => {
  assert.equal(isCalm(rootWith({})), true);
  assert.equal(isCalm(rootWith({ '[aria-busy="true"]': true })), false);
  assert.equal(isCalm(rootWith({ ':not(:defined)': true })), false);
});

test('the page is settled after three calm frames in a row', async () => {
  const w = withWindow({});
  try {
    let settled = false;
    const done = whenSettled(rootWith({}), 3500).then(() => { settled = true; });
    // The first look is made at once, so it is the first calm frame.
    w.run();
    await Promise.resolve();
    assert.equal(settled, false, 'two calm frames were enough');
    w.run();
    await done;
    assert.equal(settled, true);
  } finally { w.restore(); }
});

test('a busy frame starts the count again', async () => {
  const w = withWindow({});
  try {
    const matches = {};
    let settled = false;
    const done = whenSettled(rootWith(matches), 3500).then(() => { settled = true; });
    w.run();
    matches['[aria-busy="true"]'] = true;
    w.run();
    matches['[aria-busy="true"]'] = false;
    w.run(); w.run();
    await Promise.resolve();
    assert.equal(settled, false, 'the count was not started again');
    w.run();
    await done;
    assert.equal(settled, true);
  } finally { w.restore(); }
});

test('a card that never answers does not hold the page past the limit', async () => {
  const w = withWindow({});
  try {
    const done = whenSettled(rootWith({ '[aria-busy="true"]': true }), 0);
    w.run();
    await done;
  } finally { w.restore(); }
});

test('the fonts are waited for, but not past the limit', async () => {
  const saved = globalThis.document;
  try {
    globalThis.document = { fonts: { ready: new Promise(() => {}) } };
    await whenFonts(5);
    globalThis.document = {};
    await whenFonts(5);
  } finally { globalThis.document = saved; }
});

test('hold puts every item in wait', () => {
  const e = new Entrance({});
  const items = [item(0, 0), item(10, 0)];
  e.hold(items);
  assert.deepEqual(items.map((i) => i.dataset.enter), ['wait', 'wait']);
});

test('the items in view come in top to bottom, left to right, each a stagger later', () => {
  const w = withWindow({ IntersectionObserver: undefined });
  try {
    const e = new Entrance({});
    const second = item(0, 400), first = item(0, 0), third = item(300, 0);
    e.hold([second, first, third]);
    e.play([second, first, third]);
    w.run();
    assert.deepEqual([first, second, third].map((i) => i.content.style.transitionDelay),
      ['0ms', '70ms', '140ms']);
    assert.deepEqual([first, second, third].map((i) => i.dataset.enter), ['in', 'in', 'in']);
  } finally { w.restore(); }
});

test('an item below the fold waits to be scrolled to, then comes in at once', () => {
  let watching = null;
  const unobserved = [];
  class Observer {
    constructor(fn, options) { this.fn = fn; this.options = options; watching = this; }
    observe(node) { (this.nodes = this.nodes || []).push(node); }
    unobserve(node) { unobserved.push(node); }
    disconnect() {}
  }
  const w = withWindow({ IntersectionObserver: Observer });
  globalThis.IntersectionObserver = Observer;
  try {
    const e = new Entrance({});
    const high = item(0, 0), low = item(2000, 0);
    e.hold([high, low]);
    e.play([high, low]);
    w.run();
    assert.equal(high.dataset.enter, 'in');
    assert.equal(low.dataset.enter, 'wait', 'a card out of view came in');
    assert.equal(watching.options.rootMargin, '0px 0px -10% 0px');
    watching.fn([{ isIntersecting: false, target: low }]);
    assert.equal(low.dataset.enter, 'wait');
    watching.fn([{ isIntersecting: true, target: low }]);
    assert.equal(low.dataset.enter, 'in');
    assert.equal(low.content.style.transitionDelay, '0ms');
    assert.deepEqual(unobserved, [low]);
  } finally { delete globalThis.IntersectionObserver; w.restore(); }
});

test('without an observer everything below the fold comes in', () => {
  const w = withWindow({});
  try {
    const e = new Entrance({});
    const low = item(2000, 0);
    e.hold([low]);
    e.play([low]);
    w.run();
    assert.equal(low.dataset.enter, 'in');
  } finally { w.restore(); }
});
