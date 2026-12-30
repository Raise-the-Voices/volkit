// The guided tour: a short walk over the dashboard, one card at a time.
//
// It opens by itself once, the first time a person is on the page, and then
// only when they press "Take the tour". The server keeps whether they have
// seen it (`/api/me/tour/`), so a second device or a second visit does not
// open it again. Finishing it and skipping it both count as seen. "Not now",
// on the welcome, does not: the person has not taken the tour, so the welcome
// comes back on their next visit, and not again during this one.
//
// The walk that opens by itself is the short one: the cards a new volunteer
// uses first (the tasks, the certificates, the cases). The button walks the
// whole page.
//
// The walk ends where the work starts: with "Do this next" on the page, the
// last step's button is "Take your first task", and it leaves the person at
// that card. Without that card it is "Done", and the page is left as it was.
//
// A step points at a card by its `data-card` id. A card that is not on the page
// (it hid itself because it had nothing to show, or the person put it away) is
// left out of the walk, so the tour never points at an empty place and the
// count it shows ("Step 2 of 6") is the count of what is really there. So is a
// card that stayed and says in its one quiet line that it has nothing to show:
// a step that explains a team, over "No team to show yet.", explains nothing.
//
// The words of a step are written here, once. They say what a card is for, and
// nothing about the person's own data.
//
// Vanilla JS, no framework, no build step, no shadow DOM; the page styles it
// by class name (`.tour-*`). Everything is built with createElement and
// textContent.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-tour';

  // How long the page is given to fill its cards before the tour opens by
  // itself. A card that has not answered yet is not on the page, and the tour
  // would leave it out.
  var SETTLE_MS = 1500;

  // "Not now" is kept for the visit only, in the tab's own storage: a reload
  // does not ask again, and the next visit does. Nothing is kept past the tab.
  var LATER = 'volkit-tour-later';

  function putOff() {
    try { window.sessionStorage.setItem(LATER, '1'); } catch (e) { /* no storage: it asks again */ }
  }

  function wasPutOff() {
    try { return window.sessionStorage.getItem(LATER) === '1'; } catch (e) { return false; }
  }

  // The card the walk ends at: where a volunteer takes a task.
  var FIRST_TASK = 'do-this-next';

  // The walk, in the order a person reads the page. `first` marks the cards a
  // new volunteer uses first: the walk that opens by itself holds only those.
  var STEPS = [
    { card: 'getting-started', title: 'Start here',
      body: 'The short list of first steps, each with a link to its guide. When every step is done the list folds, and "Show" opens it again.' },
    { card: 'do-this-next', title: 'Do this next', first: true,
      body: 'The work waiting for you: tasks from the task board and tasks added here. Take one, finish it, and it counts toward your points. When there is a limit on how many you can take in a day, the card says so.' },
    { card: 'certificates', title: 'Your certificates', first: true,
      body: 'What you have earned and how far you are from the next level. Ask for a certificate here when you reach it.' },
    { card: 'cases', title: 'Cases that need a voice', first: true,
      body: 'Cases waiting for a report. Search for news about one and tell the team what you find.' },
    { card: 'team', title: 'Your team',
      body: 'The people you work with, and who to ask when you are stuck.' },
    { card: 'amplify-posts', title: 'Amplify',
      body: 'Posts you can share. The link and the facts are ready; the words are yours.' },
    { card: 'ask', title: 'Ask a company to help',
      body: 'A starting point for a note to a company. Change it into your own words before you send it.' },
    { card: 'events', title: 'Upcoming events',
      body: 'Talks and meetings coming up, in one place.' },
    { card: 'activity-news', title: 'What happened',
      body: 'News from Raise the Voices, and a record of what you have done here.' },
    { card: 'projects', title: 'Active projects',
      body: 'The projects that have open work right now, and how many items each has.' },
  ];

  // The page's own control that shows one card at a time, by the name the grid
  // gives it. It is easy to miss, so the last step says where it is.
  var ONE = 'One at a time';
  var ONE_LINE = '"' + ONE + '", at the top of the page, shows one card at a time.';

  function loadKit() {
    return new Promise(function (resolve, reject) {
      if (window.embedKits && window.embedKits[KIT]) return resolve(window.embedKits[KIT](SLUG));
      var script = document.createElement('script');
      script.src = KIT;
      script.onload = function () { resolve(window.embedKits[KIT](SLUG)); };
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  // A card is on the page when it is there, not hidden by itself or by what it
  // sits in, and the browser has given it a place.
  function shown(node) {
    for (var n = node; n; n = n.parentNode) {
      if (n.hidden) return false;
    }
    if (!node) return false;
    if (typeof node.getClientRects === 'function') return node.getClientRects().length > 0;
    return true;
  }

  // Is that control on the page now? It is not there for a page whose
  // arrangement cannot be kept, and the tour does not point at what is not.
  function oneAtATime() {
    return Array.prototype.some.call(document.querySelectorAll('.bg-tools button'), function (b) {
      return b.textContent === ONE && shown(b);
    });
  }

  function cardOf(id) {
    return document.querySelector('[data-card="' + id + '"]');
  }

  // The quiet line a card with nothing to show is left with. Every component
  // has its own copy of the kit and its own prefix, and `kit.empty` writes the
  // same thing with each: one paragraph, `<prefix>-empty`, and nothing else.
  var QUIET = /(^|\s)[\w-]+-empty(\s|$)/;

  // The components of a card: the custom elements in it, each one whole.
  function parts(node, found) {
    Array.prototype.forEach.call(node.children || [], function (child) {
      if (String(child.tagName || '').indexOf('-') > 0) found.push(child);
      else parts(child, found);
    });
    return found;
  }

  function quiet(part) {
    if (part.getAttribute('aria-busy') === 'true') return false;
    if (!part.children || part.children.length !== 1) return false;
    var line = part.children[0];
    return String(line.tagName).toUpperCase() === 'P' && QUIET.test(line.className || '');
  }

  // A card has nothing to show when every component on show in it holds only
  // the quiet line. One that is still coming is busy, or holds its placeholder,
  // and is kept; so is a card with no component of its own to ask.
  function bare(card) {
    var on = parts(card, []).filter(function (part) { return !part.hidden; });
    return on.length > 0 && on.every(quiet);
  }

  // The steps whose cards are on the page now, with something in them. It is
  // asked once, when the walk starts: the cards have answered by then.
  function plan(short) {
    var there = STEPS.filter(function (step) {
      var card = cardOf(step.card);
      return shown(card) && !bare(card);
    });
    if (!short) return there;
    // The short walk: the first cards only. With none of them on the page the
    // whole walk is better than no walk.
    var first = there.filter(function (step) { return step.first; });
    return first.length ? first : there;
  }

  // Has the reader asked for less motion? Then nothing glides.
  function still() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function add(parent, children) {
    children.forEach(function (c) { parent.appendChild(c); });
    return parent;
  }

  function button(label, className, onclick) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = className;
    b.textContent = label;
    b.addEventListener('click', onclick);
    return b;
  }

  customElements.define('volkit-tour', class extends HTMLElement {
    connectedCallback() {
      // The grid moves things when it arranges the page, and an element that
      // moves is connected again. The button is made once.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.steps = [];
      this.at = -1;
      this.panel = null;
      this.lit = null;
      loadKit().then(function (kit) {
        host.kit = kit;
        return kit.getJSON(host, '/api/me/tour/');
      }).then(function (data) {
        // The button is there for anyone who is signed in; the tour opens
        // itself only for a person who has not seen it.
        host.replaceChildren(button('Take the tour', 'tour-open', function () { host.start(); }));
        if (data && data.seen === false && !wasPutOff()) {
          setTimeout(function () { host.start(true); }, SETTLE_MS);
        }
      }).catch(function () {
        // The answer was not read: there is no tour, and no button.
        host.replaceChildren();
      });
    }

    // Open the walk. `welcome` opens with a question first, for the first visit,
    // and walks the short way; the button goes straight to the first card and
    // walks the whole page.
    start(welcome) {
      if (this.panel) return;
      this.steps = plan(!!welcome);
      if (!this.steps.length) return;
      // Where the keyboard was: it goes back there when the tour closes.
      var active = document.activeElement;
      this.from = active && active !== document.body ? active : null;
      this.keys = this.keys || this.onKey.bind(this);
      document.addEventListener('keydown', this.keys);
      this.show(welcome ? -1 : 0);
    }

    // One step. -1 is the welcome, and the steps follow it.
    show(index) {
      this.at = index;
      var host = this;
      var last = this.steps.length - 1;
      var panel = document.createElement('div');
      panel.className = 'tour-panel';
      panel.setAttribute('role', 'dialog');
      panel.setAttribute('aria-label', 'Guided tour');

      var count = document.createElement('p');
      count.className = 'tour-count';
      var title = document.createElement('h2');
      title.className = 'tour-title';
      var body = document.createElement('p');
      body.className = 'tour-body';
      var row = document.createElement('div');
      row.className = 'tour-actions';

      var focus;
      var more = null;
      if (index < 0) {
        count.textContent = 'Welcome';
        title.textContent = 'Take a quick tour?';
        body.textContent = 'It takes a minute and shows the parts of this page you will use first. "Take the tour" walks the whole page, any time.';
        focus = button('Start the tour', 'btn tour-next', function () { host.show(0); });
        add(row, [button('Not now', 'btn team-quiet tour-skip', function () { host.later(); }), focus]);
      } else {
        var step = this.steps[index];
        count.textContent = 'Step ' + (index + 1) + ' of ' + this.steps.length;
        title.textContent = step.title;
        body.textContent = step.body;
        var back = button('Back', 'btn team-quiet tour-back', function () { host.show(index - 1); });
        if (index === 0) back.disabled = true;
        // The last step ends at the card where a task is taken, when it is on
        // the page; it is asked for now, so a card put away mid-walk is not
        // promised.
        var task = index === last && shown(cardOf(FIRST_TASK)) ? cardOf(FIRST_TASK) : null;
        var label = index !== last ? 'Next' : task ? 'Take your first task' : 'Done';
        var next = button(label, 'btn tour-next', function () {
          if (index !== last) return host.show(index + 1);
          host.finish();
          if (task) host.land(task);
        });
        focus = next;
        if (index === last && oneAtATime()) {
          more = document.createElement('p');
          more.className = 'tour-body';
          more.textContent = ONE_LINE;
        }
        add(row, [button('Skip tour', 'btn team-quiet tour-skip', function () { host.finish(); }), back, next]);
        this.light(cardOf(step.card));
      }
      if (index < 0) this.light(null);
      add(panel, more ? [count, title, body, more, row] : [count, title, body, row]);
      if (this.panel) this.panel.replaceWith(panel); else document.body.appendChild(panel);
      this.panel = panel;
      focus.focus();
    }

    // The card the step is about stands out, and comes into view.
    light(card) {
      if (this.lit) this.lit.classList.remove('tour-on');
      this.lit = card;
      if (!card) return;
      card.classList.add('tour-on');
      if (typeof card.scrollIntoView === 'function') {
        card.scrollIntoView({ block: 'start', behavior: still() ? 'auto' : 'smooth' });
      }
    }

    // The walk is over and the person is put at a card: it comes into view and
    // takes the keyboard, the way the page's skip link puts them at the content.
    // A card is not a control, so it is given a place focus can land on.
    land(card) {
      if (!card.hasAttribute('tabindex')) card.setAttribute('tabindex', '-1');
      if (typeof card.scrollIntoView === 'function') {
        card.scrollIntoView({ block: 'start', behavior: still() ? 'auto' : 'smooth' });
      }
      card.focus({ preventScroll: true });
    }

    // Escape leaves: the welcome as "Not now" does, the walk as "Skip tour" does.
    onKey(event) {
      if (event.key !== 'Escape') return;
      if (this.at < 0) this.later(); else this.finish();
    }

    // The panel goes and the page is left as it was.
    close() {
      if (this.lit) this.lit.classList.remove('tour-on');
      this.lit = null;
      if (this.panel) this.panel.remove();
      this.panel = null;
      document.removeEventListener('keydown', this.keys);
      var back = this.from && this.from.isConnected ? this.from : this.querySelector('.tour-open');
      if (back) back.focus({ preventScroll: true });
    }

    // "Not now": the person has not taken the tour. Nothing is written down on
    // the server, so the welcome comes back on their next visit; this visit is
    // left alone.
    later() {
      this.close();
      putOff();
    }

    // The walk is over, whichever way: it is written down once, and the page is
    // left as it was.
    finish() {
      this.close();
      // A failed write only means the tour may open once more; it is not shown.
      this.kit.post(this, '/api/me/tour/').catch(function () {});
    }
  });
})();
