// The browser's own frame.
//
// The cards come at different moments, as their data arrives, and each one that
// arrives changes what the grid should show. Laying the cards out again for
// each of them packs the grid and repacks it many times over, and the page
// moves under the person's eye while they watch it.
//
// So the change is remembered and the cards are laid out once, on the next
// frame: however many cards arrive together, the grid is packed once for them.
//
// These tests drive the real part: the class is loaded from the real file, and
// the frames it asks for are the ones it asks for.
//
// Run it with: node --test tests/grid_reveal.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { Frame } from '../dashboard/static/embed/grid/frames.js';

// A window that answers with the frames it is given, so the test can decide
// when a frame happens.
function withWindow(frames) {
  const saved = globalThis.window;
  globalThis.window = {
    requestAnimationFrame(fn) {
      frames.push(fn);
      return frames.length;
    },
  };
  return () => { globalThis.window = saved; };
}

test('the work is done on the next frame', () => {
  const frames = [];
  const restore = withWindow(frames);
  try {
    let done = 0;
    const frame = new Frame(function () { done += 1; });

    frame.ask();

    assert.equal(done, 0, 'the work was done before the frame');
    assert.equal(frames.length, 1, 'no frame was asked for');

    frames[0]();

    assert.equal(done, 1, 'the work was not done on the frame');
  } finally {
    restore();
  }
});

test('work asked for many times is done once', () => {
  const frames = [];
  const restore = withWindow(frames);
  try {
    let done = 0;
    const frame = new Frame(function () { done += 1; });

    // Three cards arrive before the browser draws.
    frame.ask();
    frame.ask();
    frame.ask();

    assert.equal(frames.length, 1, 'a frame was asked for more than once');

    frames[0]();

    assert.equal(done, 1, 'the work was done more than once');
  } finally {
    restore();
  }
});

test('work asked for after the frame is done again', () => {
  const frames = [];
  const restore = withWindow(frames);
  try {
    let done = 0;
    const frame = new Frame(function () { done += 1; });

    frame.ask();
    frames[0]();
    assert.equal(done, 1);

    // A card arrives after the frame was drawn: the work is done again.
    frame.ask();
    assert.equal(frames.length, 2, 'no frame was asked for the second ask');
    frames[1]();

    assert.equal(done, 2, 'the ask that came later was not done');
  } finally {
    restore();
  }
});

test('without a frame of its own the work is done at once', () => {
  const saved = globalThis.window;
  globalThis.window = {};
  try {
    let done = 0;
    const frame = new Frame(function () { done += 1; });

    frame.ask();

    assert.equal(done, 1, 'the work was not done');
  } finally {
    globalThis.window = saved;
  }
});
