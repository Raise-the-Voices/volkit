// A look at the "What happened" component's rendering, without a browser.
//
// A small DOM stands in for the browser's: enough of it to build the component's
// rows and read back what a person would see. Run it with `node`.
//
//   node tests/activity_dom_check.js

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const SOURCE = fs.readFileSync(path.join(ROOT, 'dashboard/static/activity.js'), 'utf8');

// --- The little DOM --------------------------------------------------------

class Node {
  constructor(tag) {
    this.tagName = (tag || 'div').toUpperCase();
    this.children = [];
    this.attributes = {};
    this.className = '';
    this.textContent = '';
    this.hidden = false;
    this.parentNode = null;
    this.style = {};
  }
  set className(value) { this._className = value; }
  get className() { return this._className || ''; }
  set textContent(value) {
    this._text = value;
    this.children = [];
  }
  get textContent() {
    if (this.children.length) return this.children.map((c) => c.textContent).join('');
    return this._text || '';
  }
  addEventListener(type, handler) { (this.handlers = this.handlers || {})[type] = handler; }
  click() { this.handlers.click(); }
  appendChild(child) {
    child.parentNode = this;
    this.children.push(child);
    return child;
  }
  replaceChildren(...nodes) {
    this.children = [];
    nodes.forEach((n) => this.appendChild(n));
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  getAttribute(name) { return this.attributes[name] ?? null; }
  hasAttribute(name) { return name in this.attributes; }
  removeAttribute(name) { delete this.attributes[name]; }
  closest(selector) {
    const cls = selector.replace('.', '');
    let node = this;
    while (node) {
      if (node.className && node.className.split(/\s+/).includes(cls)) return node;
      node = node.parentNode;
    }
    return null;
  }
  // The text a person reads, with the tags' own names out of the way.
  read() {
    if (!this.children.length) return this.textContent;
    return this.children.map((c) => c.read()).join(' ');
  }
}

// The page itself: it makes the elements a component puts on it.
const PAGE = { createElement: (tag) => new Element(tag) };

class Element extends Node {
  constructor(tag) {
    super(tag);
    this.dataset = {};
    // A component builds its placeholder in the host's own document, so the
    // elements belong to the page.
    this.ownerDocument = PAGE;
  }
  // A browser reflects `datetime` on a <time> as its `dateTime` property, and
  // the other way about. The component sets the property; a person reading the
  // page, and a screen reader, get the attribute.
  set dateTime(value) { this.setAttribute('datetime', value); }
  get dateTime() { return this.getAttribute('datetime'); }
}

// The page's events: a component says what it found, and another one listens.
const listeners = {};
class CustomEvent {
  constructor(type, options) {
    this.type = type;
    this.detail = (options && options.detail) || {};
  }
}

const document = {
  createElement: (tag) => new Element(tag),
  createDocumentFragment: () => new Element('fragment'),
  readyState: 'complete',
  addEventListener(type, handler) {
    (listeners[type] = listeners[type] || []).push(handler);
  },
  dispatchEvent(event) {
    (listeners[event.type] || []).forEach((handler) => handler(event));
    return true;
  },
  head: new Element('head'),
  querySelector: () => null,
};

// --- The page --------------------------------------------------------------

// A column: the heading, the element, and the link under it.
function column() {
  const card = new Element('section');
  card.className = 'activity-card';
  const heading = new Element('h3');
  heading.className = 'activity-card-title';
  heading.textContent = 'News';
  const host = new Element('volkit-news');
  host.dataset.up = 'http://volkit.test';
  const link = new Element('a');
  link.className = 'activity-see-all';
  link.textContent = 'See everything →';
  card.appendChild(heading);
  card.appendChild(host);
  card.appendChild(link);
  return { card, host };
}

// --- The component ---------------------------------------------------------

const ANSWERS = {
  '/api/news/': { entries: [] },
  '/api/activity/mine/': { entries: [] },
};

const customElements = {
  get: () => undefined,
  define: (name, klass) => { customElements[name] = klass; },
};

const window = { embedKits: {}, customElements, document };

// The browser's element base, so `class extends HTMLElement` works.
class HTMLElement extends Element {
  connectedCallback() {}
}

const context = vm.createContext({
  window,
  document,
  customElements,
  HTMLElement,
  console,
  Date,
  Math,
  JSON,
  Promise,
  Error,
  URL,
  Object,
  Array,
  String,
  Number,
  isNaN,
  parseInt,
  setTimeout,
});
context.globalThis = context;
context.self = context;

// The kit, as the page's own kit.js hands it over.
const KIT_SOURCE = fs.readFileSync(path.join(ROOT, 'dashboard/static/embed/kit.js'), 'utf8');
const kitContext = vm.createContext({
  window: { embedKits: {} },
  document: {
    currentScript: { src: 'http://volkit.test/static/embed/kit.js' },
    createElement: (tag) => new Element(tag),
  },
  console,
  Promise,
  Error,
  fetch: () => Promise.reject(new Error('no network in this check')),
});
kitContext.globalThis = kitContext;
vm.runInContext(KIT_SOURCE, kitContext);
const kit = kitContext.window.embedKits['http://volkit.test/static/embed/kit.js']('volkit-activity');
// The kit's getJSON answers from the table above.
kit.getJSON = (host, path) => Promise.resolve(ANSWERS[path]);
kit.empty = (host, message) => {
  const line = new Element('p');
  line.className = 'vk-empty';
  line.textContent = message || 'Nothing here yet.';
  host.replaceChildren(line);
  host.hidden = false;
};

context.window.embedKits = { 'http://volkit.test/static/embed/kit.js': () => kit };
context.document.currentScript = { src: 'http://volkit.test/static/activity.js' };

vm.runInContext(SOURCE, context);

// --- The check -------------------------------------------------------------

let failures = 0;
function check(what, ok, detail) {
  if (ok) {
    console.log('  ok   ' + what);
  } else {
    failures += 1;
    console.log('  FAIL ' + what + (detail ? ' — ' + detail : ''));
  }
}

function mount(tag, path, entries) {
  ANSWERS[path] = { entries: entries };
  const { card, host } = column();
  const Klass = customElements[tag];
  const element = new Klass();
  element.tagName = tag.toUpperCase();
  element.getAttribute = (name) => (name === 'data-up' ? 'http://volkit.test' : null);
  element.dataset = { up: 'http://volkit.test' };
  card.appendChild(element);
  // The browser calls this when the element goes on the page.
  element.connectedCallback();
  return { card, host, element };
}

function now(offsetHours) {
  return new Date(Date.now() - offsetHours * 3600000).toISOString();
}

// The part of a row with a given class: the row's children, read by name
// rather than by position, so a row that grows a part does not break the check.
function part(row, cls) {
  return row.children.find((c) => (c.className || '').split(/\s+/).includes(cls)) || null;
}

// The rows of a column, in the order they are drawn.
function rowsOf(element) {
  const rows = [];
  element.children.forEach((group) => {
    group.children[1].children.forEach((r) => rows.push(r));
  });
  return rows;
}

async function run() {
  console.log('the news column');
  {
    const { card, element } = mount('volkit-news', '/api/news/', [
      { kind: 'post', id: 'p1', title: 'A new report on the case', detail: '', url: 'https://rtv.example/a', occurred_at: now(2) },
      { kind: 'post', id: 'p1b', title: 'Something from yesterday', detail: '', url: 'https://rtv.example/y', occurred_at: now(26) },
      { kind: 'post', id: 'p2', title: 'An older update', detail: '', url: 'https://rtv.example/b', occurred_at: now(72) },
      { kind: 'post', id: 'p3', title: 'Something from last month', detail: '', url: 'https://rtv.example/c', occurred_at: now(24 * 40) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    const text = element.read();
    check('the entries are shown', text.includes('A new report on the case'), text);
    check('today comes first', text.indexOf('A new report') < text.indexOf('An older update'));
    check('the groups are named', text.includes('Today') && text.includes('Yesterday')
      && text.includes('This week') && text.includes('Earlier'), text);
    check('the times are shown', /\d+h|\d+d|Tue|Mon/.test(text), text);
    check('the column stays', card.hidden !== true);
    // The news keeps the mock's row: the dot, the words, and the time at the end.
    const newsRow = rowsOf(element)[0];
    check('the news row keeps its mark', part(newsRow, 'act-mark') !== null);
    check('the news row keeps the time at the end',
      newsRow.children[newsRow.children.length - 1].className.indexOf('act-when') !== -1);
    check('the news row has no badge', part(newsRow, 'act-badge') === null);
    console.log('');
    console.log('  what a person reads:');
    console.log('');
    element.children.forEach((group) => {
      console.log('    ' + group.children[0].textContent);
      group.children[1].children.forEach((r) => {
        console.log('      • ' + part(r, 'act-text').read() + '   ' + part(r, 'act-when').textContent);
      });
    });
    console.log('');
  }

  console.log('the news column with nothing');
  {
    const { card, element } = mount('volkit-news', '/api/news/', []);
    await new Promise((r) => setTimeout(r, 30));
    check('the column stays', card.hidden === false);
    check('it says so, in one quiet line', element.read().trim() === 'Nothing here yet.');
  }

  console.log('a group with more than six');
  {
    const many = Array.from({ length: 9 }, (_, i) => (
      { kind: 'post', id: 'm' + i, title: 'Post ' + i, detail: '', url: '', occurred_at: now(24 * 40 + i) }));
    const { element } = mount('volkit-news', '/api/news/', many);
    await new Promise((r) => setTimeout(r, 30));
    const [, shown, rest, button] = element.children[0].children;
    check('six are on show', shown.children.length === 6);
    check('the rest are kept, not dropped', rest.children[0].children.length === 3);
    check('the button says how many', button.textContent === 'Read more (3 more)', button.textContent);
    button.click();
    check('it opens', rest.className.includes('vk-list-open') && button.textContent === 'Show fewer');
  }

  console.log('the activity column');
  {
    const { card, element } = mount('volkit-my-activity', '/api/activity/mine/', [
      { kind: 'claimed', id: 'c1', title: 'Write the report', detail: 'Sudan team', url: 'https://cases.example/k', label: 'Claimed a task', occurred_at: now(1) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    const text = element.read();
    check('the entry is shown', text.includes('Write the report'), text);
    check('the team is shown', text.includes('Sudan team'), text);
    check('the column stays', card.hidden !== true);
    // The row the mock draws: the date on the left, the words in the middle,
    // and the kind of thing it was on the right.
    const row = rowsOf(element)[0];
    check('the date is on the left', row.children[0].className.indexOf('act-when') !== -1);
    check('the words are in the middle', row.children[1].className.indexOf('act-text') !== -1);
    check('the badge is on the right', part(row, 'act-badge') !== null);
    check('the badge says the kind of thing it was',
      part(row, 'act-badge').textContent === 'Claimed a task',
      part(row, 'act-badge').textContent);
    check('there is no dot: the badge says the kind', part(row, 'act-dot') === null);
    check('the date is the exact time', row.children[0].getAttribute('datetime') !== null);
  }

  console.log('the activity column with nothing');
  {
    const { card, element } = mount('volkit-my-activity', '/api/activity/mine/', []);
    await new Promise((r) => setTimeout(r, 30));
    check('the column stays', card.hidden === false);
    check('it says so, in one quiet line', element.read().trim() === 'Nothing here yet.');
  }

  console.log('an entry with nothing to badge');
  {
    const { element } = mount('volkit-my-activity', '/api/activity/mine/', [
      { kind: 'something_else', id: 'x1', title: 'Something another app did', detail: '', url: '', occurred_at: now(1) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    const row = rowsOf(element)[0];
    check('the entry is still shown', element.read().includes('Something another app did'));
    check('there is no badge', part(row, 'act-badge') === null);
    check('the row is still the date and the words', row.children.length === 2);
  }

  console.log('an entry with no link');
  {
    const { element } = mount('volkit-my-activity', '/api/activity/mine/', [
      { kind: 'onboarding', id: 'o1', title: 'Join the team chat', detail: '', url: '', occurred_at: now(1) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    const text = element.read();
    check('the entry is still shown', text.includes('Join the team chat'), text);
    check('no broken link', !element.children.some((c) => c.tagName === 'A'), text);
  }

  console.log('an entry with an unsafe link');
  {
    const { element } = mount('volkit-news', '/api/news/', [
      { kind: 'post', id: 'p1', title: 'Bad link', detail: '', url: 'javascript:alert(1)', occurred_at: now(1) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    check('no link is made', !element.children.some((c) => c.tagName === 'A'));
    check('the text is still shown', element.read().includes('Bad link'));
  }

  console.log('the newest first');
  {
    const { element } = mount('volkit-news', '/api/news/', [
      { kind: 'post', id: 'old', title: 'The older one', detail: '', url: 'https://rtv.example/a', occurred_at: now(50) },
      { kind: 'post', id: 'new', title: 'The newer one', detail: '', url: 'https://rtv.example/b', occurred_at: now(1) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    const text = element.read();
    check('the newer one is first', text.indexOf('The newer one') < text.indexOf('The older one'), text);
  }

  console.log("the other apps' entries");
  {
    const { element } = mount('volkit-news', '/api/news/', [
      { kind: 'post', id: 'own', title: 'A post of our own', detail: '', url: 'https://rtv.example/a', occurred_at: now(5) },
    ]);
    await new Promise((r) => setTimeout(r, 30));
    // The cases app's own component says what it found.
    document.dispatchEvent(new CustomEvent('rtv:activity', {
      detail: { entries: [{
        kind: 'report_added',
        title: 'Nadia K.',
        detail: 'added a report',
        actor_name: 'Nadia K.',
        person_name: 'Leyla A.',
        url: '/persons/12',
        occurred_at: now(1),
      }] },
    }));
    await new Promise((r) => setTimeout(r, 30));
    const text = element.read();
    check("the other app's entry is in the list", text.includes('added a report'), text);
    check('it says who did it', text.includes('Nadia K.'), text);
    check('it says which case', text.includes('on Leyla A.'), text);
    check('our own entry is still there', text.includes('A post of our own'), text);
    check('the newest is first', text.indexOf('Nadia K.') < text.indexOf('A post of our own'), text);
  }

  console.log("the other app's entries, said before this list is on the page");
  {
    // The other app's component may load first: what it said is not lost.
    document.dispatchEvent(new CustomEvent('rtv:activity', {
      detail: { entries: [{
        kind: 'case_opened',
        title: 'Amal S.',
        detail: 'opened a case',
        actor_name: 'Amal S.',
        person_name: 'Sami R.',
        url: 'https://cases.example/persons/9',
        occurred_at: now(3),
      }] },
    }));
    const { element } = mount('volkit-news', '/api/news/', []);
    await new Promise((r) => setTimeout(r, 30));
    const text = element.read();
    check("the other app's entry is in the list", text.includes('opened a case'), text);
    check('it says who did it', text.includes('Amal S.'), text);
  }

  console.log('');
  console.log(failures ? failures + ' failed' : 'all good');
  process.exit(failures ? 1 : 0);
}

run();
