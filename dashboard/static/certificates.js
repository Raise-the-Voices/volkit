// The "Your certificates" section: what the signed-in person has earned, and how
// far they are on the way to what is next.
//
// The rows come from this app's own backend, given as data-up. This app keeps
// the person's own record of what they did — the onboarding steps they ticked
// and the tasks they took on — and decides what that means. Nothing is copied
// from another system.
//
// A certificate can have levels (Silver, Gold, Platinum) reached by the person's
// points. The server sends the level they are at (`level`, `level_label`), the next
// one (`next_level`), the points they have and the points the next level takes
// (`progress`, `target`), and, for each of the three levels, where it stands (`levels`:
// locked, ready, requested or issued). Each level is asked for on its own, so a row with
// `levels` has a line for each level that is not locked: a button, "Asked for", or a link.
// The card writes the level's name every time: a colour is never the only way to tell
// them apart. A row without `levels` (an older server) is drawn as it always was.
//
// A certificate that takes tasks moves through four states, and the server says
// which: in_progress, ready (the person finished what it takes, and a button
// asks for it), requested, and issued (the staff pasted a link, and the row
// links to it). The server decides whether an ask is allowed; the card only
// asks. Issued is a recorded fact the server reads, not one worked out here.
//
// Vanilla JS, no framework, no build step, no shadow DOM: the host page
// styles it by tag name and by class name.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-certificates';

  // The placeholder for a certificate: a mark, a name, and a line under it.
  // The page holds its shape while the answer is on its way.
  var PLACEHOLDER = [
    [{ bars: ['42%', '24%'] }],
    [{ bars: ['38%'] }],
  ];

  // The months a person reads: January, February, and the rest of them.
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
                'August', 'September', 'October', 'November', 'December'];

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

  // When a certificate was earned, the way a person reads it: "Finished March
  // 2026". A date that cannot be read is no date: the line is left out.
  function earnedOn(iso) {
    if (typeof iso !== 'string' || !iso) return '';
    var when = new Date(iso);
    if (isNaN(when.getTime())) return '';
    return MONTHS[when.getMonth()] + ' ' + when.getFullYear();
  }

  // A link the card may follow: http or https, nothing else.
  function webLink(url) {
    return typeof url === 'string' && /^https?:\/\/\S+$/i.test(url) ? url : '';
  }

  // The server's words for a level: a short name, or nothing.
  function levelName(value) {
    return typeof value === 'string' && value ? value : '';
  }

  // The level slug as a class: only the three names, never what the server sent.
  // The names of the levels, as the server writes them (dashboard/models.py LEVEL_LABELS):
  // a test holds the two together. The server sends the slug of the next level only.
  var LEVEL_NAMES = { silver: 'Silver', gold: 'Gold', platinum: 'Platinum' };
  var LEVEL_CLASSES = { silver: 'cert-level-silver', gold: 'cert-level-gold', platinum: 'cert-level-platinum' };

  // The levels issued before, as the server sent them: those with a name.
  function earlier(one) {
    return Array.isArray(one.history) ? one.history.filter(function (h) {
      return h && levelName(h.level_label);
    }) : [];
  }

  // The levels of a row that has them: the entries with a name and a slug the card knows.
  function levelsOf(one) {
    return Array.isArray(one.levels) ? one.levels.filter(function (e) {
      return e && LEVEL_NAMES[e.level] && levelName(e.level_label);
    }) : null;
  }

  // A row with what the server said of it just now. Two levels can be asked for close
  // together, and an answer may have been read before the other was written: a level
  // that is asked for or issued does not go back to ready.
  function merged(now, said) {
    var fresh = Object.assign({}, now, said);
    if (!Array.isArray(now.levels) || !Array.isArray(said.levels)) return fresh;
    fresh.levels = said.levels.map(function (level) {
      var had = now.levels.filter(function (one) { return one && level && one.level === level.level; })[0];
      return had && level.state === 'ready' && had.state !== 'ready' && had.state !== 'locked' ? had : level;
    });
    return fresh;
  }

  // What this app's own cards say on the page when a finished task changes the points.
  var POINTS_CHANGED = ['volkit-next:changed', 'volkit-task:changed', 'volkit-events:changed'];

  customElements.define('volkit-certificates', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once: the list is already there
      // the second time.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.rows = [];
      this.asking = {};   // the asks on their way, by certificate and level
      this.refused = {};  // why the last ask was not taken, the same way
      this.turn = 0;      // moves on with every read and every ask that was taken
      // The line that says what an ask did: it stays on the page while the rows change.
      this.status = document.createElement('div');
      this.status.className = 'cert-note';
      this.status.setAttribute('role', 'status');
      POINTS_CHANGED.forEach(function (name) {
        document.addEventListener(name, function (event) {
          if (host.isConnected && event.detail && event.detail.type === 'points') host.reread();
        });
      });
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the
        // certificates that are coming: the page does not jump when they land.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        host.show();
        return kit.getJSON(host, '/api/me/certificates/');
      }).then(function (data) {
        host.take(data);
        if (!host.rows.length) {
          host.hide();
          return;
        }
        host.paint();
      }).catch(function () {
        // The answer was not read. The card says so: it is not shown broken, and
        // not as if the person had started nothing.
        host.hide('Your certificates could not be loaded.');
      });
    }

    // The points changed in another card: how far each certificate is, and which can be
    // asked for, is read again. Only the newest read counts, and none from before an ask
    // was taken; one that fails leaves the rows as they are.
    reread() {
      if (!this.kit) return;
      var host = this;
      var turn = this.turn += 1;
      this.reading = true;
      this.kit.getJSON(this, '/api/me/certificates/').then(function (data) {
        if (turn !== host.turn) return;
        host.reading = false;
        host.take(data);
        if (!host.rows.length) return host.hide();
        var held = host.held();
        host.paint();
        host.giveBack(held);
      }).catch(function () {
        if (turn === host.turn) host.reading = false;
      });
    }

    // The control of a row that has the keyboard now, and the same one once it is drawn again.
    held() {
      var active = document.activeElement;
      if (!active || !this.contains(active)) return null;
      var row = active.closest('[data-cert]');
      return row && { id: row.getAttribute('data-cert'), text: active.textContent };
    }

    giveBack(held) {
      var row = held && this.rowOf(held.id);
      if (!row) return;
      var controls = Array.prototype.slice.call(row.querySelectorAll('button, a'));
      var same = controls.filter(function (one) { return one.textContent === held.text; })[0];
      if (same) same.focus({ preventScroll: true });
    }

    rowOf(id) {
      return Array.prototype.filter.call(this.querySelectorAll('.cert-item'), function (li) {
        return li.getAttribute('data-cert') === id;
      })[0] || null;
    }

    // One row drawn again, as it stands now.
    redraw(id) {
      var li = this.rowOf(id);
      var one = this.rows.filter(function (row) { return row.id === id; })[0];
      if (li && one) li.replaceWith(this.item(one));
    }

    // What the server said: the certificates there are, in the order it gave
    // them.
    take(data) {
      var rows = (data && Array.isArray(data.certificates)) ? data.certificates : [];
      this.rows = rows.filter(function (row) {
        return row && typeof row.name === 'string' && row.name;
      });
      // Whether issuing here also publishes a public claim on LinkedTrust. The server
      // says so; only then does the card tell the person, before they ask.
      this.linkedtrust = Boolean(data) && data.linkedtrust === true;
    }

    // The certificates, one under the other. With none to show, the card leaves
    // the page.
    paint() {
      var host = this;
      var list = document.createElement('ul');
      list.className = 'cert-list';
      this.rows.forEach(function (one) { list.appendChild(host.item(one)); });
      this.replaceChildren(list, this.status);
      if (this.kit) this.kit.busy(this, false);
      this.show();
    }

    // One certificate: the mark beside it, its name, what it means, when it was
    // earned, and — while it is not earned — how far along it is.
    item(one) {
      var li = document.createElement('li');
      li.className = 'cert-item';
      li.setAttribute('data-cert', one.id || '');

      var levels = levelsOf(one);
      var earned = one.state === 'earned' || one.state === 'issued' || earlier(one).length > 0
        || (levels !== null && levels.some(function (e) { return e.state === 'issued'; }));

      var seal = document.createElement('span');
      seal.className = 'cert-seal';
      if (!earned) seal.classList.add('cert-seal-pending');
      seal.setAttribute('aria-hidden', 'true');
      li.appendChild(seal);

      var body = document.createElement('div');
      body.className = 'cert-body';

      var name = document.createElement('span');
      name.className = 'cert-name';
      name.textContent = one.name;
      var head = name;
      // The badge is the highest level the team has issued, and nothing before: a level that
      // is only reached, or only asked for, is not one the person holds yet.
      var held = levels !== null ? levels.filter(function (e) { return e.state === 'issued'; }).pop()
        : (levelName(one.level_label) ? { level: one.level, level_label: one.level_label } : null);
      if (held) {
        // The level they hold, written out, beside the name.
        head = document.createElement('span');
        head.className = 'cert-head';
        var badge = document.createElement('span');
        badge.className = 'cert-level ' + (LEVEL_CLASSES[held.level] || '');
        badge.textContent = held.level_label;
        head.appendChild(name);
        head.appendChild(badge);
      }
      body.appendChild(head);

      var note = document.createElement('span');
      note.className = 'cert-note';
      note.textContent = one.note || '';
      body.appendChild(note);

      var when = levels ? '' : (one.state === 'issued' ? earnedOn(one.issued_at) : earnedOn(one.earned_at));
      if (when) {
        var line = document.createElement('span');
        line.className = 'cert-when';
        line.textContent = (one.state === 'issued' ? 'Issued ' : 'Finished ') + when;
        body.appendChild(line);
      }

      var levelled = 'level' in one;
      if (levelled ? Boolean(LEVEL_NAMES[one.next_level]) : (!earned && one.state !== 'requested')) {
        body.appendChild(this.meter(one));
      }
      if (levels) {
        var lines = this.levelLines(one, levels);
        if (lines) body.appendChild(lines);
      } else {
        var action = this.action(one);
        if (action) body.appendChild(action);
        var past = earlier(one);
        if (past.length) body.appendChild(this.history(past));
      }

      li.appendChild(body);
      return li;
    }

    // What a person can do about a certificate, by where it stands: ask for it
    // when they have finished what it takes, wait when they have asked, open it
    // when it is issued. Nothing otherwise.
    action(one) {
      if (one.state === 'requested') {
        var waiting = document.createElement('span');
        waiting.className = 'cert-status';
        waiting.textContent = 'Requested';
        return waiting;
      }
      if (one.state === 'issued') {
        var href = webLink(one.link);
        if (!href) return null;
        var open = document.createElement('a');
        open.className = 'cert-link';
        open.setAttribute('href', href);
        open.setAttribute('target', '_blank');
        open.setAttribute('rel', 'noopener noreferrer');
        open.textContent = 'View certificate';
        return open;
      }
      if (one.state !== 'ready') return null;
      return this.requestControl(one, '', levelName(one.level_label), one.rejected);
    }

    // The button that asks for a certificate, with the line that says what is published
    // and the place a refusal is written. `level` is the slug of the level it asks for, or
    // '' for a certificate with no levels of its own (then the server picks).
    requestControl(one, level, label, rejected) {
      var host = this;
      var wrap = document.createElement('div');
      wrap.className = 'cert-action';
      if (rejected) {
        var turned = document.createElement('span');
        turned.className = 'cert-status cert-rejected';
        turned.textContent = 'Not approved' + (rejected.reason ? ': ' + rejected.reason : '.');
        wrap.appendChild(turned);
      }
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'btn cert-request';
      button.textContent = label ? 'Request ' + label + ' certificate' : 'Request certificate';
      var problem = document.createElement('span');
      problem.className = 'cert-problem';
      problem.setAttribute('role', 'alert');
      problem.hidden = true;
      // The pressed button stays on the page until the server has answered:
      // a button that leaves the page mid-press can lose the press.
      var key = one.id + ' ' + level;
      button.disabled = !!this.asking[key];
      if (this.refused[key]) {
        problem.textContent = this.refused[key];
        problem.hidden = false;
      }
      button.addEventListener('click', function () {
        if (button.disabled) return;
        // Its place on the page may be drawn again before the answer comes, so what
        // stands is kept on the card and the row is looked up then.
        var held = document.activeElement === button;
        host.asking[key] = true;
        delete host.refused[key];
        button.disabled = true;
        problem.hidden = true;
        host.status.textContent = '';
        var path = '/api/me/certificates/' + encodeURIComponent(one.id) + '/request/';
        (level ? host.kit.post(host, path, { level: level }) : host.kit.post(host, path))
          .then(function (row) {
            delete host.asking[key];
            host.turn += 1;
            host.rows = host.rows.map(function (r) {
              return r.id === one.id ? merged(r, row || { state: 'requested' }) : r;
            });
            host.redraw(one.id);
            host.status.textContent = 'You asked for the ' + (label ? label + ' certificate' : 'certificate')
              + '. The team will issue it.';
            if (held) host.landOn(one.id, level);
            // The read that was on its way may be from before the ask.
            if (host.reading) host.reread();
          })
          .catch(function (error) {
            delete host.asking[key];
            button.disabled = false;
            problem.textContent = error && error.status === 409 && error.data && error.data.detail
              ? error.data.detail
              : (error && error.signedOut) || 'The request was not sent. Try again.';
            problem.hidden = false;
            host.refused[key] = problem.textContent;
            // Drawn again meanwhile: the row on the page says it.
            if (!button.isConnected) host.redraw(one.id);
            if (held) host.landOn(one.id, level);
          });
      });
      wrap.appendChild(button);
      if (host.linkedtrust) {
        // Pressing the button is the person's consent, so the line says what it covers.
        var consent = document.createElement('span');
        consent.className = 'cert-consent';
        // The words are the server's (dashboard/linkedtrust.py `note`); tests/test_linkedtrust_consent.py
        // holds this sentence to them.
        consent.textContent = 'When issued, this will be verified publicly on LinkedTrust: your LinkedTrust ID, '
          + (label ? 'the level' : 'the certificate\'s name') + ' and the date. No name, no email.';
        wrap.appendChild(consent);
      }
      wrap.appendChild(problem);
      return wrap;
    }

    // The button that was pressed is gone, or was disabled: the keyboard goes to what is
    // in its place, unless the person has moved on.
    landOn(id, level) {
      var active = document.activeElement;
      if (active && active !== document.body) return;
      var row = this.rowOf(id);
      if (row && level) row = row.querySelector('[data-level="' + level + '"]') || row;
      var place = row && (row.querySelector('.cert-request') || row.querySelector('.cert-status'));
      if (!place) return;
      if (place.tagName !== 'BUTTON') place.tabIndex = -1;
      place.focus({ preventScroll: true });
    }

    // One line for each level that is not locked, in the order the server gave them:
    // a button to ask for a level that is ready, "Asked for" while the team has it, and
    // a link to the certificate once it is issued. A locked level has no line: the meter
    // already says how far the next one is. The one locked level that has a line is one
    // the person asked for whose points went back down (`asked`): the ask is kept, and
    // the line says what it waits for. With no line to show, nothing.
    levelLines(one, levels) {
      var host = this;
      var list = document.createElement('ul');
      list.className = 'cert-levels';
      levels.forEach(function (entry) {
        var held = entry.state === 'locked' && entry.asked === true;
        if (entry.state !== 'ready' && entry.state !== 'requested' && entry.state !== 'issued' && !held) return;
        var item = document.createElement('li');
        item.className = 'cert-levels-item';
        item.setAttribute('data-level', entry.level);
        if (held) {
          var kept = document.createElement('span');
          kept.className = 'cert-levels-label';
          kept.textContent = entry.level_label + ': ';
          var why = document.createElement('span');
          why.className = 'cert-status';
          var need = Number(entry.points);
          why.textContent = 'Asked for. It needs ' + need + (need === 1 ? ' point' : ' points')
            + ' again before the team can issue it.';
          item.appendChild(kept);
          item.appendChild(why);
        } else if (entry.state === 'ready') {
          item.appendChild(host.requestControl(one, entry.level, entry.level_label, entry.rejected));
        } else if (entry.state === 'requested') {
          var waiting = document.createElement('span');
          waiting.className = 'cert-status';
          waiting.textContent = 'Asked for. The team will issue it.';
          var named = document.createElement('span');
          named.className = 'cert-levels-label';
          named.textContent = entry.level_label + ': ';
          item.appendChild(named);
          item.appendChild(waiting);
        } else {
          var href = webLink(entry.link);
          var label = entry.level_label + ' certificate';
          if (href) {
            var a = document.createElement('a');
            a.className = 'cert-link';
            a.setAttribute('href', href);
            a.setAttribute('target', '_blank');
            a.setAttribute('rel', 'noopener noreferrer');
            a.textContent = label;
            item.appendChild(a);
          } else {
            var plain = document.createElement('span');
            plain.className = 'cert-history-label';
            plain.textContent = label;
            item.appendChild(plain);
          }
          var when = earnedOn(entry.issued_at);
          if (when) {
            var date = document.createElement('span');
            date.className = 'cert-when';
            date.textContent = ' Issued ' + when;
            item.appendChild(date);
          }
        }
        list.appendChild(item);
      });
      return list.children.length ? list : null;
    }

    // How far along the certificate is: a bar and the count behind it. A
    // certificate with no steps of its own has no meter.
    meter(one) {
      var wrap = document.createElement('div');
      wrap.className = 'cert-progress-wrap';

      var track = document.createElement('div');
      track.className = 'cert-meter';
      var fill = document.createElement('div');
      fill.className = 'cert-meter-fill';
      var target = typeof one.target === 'number' && one.target > 0 ? one.target : 0;
      var done = typeof one.progress === 'number' && one.progress > 0 ? one.progress : 0;
      var share = target > 0 ? Math.min(100, Math.round((done / target) * 100)) : 0;
      fill.style.width = share + '%';
      track.appendChild(fill);
      wrap.appendChild(track);

      var count = document.createElement('span');
      count.className = 'cert-progress';
      if ('level' in one) {
        // A certificate with levels counts points to the next level.
        var left = Math.max(target - done, 0);
        count.textContent = left + (left === 1 ? ' point to ' : ' points to ') + LEVEL_NAMES[one.next_level];
      } else {
        count.textContent = done + ' of ' + target + ' done';
      }
      wrap.appendChild(count);

      return wrap;
    }

    // The levels that were issued before, each a link to its certificate.
    history(past) {
      var list = document.createElement('ul');
      list.className = 'cert-history';
      past.forEach(function (h) {
        var li = document.createElement('li');
        li.className = 'cert-history-item';
        var href = webLink(h.link);
        var label = h.level_label + ' certificate';
        var when = earnedOn(h.issued_at);
        if (href) {
          var a = document.createElement('a');
          a.className = 'cert-link';
          a.setAttribute('href', href);
          a.setAttribute('target', '_blank');
          a.setAttribute('rel', 'noopener noreferrer');
          a.textContent = label;
          li.appendChild(a);
        } else {
          var plain = document.createElement('span');
          plain.className = 'cert-history-label';
          plain.textContent = label;
          li.appendChild(plain);
        }
        if (when) {
          var date = document.createElement('span');
          date.className = 'cert-when';
          date.textContent = ' Issued ' + when;
          li.appendChild(date);
        }
        list.appendChild(li);
      });
      return list;
    }

    // Nothing to show: the card stays, and says so in one quiet line.
    hide(message) {
      if (this.kit) {
        this.kit.empty(this, message || 'No certificates started yet.');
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
