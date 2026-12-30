// The "Your team" section: the team the signed-in person is in, the people on
// it, the role each one has, and the team's next call.
//
// The rows come from this app's own backend, given as data-up. The task board
// keeps the members and decides who they are; this file shows what it is
// given and decides nothing about what may be seen.
//
// An editor of this app can put someone on the team from here: an email
// address, and a name if they have one. The board keeps the
// record; the card shows the roster the board answers with.
//
// The call is a chip of words, and only when the task board sends one. A card
// must not make a call up.
//
// The board sends the call as a schedule, and this app's backend works out
// the date that falls on. What is left for this file is the words: which day
// the call is on, and the time of it.
//
// Vanilla JS, no framework, no build step, no shadow DOM: the host page
// styles it by tag name and by class name.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SCHEMA = new URL('team/schema.mjs', HERE).href;
  var SLUG = 'volkit-team';

  // How many people the list shows before it is opened. A long list stretches
  // the page down; the rest is one click away.
  var VISIBLE = 4;

  var UNVERIFIED = 'Your team is found by your email, and it is not verified yet. '
    + 'Verify it with LinkedTrust, then sign out and in again.';

  // The list's own id, so the button that opens it can point at it.
  var COUNT = 0;

  // The placeholder for a person on the team: a badge, a name and a role.
  var PLACEHOLDER = [
    [{ bars: ['38%', '22%'] }],
    [{ bars: ['58%'] }],
    [{ bars: ['28%'] }],
  ];

  // The days of the week, as the card says them. The date that comes from the
  // server is a plain date, and the day is named from it here.
  var DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday',
              'Friday', 'Saturday'];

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

  // The colour of a person's badge. The team board knows the roles, and they
  // are the board's own words, not this app's: the badge takes its colour
  // from where the person stands in the list, so that the people on the team
  // are told apart at a glance.
  var MARKS = ['team-badge-ra', 'team-badge-nk', 'team-badge-sb'];
  function teamMark(index) {
    return MARKS[index % MARKS.length];
  }

  // The day a date falls on, and the day it was read on.
  //
  // The date is read as it was written, and not through the reader's own
  // clock: the call is at the same time for everybody, and a reader in
  // another country is told about the same call as the rest.
  function daysOf(date, today) {
    if (!date || !today) return null;
    var when = new Date(date + 'T00:00:00Z');
    var now = new Date(today + 'T00:00:00Z');
    if (isNaN(when.getTime()) || isNaN(now.getTime())) return null;
    return {
      // The day of the week of the date.
      name: DAYS[when.getUTCDay()],
      // Whether the date is the day the card was read on.
      isToday: when.getTime() === now.getTime(),
    };
  }

  // The time of a call, as a person writes it: "6pm", "9:30am", "12am".
  //
  // The time is UTC, and the card says so beside it.
  function timeOf(time) {
    if (typeof time !== 'string') return '';
    var parts = time.split(':');
    if (parts.length !== 2) return '';
    var hour = parseInt(parts[0], 10);
    var minute = parseInt(parts[1], 10);
    if (isNaN(hour) || isNaN(minute)) return '';
    var suffix = hour < 12 ? 'am' : 'pm';
    var onClock = hour % 12;
    if (onClock === 0) onClock = 12;
    return onClock + (minute ? ':' + (minute < 10 ? '0' + minute : minute) : '') + suffix;
  }

  // The line under the list: when the team next meets.
  //
  // "Team call Thursday 6pm UTC", and "Team call today 6pm UTC" when the call
  // is today, so a volunteer can see at a glance whether the call is now or in
  // a few days.
  function callWords(call) {
    if (!call || typeof call !== 'object') return '';
    var days = daysOf(call.date, call.today);
    if (!days) return '';
    var time = timeOf(call.time);
    if (!time) return '';
    var when = days.isToday ? 'today' : days.name;
    return 'Team call ' + when + ' ' + time + ' UTC';
  }

  customElements.define('volkit-team', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once: the list is already there
      // the second time.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.members = [];
      this.expanded = false;
      this.call = '';
      this.canEdit = false;
      this.editor = null;
      this.listId = 'volkit-team-list-' + (++COUNT);
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the people
        // that are coming: the page does not jump when they arrive.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        host.show();
        return kit.getJSON(host, '/api/team/');
      }).then(function (data) {
        host.take(data);
        if (!host.members.length && !host.canEdit && !host.addClosed) {
          // Nobody on the team, and this person may not put anyone on it: the
          // card has nothing to show, and says so, and why when there is a why.
          host.hide(host.unverified ? UNVERIFIED : '');
          return;
        }
        // An editor whose team is empty still gets the card: the button to
        // put the first person on it is what the card is for.
        host.paint();
      }).catch(function () {
        // The task board is down, or the answer was not read. The card says
        // so: it is not shown broken, and not as if there were no team.
        host.hide('Your team could not be loaded.');
      });
    }

    // What the server said: the team, the people on it, and the next call.
    take(data) {
      var team = data && data.team;
      // Whether this person may put someone on the team. The server is the
      // gate; the button is a convenience.
      this.canEdit = !!(data && data.can_edit);
      this.unverified = !!(data && data.unverified);
      this.addClosed = !!(data && data.add_closed);
      if (!team) {
        this.members = [];
        this.name = '';
        this.call = '';
        return;
      }
      this.name = team.name || '';
      this.members = Array.isArray(team.members) ? team.members : [];
      // The call, when the task board sent one. The words are worked out
      // here: the server says the date and the time, and this file says what
      // they mean. Nothing else is read from it.
      var call = team.next_call;
      this.call = callWords(call);
    }

    // The heading names the team the person is on.
    heading() {
      var card = this.closest('.team-section');
      var slot = card ? card.querySelector('.team-sub') : null;
      if (slot) slot.textContent = this.name || '';
    }

    // The people, one under the other. The first few are on show to begin with,
    // and the rest is one click away: a long list does not stretch the page
    // down. With nobody to show, the card leaves the page.
    paint() {
      var host = this;
      var list = document.createElement('div');
      list.className = 'team-list';
      list.id = this.listId;
      // The people who are on show are always there. The rest is a group of
      // their own, and the group opens and closes: the list grows and shrinks
      // smoothly rather than snapping between two sets of rows.
      var shown = document.createElement('div');
      shown.className = 'vk-list-rows';
      shown.setAttribute('role', 'list');
      this.members.slice(0, VISIBLE).forEach(function (one, i) { shown.appendChild(host.item(one, i)); });
      list.appendChild(shown);
      if (this.members.length > VISIBLE) {
        var rest = document.createElement('div');
        rest.className = 'vk-list-rest';
        var restRows = document.createElement('div');
        restRows.className = 'vk-list-rows';
        restRows.setAttribute('role', 'list');
        this.members.slice(VISIBLE).forEach(function (one, i) { restRows.appendChild(host.item(one, VISIBLE + i)); });
        rest.appendChild(restRows);
        if (this.expanded) rest.classList.add('vk-list-open');
        list.appendChild(rest);
      }
      var parts = [list];
      // What is missing and why, so nothing is gone without a word.
      if (this.unverified) parts.push(this.note(UNVERIFIED));
      if (this.addClosed) parts.push(this.note('Adding members from this card is not set up on this site yet.'));
      if (this.members.length > VISIBLE) parts.push(this.moreButton());
      if (this.call) parts.push(this.callChip());
      // The editor, when it is open: it stands where the list was, so the
      // card does not grow and shrink under the person typing.
      if (this.editor) parts.push(this.editor);
      // The button that opened the editor stays on the page while the editor
      // is open, and is only put away. It was the button the person's finger
      // was on when the page changed under it: a browser that sees the
      // pressed control taken out of the page mid-press can drop the tap
      // altogether, so the form opens on some presses and not on others. The
      // button is still there, whole, and the tap lands on it every time.
      if (this.canEdit) {
        var actions = this.actions();
        this.addButton().hidden = !!this.editor;
        this.peopleLink().hidden = !!this.editor;
        parts.push(actions);
      }
      // The message, when there is one: it stands under everything else.
      if (this.messageEl && !this.messageEl.hidden) parts.push(this.messageEl);
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.heading();
      this.show();
    }

    note(text) {
      var line = document.createElement('p');
      line.className = 'team-note';
      line.textContent = text;
      return line;
    }

    // The button that opens the form for putting someone on the team. It is
    // here only for an editor of this app: the server is the gate, and this
    // button only says who may try.
    //
    // It is made once and kept, because it is the control a person presses
    // and the page changes under their finger when they do. A button made
    // afresh on every paint is a different button each time, and the one
    // under the finger can be taken out of the page mid-press.
    addButton() {
      if (this.addBtn) return this.addBtn;
      var host = this;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'team-add btn';
      button.textContent = 'Add a member';
      button.addEventListener('click', function () { host.openEditor(); });
      this.addBtn = button;
      return button;
    }

    // The button and the link side by side: the card's own way to add one
    // person, and the page where an editor adds several and makes admins. Made
    // once, like the button, so the pressed control is never replaced.
    actions() {
      if (this.actionsEl) return this.actionsEl;
      var row = document.createElement('div');
      row.className = 'team-actions';
      row.appendChild(this.addButton());
      row.appendChild(this.peopleLink());
      this.actionsEl = row;
      return row;
    }

    // The link to the page where people are added. It is on VolKit's own
    // origin, the one the card reads its team from (data-up), and it is here
    // only for an editor: the server decides who that is, and the page itself
    // answers 403 to anyone else.
    peopleLink() {
      if (this.peopleEl) return this.peopleEl;
      var link = document.createElement('a');
      link.className = 'team-people';
      link.textContent = 'Add people';
      link.href = (this.dataset.up || '').replace(/\/+$/, '') + '/people/';
      this.peopleEl = link;
      return link;
    }

    // The form: an email address, and a name if they have one. The role is not
    // asked: the card adds volunteers only, and the server gives the role.
    // It stands where the button was, in the card, with no window over the
    // page.
    openEditor() {
      if (this.editor) return;
      var host = this;
      var box = document.createElement('div');
      box.className = 'team-editor';

      var error = document.createElement('p');
      error.className = 'team-editor-error';
      error.setAttribute('role', 'alert');
      error.setAttribute('data-error', 'text');
      error.hidden = true;
      box.appendChild(error);

      var fields = {};
      [['email', 'Email address', true],
       ['name', 'Name', false]]
        .forEach(function (one) {
          var label = document.createElement('label');
          label.className = 'team-editor-label';
          label.textContent = one[1];
          var field = document.createElement('input');
          field.type = one[0] === 'email' ? 'email' : 'text';
          field.className = 'team-editor-field';
          field.name = one[0];
          field.setAttribute('data-field', one[0]);
          if (one[0] === 'name') field.setAttribute('dir', 'auto');
          if (one[2]) field.setAttribute('required', '');
          fields[one[0]] = field;
          label.appendChild(field);
          box.appendChild(label);
        });
      // The fields are kept here, not found again by name: the card is asked
      // for one thing at a time, and this is the one thing it asks for.
      this.fields = fields;

      var row = document.createElement('div');
      row.className = 'team-editor-row';
      var save = document.createElement('button');
      save.type = 'button';
      save.className = 'btn';
      save.textContent = 'Add them';
      save.addEventListener('click', function () { host.save(); });
      row.appendChild(save);
      var cancel = document.createElement('button');
      cancel.type = 'button';
      cancel.className = 'btn team-quiet';
      cancel.textContent = 'Cancel';
      cancel.addEventListener('click', function () { host.closeEditor(); });
      row.appendChild(cancel);
      box.appendChild(row);

      this.editor = box;
      this.errorEl = error;
      this.paint();
      // The form is brought into view and the field is given the keyboard, but
      // not in the middle of the press. Doing it here, inside the click, the
      // page scrolls while the finger is still down and the phone's keyboard
      // opens over the form the person has not read yet, so the first press
      // looks like it did nothing. The press is finished first; then the form
      // is shown whole.
      setTimeout(function () {
        if (host.editor !== box) return;
        if (box.scrollIntoView) {
          try { box.scrollIntoView({ block: 'nearest' }); }
          catch (e) { box.scrollIntoView(); }
        }
        fields.email.focus();
      }, 0);
    }

    // The form is let go: the card is the card again.
    closeEditor() {
      if (!this.editor) return;
      this.editor = null;
      this.fields = null;
      this.errorEl = null;
      // The paint puts the button back out: it was put away when the form
      // opened, and the paint is the one place that says what is on the page.
      this.paint();
      // The form is gone, and what was pressed in it: the keyboard goes back to its button.
      var active = document.activeElement;
      if (this.canEdit && (!active || active === document.body)) this.addButton().focus({ preventScroll: true });
    }

    // What the person is told. While the form is open the message stands in
    // it, under the fields; once it is closed it stands under the list. It is
    // one message, and it has one place to be read from.
    say(message, isBad) {
      var text = message || '';
      var error = this.errorEl;
      if (error) {
        error.textContent = text;
        error.hidden = !text;
        error.classList.toggle('is-bad', !!isBad);
        return;
      }
      if (!this.messageEl) {
        this.messageEl = document.createElement('p');
        this.messageEl.className = 'team-message';
        this.messageEl.setAttribute('role', 'status');
        this.messageEl.hidden = true;
      }
      var el = this.messageEl;
      el.textContent = text;
      el.hidden = !text;
      el.classList.toggle('is-bad', !!isBad);
      // The message is a part of the card: it is painted with everything else.
      this.paint();
    }

    // The rules of the form, fetched the first time it is needed.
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

    // The add: the address is checked here and again by the server, and then
    // the board is asked to write the membership.
    save() {
      var host = this;
      if (!this.fields || this.saving) return;
      this.saving = true;
      var done = function () { host.saving = false; };
      var values = {
        email: this.fields.email ? this.fields.email.value : '',
        name: this.fields.name ? this.fields.name.value : '',
      };
      this.schema().then(function (schema) {
        var parsed = schema.memberSchema.safeParse(values);
        if (!parsed.success) {
          var messages = schema.fieldErrors(parsed.error);
          var first = messages.email || messages.name;
          host.say(first, true);
          return;
        }
        host.say('');
        return host.kit.post(host, '/api/members/', parsed.data)
          .then(function (answer) {
            // The roster that came back is the roster now: the card is painted
            // from it, so the person is on the list at once.
            if (answer && answer.members) host.members = answer.members;
            var added = (answer && answer.added) || {};
            var who = added.name && added.role_name
              ? added.name + ' is on the team as ' + added.role_name
              : 'They are on the team';
            // The person is on the board, and they can sign in here too. If
            // the account could not be made, that is said plainly: an add
            // that did not finish is not a quiet success.
            var account = (answer && answer.account) || {};
            var said = account.ok === false
              ? who + ', but they cannot sign in here yet: ' + (account.said || 'try again in a moment') + '.'
              : who + ' and can sign in here.';
            // The form is let go and the list is painted first, so the message
            // has somewhere to stand: it belongs to the card, not to the form.
            host.closeEditor();
            host.paint();
            host.say(said);
          })
          .catch(function (error) {
            // The server's own message is the useful one: it says which role
            // was not found, that the person is already on the team, or that
            // the board could not be reached.
            if (error.data && error.data.error) {
              host.say(error.data.error, true);
              return;
            }
            if (error.status === 409) {
              host.say('They are already on this team.', true);
              return;
            }
            host.say(error.signedOut || 'They were not added. Try again in a moment.', true);
          });
      }, function () {
        host.say('They were not added. Try again in a moment.', true);
      }).then(done, done);
    }

    // The button that opens the rest of the list, and closes it again. It says
    // how many people are on the team.
    moreButton() {
      var host = this;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'team-more';
      button.setAttribute('aria-expanded', this.expanded ? 'true' : 'false');
      button.setAttribute('aria-controls', this.listId);
      var hidden = this.members.length - VISIBLE;
      button.textContent = this.expanded ? 'Show fewer' : 'See the rest of the people (' + hidden + ' more)';
      button.addEventListener('click', function () {
        host.expanded = !host.expanded;
        // The group that holds the rest of the rows opens and closes where it
        // stands: the rows are already on the page, so the list grows and
        // shrinks rather than being built again.
        var rest = host.querySelector('.vk-list-rest');
        if (rest) rest.classList.toggle('vk-list-open', host.expanded);
        button.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
        button.textContent = host.expanded ? 'Show fewer'
          : 'See the rest of the people (' + hidden + ' more)';
      });
      return button;
    }

    // The team's next call, as a chip of words under the list. It is there
    // only when the task board sent one: a card must not make a call up.
    //
    // The calendar is drawn by the stylesheet, not a character: the reader's
    // own fonts may not have the mark.
    callChip() {
      var chip = document.createElement('p');
      chip.className = 'team-call';
      var calendar = document.createElement('span');
      calendar.className = 'team-calendar';
      calendar.setAttribute('aria-hidden', 'true');
      chip.appendChild(calendar);
      var words = document.createElement('span');
      words.className = 'team-call-words';
      words.textContent = this.call;
      chip.appendChild(words);
      return chip;
    }

    // One person: the letters on a badge, their name, their role, and "You"
    // beside the person who is reading the card.
    //
    // The badge is a disc of a colour of its own, so that the people on the
    // team are told apart at a glance. The person who is reading the card
    // carries "You" on theirs, in a colour of their own.
    item(one, index) {
      var li = document.createElement('li');
      li.setAttribute('role', 'listitem');
      li.className = 'team-row';

      var badge = document.createElement('span');
      badge.className = 'team-badge ' + (one.is_you ? 'team-badge-you' : teamMark(index));
      badge.setAttribute('aria-hidden', 'true');
      badge.textContent = one.is_you ? 'You' : (one.initials || '');
      li.appendChild(badge);

      var name = document.createElement('span');
      name.className = 'team-name';
      name.textContent = one.name || 'A volunteer';
      li.appendChild(name);

      var role = document.createElement('span');
      role.className = 'team-role';
      role.textContent = one.role_name || '';
      li.appendChild(role);

      return li;
    }

    // Nothing to show: the card stays, and says so in one quiet line.
    hide(message) {
      if (this.kit) {
        this.kit.empty(this, message || 'No team to show yet.');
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
