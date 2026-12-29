// A card's link to another site opens in a tab of its own, so the dashboard
// stays where the person left it. A link to a page of this site stays in the
// tab. Read from the components' own source: the rule, and where it is used.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const STATIC = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'dashboard', 'static');
const read = (name) => readFileSync(path.join(STATIC, name), 'utf8');

// The function as a file writes it, run against a page at `origin`.
function awayOf(source, origin) {
  const match = /function away\(a\) \{[\s\S]*?\n  \}\n/.exec(source);
  assert.ok(match, 'the file has no away()');
  const location = { href: origin + '/', origin };
  return new Function('location', 'URL', match[0] + '; return away;')(location, URL);
}

for (const name of ['activity.js', 'embed/volkit.js']) {
  test(name + ': a link to another site opens in a tab of its own', () => {
    const away = awayOf(read(name), 'https://volkit.example');
    const a = away({ href: 'https://help.example/onboarding/' });
    assert.equal(a.target, '_blank');
    assert.equal(a.rel, 'noopener noreferrer');
  });

  test(name + ': a link to a page of this site stays in the tab', () => {
    const away = awayOf(read(name), 'https://volkit.example');
    for (const href of ['https://volkit.example/tasks/3/', '/tasks/3/']) {
      const a = away({ href });
      assert.equal(a.target, undefined, href);
      assert.equal(a.rel, undefined, href);
    }
  });

  test(name + ': an address that cannot be read is left as it is', () => {
    const away = awayOf(read(name), 'https://volkit.example');
    const a = away({ href: 'http://[' });
    assert.equal(a.target, undefined);
  });
}

test('the two files hold the same rule', () => {
  const body = (name) => /function away\(a\) \{[\s\S]*?\n  \}\n/.exec(read(name))[0];
  assert.equal(body('activity.js'), body('embed/volkit.js'));
});

test('the activity list and Getting started use it on their links', () => {
  assert.match(read('activity.js'), /link\.href = entry\.url;\s+away\(link\);/);
  const kit = read('embed/volkit.js');
  assert.match(kit, /away\(link\(step\.label, step\.url\)\)/);
  assert.match(kit, /away\(link\('Open the onboarding guide/);
});

test('both links to the task board open in a tab of their own', () => {
  // linkAway is the one function that makes such a link in the card.
  assert.match(read('next/dom.mjs'), /node\.target = '_blank';\s+node\.rel = 'noopener noreferrer';/);
  const source = read('next/actions.mjs');
  for (const name of ['next-board-link', 'next-other']) {
    assert.match(source, new RegExp("linkAway\\('next-alt " + name + "'"), name);
  }
});
