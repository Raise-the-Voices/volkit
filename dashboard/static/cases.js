// The "Cases that need a voice" section: the cases that are waiting for a
// report, and what a volunteer can do about each one.
//
// The rows come from this app's own backend, given as data-up. The cases app
// keeps the records and masks what it sends; this file shows what it is given
// and decides nothing about what may be seen.
//
// A row's "Search for news" goes to the case's own page in the cases app: the
// place where what a volunteer finds is written down. How to search and report
// is taught on the volunteer guide, and the card links to it once, under the
// list. The guide's address is asked of this app's own backend, so this file
// names no host of its own.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-cases';

  // How many cases a page holds. The cases app sends every open case, and a
  // long list stretches the page down; the list is read a page at a time.
  var PAGE = 6;

  // The list's own id, so the button that opens it can point at it.
  var COUNT = 0;

  // The placeholder for a case: a name, a status, and the row of links under
  // it. The page holds its shape while the cases app is answering.
  var PLACEHOLDER = [
    [{ bars: ['34%', '18%'] }],
    [{ bars: ['62%'] }],
    [{ bars: ['26%'] }],
  ];

  // The pages of the volunteer guide where the two things are taught. The
  // guide is RTV's own (help.raisethevoices.org/onboarding/), and it is docsify:
  // its routes are the markdown files listed in its own _sidebar.md. These are
  // real pages of it:
  //   work/active-cases.md      "From practice to real cases": getting a case
  //                             seen, when no one is reporting it.
  //   outreach/raise-a-case.md  bringing a case to someone who could help, as
  //                             a question, not an accusation.
  // The guide's address comes from this app's own backend; the path below is
  // the guide's own. To check one, read its page in _sidebar.md.
  var GUIDE = {
    news: '#/work/active-cases',
  };

  // How stale a case is comes from the cases app as a word (`severity`), and
  // the card shows that word. The two steps below are only for a row that
  // carries no word: they are the cases app's own steps, copied for that case
  // alone, so the card and the app that holds the case say the same thing.
  var STALE_DAYS = 30;
  var URGENT_DAYS = 90;
  // The cases app's words, and the class each one gets.
  var LEVELS = { ok: 'none', warn: 'warn', serious: 'urgent' };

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

  // A link a person follows: an address over http or https, and nothing else.
  function isWebLink(url) {
    return typeof url === 'string' && /^https?:\/\/\S+$/i.test(url);
  }

  // The volunteer guide, as this app's own backend says where it is. The
  // guide is where a volunteer learns what to do with a case; the address is
  // written down once, there.
  function guideOf(kit, host) {
    return kit.getJSON(host, '/api/me/onboarding/')
      .then(function (data) {
        return (data && isWebLink(data.guide_url)) ? data.guide_url : '';
      })
      .catch(function () {
        // No guide: the links to it are left out. The cases themselves stay.
        return '';
      });
  }

  // The status and where the case is, in one line: "<status> \u00b7 <location>". A
  // case that withholds its location shows its status alone: there is no place
  // to name, and no separator with nothing on one side of it.
  //
  // Each part is its own <bdi>, so a part in Arabic and a part in English keep
  // their own direction and the separator stays between them, instead of the
  // whole line being reordered as one run of text. The separator is outside
  // the parts.
  //
  // A place the cases app could not name comes as the word "unknown". It is not
  // a place, so it is left out as a withheld one is: "Unknown \u00b7 unknown"
  // said the same nothing twice. The status is the case's own word and stays.
  function whyParts(one) {
    var status = one.status_label || one.status || '';
    var place = '';
    var location = one.location;
    if (location && typeof location === 'object') {
      place = location.display || location.country || '';
    }
    if (typeof place !== 'string' || place.trim().toLowerCase() === 'unknown') place = '';
    return [status, place].filter(Boolean);
  }

  // A piece of text that takes its direction from its own letters.
  function bdi(text) {
    var part = document.createElement('bdi');
    part.setAttribute('dir', 'auto');
    part.textContent = text;
    return part;
  }

  // The line under the name: the parts, with the separator between them.
  function fillWhy(why, one) {
    whyParts(one).forEach(function (text, i) {
      if (i) {
        var sep = document.createElement('span');
        sep.className = 'cases-sep';
        sep.textContent = ' \u00b7 ';
        why.appendChild(sep);
      }
      why.appendChild(bdi(text));
    });
  }

  // How long ago the case was last reported on, the way a person reads it.
  function since(days) {
    if (days === 0) return 'Reported today';
    if (days === 1) return '1 day since last report';
    return days + ' days since last report';
  }

  // A text as the search compares it: no case, and no marks over or under the
  // letters, so a name is found however it was typed.
  function plain(text) {
    return String(text).normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
  }

  // The country of a case, as the cases app sends it. The row shows the place
  // the case publishes, which often leaves the country unsaid ("Juba, Jaborona
  // residential area"), and a person looks for a case by its country.
  function countryOf(one) {
    var location = one.location;
    return location && typeof location === 'object' && typeof location.country === 'string'
      ? location.country : '';
  }

  // Whether a case answers the search: every word typed is in what its row
  // shows, the name, the status or the place, or in the country of that
  // place. Nothing else is searched.
  function matches(one, words) {
    var text = plain([one.display_name].concat(whyParts(one), countryOf(one)).filter(Boolean).join(' '));
    return words.every(function (word) { return text.indexOf(word) !== -1; });
  }

  customElements.define('volkit-cases', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once: the list is already there
      // the second time.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.cases = [];
      // The cases the search leaves, all of them when nothing is typed.
      this.found = [];
      // The page the person is on, counted from 0. It lives on the element and
      // nowhere else: a reload starts again at the first page.
      this.page = 0;
      this.guide = '';
      this.listId = 'volkit-cases-list-' + (++COUNT);
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the cases
        // that are coming: the page does not jump when they arrive.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        host.show();
        // The cases, and where the volunteer guide is: both are asked for at
        // once, so the card does not wait twice.
        return Promise.all([
          kit.getJSON(host, '/api/cases/'),
          guideOf(kit, host),
        ]);
      }).then(function (answers) {
        host.take(answers[0]);
        // The guide's address, with one slash at the end: the guide's pages are
        // under it, and the path that follows says which one. No guide, no
        // links to it.
        host.guide = answers[1] ? answers[1].replace(/\/+$/, '') + '/' : '';
        if (!host.cases.length) {
          host.hide();
          return;
        }
        host.paint();
      }).catch(function () {
        // The cases app is down, or the answer was not read: that is not the same
        // as no cases, and the card says so.
        host.hide('The cases can\u2019t be loaded right now. Try again later.');
      });
    }

    // What the server said: the cases there are, in the order it gave them.
    take(data) {
      this.cases = (data && Array.isArray(data.cases)) ? data.cases : [];
      this.found = this.cases;
    }

    // The cases, one page of them under the other. Only the rows of the page
    // the person is on are on the page; the pager under them turns the page.
    // With no case to show, the card leaves the page, and with a page or less
    // there is no pager: the card shows nothing it does not need.
    //
    // The pager is under the list, where a person looks after the last row. The
    // rows of a page are not all as high (a long name, a place that takes three
    // lines), so the pager moves a little from one page to the next. That is
    // chosen over a list that holds the height of its tallest page, which left
    // an empty space under a short page.
    paint() {
      var list = document.createElement('ul');
      list.className = 'cases-list';
      list.id = this.listId;
      this.list = list;
      var parts = [list];
      this.pager = null;
      this.none = null;
      // A list of more than a page gets the search and the pager.
      if (this.cases.length > PAGE) {
        this.none = document.createElement('p');
        this.none.className = 'cases-none';
        this.none.setAttribute('aria-live', 'polite');
        this.pager = this.makePager();
        parts = [this.makeSearch(), this.none, list, this.pager.root];
      }
      var how = this.howTo();
      if (how) parts.push(how);
      this.fill();
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.show();
    }

    // The box above the list. It searches the cases already here: typing asks
    // nothing of any server. The box is made once, so it keeps the keyboard.
    makeSearch() {
      var host = this;
      var input = document.createElement('input');
      input.type = 'search';
      input.className = 'field-input cases-search';
      input.setAttribute('dir', 'auto');
      input.setAttribute('aria-label', 'Search the cases');
      input.setAttribute('aria-controls', this.listId);
      input.setAttribute('placeholder', 'Search by name, place or status');
      input.addEventListener('input', function () { host.search(input.value); });
      return input;
    }

    // Keep the cases that answer, and start again at their first page.
    search(typed) {
      var words = plain(typed || '').split(/\s+/).filter(Boolean);
      this.found = words.length
        ? this.cases.filter(function (one) { return matches(one, words); })
        : this.cases;
      this.page = 0;
      this.fill();
    }

    // The last page there is, counted from 0.
    lastPage() {
      return Math.max(0, Math.ceil(this.found.length / PAGE) - 1);
    }

    // The rows of the current page, in the list. The pager is not touched.
    showRows() {
      var host = this;
      var first = this.page * PAGE;
      var shown = this.found.slice(first, first + PAGE);
      this.list.replaceChildren.apply(this.list, shown.map(function (one) { return host.item(one); }));
      return shown;
    }

    // Put the rows of the current page in the list, and bring the pager into
    // step with it. The pager's own buttons stay where they are: a press that
    // rebuilt the button under the finger could be lost.
    fill() {
      // A list that has become shorter since the page was opened: the last
      // page there is, not an empty one.
      if (this.page > this.lastPage()) this.page = this.lastPage();
      var first = this.page * PAGE;
      var shown = this.showRows();
      if (!this.pager) return;
      var total = this.found.length;
      this.none.textContent = total ? '' : 'No case matches your search.';
      this.none.hidden = total > 0;
      this.pager.root.hidden = total <= PAGE;
      // The range, with an en dash: "7\u201312 of 165".
      this.pager.range.textContent = (first + 1) + '\u2013' + (first + shown.length) + ' of ' + total;
      this.pager.prev.disabled = this.page === 0;
      this.pager.next.disabled = this.page === this.lastPage();
    }

    // The row under the list: Previous, the range, Next. The range is read out
    // when it changes, so a person who cannot see the list still hears where
    // they are.
    makePager() {
      var root = document.createElement('div');
      root.className = 'cases-pager';
      var prev = this.pageButton('Previous', -1);
      var range = document.createElement('span');
      range.className = 'cases-range';
      range.setAttribute('aria-live', 'polite');
      range.setAttribute('aria-atomic', 'true');
      var next = this.pageButton('Next', 1);
      root.appendChild(prev);
      root.appendChild(range);
      root.appendChild(next);
      return { root: root, prev: prev, range: range, next: next };
    }

    // One of the two buttons. It is a real button, and it points at the list it
    // turns the pages of.
    pageButton(text, step) {
      var host = this;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'cases-page-btn';
      button.setAttribute('aria-controls', this.listId);
      button.textContent = text;
      button.addEventListener('click', function () { host.turn(step); });
      return button;
    }

    // Turn the page by one. A button that has just become the last one it can
    // press is disabled, and a disabled button cannot keep the keyboard: focus
    // goes to the other one, so it is never lost. The page does not scroll.
    turn(step) {
      var wanted = this.page + step;
      if (wanted < 0 || wanted > this.lastPage()) return;
      this.page = wanted;
      this.fill();
      var pager = this.pager;
      var pressed = step < 0 ? pager.prev : pager.next;
      var other = step < 0 ? pager.next : pager.prev;
      if (pressed.disabled && typeof other.focus === 'function') other.focus();
    }

    // One case: the name, the status and where it is, how long ago it was last
    // reported on, and the three things a volunteer can do about it.
    //
    // The row carries a mark on the list's own rail: a dot, in the colour that
    // says how much the case needs attention. The rail is the list's, the dot
    // is the row's.
    item(one) {
      var li = document.createElement('li');
      li.className = 'cases-row';
      li.setAttribute('data-case', one.id);

      var dot = document.createElement('span');
      dot.className = 'cases-dot ' + this.staleMark(one);
      dot.setAttribute('aria-hidden', 'true');
      li.appendChild(dot);

      var name = document.createElement('a');
      name.className = 'cases-name';
      name.setAttribute('dir', 'auto');
      name.textContent = one.display_name || 'Unnamed case';
      if (isWebLink(one.href)) {
        // The cases app is another place: its page opens in a tab of its own.
        name.href = one.href;
        name.target = '_blank';
        name.rel = 'noopener noreferrer';
      }
      li.appendChild(name);

      var why = document.createElement('span');
      why.className = 'cases-why';
      why.setAttribute('dir', 'auto');
      fillWhy(why, one);
      li.appendChild(why);

      // The footer holds the days and the action. On a narrow card it is a line
      // of its own under the status; on a wide one the stylesheet gives up its
      // box and the two parts stand in the row's own columns.
      var foot = document.createElement('span');
      foot.className = 'cases-foot';
      foot.appendChild(this.stale(one));
      foot.appendChild(this.actions(one));
      li.appendChild(foot);
      return li;
    }

    // The colour of the dot on the rail: the same colour the days are written
    // in, so the row says the same thing twice in the same way.
    staleMark(one) {
      return 'cases-dot-' + this.level(one);
    }

    // How much a case needs attention: 'urgent', 'warn' or 'none'. The cases
    // app's word wins, a case with no days included. Only a row with no word
    // is read from its days.
    level(one) {
      var word = LEVELS[one.severity];
      if (word) return word;
      var days = one.days_since_last_report;
      if (typeof days !== 'number' || !isFinite(days)) return 'none';
      if (days >= URGENT_DAYS) return 'urgent';
      if (days >= STALE_DAYS) return 'warn';
      return 'none';
    }

    // How long ago the case was last reported on, in the colour that says how
    // much it needs attention.
    stale(one) {
      var span = document.createElement('span');
      span.className = 'cases-stale';
      var days = one.days_since_last_report;
      var level = this.level(one);
      if (typeof days !== 'number' || !isFinite(days)) {
        span.classList.add('cases-stale-' + level);
        span.textContent = 'No report yet';
        return span;
      }
      if (level !== 'none') span.classList.add('cases-stale-' + level);
      // The clock is drawn, not a character: the reader's own fonts may not
      // have the mark.
      var clock = document.createElement('span');
      clock.className = 'cases-clock';
      clock.setAttribute('aria-hidden', 'true');
      span.appendChild(clock);
      var text = bdi(since(days));
      span.appendChild(text);
      return span;
    }

    // The one thing a volunteer can do with a case from here: look for what
    // has been reported about it, and say what they found. That is done on the
    // case's own page, in the cases app, so the link goes there, in a tab of
    // its own: the dashboard stays where it was. A case with no page of its
    // own has no action.
    actions(one) {
      var row = document.createElement('span');
      row.className = 'cases-actions';

      if (isWebLink(one.href)) {
        var news = document.createElement('a');
        news.className = 'cases-act';
        news.href = one.href;
        news.target = '_blank';
        news.rel = 'noopener noreferrer';
        news.textContent = 'Search for news';
        // Every row has the same words; the case's name tells them apart.
        news.setAttribute('aria-label', 'Search for news: ' + (one.display_name || 'Unnamed case'));
        row.appendChild(news);
      }

      return row;
    }

    // Where the work is taught: one link to the volunteer guide, under the
    // list, and not one a row. No guide, no link.
    howTo() {
      if (!this.guide) return null;
      var line = document.createElement('p');
      line.className = 'cases-how';
      var link = document.createElement('a');
      link.className = 'cases-guide';
      link.href = this.guide + GUIDE.news;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'How to search and report';
      line.appendChild(link);
      return line;
    }

    // Nothing to show: the card stays, and says so in one quiet line.
    hide(message) {
      if (this.kit) {
        this.kit.empty(this, message || 'No cases need a voice right now.');
      } else {
        this.replaceChildren();
      }
    }

    // There is something to show: the element is drawn again.
    show() {
      this.hidden = false;
    }
  });
})();
