// The "What happened" section: what is new, and what the signed-in person has
// done. It is this app's own card, and it talks to this app's own backend,
// given as data-up.
//
// Two lists, in one card:
//
//   <volkit-news>       What is new: the site's posts, and what the other apps'
//                       own components say. Each of those components reads its
//                       own backend, so the browser merges the lists: backends
//                       do not call each other.
//   <volkit-my-activity> What this person has done: the tasks they took, the
//                       posts they shared, the onboarding steps they ticked.
//
// The entries are grouped by when they happened: today, this week, and earlier.
// The group a thing falls in is worked out here, from the time the server sent.
//
// The two lists draw their rows differently, the way the mock draws them:
//   the news        a dot for the kind, the words, and the time on the right
//   the person's own the date on the left, the words, and the kind of thing it
//                   was on the right, as a badge
//
// Every entry says what it is and when it was, and points at where it is. An
// entry with no link, or a link that is not https, is left out: a card never
// shows a broken row. With nothing to show, the column it is in stays, with its
// heading, and says so in one quiet line.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-activity';

  // The most entries one group holds on a card. A long group stretches the page
  // down. The whole feed's own page shows every one.
  var VISIBLE = 6;

  // The placeholder for an entry: the words of it, and the time on the right.
  // The page holds its shape while the entries are coming.
  var PLACEHOLDER = [
    [{ bars: ['62%', '12%'] }],
    [{ bars: ['54%', '12%'] }],
    [{ bars: ['70%', '12%'] }],
  ];

  // The groups, in the order a person reads them.
  var GROUP_TODAY = 'today';
  var GROUP_YESTERDAY = 'yesterday';
  var GROUP_WEEK = 'week';
  var GROUP_EARLIER = 'earlier';

  var GROUP_LABELS = {};
  GROUP_LABELS[GROUP_TODAY] = 'Today';
  GROUP_LABELS[GROUP_YESTERDAY] = 'Yesterday';
  GROUP_LABELS[GROUP_WEEK] = 'This week';
  GROUP_LABELS[GROUP_EARLIER] = 'Earlier';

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

  // A link a person may follow: https, nothing else. The server builds the
  // path; this checks it before it is used.
  function safeUrl(url) {
    return typeof url === 'string' && /^https?:\/\//i.test(url);
  }

  // How old a thing is, the way the mock shows it: "2h", "5h", "Tue", "24 Jul".
  function ago(iso) {
    var then = Date.parse(iso);
    if (isNaN(then)) return '';
    var minutes = Math.floor((Date.now() - then) / 60000);
    if (minutes < 1) return 'now';
    if (minutes < 60) return minutes + 'm';
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return hours + 'h';
    var days = Math.floor(hours / 24);
    if (days < 7) return new Date(then).toLocaleDateString(undefined, { weekday: 'short' });
    return new Date(then).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  }

  // The group an entry falls in, from the time it happened. Today is today,
  // yesterday is the day before, this week is the rest of the last seven days,
  // and earlier is everything else.
  function groupOf(iso) {
    var then = Date.parse(iso);
    if (isNaN(then)) return GROUP_EARLIER;
    var now = new Date();
    var startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    if (then >= startOfToday) return GROUP_TODAY;
    if (then >= startOfToday - 86400000) return GROUP_YESTERDAY;
    if (then >= startOfToday - 7 * 86400000) return GROUP_WEEK;
    return GROUP_EARLIER;
  }

  // The entries a person reads, newest first. An entry with no title, or no
  // time, is left out: there is nothing to say and nothing to date it by.
  function clean(entries) {
    return (entries || []).filter(function (entry) {
      return entry && entry.title && entry.occurred_at;
    }).sort(function (one, other) {
      return Date.parse(other.occurred_at) - Date.parse(one.occurred_at);
    });
  }

  // One entry, in the shape this file draws. An entry from another app's own
  // component comes in its own shape; this reads the same parts of it, so the
  // two sorts of entry can sit in one list.
  function toEntry(entry) {
    if (!entry) return null;
    var title = entry.title || '';
    if (entry.actor_name) {
      // The other apps' components say who did it and what they did; this app's
      // own entries say it in the title already.
      var parts = [entry.actor_name];
      if (entry.detail) parts.push(entry.detail);
      if (entry.person_name) parts.push('on ' + entry.person_name);
      title = parts.join(' ');
    }
    return {
      kind: entry.kind || 'post',
      title: title,
      detail: entry.detail && entry.actor_name ? '' : (entry.detail || ''),
      url: entry.url || '',
      occurred_at: entry.occurred_at,
      // Who did the thing, when the entry says: the mark beside it carries
      // their letters.
      actor_name: entry.actor_name || '',
      // The words for the badge: the kind of thing it was. The server sends
      // them for its own rows; another app sends its own.
      label: entry.label || '',
    };
  }

  // The groups the entries fall in, in the order a person reads them.
  function group(entries) {
    var buckets = {};
    Object.keys(GROUP_LABELS).forEach(function (name) { buckets[name] = []; });
    entries.forEach(function (entry) {
      buckets[groupOf(entry.occurred_at)].push(entry);
    });
    return buckets;
  }

  // A link to another site opens in a tab of its own, so the dashboard stays
  // where the person left it; a link to a page of this site stays in the tab.
  function away(a) {
    try {
      if (new URL(a.href, location.href).origin !== location.origin) {
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
      }
    } catch (e) { /* an address that cannot be read is left as it is */ }
    return a;
  }

  // The words of an entry: what it is, and the detail that goes with it.
  function words(entry) {
    var text = document.createElement('span');
    text.className = 'act-text';
    if (safeUrl(entry.url)) {
      var link = document.createElement('a');
      link.className = 'act-title';
      link.href = entry.url;
      away(link);
      link.textContent = entry.title;
      text.appendChild(link);
    } else {
      var title = document.createElement('span');
      title.className = 'act-title';
      title.textContent = entry.title;
      text.appendChild(title);
    }
    if (entry.detail) {
      var detail = document.createElement('span');
      detail.className = 'act-detail';
      // The space between the words and the detail: they read as one run of
      // text, so the detail follows the title on the same line.
      detail.textContent = ' ' + entry.detail;
      text.appendChild(detail);
    }
    return text;
  }

  // When it was, in the words a person reads.
  function when(entry) {
    var time = document.createElement('time');
    time.className = 'act-when';
    time.dateTime = entry.occurred_at;
    time.textContent = ago(entry.occurred_at);
    return time;
  }

  // One entry of the person's own list: the date on the left, what they did in
  // the middle, and the kind of thing it was on the right.
  //
  // There is no dot here: the badge says what kind of thing it was, so the
  // kind would be said twice.
  function row(entry) {
    var li = document.createElement('li');
    li.className = 'act-row';

    li.appendChild(when(entry));
    li.appendChild(words(entry));

    if (entry.label) {
      var badge = document.createElement('span');
      badge.className = 'act-badge';
      badge.textContent = entry.label;
      li.appendChild(badge);
    }

    return li;
  }

  // One entry of the news list: the mark beside it, what it is, and when it
  // was. The news has no badge of its own: it is not the person's own doing,
  // so there is no kind of thing to name.
  //
  // The mark is a round badge of the kind of thing that happened. An entry
  // that says who did it carries their letters on it; an entry that does not
  // carries the mark of the thing itself, the way the mock draws a link and a
  // tick.
  function newsRow(entry) {
    var li = document.createElement('li');
    li.className = 'act-row-news';

    var mark = document.createElement('span');
    mark.className = 'act-mark act-mark-' + (entry.kind || 'post');
    mark.setAttribute('aria-hidden', 'true');
    mark.textContent = markOf(entry);
    li.appendChild(mark);

    li.appendChild(words(entry));
    li.appendChild(when(entry));

    return li;
  }

  // The letters on the mark: the person who did the thing, when the entry
  // says who it was. An entry with nobody named carries the mark of the kind
  // of thing it was.
  var MARKS = {
    post: '↗',
    case_opened: '✚',
    report_added: '✚',
    case_updated: '↻',
    testimonial_published: '✎',
    claimed: '✓',
    shared: '✓',
    onboarding: '✓',
  };

  function markOf(entry) {
    var who = entry.actor_name || '';
    if (!who) return MARKS[entry.kind] || '';
    return who.split(/\s+/).filter(Boolean).slice(0, 2)
      .map(function (part) { return part.charAt(0); }).join('').toUpperCase();
  }

  // The list of entries, in its groups. The two lists draw their rows
  // differently: the news keeps the mock's dot and its time on the right, the
  // person's own list puts the date on the left and the badge on the right.
  // The rest of a group, and the button that opens and closes it. Which groups
  // are open is kept on the host, so a list that is drawn again stays as it was.
  function restOf(host, name, items, drawRow) {
    var rest = document.createElement('div');
    rest.className = 'vk-list-rest' + (host.open[name] ? ' vk-list-open' : '');
    var list = document.createElement('ul');
    list.className = 'act-list vk-list-rows';
    items.forEach(function (entry) { list.appendChild(drawRow(entry)); });
    rest.appendChild(list);
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'act-more';
    function say() {
      button.textContent = host.open[name] ? 'Show fewer' : 'Read more (' + items.length + ' more)';
      button.setAttribute('aria-expanded', host.open[name] ? 'true' : 'false');
    }
    button.addEventListener('click', function () {
      host.open[name] = !host.open[name];
      rest.className = 'vk-list-rest' + (host.open[name] ? ' vk-list-open' : '');
      say();
    });
    say();
    return [rest, button];
  }

  function paint(host, entries, drawRow, most) {
    host.open = host.open || {};
    var buckets = group(entries);
    var parts = [];
    Object.keys(GROUP_LABELS).forEach(function (name) {
      var items = buckets[name];
      if (!items.length) return;
      var block = document.createElement('div');
      block.className = 'act-group';
      // Under the card's own title, which is the third level of the page.
      var heading = document.createElement('h4');
      heading.className = 'act-group-heading';
      heading.textContent = GROUP_LABELS[name];
      block.appendChild(heading);
      var list = document.createElement('ul');
      list.className = 'act-list';
      items.slice(0, most).forEach(function (entry) { list.appendChild(drawRow(entry)); });
      block.appendChild(list);
      if (items.length > most) {
        restOf(host, name, items.slice(most), drawRow).forEach(function (el) { block.appendChild(el); });
      }
      parts.push(block);
    });
    host.replaceChildren.apply(host, parts);
  }

  // Nothing to show: the column this element is in stays, with its heading, and
  // says so in one quiet line.
  function emptyColumn(host) {
    if (host.kit) host.kit.empty(host, host.problem);
    else host.replaceChildren();
  }

  // The column this element is in comes back: something came after all.
  function showColumn(host) {
    var column = host.closest('.activity-card');
    if (column) column.hidden = false;
    host.hidden = false;
  }

  // The other apps' own components say what they found on an event on the page.
  // The page's list draws it. The entries are kept here from the moment the
  // event comes, because the other app's component may load before this one
  // is on the page: what it said is not lost.
  var MERGED = {};
  var LISTENERS = {};

  function mergedFrom(name) {
    if (!MERGED[name]) {
      MERGED[name] = [];
      LISTENERS[name] = [];
      document.addEventListener(name, function (event) {
        var entries = (event.detail && event.detail.entries) || [];
        MERGED[name] = MERGED[name].concat(entries.map(toEntry).filter(Boolean));
        LISTENERS[name].forEach(function (listener) { listener(); });
      });
    }
    return MERGED[name];
  }

  // One of the two lists: read it, show it, or say the column is empty.
  //
  // The news list is more than this app's own posts: the other apps' own
  // components read their own backends and say what they found, on an event
  // on the page. The browser puts the lists together — no app's backend calls
  // another's.
  function defineFeed(tag, path, mergeFrom, drawRow) {
    if (customElements.get(tag)) return;
    if (mergeFrom) mergedFrom(mergeFrom);
    customElements.define(tag, class extends HTMLElement {
      connectedCallback() {
        var host = this;
        if (this.started) return;
        this.started = true;
        this.own = [];
        this.whole = !!this.closest('.activity-all');
        this.others = mergeFrom ? mergedFrom(mergeFrom).slice() : [];
        if (mergeFrom) {
          LISTENERS[mergeFrom].push(function () {
            host.others = mergedFrom(mergeFrom).slice();
            host.paint();
          });
        }
        loadKit().then(function (kit) {
          host.kit = kit;
          // While the answer is on its way, the column holds the shape of the
          // entries that are coming: the page does not jump when they arrive.
          host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
          kit.busy(host, true);
          showColumn(host);
          // The whole feed asks for all the server will give.
          return kit.getJSON(host, host.whole ? path + '?limit=100' : path).then(function (data) {
            host.own = clean(data && data.entries).map(toEntry).filter(Boolean);
            host.paint();
          });
        }).catch(function (error) {
          // 404 is a source that is not set up; anything else could not be read.
          host.problem = error && error.message === 'http 404'
            ? 'This source is not set up yet.'
            : 'This can\u2019t be loaded right now.';
          host.paint();
        });
      }
      // The list: this app's own entries and the other apps', newest first.
      paint() {
        var entries = clean(this.own.concat(this.others));
        if (!entries.length) {
          if (this.kit) this.kit.busy(this, false);
          emptyColumn(this);
          return;
        }
        paint(this, entries, drawRow, this.whole ? entries.length : VISIBLE);
        // Other apps' entries are here but this app's own could not be read.
        if (this.problem) {
          var note = document.createElement('p');
          note.className = 'act-problem';
          note.textContent = this.problem;
          this.appendChild(note);
        }
        if (this.kit) this.kit.busy(this, false);
        showColumn(this);
      }
    });
  }

  defineFeed('volkit-news', '/api/news/', 'rtv:activity', newsRow);
  defineFeed('volkit-my-activity', '/api/activity/mine/', null, row);
})();
