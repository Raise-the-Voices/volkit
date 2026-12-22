// Where an arrow key on a card's move button puts the cards.
//
// Run it with: node --test tests/grid_move.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { moved } from '../dashboard/static/embed/grid/state.js';

const NODES = [
  { id: 'a', x: 0, y: 0, w: 7, h: 10 },
  { id: 'b', x: 7, y: 0, w: 5, h: 10 },
  { id: 'c', x: 7, y: 10, w: 5, h: 4 },
  { id: 'd', x: 0, y: 14, w: 12, h: 4 },
];

test('left and right change places within the row', () => {
  assert.deepEqual(moved(NODES, 'a', 'ArrowRight'), { b: { x: 0, y: 0, w: 5 }, a: { x: 5, y: 0, w: 7 } });
  assert.deepEqual(moved(NODES, 'b', 'ArrowLeft'), { b: { x: 0, y: 0, w: 5 }, a: { x: 5, y: 0, w: 7 } });
});

test('cards of one width in one column change places', () => {
  assert.deepEqual(moved(NODES, 'b', 'ArrowDown'), { b: { x: 7, y: 10, w: 5 }, c: { x: 7, y: 0, w: 5 } });
});

test('cards of different widths take their rows with them', () => {
  assert.deepEqual(moved(NODES, 'd', 'ArrowUp'), { c: { x: 7, y: 14, w: 5 }, d: { x: 0, y: 10, w: 12 } });
});

test('nothing that way moves nothing', () => {
  assert.equal(moved(NODES, 'a', 'ArrowLeft'), null);
  assert.equal(moved(NODES, 'a', 'ArrowUp'), null);
});
