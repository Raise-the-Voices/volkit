// The task's own page: what the volunteer can do with the task they are reading.
//
// Claim it, let it go, or mark it done. The facts on the page are the server's
// job; this is the row of buttons under them.
//
// A press changes those facts, so after one the element reads the task's page
// again and copies the text of the parts the page marks data-task-live (who
// holds it, when the reader took and finished it, what it counts toward), and
// its own data-* attributes. The sentences stay the template's: none is
// written here a second time.
//
// It talks to this app's own backend, given as data-up, and holds no hostname of
// its own. Vanilla JS, no framework, no build step, no shadow DOM.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-task';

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

  // "2027-01-14" as "14 Jan 2027". The date is read as written, so no clock
  // or time zone can move it a day.
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function dueLabel(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    if (!m || !MONTHS[Number(m[2]) - 1]) return '';
    return 'Due ' + Number(m[3]) + ' ' + MONTHS[Number(m[2]) - 1] + ' ' + m[1];
  }

  // What the page says about the task, as the element was given it: the
  // names of its own data-* attributes.
  var FACTS = ['claimed', 'held', 'completed', 'holder', 'capacity', 'taken', 'doneCount', 'full',
    'openToAll', 'due', 'overdue', 'pastDue'];

  // The task's own page, read again: the server's words as they are now. It is
  // parsed into a document of its own that is never shown and runs nothing;
  // only text and data-* attributes are taken from it. An answer that is not
  // the task's page (a refusal, the sign-in page) is a failed read.
  function readPage(host) {
    var base = (host.dataset.up || '').replace(/\/+$/, '');
    return Promise.resolve().then(function () {
      return fetch(base + '/tasks/' + host.dataset.taskId + '/', {
        credentials: 'include',
        headers: { Accept: 'text/html' },
      });
    }).then(function (response) {
      if (!response.ok) throw new Error('http ' + response.status);
      return response.text();
    }).then(function (text) {
      var fresh = new DOMParser().parseFromString(text, 'text/html');
      if (!fresh.querySelector('[data-task-live="status"]')) throw new Error('not the task page');
      return fresh;
    });
  }

  // Said when the page could not be read again after a press.
  var STALE = 'Reload the page to see it above.';

  // A quiet text button: the same look as the card's own quiet links.
  function quietButton(text, onClick) {
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'next-alt';
    button.textContent = text;
    button.addEventListener('click', onClick);
    return button;
  }

  customElements.define('volkit-task-actions', class extends HTMLElement {
    connectedCallback() {
      // A second connect leaves the buttons as they are: what the volunteer has
      // done since the page was written (claimed, let go) is in this element,
      // and the page's data-* attributes are older than that.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.id = this.dataset.taskId;
      this.read();
      this.status = document.createElement('p');
      this.status.className = 'task-status-line';
      this.status.setAttribute('role', 'status');
      this.row = document.createElement('div');
      this.row.className = 'task-actions';
      this.replaceChildren(this.row, this.status);
      this.paint();
      this.load().catch(function () { /* Fetched again at the first press, which says so if it fails. */ });
    }

    // The kit that talks to the server. A fetch that failed is forgotten, so the next press asks again.
    load() {
      var host = this;
      if (!this.loading) {
        this.loading = loadKit().then(function (kit) { host.kit = kit; }, function (error) {
          host.loading = null;
          throw error;
        });
      }
      return this.loading;
    }

    // One request. A press can come before the kit does: it waits for it.
    request(method, path, body) {
      var host = this;
      if (this.kit) return this.kit.request(this, method, path, body);
      return this.load().then(function () { return host.kit.request(host, method, path, body); });
    }

    // What the data-* attributes say about the task.
    read() {
      this.claimed = this.dataset.claimed === '1';
      this.completed = this.dataset.completed === '1';
      this.holder = this.dataset.holder || '';
      // Whether anybody holds the task. It is not the same as the name: a
      // holder with no name is still a holder.
      this.held = this.dataset.held === '1';
      // The places, when the task has more than one: the counts, never names.
      this.capacity = Number(this.dataset.capacity) || 1;
      this.taken = Number(this.dataset.taken) || 0;
      this.doneCount = Number(this.dataset.doneCount) || 0;
      this.full = this.dataset.full === '1';
      // Open to everyone, the server says: the count of places is not shown.
      this.openToAll = this.dataset.openToAll === '1';
      // The day it is due, as the server wrote it, and whether it is overdue.
      this.due = this.dataset.due || '';
      this.overdue = this.dataset.overdue === '1';
      this.pastDue = this.dataset.pastDue === '1';
    }

    // The facts the buttons are drawn from, as one string: two that are equal
    // draw the same row.
    drawn() {
      return JSON.stringify([this.gone, this.claimed, this.completed, this.holder, this.held,
        this.capacity, this.taken, this.doneCount, this.full, this.openToAll, this.due, this.overdue]);
    }

    // After a press: bring the page up to date with what the server says now.
    // Only the newest read counts, so a slow answer never undoes a later one.
    refresh() {
      var host = this;
      var turn = this.turn = (this.turn || 0) + 1;
      return readPage(this).then(function (fresh) {
        if (turn === host.turn) host.follow(fresh);
      }).catch(function () {
        // The press was answered and the buttons say so; the sentences above
        // them could not be read again, and the person is told.
        if (turn !== host.turn) return;
        host.status.textContent = (host.status.textContent + ' ' + STALE).trim();
      });
    }

    // Take the new facts from a fresh copy of the page.
    follow(fresh) {
      var page = this.closest('.task-page');
      var slots = page ? page.querySelectorAll('[data-task-live]') : [];
      slots.forEach(function (slot) {
        var from = fresh.querySelector('[data-task-live="' + slot.getAttribute('data-task-live') + '"]');
        var text = from ? from.textContent.replace(/\s+/g, ' ').trim() : '';
        if (slot.textContent !== text) slot.textContent = text;
        // A fact with nothing to say hides its whole row, label and all.
        (slot.closest('.task-fact') || slot).hidden = !text;
      });
      var before = this.drawn();
      var mine = fresh.querySelector('volkit-task-actions');
      // The page offers no actions any more (the task was archived, or its
      // event is over): the buttons go, and the page's own sentence says why.
      this.gone = !mine;
      if (mine) {
        var host = this;
        FACTS.forEach(function (name) {
          if (mine.dataset[name] === undefined) delete host.dataset[name];
          else host.dataset[name] = mine.dataset[name];
        });
        this.read();
      }
      if (this.drawn() !== before) this.paint();
    }

    // The row of buttons: what the volunteer can do with the task right now.
    paint() {
      // The pressed button is about to leave the page: the keyboard goes to the first of
      // the buttons that come, or to the line that says what happened.
      var active = document.activeElement;
      var held = !!active && this.row.contains(active);
      this.draw();
      if (!held) return;
      var next = Array.prototype.filter.call(this.row.querySelectorAll('button'), function (one) {
        return !one.disabled;
      })[0];
      if (!next) {
        next = this.status;
        next.tabIndex = -1;
      }
      next.focus({ preventScroll: true });
    }

    draw() {
      this.row.replaceChildren();
      if (this.gone) return;
      this.buttons();
      // The counts of a task of several places stand last in the row. A task
      // open to everyone has none: its count tells nobody anything.
      if (this.capacity > 1 && !this.openToAll) this.row.appendChild(this.placesNote());
      if (dueLabel(this.due)) this.row.appendChild(this.dueNote());
    }

    buttons() {
      var host = this;

      if (this.claimed) {
        if (!this.completed) {
          var done = document.createElement('button');
          done.type = 'button';
          done.className = 'btn next-done';
          done.textContent = 'I finished it';
          done.addEventListener('click', function () { host.complete(); });
          this.row.appendChild(done);
        } else {
          var finished = document.createElement('span');
          finished.className = 'next-done-note';
          finished.textContent = 'Done';
          this.row.appendChild(finished);
          // A done marked by mistake can be taken back; the task stays the holder's.
          var undo = quietButton('undo done', function () { host.undo(); });
          undo.classList.add('task-undo');
          this.row.appendChild(undo);
        }
        if (!this.completed) {
          // A task that is done stays done: only an open one can be let go.
          var release = quietButton('Let it go', function () { host.release(); });
          release.classList.add('task-release');
          this.row.appendChild(release);
        }
        return;
      }

      if (this.capacity > 1) {
        // A task of several places: a button, or "Full" when none is left.
        var take = document.createElement('button');
        take.type = 'button';
        if (this.full) {
          take.className = 'btn next-claimed next-full';
          take.textContent = 'Full';
          take.disabled = true;
        } else {
          take.className = 'btn';
          take.textContent = 'Claim this task';
          take.addEventListener('click', function () { host.claim(); });
        }
        this.row.appendChild(take);
        return;
      }

      if (this.held) {
        // Somebody else has it: there is nothing to press. A holder with no
        // name is still a holder, so the button does not come back.
        var taken = document.createElement('span');
        if (this.completed) {
          taken.className = 'next-done-note';
          taken.textContent = this.holder ? 'Done by ' + this.holder : 'Done';
        } else {
          taken.className = 'next-taken';
          taken.textContent = 'Taken by ' + (this.holder || 'another volunteer');
        }
        this.row.appendChild(taken);
        return;
      }

      var claim = document.createElement('button');
      claim.type = 'button';
      claim.className = 'btn';
      claim.textContent = 'Claim this task';
      claim.addEventListener('click', function () { host.claim(); });
      this.row.appendChild(claim);
    }

    // "Due 14 Jan 2027", and "Overdue" beside it when it applies.
    dueNote() {
      var note = document.createElement('span');
      note.className = 'task-due';
      var when = document.createElement('span');
      when.textContent = dueLabel(this.due);
      note.appendChild(when);
      if (this.overdue) {
        var late = document.createElement('span');
        late.className = 'task-overdue';
        late.textContent = 'Overdue';
        note.appendChild(late);
      }
      return note;
    }

    // "3 of 5 taken · 2 done": the counts, never names.
    placesNote() {
      var text = this.taken + ' of ' + this.capacity + ' taken';
      if (this.doneCount > 0) text += ' · ' + this.doneCount + ' done';
      var note = document.createElement('span');
      note.className = 'task-places';
      note.textContent = text;
      return note;
    }

    claim() {
      var host = this;
      this.say('Claiming the task…');
      this.request('POST', '/api/tasks/' + this.id + '/claim/', {})
        .then(function () {
          host.claimed = true;
          host.held = true;
          host.taken += 1;
          host.say('The task is yours.');
          host.paint();
          host.refresh();
        })
        .catch(function (error) {
          // Somebody else got there first: the server says who holds it.
          if (error.status === 429 && error.data) {
            host.say(error.data.detail, true);
          } else if (error.status === 409 && error.data && error.data.full && host.capacity > 1) {
            host.full = true;
            if (typeof error.data.taken === 'number') host.taken = error.data.taken;
            host.say('This task is full.', true);
          } else if (error.status === 409 && error.data && error.data.claimed_by) {
            host.held = true;
            host.holder = error.data.claimed_by.name || '';
            host.say('Taken by ' + (host.holder || 'another volunteer') + '.', true);
          } else if (error.status === 409 && error.data && error.data.detail) {
            // Nobody has it, and it cannot be taken: its event is over.
            host.say(error.data.detail, true);
          } else {
            host.say(error.signedOut || 'The task was not claimed.', true);
          }
          host.paint();
          // Somebody else's claim changed what the page says too.
          if (error.status === 409) host.refresh();
        });
    }

    release() {
      var host = this;
      this.say('Letting the task go…');
      this.request('DELETE', '/api/tasks/' + this.id + '/claim/', {})
        .then(function () {
          host.claimed = false;
          host.held = false;
          host.holder = '';
          host.taken = Math.max(0, host.taken - 1);
          host.full = false;
          host.say('The task is free again.');
          host.paint();
          host.refresh();
        })
        .catch(function (error) {
          if (error.status === 409) {
            host.say('The task is done and stays done.', true);
            host.paint();
            host.refresh();
          } else {
            host.say(error.signedOut || 'The task was not let go.', true);
          }
        });
    }

    complete() {
      var host = this;
      this.say('Marking the task as done…');
      this.request('POST', '/api/tasks/' + this.id + '/complete/', {})
        .then(function () {
          host.completed = true;
          host.overdue = false;
          host.doneCount += 1;
          host.say('The task is done.');
          host.paint();
          // The points beside the name are older than this finish: the bar reads them again.
          host.kit.changed('points', host.id);
          host.refresh();
        })
        .catch(function (error) {
          // The claim ran out, or was let go in another tab: the page is read again.
          if (error.status === 403) {
            host.say('You no longer hold this task: the time for it ran out, or it was let go.', true);
            host.refresh();
            return;
          }
          host.say(error.signedOut || 'The task was not marked as done.', true);
        });
    }

    undo() {
      var host = this;
      this.request('DELETE', '/api/tasks/' + this.id + '/complete/', {})
        .then(function () {
          host.completed = false;
          host.overdue = host.pastDue;
          host.doneCount = Math.max(0, host.doneCount - 1);
          host.say('The task is not marked as done any more.');
          host.paint();
          host.kit.changed('points', host.id);
          host.refresh();
        })
        .catch(function (error) {
          host.say(error.status === 403 ? 'You cannot undo this.'
            : error.signedOut || 'The task was not changed.', true);
        });
    }

    say(text, isError) {
      this.status.textContent = text;
      this.status.classList.toggle('task-status-line-error', !!isError);
    }
  });
})();
