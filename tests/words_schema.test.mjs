// What an editor may write in a tag, a fact and the badge letters: words of every script,
// and nothing that could be markup.
//
// Run it with: node --test tests/words_schema.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { taskSchema } from '../dashboard/static/next/schema.mjs';
import { postSchema } from '../dashboard/static/amplify/schema.mjs';

const task = (tag) => taskSchema.shape.tags.safeParse([tag]).success;
const fact = (words) => postSchema.shape.facts.safeParse([words]).success;
const initials = (letters) => postSchema.shape.initials.safeParse(letters).success;

// With vowel marks, a joiner, and combining letters: what a name in these scripts is made of.
const WORDS = ['كتابة', 'مُتَطَوِّع', 'می‌خواهم', 'हिन्दी', 'বাংলা', 'français', 'e\u0301crire'];

test('a tag and a fact can be written in any script', () => {
  for (const word of WORDS) {
    assert.ok(task(word), 'the tag ' + word);
    assert.ok(fact(word), 'the fact ' + word);
  }
});

test('a fact carries an amount, a share and a curly apostrophe', () => {
  for (const words of ['40% of families', '$20 a day', '€15', 'Leyla’s case', 'الخرطوم، السودان']) {
    assert.ok(fact(words), words);
  }
});

test('the badge letters can be of any script, and are letters', () => {
  for (const letters of ['RTV', 'رف', 'ÉB', '']) assert.ok(initials(letters), letters);
  for (const letters of ['R T', 'R1', '<b>']) assert.ok(!initials(letters), letters);
});

test('markup is still refused', () => {
  for (const words of ['<b>x</b>', 'a"b', 'x`', '{y}', '\u202eabc']) {
    assert.ok(!task(words), 'the tag ' + words);
    assert.ok(!fact(words), 'the fact ' + words);
  }
});
