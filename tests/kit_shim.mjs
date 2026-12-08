// The real kit, for the component tests.
//
// The components ask the kit for the placeholder that stands in for a thing
// that is still coming. A test that mocks the kit has to mock that too, and a
// mock of it is a second copy of it that drifts. So the tests load the real
// kit.js and give it only the answers the test decides.
//
// Usage:
//
//   const kit = realKit(context, { '/api/team/': team });
//
// `context` is the VM context the component runs in; the kit needs the same
// `document` and `window` the component has, so the placeholder is made in the
// page that holds the card.

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const KIT_SOURCE = readFileSync(join(ROOT, 'dashboard/static/embed/kit.js'), 'utf8');
const KIT_URL = 'http://testserver/static/embed/kit.js';

// The real kit, made in the context the component runs in, with the answers the
// test gives. `answers` maps a path to what the server said; a path that is
// not in it is an error, so a component that asks for something else fails.
//
// `register` says whether the page's kit becomes this one. A test that wants
// its own kit on the page — one that writes down what the component sent —
// passes false and takes the pieces it wants from the kit that is returned.
export function realKit(context, answers = {}, { register = true } = {}) {
  context.window.embedKits = context.window.embedKits || {};
  // The kit is served from its own address, and it registers itself under that
  // address; it makes its elements in the page the component runs in.
  const kitDocument = {
    currentScript: { src: KIT_URL },
    createElement: context.document.createElement,
  };
  const kitContext = vm.createContext({
    window: { embedKits: {} },
    document: kitDocument,
    console,
    Promise,
    Error,
    fetch: () => Promise.reject(new Error('no network in this test')),
  });
  kitContext.globalThis = kitContext;
  vm.runInContext(KIT_SOURCE, kitContext, { filename: 'kit.js' });
  const kit = kitContext.window.embedKits[KIT_URL]('volkit-test');
  kit.getJSON = (host, path) => {
    if (!(path in answers)) {
      return Promise.reject(new Error('the component asked for something else: ' + path));
    }
    const answer = answers[path];
    return answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer);
  };
  if (register) context.window.embedKits[KIT_URL] = () => kit;
  return kit;
}
