// The "Upcoming events" card: the events still to come — what each one is, when
// it starts, who speaks, and where to read more. It is this app's own list, and
// it talks to this app's own backend, given as data-up.
//
// When it starts is shown in the reader's own time and language: the server
// keeps one instant, and the browser says it the way this person reads a date.
//
// A volunteer reads. An editor adds, changes and deletes, in a form that opens
// over the card. The rules of the form live in events/schema.mjs; this file
// shows what the server says. With no event to come the card stays and
// says so.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SCHEMA = new URL('events/schema.mjs', HERE).href;
  var SLUG = 'volkit-events';
  var COUNT = 0;    // the lists on the page, each with a name of its own
  var VISIBLE = 5;  // the events on show to begin with

  // The placeholder for an event: what it is, and when. The page holds its
  // shape while the events are coming.
  var PLACEHOLDER = [
    [{ bars: ['52%'] }, { bars: ['26%'] }],
    [{ bars: ['44%'] }, { bars: ['30%'] }],
  ];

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

  // A link a person follows: https, nothing else.
  function isWebLink(url) {
    return typeof url === 'string' && /^https:\/\/\S+$/i.test(url);
  }

  // When it starts, the way this reader reads a date: "Tue, 14 Jan, 18:30".
  function startsAt(iso) {
    var then = new Date(iso);
    if (isNaN(then.getTime())) return '';
    return then.toLocaleString(undefined, {
      weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
      // Whose clock it is: people read this from several countries, and tell each other the time.
      timeZoneName: 'short',
    });
  }

  // The day a step is due, the way this reader reads a date: "Tue, 14 Jan".
  // The server sends a day with no time, so it is read as that day here, not
  // moved by the reader's zone.
  function dueDay(day) {
    var parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day || '');
    if (!parts) return '';
    var then = new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]));
    return then.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
  }

  // An instant as the form's own field holds it: the reader's local time,
  // "2027-01-14T18:30".
  function toLocalField(iso) {
    var then = new Date(iso);
    if (isNaN(then.getTime())) return '';
    var two = function (n) { return String(n).padStart(2, '0'); };
    return then.getFullYear() + '-' + two(then.getMonth() + 1) + '-' + two(then.getDate())
      + 'T' + two(then.getHours()) + ':' + two(then.getMinutes());
  }

  // What the field says, as an instant. A field with nothing in it, or with
  // something that is not a time, is left as it is: the form says what is wrong.
  function toInstant(local) {
    if (!local) return '';
    var then = new Date(local);
    return isNaN(then.getTime()) ? local : then.toISOString();
  }

  // What the form holds, in the shape the checker wants.
  function readForm(form) {
    var text = function (name) {
      var input = form.querySelector('[name="' + name + '"]');
      return input ? input.value : '';
    };
    return {
      title: text('title'),
      starts_at: toInstant(text('starts_at')),
      speaker: text('speaker'),
      place: text('place'),
      url: text('url'),
      fundraiser_url: text('fundraiser_url'),
    };
  }

  // What is sent for a row that was there: with the version the editor read, so the server can
  // refuse a save over somebody else's change. An older server gives none, and none is sent.
  function versioned(values, editing) {
    if (!editing || editing.version === undefined) return values;
    return Object.assign({}, values, { version: editing.version });
  }

  // What is in the fields now, as one string: two that are equal say that nothing was typed between.
  function written(form) {
    return JSON.stringify(Array.prototype.map.call(form.querySelectorAll('[name]'), function (input) {
      return input.value;
    }));
  }

  customElements.define(SLUG, class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.events = [];
      this.canEdit = false;
      this.editing = null;
      // Which opening of the dialog this is. It moves on when the form opens and when it
      // closes, so an answer that comes late knows the form is no longer the one it is for.
      this.turn = 1;
      this.schemaPromise = null;
      this.expanded = false;
      this.listId = SLUG + '-list-' + (++COUNT);
      this.status = document.createElement('p');
      this.status.className = 'events-status';
      this.status.setAttribute('role', 'status');
      this.section = this.closest('.events-section');
      this.dialog = this.section ? this.section.querySelector('#events-dialog') : null;
      this.form = this.dialog ? this.dialog.querySelector('#events-form') : null;
      this.confirm = this.form ? this.form.querySelector('[data-events-confirm]') : null;
      this.wire();
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the
        // events that are coming: the page does not jump when they arrive.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        return kit.getJSON(host, '/api/events/' + (host.dataset.limit ? '?limit=' + encodeURIComponent(host.dataset.limit) : ''));
      }).then(function (data) {
        host.take(data);
        host.paint();
      }).catch(function () {
        // The events could not be read: the card says so, and it is not
        // waiting for anything.
        host.leave('The events could not be loaded.');
      });
    }

    // What the server said: the events to come, and whether this person may
    // change them.
    take(data) {
      this.canEdit = !!(data && data.can_edit);
      this.events = (data && Array.isArray(data.events)) ? data.events : [];
    }

    // No events to come, and nobody here to add one: the section stays, and says so.
    leave(message) {
      if (this.kit) this.kit.empty(this, message || 'No events coming up.');
      else this.replaceChildren();
    }

    // The events to come, soonest first.
    paint() {
      var host = this;
      if (!this.events.length && !this.canEdit) {
        this.leave();
        return;
      }
      this.hidden = false;
      if (!this.events.length) {
        var empty = document.createElement('p');
        empty.className = 'events-empty';
        empty.textContent = 'There is no event to come. Add one.';
        this.replaceChildren(empty, this.status);
        if (this.kit) this.kit.busy(this, false);
        return;
      }
      var list = document.createElement('ul');
      list.className = 'events-list';
      list.id = this.listId;
      this.events.slice(0, VISIBLE).forEach(function (event) { list.appendChild(host.item(event)); });
      var parts = [list];
      // The ones after the first few are one press away, not out of reach.
      if (this.events.length > VISIBLE) {
        var rest = document.createElement('div');
        rest.className = 'vk-list-rest';
        if (this.expanded) rest.classList.add('vk-list-open');
        var more = document.createElement('ul');
        more.className = 'events-list vk-list-rows';
        this.events.slice(VISIBLE).forEach(function (event) { more.appendChild(host.item(event)); });
        rest.appendChild(more);
        parts.push(rest, this.moreButton(rest));
      }
      parts.push(this.status);
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
    }

    // Opens the rest of the list, and closes it again.
    moreButton(rest) {
      var host = this;
      var hidden = this.events.length - VISIBLE;
      var words = function () { return host.expanded ? 'Show fewer' : 'Read more (' + hidden + ' more)'; };
      var button = this.quiet(words(), function () {
        host.expanded = !host.expanded;
        rest.classList.toggle('vk-list-open', host.expanded);
        button.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
        button.textContent = words();
      });
      button.className = 'events-alt events-more';
      button.setAttribute('aria-expanded', this.expanded ? 'true' : 'false');
      return button;
    }

    // One event: what it is, when it starts, who speaks, and where to go.
    item(event) {
      var host = this;
      var li = document.createElement('li');
      li.className = 'events-item';
      li.setAttribute('data-event', event.id);

      var title = document.createElement('p');
      title.className = 'events-title';
      title.textContent = event.title;
      li.appendChild(title);

      var when = startsAt(event.starts_at);
      if (when) {
        var time = document.createElement('time');
        time.className = 'events-when';
        time.dateTime = event.starts_at;
        time.textContent = when;
        li.appendChild(time);
      }

      if (event.speaker) {
        var speaker = document.createElement('p');
        speaker.className = 'events-speaker';
        speaker.textContent = event.speaker;
        li.appendChild(speaker);
      }

      // Where it is: a meeting's link is followed, anything else is read.
      if (event.place) {
        var place = document.createElement('p');
        place.className = 'events-speaker events-place';
        if (isWebLink(event.place)) place.appendChild(this.link('Join the event', event.place, event.title));
        else place.textContent = event.place;
        li.appendChild(place);
      }

      var links = document.createElement('div');
      links.className = 'events-links';
      if (isWebLink(event.url)) links.appendChild(this.link('Read about it', event.url, event.title));
      // With steps shown, step 4 is where "Support the speaker" lives.
      var hasSteps = Array.isArray(event.steps) && event.steps.length > 0;
      if (!hasSteps && isWebLink(event.fundraiser_url)) links.appendChild(this.link('Support the speaker', event.fundraiser_url, event.title));
      if (this.canEdit) {
        var edit = document.createElement('span');
        edit.className = 'events-item-edit';
        edit.appendChild(this.quiet('Edit this event', function () { host.openForm(event); }));
        var remove = this.quiet('Delete this event', function () {
          host.openForm(event);
          host.askDelete();
        });
        remove.classList.add('events-remove');
        edit.appendChild(remove);
        links.appendChild(edit);
      }
      if (links.childNodes.length) li.appendChild(links);
      var steps = this.steps(event);
      if (steps) li.appendChild(steps);
      return li;
    }

    // What a volunteer can do for the event: its steps, in order. The server
    // sends them in order and leaves out a step with nowhere to go. An editor
    // sees one button when the server says a step can be made.
    steps(event) {
      var host = this;
      var rows = Array.isArray(event.steps) ? event.steps : [];
      if (!rows.length) {
        if (!this.canEdit || !event.can_make_steps) return null;
        var wrap = document.createElement('div');
        wrap.className = 'events-steps-make';
        var make = this.quiet('Create steps', function () { host.makeSteps(event, make); });
        make.setAttribute('data-events-steps-make', event.id);
        wrap.appendChild(make);
        return wrap;
      }
      // One closed line says how far this person is; opening it shows the
      // steps. A native disclosure: the keyboard and screen readers know it.
      var box = document.createElement('details');
      box.className = 'events-steps-box';
      var head = document.createElement('summary');
      head.className = 'events-steps-head';
      box.appendChild(head);
      var list = document.createElement('ol');
      list.className = 'events-steps';
      var recount = function () { host.count(rows, head); };
      rows.forEach(function (step) { list.appendChild(host.step(event, step, recount)); });
      box.appendChild(list);
      recount();
      // The server says when a step the event would offer is not made yet (an
      // event made before a step was added): the editor's button makes it.
      if (!this.canEdit || !event.can_make_steps) return box;
      var wrap = document.createElement('div');
      wrap.className = 'events-steps-make';
      var make = this.quiet('Create steps', function () { host.makeSteps(event, make); });
      make.setAttribute('data-events-steps-make', event.id);
      wrap.appendChild(box);
      wrap.appendChild(make);
      return wrap;
    }

    // "Your steps · 1/4 done": the steps this person has finished, of those shown.
    count(rows, head) {
      var done = rows.filter(function (step) { return step.done; }).length;
      head.textContent = 'Your steps \u00b7 ' + done + '/' + rows.length + ' done';
    }

    // One step: what to do, the day it is due, where to go, and whether this
    // person has finished it. The first two steps are shared with the share row
    // the Amplify card has; the others are a plain link.
    step(event, step, recount) {
      var host = this;
      var li = document.createElement('li');
      li.className = 'events-step';
      li.setAttribute('data-step', step.id);

      var text = document.createElement('div');
      text.className = 'events-step-text';
      var name = document.createElement('p');
      name.className = 'events-step-title';
      name.textContent = step.title;
      text.appendChild(name);
      var due = dueDay(step.due_on);
      if (due) {
        var day = document.createElement('time');
        day.className = 'events-step-due';
        day.dateTime = step.due_on;
        day.textContent = 'Due ' + due;
        text.appendChild(day);
      }
      if (step.description) {
        var about = document.createElement('p');
        about.className = 'events-step-about';
        about.textContent = step.description;
        text.appendChild(about);
      }
      li.appendChild(text);

      var acts = document.createElement('div');
      acts.className = 'events-step-acts';
      if (isWebLink(step.link)) {
        if (step.order <= 2) {
          var share = document.createElement('volkit-share');
          share.dataset.up = this.dataset.up || '';
          share.dataset.url = step.link;
          share.dataset.title = event.title;
          acts.appendChild(share);
        } else {
          var text = { 4: 'Support the speaker', 5: 'Write in Ghost' }[step.order] || 'Open the event';
          acts.appendChild(this.link(text, step.link));
        }
      }
      var done = document.createElement('button');
      done.type = 'button';
      done.className = 'events-alt events-done';
      done.addEventListener('click', function () {
        host.toggle(step, done, recount);
      });
      this.markDone(step, done);
      acts.appendChild(done);
      li.appendChild(acts);
      return li;
    }

    // The button says what pressing it does, and what is so now.
    markDone(step, button) {
      button.textContent = step.done ? 'Done ✓' : 'Mark done';
      button.setAttribute('aria-pressed', step.done ? 'true' : 'false');
      button.setAttribute('aria-label', (step.done ? 'Done, take it back: ' : 'Mark done: ') + step.title);
    }

    // Finish a step, or take the finish back. A step is a task, so it is the
    // tasks' own claim and complete that are asked: take it on, then finish it.
    // The button is changed where it stands; the card is not rebuilt, so the
    // press is not lost.
    toggle(step, button, after) {
      // One press at a time. The button is not disabled for it: that takes the keyboard off it.
      if (button.saving) return;
      button.saving = true;
      var host = this;
      var path = '/api/tasks/' + step.id;
      var run = step.done
        ? this.kit.request(this, 'DELETE', path + '/complete/')
        : this.kit.request(this, 'POST', path + '/claim/', {})
          .then(function () { return host.kit.request(host, 'POST', path + '/complete/', {}); });
      run.then(function () {
        step.done = !step.done;
        host.markDone(step, button);
        if (after) after();
        host.say('');
        // A step is a task: the points beside the name are older than this press.
        host.kit.changed('points', step.id);
      }).catch(function (error) {
        // An event that is over closes its steps: the server says so, and trying again would not help.
        var closed = error.status === 409 && error.data && error.data.detail;
        host.say(error.signedOut || closed || 'The step was not saved. Try again.', true);
      }).then(function () {
        button.saving = false;
      });
    }

    // The editor's button: make the event's five steps.
    makeSteps(event, button) {
      var host = this;
      if (button.saving) return;
      button.saving = true;
      this.kit.request(this, 'POST', '/api/events/' + event.id + '/steps/', {})
        .then(function () {
          host.say('The steps were made.');
          return host.reload();
        })
        .catch(function (error) {
          button.saving = false;
          host.say(error.signedOut || 'The steps were not made.', true);
        });
    }

    // A link out of the card: it opens in its own tab.
    link(text, href, about) {
      var a = document.createElement('a');
      a.className = 'events-link';
      a.href = href;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = text;
      // The same words on every event; the event's name tells them apart.
      if (about) a.setAttribute('aria-label', text + ': ' + about);
      return a;
    }

    // A quiet text button, like the rest of the card.
    quiet(text, onClick) {
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'events-alt';
      button.textContent = text;
      button.addEventListener('click', onClick);
      return button;
    }

    // The editor's form: add an event, change one, or delete one.
    wire() {
      var host = this;
      var add = this.section ? this.section.querySelector('[data-events-add]') : null;
      if (add) add.addEventListener('click', function () { host.openForm(null); });
      if (!this.form) return;
      this.form.addEventListener('submit', function (event) {
        event.preventDefault();
        host.save();
      });
      var cancel = this.form.querySelector('[data-events-cancel]');
      if (cancel) cancel.addEventListener('click', function () { host.askLeave(); });
      var close = this.form.querySelector('[data-events-close]');
      if (close) close.addEventListener('click', function () { host.askLeave(); });
      var remove = this.form.querySelector('[data-events-delete]');
      if (remove) remove.addEventListener('click', function () { host.askDelete(); });
      var yes = this.form.querySelector('[data-events-delete-yes]');
      if (yes) yes.addEventListener('click', function () { host.remove(); });
      var no = this.form.querySelector('[data-events-delete-no]');
      if (no) no.addEventListener('click', function () {
        host.hideConfirm();
        host.form.querySelector('[data-events-delete]').focus();
      });
      // The escape key, and a phone's back, close a dialog on their own; what was typed is asked about first.
      this.dialog.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') return;
        event.preventDefault();
        host.askLeave();
      });
      this.dialog.addEventListener('cancel', function (event) {
        event.preventDefault();
        host.askLeave();
      });
      // However it closed, the form is put back as it was, so the next time it opens it is not half a delete.
      this.dialog.addEventListener('close', function () { host.left(); });
      // A click on the backdrop, outside the dialog, closes it too. The press has to begin
      // there: selecting text and letting go outside the dialog is a click on it as well.
      var pressed = false;
      this.dialog.addEventListener('mousedown', function (event) { pressed = host.onBackdrop(event); });
      this.dialog.addEventListener('click', function (event) {
        if (pressed && host.onBackdrop(event)) host.askLeave();
        pressed = false;
      });
    }

    // Whether the pointer is on the backdrop: the dialog itself is what it met, outside its box.
    onBackdrop(event) {
      if (event.target !== this.dialog) return false;
      var box = this.dialog.getBoundingClientRect();
      return event.clientX < box.left || event.clientX > box.right
        || event.clientY < box.top || event.clientY > box.bottom;
    }

    // The form's heading.
    setTitle(title) {
      var heading = this.dialog.querySelector('#events-dialog-title');
      if (heading) heading.textContent = title;
    }

    openForm(event) {
      var form = this.form;
      if (!form) return;
      this.turn += 1;
      this.editing = event || null;
      this.clearErrors();
      this.setTitle(event ? 'Edit the event' : 'Add an event');
      var save = form.querySelector('[data-events-save]');
      if (save) save.textContent = event ? 'Save changes' : 'Save the event';
      this.show(null);
      form.querySelector('[data-events-delete]').hidden = !event;
      var set = function (name, value) {
        var input = form.querySelector('[name="' + name + '"]');
        if (input) input.value = value;
      };
      set('title', event ? event.title : '');
      set('starts_at', event ? toLocalField(event.starts_at) : '');
      set('speaker', event ? event.speaker : '');
      set('place', event ? (event.place || '') : '');
      set('url', event ? (event.url || '') : '');
      set('fundraiser_url', event ? (event.fundraiser_url || '') : '');
      this.opened = written(form);
      this.dialog.showModal();
      var first = form.querySelector('[name="title"]');
      if (first) first.focus();
    }

    // The dialog holds the fields, or one question: before a delete, or before
    // what was typed is thrown away. `question` is the block that asks, or none.
    show(question) {
      this.form.querySelector('.events-fields').hidden = !!question;
      this.form.querySelector('.events-dialog-actions').hidden = !!question;
      this.confirm.hidden = question !== this.confirm;
      if (this.question) this.question.hidden = question !== this.question;
    }

    // Leave the form. With something typed and not saved it asks first.
    askLeave() {
      if (this.question && !this.question.hidden) {
        this.stay();
        return;
      }
      if (written(this.form) === this.opened) {
        this.closeForm();
        return;
      }
      if (!this.question) this.question = this.leaveQuestion();
      this.setTitle('Leave without saving?');
      this.show(this.question);
      this.question.querySelector('.events-quiet').focus();
    }

    // Back to the fields, with what was typed in them.
    stay() {
      this.hideConfirm();
      var first = this.form.querySelector('[name="title"]');
      if (first) first.focus();
    }

    leaveQuestion() {
      var host = this;
      var box = document.createElement('div');
      box.className = 'events-confirm';
      var words = document.createElement('p');
      words.className = 'events-confirm-text';
      words.textContent = 'Close the form? What you wrote will be lost.';
      var close = document.createElement('button');
      close.type = 'button';
      close.className = 'btn events-danger';
      close.textContent = 'Close without saving';
      close.addEventListener('click', function () { host.closeForm(); });
      var keep = document.createElement('button');
      keep.type = 'button';
      keep.className = 'btn events-quiet';
      keep.textContent = 'Keep writing';
      keep.addEventListener('click', function () { host.stay(); });
      box.appendChild(words);
      box.appendChild(close);
      box.appendChild(keep);
      this.form.appendChild(box);
      return box;
    }

    closeForm() {
      if (this.dialog && this.dialog.open) this.dialog.close();
      this.left();
    }

    // The control of the list that has the keyboard now. Drawing the list again takes it
    // off the page, so it is remembered and given back.
    held() {
      var active = document.activeElement;
      if (!active || !this.contains(active)) return null;
      var row = active.closest('[data-event]');
      return { row: row && row.getAttribute('data-event'), text: active.textContent };
    }

    // Back to the same control of the same row; with the row gone, to the button that adds one.
    giveBack(held) {
      if (!held) return;
      var row = Array.prototype.filter.call(this.querySelectorAll('[data-event]'), function (one) {
        return one.getAttribute('data-event') === held.row;
      })[0];
      var all = Array.prototype.slice.call((row || this).querySelectorAll('button, a, summary'));
      var same = all.filter(function (one) { return one.textContent === held.text; })[0];
      var target = (held.row && !row) ? this.section && this.section.querySelector('[data-events-add]') : same || all[0];
      if (target) target.focus({ preventScroll: true });
    }

    // The form is closed: what was in it is let go. A row somebody else changed meanwhile
    // is read again, so opening it once more gives the row as it is now.
    left() {
      this.turn += 1;
      this.editing = null;
      if (!this.outdated) return;
      this.outdated = false;
      this.reload();
    }

    askDelete() {
      this.setTitle('Delete the event');
      this.show(this.confirm);
      var yes = this.form.querySelector('[data-events-delete-yes]');
      if (yes) yes.focus();
    }

    hideConfirm() {
      this.setTitle(this.editing ? 'Edit the event' : 'Add an event');
      this.show(null);
    }

    remove() {
      var host = this;
      var event = this.editing;
      var turn = this.turn;
      if (!event || this.removing) return;
      this.removing = true;
      this.kit.request(this, 'DELETE', '/api/events/' + event.id + '/')
        .then(function (answer) {
          host.removing = false;
          if (turn === host.turn) host.closeForm();
          var archived = answer && answer.data && answer.data.archived;
          host.say(archived ? 'The event was taken off the board. What was finished stays on record.'
                            : 'The event was deleted.');
          host.reload();
        })
        .catch(function (error) {
          host.removing = false;
          host.notSaved(error.signedOut || 'The event was not deleted.', turn);
        });
    }

    save() {
      var host = this;
      // Those of the press: the form may close, and another open, before the answer comes.
      var turn = this.turn;
      var editing = this.editing;
      // A press while this form's save is on its way does nothing; the next form's may be sent.
      if (this.saving === turn) return;
      this.saving = turn;
      var done = function () { if (host.saving === turn) host.saving = 0; };
      var values = readForm(this.form);
      // A start nobody touched goes back as it came: the field holds no seconds, and the
      // server lets an event that has begun be changed only while its start is the same.
      var field = this.form.querySelector('[name="starts_at"]');
      var kept = editing && field && field.value && field.value === toLocalField(editing.starts_at)
        ? editing.starts_at : '';
      if (kept) values.starts_at = kept;
      this.clearErrors();
      this.schema().then(function (schema) {
        // Closed while the rules were coming: nothing is sent, and the card says so.
        if (turn !== host.turn) {
          host.notSaved('The event was not saved.', turn);
          return;
        }
        var parsed = (kept ? schema.eventRules(kept) : schema.eventSchema).safeParse(values);
        if (!parsed.success) {
          host.showErrors(schema.fieldErrors(parsed.error));
          return;
        }
        var path = editing ? '/api/events/' + editing.id + '/' : '/api/events/';
        return host.kit.request(host, editing ? 'PUT' : 'POST', path, versioned(parsed.data, editing))
          .then(function () {
            if (turn === host.turn) host.closeForm();
            host.say(editing ? 'The event was changed.' : 'The event was added.');
            host.reload();
          })
          .catch(function (error) {
            if (error.status === 409 && error.data && error.data.detail) {
              host.changedMeanwhile(String(error.data.detail), turn);
              return;
            }
            host.notSaved(error.signedOut || 'The event was not saved.', turn);
            if (turn === host.turn && error.status === 400 && error.data) host.showErrors(error.data);
          });
      }, function () {
        host.notSaved(turn === host.turn
          ? 'The event was not saved. What you wrote is still here. Try again.' : 'The event was not saved.', turn);
      }).then(done, done);
    }

    // Somebody else changed the row while this form was open. The server says so, and what
    // to do; it is said in the form alone, over the words it is about.
    changedMeanwhile(text, turn) {
      if (turn !== this.turn) {
        this.notSaved('The event was not saved: someone changed it meanwhile.', turn);
        this.reload();
        return;
      }
      this.outdated = true;
      if (this.question && !this.question.hidden) this.hideConfirm();
      this.showErrors({ form: text });
    }

    // Said in the form as well: while the dialog is open it covers the card's own line.
    notSaved(text, turn) {
      this.say(text, true);
      if (!this.form || turn !== this.turn) return;
      // Asked whether to leave meanwhile: the fields come back, with the message in them.
      if (this.question && !this.question.hidden) this.hideConfirm();
      this.showErrors({ form: text });
    }

    // The rules of the form, fetched the first time an editor needs them.
    schema() {
      var host = this;
      if (!this.schemaPromise) {
        // A browser may remember that an address failed, so a retry has its own.
        var url = this.schemaFails ? SCHEMA + '?retry=' + this.schemaFails : SCHEMA;
        this.schemaPromise = import(url).catch(function (error) {
          // A failed fetch is forgotten: the next press of Save tries again.
          host.schemaPromise = null;
          host.schemaFails = (host.schemaFails || 0) + 1;
          throw error;
        });
      }
      return this.schemaPromise;
    }

    showErrors(messages) {
      var form = this.form;
      var first = null;
      Object.keys(messages).forEach(function (field) {
        var slot = form.querySelector('[data-error="' + field + '"]');
        if (!slot) return;
        var message = messages[field];
        slot.hidden = false;
        slot.textContent = Array.isArray(message) ? message[0] : String(message);
        var input = form.querySelector('[name="' + field + '"]');
        if (!input) return;
        input.setAttribute('aria-invalid', 'true');
        if (!first) first = input;
      });
      // The person is sent to the field that is wrong, not left to find it.
      if (first) first.focus();
    }

    clearErrors() {
      if (!this.form) return;
      this.form.querySelectorAll('[data-error]').forEach(function (slot) {
        slot.textContent = '';
        slot.hidden = true;
      });
      this.form.querySelectorAll('[aria-invalid]').forEach(function (input) {
        input.removeAttribute('aria-invalid');
      });
    }

    reload() {
      var host = this;
      return this.kit.getJSON(this, '/api/events/')
        .then(function (data) {
          host.take(data);
          var held = host.held();
          host.paint();
          host.giveBack(held);
        })
        .catch(function () {
          host.say('The events could not be loaded.', true);
        });
    }

    say(text, isError) {
      this.status.textContent = text;
      this.status.classList.toggle('events-status-error', !!isError);
    }
  });
})();
