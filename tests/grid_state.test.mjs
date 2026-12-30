// Where a card goes: the arrangement a person saved, and the cards it does not name.
//
// The arrangement is loaded from the real file; it touches no DOM.
//
// Run it with: node --test tests/grid_state.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { LayoutState } from '../dashboard/static/embed/grid/state.js';

// Two bands of a card each, as the page writes them: the heading, then its card.
function page(items) {
  const state = new LayoutState([
    { id: 'band-a', band: true, bandId: 'band-a', w: 12 },
    { id: 'one', bandId: 'band-a', w: 12 },
    { id: 'band-b', band: true, bandId: 'band-b', w: 12 },
    { id: 'two', bandId: 'band-b', w: 12 },
  ]);
  state.saved.items = items;
  return state;
}

const order = (state) => ['band-a', 'one', 'band-b', 'two']
  .sort((a, b) => state.intended(a).y - state.intended(b).y);

test('nothing saved: each heading is above its own card', () => {
  assert.deepEqual(order(page({})), ['band-a', 'one', 'band-b', 'two']);
});

test('a heading none of whose cards was saved stays with them, below the saved ones', () => {
  assert.deepEqual(order(page({ two: { x: 0, y: 3, w: 12 } })), ['band-b', 'two', 'band-a', 'one']);
});

test('a heading goes where its saved card went', () => {
  const state = page({ one: { x: 0, y: 9, w: 12 }, two: { x: 0, y: 2, w: 12 } });
  assert.deepEqual(order(state), ['band-b', 'two', 'band-a', 'one']);
});

test('a card shown wide for now is saved with its own width, and still shown wide', () => {
  const state = new LayoutState([{ id: 'cases', w: 12, ownW: 7 }, { id: 'next', w: 7 }]);
  state.saved.items = state.merge([{ id: 'cases', x: 0, y: 4, w: 12 }, { id: 'next', x: 0, y: 0, w: 7 }]);
  assert.deepEqual(state.saved.items, { cases: { x: 0, y: 4, w: 7 }, next: { x: 0, y: 0, w: 7 } });
  assert.deepEqual(state.intended('cases'), { x: 0, y: 4, w: 12 });
});

test('a width the person chose for such a card is kept as it is', () => {
  const state = new LayoutState([{ id: 'cases', w: 12, ownW: 7 }]);
  state.saved.items = state.merge([{ id: 'cases', x: 2, y: 4, w: 9 }]);
  assert.deepEqual(state.intended('cases'), { x: 2, y: 4, w: 9 });
});
