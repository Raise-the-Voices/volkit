// The task's own page: what the volunteer can do with the task they are reading.
//
// Claim it, let it go, or mark it done. The facts on the page are the server's
// job; this is the row of buttons under them.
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
      // The day it is due, as the server wrote it, and whether it is overdue.
      this.due = this.dataset.due || '';
      this.overdue = this.dataset.overdue === '1';
      this.pastDue = this.dataset.pastDue === '1';
      this.status = document.createElement('p');
      this.status.className = 'task-status-line';
      this.status.setAttribute('role', 'status');
      this.row = document.createElement('div');
      this.row.className = 'task-actions';
      this.replaceChildren(this.row, this.status);
      this.paint();
      loadKit().then(function (kit) {
        host.kit = kit;
      });
    }

    // The row of buttons: what the volunteer can do with the task right now.
    paint() {
      this.row.replaceChildren();
      this.buttons();
      // The counts of a task of several places stand last in the row.
      if (this.capacity > 1) this.row.appendChild(this.placesNote());
      if (dueLabel(this.due)) this.row.appendChild(this.dueNote());
    }

    buttons() {
      var host = this;

      if (this.claimed) {
        if (!this.completed) {
          var done = document.createElement('button');
          done.type = 'button';
          done.className = 'btn next-done';
          done.textContent = 'Mark as done';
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
          var release = quietButton('release it', function () { host.release(); });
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
      this.kit.request(this, 'POST', '/api/tasks/' + this.id + '/claim/', {})
        .then(function () {
          host.claimed = true;
          host.held = true;
          host.taken += 1;
          host.say('The task is yours.');
          host.paint();
        })
        .catch(function (error) {
          // Somebody else got there first: the server says who holds it.
          if (error.status === 429 && error.data) {
            host.say(error.data.detail, true);
          } else if (error.status === 409 && host.capacity > 1) {
            host.full = true;
            if (error.data && typeof error.data.taken === 'number') host.taken = error.data.taken;
            host.say('This task is full.', true);
          } else if (error.status === 409 && error.data && error.data.claimed_by) {
            host.held = true;
            host.holder = error.data.claimed_by.name || '';
            host.say('Taken by ' + (host.holder || 'another volunteer') + '.', true);
          } else {
            host.say('The task was not claimed.', true);
          }
          host.paint();
        });
    }

    release() {
      var host = this;
      this.say('Letting the task go…');
      this.kit.request(this, 'DELETE', '/api/tasks/' + this.id + '/claim/', {})
        .then(function () {
          host.claimed = false;
          host.held = false;
          host.holder = '';
          host.taken = Math.max(0, host.taken - 1);
          host.full = false;
          host.say('The task is free again.');
          host.paint();
        })
        .catch(function (error) {
          if (error.status === 409) {
            host.say('The task is done and stays done.', true);
            host.paint();
          } else {
            host.say('The task was not let go.', true);
          }
        });
    }

    complete() {
      var host = this;
      this.say('Marking the task as done…');
      this.kit.request(this, 'POST', '/api/tasks/' + this.id + '/complete/', {})
        .then(function () {
          host.completed = true;
          host.overdue = false;
          host.doneCount += 1;
          host.say('The task is done.');
          host.paint();
        })
        .catch(function () {
          host.say('The task was not marked as done.', true);
        });
    }

    undo() {
      var host = this;
      this.kit.request(this, 'DELETE', '/api/tasks/' + this.id + '/complete/', {})
        .then(function () {
          host.completed = false;
          host.overdue = host.pastDue;
          host.doneCount = Math.max(0, host.doneCount - 1);
          host.say('The task is not marked as done any more.');
          host.paint();
        })
        .catch(function (error) {
          host.say(error.status === 403 ? 'You cannot undo this.' : 'The task was not changed.', true);
        });
    }

    say(text, isError) {
      this.status.textContent = text;
      this.status.classList.toggle('task-status-line-error', !!isError);
    }
  });
})();
