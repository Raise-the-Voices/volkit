// Helpers for this app's web components. The generator copied this file in; it is not
// shared with any other app. The web components file loads it from the same directory
// and finds it at window.embedKits[<this file's URL>], so two apps' kits on one
// dashboard never replace each other.
//
// Every call takes the card element (`host`) and reads its data-up.
//
// The kit is made with a slug and a prefix: the prefix names the classes the
// placeholder is built with, so a published component styles only its own.

(function () {
  'use strict';

  var HERE = document.currentScript.src;

  // The shapes the cards of this app can be holding while they wait.
  //
  // Every card of this app asks for its own kit, and every kit is made here,
  // so the shapes are kept once, outside the kit, and every kit reads the same
  // ones. A shape named by one card is known to every other.
  var shapes = {};

  // The shapes this app's cards hold while they wait.
  //
  // A card's body arrives from a backend, and while it is on its way the card
  // holds the shape of the rows that are coming. The shape is the shape of
  // those rows: a task holds a title and a line of facts, a team holds a
  // badge, a name and a role, and a case holds a name, a line and a count of
  // days. So the card looks the same before and after the answer lands.
  //
  // Each row says what kind of row it stands in for, and the stylesheet gives
  // each kind its height: a task's row is taller than a case's, and the page
  // does not move when the answer lands.
  //
  // The dashboard file names the shape a card holds, so a card can be added,
  // removed or moved without this list changing.
  var SHAPES = {
    // A task: what it is, and the facts under it.
    tasks: [
      { kind: 'task', lines: [{ size: 'title', bars: ['52%'] }, { bars: ['22%', '14%'] }] },
      { kind: 'task', lines: [{ size: 'title', bars: ['44%'] }, { bars: ['18%', '16%'] }] },
    ],
    // A case: its name, the line under it, and the days on the right.
    cases: [
      { kind: 'row', lines: [{ bars: ['46%'] }, { bars: ['30%'] }] },
      { kind: 'row', lines: [{ bars: ['38%'] }, { bars: ['26%'] }] },
    ],
    // A certificate: its name, the note under it, and the meter.
    certificates: [
      { kind: 'cert', lines: [{ size: 'title', bars: ['40%'] }, { size: 'body', bars: ['24%'] }] },
    ],
    // A member of the team: the badge, the name, and the role.
    team: [
      { kind: 'row', lines: [{ bars: ['8%', '40%', '18%'] }] },
      { kind: 'row', lines: [{ bars: ['8%', '34%', '14%'] }] },
    ],
    // A post to share: who it is from, when, and the post itself.
    posts: [
      { kind: 'post', lines: [{ size: 'title', bars: ['6%', '26%', '12%'] }, { bars: ['54%'] }] },
    ],
    // An ask: the company, the facts, and the quote.
    asks: [
      { kind: 'ask', lines: [{ size: 'title', bars: ['38%'] }, { size: 'body', bars: ['18%', '12%'] }] },
    ],
    // An entry in the feed: the date on the left, what was done, the kind.
    activity: [
      { kind: 'entry', lines: [{ bars: ['12%', '46%', '16%'] }] },
      { kind: 'entry', lines: [{ bars: ['12%', '38%', '14%'] }] },
    ],
  };

  // The shapes are known before any card asks for one.
  Object.keys(SHAPES).forEach(function (name) {
    if (shapes[name]) return;
    shapes[name] = SHAPES[name];
  });

  // What a press of a person who is signed out is answered with, on every card.
  var SIGNED_OUT = 'You are signed out. Sign in in another tab, then try again.';

  function embedKit(slug, prefix) {
    prefix = prefix || 'vk';

    function up(host) {
      var base = (host.dataset.up || '').replace(/\/+$/, '');
      if (!base) throw new Error(host.tagName.toLowerCase() + ' has no data-up');
      return base;
    }

    // Any request to this app's API, with the viewer's own session. A write
    // carries X-Embed, so the server knows where it came from. The answer is
    // the status and what the server said; when the server refuses, the error
    // carries both, so the caller can say what went wrong.
    function request(host, method, path, body) {
      return Promise.resolve()
        .then(function () {
          var options = { method: method, credentials: 'include', headers: {} };
          if (method !== 'GET' && method !== 'HEAD') {
            options.headers['Content-Type'] = 'application/json';
            options.headers['X-Embed'] = '1';
            options.body = JSON.stringify(body === undefined ? {} : body);
          }
          return fetch(up(host) + path, options);
        })
        .then(function (response) {
          return response.text().then(function (text) {
            var data = null;
            if (text) {
              try { data = JSON.parse(text); } catch (error) { data = null; }
            }
            if (!response.ok) {
              var failure = new Error('http ' + response.status);
              failure.status = response.status;
              failure.data = data;
              // The session has ended (it lasts a few days, and a page can stay open longer).
              // Trying again never helps, so the card says this in place of its own words.
              if (response.status === 401) failure.signedOut = SIGNED_OUT;
              throw failure;
            }
            return { status: response.status, data: data };
          });
        });
    }

    // GET JSON with the viewer's own session. Rejects on anything but a 200.
    function getJSON(host, path) {
      return request(host, 'GET', path).then(function (answer) {
        if (answer.status !== 200) throw new Error('http ' + answer.status);
        return answer.data;
      });
    }

    function post(host, path, body) {
      return request(host, 'POST', path, body).then(function (answer) {
        return answer.status === 204 ? null : answer.data;
      });
    }

    // Nothing to show: the card stays on the page and says so in one quiet line.
    // The line is the message given, else the host's own `data-empty`, else a
    // plain one. A card that is not there is a card the person cannot find, and
    // it is not waiting for anything, so it is not busy.
    function empty(host, message) {
      var line = doc(host).createElement('p');
      line.className = prefix + '-empty';
      line.textContent = message || (host.dataset && host.dataset.empty) || 'Nothing here yet.';
      host.replaceChildren(line);
      host.hidden = false;
      busy(host, false);
    }

    // A placeholder for a thing that is still coming.
    //
    // It is built here, once, so every card's placeholder is the same shape and
    // the rules for it live in one place. A bar of grey in the place of a line of
    // text: the page holds its shape while the answer is on its way, so nothing
    // jumps when it lands.
    //
    // The placeholder carries no words of its own — it is hidden from a screen
    // reader, and the host says it is busy while the answer is coming.
    //
    // The class names carry a prefix, because a published component styles only
    // its own classes: the page's cards use `vk-`, the published ones `gs-`.
    //
    // The elements are made in the host's own document, so the placeholder
    // belongs to the page that holds the card.
    function doc(host) {
      return (host && host.ownerDocument) || document;
    }

    // A bar of grey: it stands in for a line of text.
    //
    // The width is a share of the line it stands for, and the height is the
    // height of that line: so the card holds the shape of the rows that are
    // coming, and the page does not move when they arrive.
    function bar(host, width, size) {
      var el = doc(host).createElement('span');
      el.className = prefix + '-bar' + (size ? ' ' + prefix + '-bar-' + size : '');
      if (width) el.style.width = width;
      el.setAttribute('aria-hidden', 'true');
      return el;
    }

    // One placeholder row: the shape of the row it stands in for.
    //
    // The row says what kind of row it stands in for, so the row is as tall as
    // the row it stands for: a task's row is taller than a case's, and the
    // page does not move when the answer lands.
    function skeletonRow(host, lines, kind) {
      var row = doc(host).createElement('div');
      row.className = prefix + '-skeleton-row' + (kind ? ' ' + prefix + '-skeleton-kind-' + kind : '');
      row.setAttribute('aria-hidden', 'true');
      (lines || []).forEach(function (line) {
        if (typeof line === 'string') {
          row.appendChild(bar(host, line));
          return;
        }
        // A line with more than one bar in it: a name and a time, say.
        var group = doc(host).createElement('div');
        group.className = prefix + '-bars';
        (line.bars || []).forEach(function (each) {
          group.appendChild(bar(host, each.bars || each, line.size));
        });
        row.appendChild(group);
      });
      return row;
    }

    // The placeholder for a whole list: `rows` rows of the shape given. Each
    // row is a list of lines, and a line is either a width or a group of
    // widths. A row may say what kind of row it stands in for, and then it is
    // as tall as one.
    function skeleton(host, rows) {
      var block = doc(host).createElement('div');
      block.className = prefix + '-skeleton';
      block.setAttribute('aria-hidden', 'true');
      (rows || []).forEach(function (row) {
        // A row is either a list of lines, or a list of lines and the kind of
        // row it stands in for.
        if (Array.isArray(row)) {
          block.appendChild(skeletonRow(host, row, ''));
          return;
        }
        block.appendChild(skeletonRow(host, row.lines, row.kind || ''));
      });
      return block;
    }

    // The shapes a card can be holding while it waits.
    //
    // A card's body arrives from a backend, and while it is on its way the
    // card holds the shape of what is coming, so the page does not jump when
    // it lands. Which shape it holds is the card's own: the dashboard file
    // names it, and the shape is here.
    //
    // A shape is a list of rows, and a row is a list of lines, and a line is
    // either a width or a group of widths. The shape of a card is the shape
    // of the rows it will hold, so the page does not change shape under the
    // person when the answer lands.

    // Name a shape. A shape that is already named is kept: the first name is
    // the one that counts, so a page that loads two copies of a card does not
    // change the shape under the person.
    function shape(name, rows) {
      if (!name) return;
      if (shapes[name]) return;
      shapes[name] = rows || [];
    }

    // The shape a card named: its own, or the one the card falls back to.
    //
    // A card that names a shape this page does not know gets the fallback, and
    // the name is said in the log: the card is not broken, and the mistake is
    // visible.
    function shapeOf(host, fallback) {
      var name = host && host.dataset ? host.dataset.skeleton : '';
      if (!name) return fallback || [];
      if (shapes[name]) return shapes[name];
      if (typeof console !== 'undefined' && console.warn) {
        console.warn('Unknown skeleton: ' + name);
      }
      return fallback || [];
    }

    // The host says it is busy while it waits, so a screen reader knows the
    // card is not empty, it is still coming.
    function busy(host, on) {
      if (on) host.setAttribute('aria-busy', 'true');
      else host.removeAttribute('aria-busy');
    }

    function changed(type, id) {
      document.dispatchEvent(new CustomEvent(slug + ':changed', { detail: { type: type, id: id } }));
    }

    return {
      getJSON: getJSON, post: post, request: request, empty: empty, changed: changed,
      bar: bar, skeletonRow: skeletonRow, skeleton: skeleton, busy: busy,
      shape: shape, shapeOf: shapeOf,
    };
  }

  (window.embedKits = window.embedKits || {})[HERE] = embedKit;
})();
