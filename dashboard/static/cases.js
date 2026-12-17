// The "Cases that need a voice" section: the cases that are waiting for a
// report, and what a volunteer can do about each one.
//
// The rows come from this app's own backend, given as data-up. The cases app
// keeps the records and masks what it sends; this file shows what it is given
// and decides nothing about what may be seen.
//
// The two things a volunteer has to learn before they can do the work — reading
// up on a case, and raising it as a question — are taught on the volunteer
// guide. The guide's address is asked of this app's own backend, so this file
// names no host of its own.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-cases';

  // How many cases a page holds. The cases app sends every open case, and a
  // long list stretches the page down; the list is read a page at a time.
  var PAGE = 10;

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

  // A case that has not been reported on for this long is stale, and one that
  // has not been reported on for longer than this is urgent. These are the
  // cases app's own steps, from its attention endpoint, so the card and the
  // app that holds the case say the same thing about it.
  var STALE_DAYS = 30;
  var URGENT_DAYS = 90;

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

  // The status and where the case is, in one line: "<status> · <location>". A
  // case that withholds its location shows its status alone: there is no place
  // to name, and no separator with nothing on one side of it.
  function whyText(one) {
    var status = one.status_label || one.status || '';
    var place = '';
    var location = one.location;
    if (location && typeof location === 'object') {
      place = location.display || location.country || '';
    }
    if (status && place) return status + ' \u00b7 ' + place;
    return status || place;
  }

  // How long ago the case was last reported on, the way a person reads it.
  function since(days) {
    if (days === 0) return 'Reported today';
    if (days === 1) return '1 day since last report';
    return days + ' days since last report';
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
        // The cases app is down, or the answer was not read. The card hides:
        // it is not shown broken.
        host.hide();
      });
    }

    // What the server said: the cases there are, in the order it gave them.
    take(data) {
      this.cases = (data && Array.isArray(data.cases)) ? data.cases : [];
    }

    // The cases, one page of them under the other. Only the rows of the page
    // the person is on are on the page; the pager over them turns the page.
    // With no case to show, the card leaves the page, and with a page or less
    // there is no pager: the card shows nothing it does not need.
    //
    // The pager is over the list, not under it. The rows of a page are not all
    // as high (a long name, a place that takes three lines), so the list is a
    // different height on every page. Under the list, the pager would move on
    // every turn, and the pointer that pressed Next would no longer be over it.
    // Over the list, the pager stays where it is: the card's top does not move
    // when the card's height changes.
    paint() {
      var list = document.createElement('ul');
      list.className = 'cases-list';
      list.id = this.listId;
      this.list = list;
      // The list stands in a box of its own, and the box keeps the height (see
      // settle): the rows stay together at the top of it, and the rail beside
      // them is as long as the rows are, whatever the box holds under them.
      var body = document.createElement('div');
      body.className = 'cases-body';
      body.appendChild(list);
      this.body = body;
      var parts = [];
      this.pager = null;
      if (this.cases.length > PAGE) {
        this.pager = this.makePager();
        parts.push(this.pager.root);
      }
      parts.push(body);
      this.fill();
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.show();
      // The list is on the page now, so its rows can be measured.
      this.settle();
      if (!this.watching) {
        this.watching = true;
        this.watchWidth();
      }
    }

    // The last page there is, counted from 0.
    lastPage() {
      return Math.max(0, Math.ceil(this.cases.length / PAGE) - 1);
    }

    // The rows of the current page, in the list. The pager is not touched.
    showRows() {
      var host = this;
      var first = this.page * PAGE;
      var shown = this.cases.slice(first, first + PAGE);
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
      var total = this.cases.length;
      // The range, with an en dash: "11\u201320 of 165".
      this.pager.range.textContent = (first + 1) + '\u2013' + (first + shown.length) + ' of ' + total;
      this.pager.prev.disabled = this.page === 0;
      this.pager.next.disabled = this.page === this.lastPage();
    }

    // The list's box is as high as its tallest page, from the first paint on. A page
    // of short rows would otherwise make the card shorter, and the next page
    // taller again. The grid measures the card each time its height changes and
    // sorts the card's place in the page again: a card that changes height on a
    // turn was seen pushed down the page, and a press that landed while the grid
    // moved the card was lost. With the height held, a turn changes what is in
    // the card and not how big the card is, so the grid has nothing to lay out
    // again. Every page is measured once, here, before the person can press
    // anything; the width is what changes the rows, so a card of another width is
    // measured again.
    settle() {
      var list = this.list;
      if (!list || !this.pager || typeof list.getBoundingClientRect !== 'function') return;
      var keep = this.page;
      var tallest = 0;
      this.body.style.minHeight = '';
      for (var page = 0; page <= this.lastPage(); page += 1) {
        this.page = page;
        this.showRows();
        tallest = Math.max(tallest, list.getBoundingClientRect().height);
      }
      this.page = keep;
      this.showRows();
      this.body.style.minHeight = tallest + 'px';
      this.heldWidth = this.getBoundingClientRect().width;
    }

    // The card's width changed: the rows are laid out again, so the held height
    // is measured again. A change of height alone is not a reason: the list's own
    // height is what is held.
    watchWidth() {
      var host = this;
      if (typeof ResizeObserver !== 'function') return;
      new ResizeObserver(function () {
        if (host.getBoundingClientRect().width !== host.heldWidth) host.settle();
      }).observe(this);
    }

    // The row over the list: Previous, the range, Next. The range is read out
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
    // goes to the other one, so it is never lost. The page does not scroll: the
    // pager is where the pointer is, and the new page starts right under it.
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
      name.textContent = one.display_name || 'Unnamed case';
      if (isWebLink(one.href)) name.href = one.href;
      li.appendChild(name);

      var why = document.createElement('span');
      why.className = 'cases-why';
      why.textContent = whyText(one);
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
      var days = one.days_since_last_report;
      if (typeof days !== 'number' || !isFinite(days)) return 'cases-dot-none';
      if (days >= URGENT_DAYS) return 'cases-dot-urgent';
      if (days >= STALE_DAYS) return 'cases-dot-warn';
      return 'cases-dot-none';
    }

    // How long ago the case was last reported on, in the colour that says how
    // much it needs attention.
    stale(one) {
      var span = document.createElement('span');
      span.className = 'cases-stale';
      var days = one.days_since_last_report;
      if (typeof days !== 'number' || !isFinite(days)) {
        span.classList.add('cases-stale-none');
        span.textContent = 'No report yet';
        return span;
      }
      if (days >= URGENT_DAYS) span.classList.add('cases-stale-urgent');
      else if (days >= STALE_DAYS) span.classList.add('cases-stale-warn');
      // The clock is drawn, not a character: the reader's own fonts may not
      // have the mark.
      var clock = document.createElement('span');
      clock.className = 'cases-clock';
      clock.setAttribute('aria-hidden', 'true');
      span.appendChild(clock);
      var text = document.createElement('span');
      text.textContent = since(days);
      span.appendChild(text);
      return span;
    }

    // The one thing a volunteer can do with a case from here: look for what
    // has been reported about it. The case's own page is where the case is
    // kept, and a question is a thing a volunteer writes, not a link.
    actions(one) {
      var row = document.createElement('span');
      row.className = 'cases-actions';

      var news = this.guideLink('Search for news', GUIDE.news);
      if (news) row.appendChild(news);

      return row;
    }

    // A page of the volunteer guide: the place where the thing is taught.
    guideLink(text, path) {
      if (!this.guide) return null;
      var link = document.createElement('a');
      link.className = 'cases-act';
      link.href = this.guide + path;
      link.textContent = text;
      return link;
    }

    // Nothing to show: the element and the card it is in leave the page.
    hide() {
      if (this.kit) {
        this.kit.busy(this, false);
        this.kit.hide(this);
      } else {
        this.replaceChildren();
        this.hidden = true;
      }
      var card = this.closest('.card');
      if (card) card.hidden = true;
    }

    // There is something to show: the card comes back to the page.
    show() {
      this.hidden = false;
      var card = this.closest('.card');
      if (card) card.hidden = false;
    }
  });
})();
