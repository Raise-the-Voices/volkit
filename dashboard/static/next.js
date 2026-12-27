// The "Do this next" section: the task a volunteer can pick up, what it takes,
// and what it earns. It is this app's own list, and it talks to this app's own
// backend, given as data-up.
//
// The list of tasks, the claim on one of them and the editor's form are here.
// The rules of the form live in next/schema.mjs; this file shows what the server
// says, and keeps out of the way of what a person reads.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SCHEMA = new URL('next/schema.mjs', HERE).href;
  var SLUG = 'volkit-next';

  // How many tasks of each kind are shown before the rest is opened. One of
  // each kind is enough to show what a task looks like: the board's, and this
  // app's own. The rest is one click away.
  var VISIBLE = 1;

  // The list's own id, so the button that opens it can point at it.
  var COUNT = 0;

  // The placeholder for a task: a title, a line of what it takes, and the row
  // of chips under it. The page holds its shape while the tasks are coming.
  //
  // This is the card's own shape, and the dashboard file names the shape it
  // holds. The shape here is the one it falls back to.
  var PLACEHOLDER = [
    [{ bars: ['46%'] }],
    [{ bars: ['72%'] }],
    [{ bars: ['30%', '20%'] }],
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

  // A chip: the ground it sits on says what kind of fact it is. The kinds are
  // the ones the mock uses: a team, a length of time, a certificate, and a
  // plain fact with no colour of its own.
  function chip(text, kind) {
    var span = document.createElement('span');
    span.className = 'next-chip' + (kind ? ' next-chip-' + kind : '');
    span.textContent = text;
    return span;
  }

  function worth(value) {
    return 'Worth ' + value + (value === 1 ? ' point' : ' points');
  }

  function minutes(value) {
    return 'About ' + value + (value === 1 ? ' minute' : ' minutes');
  }

  // "2027-01-14" as "14 Jan 2027". The date is read as written, so no clock
  // or time zone can move it a day.
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function dayLabel(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    if (!m || !MONTHS[Number(m[2]) - 1]) return '';
    return Number(m[3]) + ' ' + MONTHS[Number(m[2]) - 1] + ' ' + m[1];
  }

  function dueLabel(iso) {
    var day = dayLabel(iso);
    return day ? 'Due ' + day : '';
  }

  // Today as the picker writes it. Only a hint for the date input; the server
  // checks the date against its own.
  function todayHint() {
    var now = new Date();
    var pad = function (n) { return (n < 10 ? '0' : '') + n; };
    return now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate());
  }

  // How many places a task of several has taken, and how many are done. A task
  // of one place says nothing here: its holder is named instead. Nor does a
  // task the server says is open to everyone: its count tells nobody anything.
  function places(task) {
    if (!(task.capacity > 1) || task.open_to_all) return '';
    var text = (task.taken || 0) + ' of ' + task.capacity + ' taken';
    if (task.done_count > 0) text += ' · ' + task.done_count + ' done';
    return text;
  }

  // A quiet text button: the mock's "or pick another from the board".
  function quietButton(text, onClick) {
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'next-alt';
    button.textContent = text;
    button.addEventListener('click', onClick);
    return button;
  }

  // The number a task of this app's own has, for the addresses that take one.
  //
  // A row's id names where it came from ("local:12"), and only the number
  // after the colon addresses a task of this app's own.
  function pkOf(task) {
    var id = task && typeof task.id === 'string' ? task.id : '';
    var parts = id.split(':');
    return parts.length > 1 ? parts[parts.length - 1] : id;
  }

  // What the form holds, in the shape the checker wants.
  function readForm(form) {
    var field = function (name) {
      return form.querySelector('[name="' + name + '"]');
    };
    var text = function (name) {
      var input = field(name);
      return input ? input.value : '';
    };
    var tags = text('tags').split(',').map(function (tag) { return tag.trim(); }).filter(Boolean);
    var certificate = field('certificate');
    return {
      title: text('title'),
      description: text('description'),
      team: text('team'),
      tags: tags,
      minutes: Number(text('minutes')),
      capacity: Number(text('capacity')),
      points: Number(text('points')),
      good_first: !!(field('good_first') && field('good_first').checked),
      due_on: text('due_on'),
      certificate: certificate && certificate.value ? certificate.value : null,
      url: text('url'),
    };
  }

  // What the server says about the claim limit: how many tasks a day (0: none),
  // whether another ordinary task can be taken now, and its own sentence when
  // not. The server counts; nothing is worked out here. A server that says
  // nothing of a limit gives none.
  function limitOf(data) {
    var said = data && data.claim_limit;
    if (!said || typeof said !== 'object') return null;
    var reason = typeof said.reason === 'string' ? said.reason : '';
    return {
      perDay: typeof said.per_day === 'number' && said.per_day > 0 ? said.per_day : 0,
      // Without the server's sentence there is nothing to tell the person, so
      // nothing is closed to them.
      reached: said.can_claim === false && reason !== '',
      reason: reason,
    };
  }

  // A web address in a run of text, and what ends a sentence and not an address.
  // The same two rules as the task's page (`linked` in dashboard_tags.py).
  var ADDRESS = /https?:\/\/[^\s<>"']+/gi;
  var AFTER = /[.,;:!?)\]}]+$/;

  // Put text in a node with its web addresses made links, and nothing else made
  // of it: the words go in as text, and only an http or https address becomes a
  // link, in a tab of its own. Text with no address is set as it always was.
  function linked(node, text) {
    text = String(text);
    var last = 0;
    var found;
    var any = false;
    ADDRESS.lastIndex = 0;
    while ((found = ADDRESS.exec(text))) {
      var address = found[0].replace(AFTER, '');
      if (!/^https?:\/\/[^/]/i.test(address)) continue;
      any = true;
      if (found.index > last) node.appendChild(document.createTextNode(text.slice(last, found.index)));
      var a = document.createElement('a');
      a.href = address;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = address;
      node.appendChild(a);
      last = found.index + address.length;
    }
    if (!any) { node.textContent = text; return; }
    if (last < text.length) node.appendChild(document.createTextNode(text.slice(last)));
  }

  customElements.define('volkit-do-this-next', class extends HTMLElement {
    connectedCallback() {
      var host = this;
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once.
      if (this.started) return;
      this.started = true;
      this.tasks = [];
      this.boardTasks = [];
      this.canEdit = false;
      this.help = null;
      this.limit = null;
      this.editing = null;
      this.fresh = null;
      this.expanded = false;
      this.listId = 'volkit-next-list-' + (++COUNT);
      this.schemaPromise = null;
      this.status = document.createElement('p');
      this.status.className = 'next-status';
      this.status.setAttribute('role', 'status');
      this.section = this.closest('.next-section');
      this.dialog = this.section ? this.section.querySelector('#next-dialog') : null;
      this.form = this.dialog ? this.dialog.querySelector('#next-form') : null;
      this.confirm = this.form ? this.form.querySelector('[data-next-confirm]') : null;
      this.wire();
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the tasks
        // that are coming: the page does not jump when they arrive.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        return kit.getJSON(host, '/api/tasks/');
      }).then(function (data) {
        host.take(data);
        host.paint();
      }).catch(function () {
        // The line takes the placeholder's place: the card is not still waiting.
        host.replaceChildren(host.status);
        host.removeAttribute('aria-busy');
        host.say('The tasks could not be loaded.', true);
      });
    }

    // What the server said: the two lists, whether this person may change the
    // local one, and who to ask for help.
    //
    // The board's tasks are read-only and are kept in their own list, so a
    // reader is never shown one for the other. A task that was just saved is
    // the one the eye goes to.
    take(data, focus) {
      this.canEdit = !!(data && data.can_edit);
      this.help = (data && data.help) || null;
      this.tasks = (data && Array.isArray(data.tasks)) ? data.tasks : [];
      this.certificates = (data && Array.isArray(data.certificates)) ? data.certificates : [];
      this.boardTasks = (data && Array.isArray(data.board_tasks)) ? data.board_tasks : [];
      // Where the board is: the address a volunteer picks another task from.
      // The board owns the tasks, so the link points there. No address, no link.
      this.board = (data && typeof data.board_url === 'string' && /^https:\/\//i.test(data.board_url))
        ? data.board_url : '';
      this.limit = limitOf(data);
      this.fresh = (focus && focus.id) ? focus.id : null;
    }

    // Whether the claim limit keeps the reader from taking this row now. The
    // limit is on ordinary tasks, the board's and this app's own together; an
    // event's step is outside it, and the server says which rows those are.
    limited(task, isBoard) {
      if (!this.limit || !this.limit.reached) return false;
      return isBoard || task.claim_limited !== false;
    }

    // The limit, said before anyone meets it: one quiet line above the lists.
    // With no limit for the day there is no line.
    limitLine() {
      var line = document.createElement('p');
      line.className = 'next-limit';
      var n = this.limit.perDay;
      line.textContent = 'You can take ' + n + (n === 1 ? ' task' : ' tasks') + ' a day.';
      return line;
    }

    // A claim or a letting go changes what the limit says, and only the server
    // counts: it is asked again, and only its word on the limit is taken, so
    // the rows stay as the person left them. A server that never spoke of a
    // limit is not asked.
    refreshLimit() {
      var host = this;
      if (!this.limit) return;
      this.kit.getJSON(this, '/api/tasks/')
        .then(function (data) {
          host.limit = limitOf(data);
          host.paint();
        })
        .catch(function () { /* The limit stays as it was last said. */ });
    }

    // The two lists, each under its own heading.
    //
    // The board's tasks come first: they are the tasks a volunteer is given.
    // This app's own list comes after, under a heading of its own, so an
    // urgent task added here is never mistaken for one of the board's.
    paint() {
      var held = this.heldFocus();
      this.draw();
      if (held) this.returnFocus(held);
    }

    // The control that has the keyboard now, if it is one of the list's: drawing
    // the list again takes it off the page.
    heldFocus() {
      var active = document.activeElement;
      if (!active || !this.contains(active)) return null;
      var row = active.closest('[data-task]');
      return { task: row && row.getAttribute('data-task'), cls: active.className, text: active.textContent };
    }

    // Back to the same control; where the press changed it, to another of the same
    // row; where the row is gone, to the list's first.
    returnFocus(held) {
      var rows = Array.prototype.slice.call(this.querySelectorAll('[data-task]'));
      var row = rows.filter(function (one) { return one.getAttribute('data-task') === held.task; })[0];
      var all = Array.prototype.slice.call((row || this).querySelectorAll('button, a'))
        .filter(function (one) { return !one.disabled; });
      var same = all.filter(function (one) { return one.className === held.cls; });
      var target = same.filter(function (one) { return one.textContent === held.text; })[0]
        || same[0] || all[0];
      if (!target) {
        target = this.status;
        target.tabIndex = -1;
      }
      target.focus({ preventScroll: true });
    }

    draw() {
      var host = this;
      if (!this.boardTasks.length && !this.tasks.length) {
        var empty = document.createElement('p');
        empty.className = 'next-empty';
        empty.textContent = this.canEdit
          ? 'There is no task yet. Add one.'
          : this.dataset.board === 'down'
            ? 'No task to show while the task board can\u2019t be reached.'
            : 'There is no task yet.';
        this.replaceChildren(empty, this.status);
        if (this.kit) this.kit.busy(this, false);
        return;
      }
      // The task that was just saved is on top of the list. If it is not among
      // the ones on show, the list opens: it is there to be read.
      if (this.fresh && !this.split(this.tasks, false).shown.some(function (task) { return task.id === host.fresh; })) {
        this.expanded = true;
      }
      var parts = [];
      if (this.limit && this.limit.perDay) parts.push(this.limitLine());
      if (this.boardTasks.length) {
        parts.push(this.group('From the task board', this.boardTasks, true));
      }
      if (this.tasks.length) {
        parts.push(this.group('Added here', this.tasks, false));
      }
      var waiting = this.waitingCount();
      if (waiting) parts.push(this.moreButton());
      if (this.help) parts.push(this.helpLine());
      parts.push(this.status);
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.fresh = null;
    }

    // How many tasks are waiting behind the ones on show.
    //
    // It is the count of the tasks that are hidden, and it is counted from the
    // groups themselves: each group keeps some of its tasks back (split), and
    // the number is those. A group that shows all of its tasks adds nothing.
    waitingCount() {
      return this.split(this.boardTasks, true).rest.length + this.split(this.tasks, false).rest.length;
    }

    // Whether the reader holds this task and has not finished it: their own
    // claim, never somebody else's.
    holds(task, isBoard) {
      return isBoard ? !!(task.claim && task.claim.mine && !task.claim.done)
        : !!(task.claimed && !task.completed);
    }

    // A group's tasks in two parts: the ones on show, and the rest behind
    // "Read more". A task the reader holds and has not finished is always on
    // show, however many there are: it is their own work, and it is never
    // folded away. A group where they hold nothing shows its first VISIBLE.
    // Each part keeps the order the server gave.
    split(tasks, isBoard) {
      var host = this;
      var held = tasks.filter(function (task) { return host.holds(task, isBoard); });
      if (held.length >= VISIBLE) {
        return { shown: held, rest: tasks.filter(function (task) { return !host.holds(task, isBoard); }) };
      }
      return { shown: tasks.slice(0, VISIBLE), rest: tasks.slice(VISIBLE) };
    }

    // One group of tasks under a heading of its own.
    //
    // Each group shows one task to begin with (and every task the reader holds),
    // and the rest is one click away.
    // The board's task is a fact, read here and acted on there; this app's own
    // task is claimed here.
    group(label, tasks, isBoard) {
      var host = this;
      var box = document.createElement('section');
      box.className = 'next-group' + (isBoard ? ' next-group-board' : ' next-group-local');
      var heading = document.createElement('h3');
      heading.className = 'next-group-label';
      heading.textContent = label;
      box.appendChild(heading);
      var list = document.createElement('div');
      list.className = 'next-list';
      if (!isBoard) list.id = this.listId;
      var shown = document.createElement('div');
      shown.className = 'vk-list-rows';
      shown.setAttribute('role', 'list');
      var parts = this.split(tasks, isBoard);
      parts.shown.forEach(function (task) {
        shown.appendChild(host.item(task, isBoard));
      });
      list.appendChild(shown);
      if (parts.rest.length) {
        var rest = document.createElement('div');
        rest.className = 'vk-list-rest';
        var restRows = document.createElement('div');
        restRows.className = 'vk-list-rows';
        restRows.setAttribute('role', 'list');
        parts.rest.forEach(function (task) { restRows.appendChild(host.item(task, isBoard)); });
        rest.appendChild(restRows);
        if (this.expanded) rest.classList.add('vk-list-open');
        list.appendChild(rest);
      }
      box.appendChild(list);
      return box;
    }

    // The button that opens the rest of the list, and closes it again. It says
    // how many tasks are waiting.
    moreButton() {
      var host = this;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'next-alt next-more';
      button.setAttribute('aria-expanded', this.expanded ? 'true' : 'false');
      button.setAttribute('aria-controls', this.listId);
      button.textContent = this.expanded ? 'Show fewer' : 'Read more (' + this.waitingCount() + ' more)';
      button.addEventListener('click', function () {
        host.expanded = !host.expanded;
        // Every group that holds the rest of its rows opens and closes where
        // it stands: the rows are already on the page, so the list grows and
        // shrinks rather than being built again. There is more than one group
        // — the board's tasks and this app's own — so all of them open.
        var rests = host.querySelectorAll('.vk-list-rest');
        for (var i = 0; i < rests.length; i++) {
          rests[i].classList.toggle('vk-list-open', host.expanded);
        }
        button.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
        button.textContent = host.expanded ? 'Show fewer' : 'Read more (' + host.waitingCount() + ' more)';
      });
      return button;
    }

    // One task: what it is, what it takes, what it earns, and what a person can
    // do with it.
    //
    // A task from the board is a fact, not a thing this app can act on: the
    // board holds it, and it is read here and nowhere else.
    item(task, isBoard) {
      var li = document.createElement('li');
      li.setAttribute('role', 'listitem');
      li.className = 'next-item' + (isBoard ? ' next-item-board' : '');
      li.setAttribute('data-task', task.id);
      if (this.fresh === task.id) li.classList.add('next-item-new');

      var title = document.createElement('h3');
      title.className = 'next-task-title';
      title.textContent = task.title;
      li.appendChild(title);

      // What the task is: the board's own words, when it has any. The board
      // writes them as text by now, so they are read as they are.
      if (task.description) {
        var why = document.createElement('div');
        why.className = 'next-task-why';
        linked(why, task.description);
        li.appendChild(why);
      }

      var meta = document.createElement('div');
      meta.className = 'next-meta';
      if (isBoard) {
        this.boardChips(task).forEach(function (one) { meta.appendChild(one); });
      } else {
        // The editor's word that this is a place to begin: said first, on every
        // row that has it, to everyone.
        if (task.good_first === true) meta.appendChild(chip('Good first task', 'first'));
        if (task.team) meta.appendChild(chip(task.team, 'team'));
        (task.tags || []).forEach(function (tag) { meta.appendChild(chip(tag, 'tag')); });
        meta.appendChild(chip(minutes(task.minutes), 'time'));
        if (typeof task.points === 'number' && task.points > 0) meta.appendChild(chip(worth(task.points), 'points'));
        if (places(task)) meta.appendChild(chip(places(task), 'places'));
        if (task.certificate) {
          meta.appendChild(chip(task.certificate_name
            ? 'Counts toward your ' + task.certificate_name + ' certificate'
            : 'Counts toward your certificate', 'certificate'));
        }
      }
      if (meta.childNodes.length) li.appendChild(meta);

      // The day it is due, and "Overdue" beside it when the server says so. A
      // task with no date draws nothing.
      if (!isBoard && dueLabel(task.due_on)) {
        var due = document.createElement('p');
        due.className = 'next-due';
        // The clock is drawn, as on a case's row: not a character, not a picture.
        var clock = document.createElement('span');
        clock.className = 'next-due-clock';
        clock.setAttribute('aria-hidden', 'true');
        due.appendChild(clock);
        var when = document.createElement('span');
        when.className = 'next-due-day';
        when.textContent = dueLabel(task.due_on);
        due.appendChild(when);
        if (task.overdue) {
          var late = document.createElement('span');
          late.className = 'next-overdue';
          late.textContent = 'Overdue';
          due.appendChild(late);
        }
        li.appendChild(due);
      }

      // A claim of the reader's that is not finished is not held for ever.
      var until = dayLabel(task.held_until);
      if (until && (isBoard ? task.claim && task.claim.mine && !task.claim.done
        : task.claimed && !task.completed)) {
        var held = document.createElement('p');
        // Its last day is said so it is seen: past it the claim is gone, with no other word.
        held.className = 'next-note next-until' + (task.last_day ? ' next-last-day' : '');
        held.textContent = task.last_day
          ? 'Less than a day left to finish it. After that it is free for others.'
          : 'Yours until ' + until + '. After that it is free for others.';
        li.appendChild(held);
      }

      li.appendChild(isBoard ? this.boardActions(task) : this.actions(task));
      return li;
    }

    // What the board says about one of its tasks: where it is, who has it, and
    // what it is part of. These are facts, so they are quiet grey text.
    boardChips(task) {
      var chips = [];
      // What the row is, and the project it belongs to: a person sees where it
      // lives before they open it. No kind, no chip; no project, only the kind.
      if (typeof task.kind === 'string' && task.kind) {
        var kind = task.kind.charAt(0).toUpperCase() + task.kind.slice(1);
        chips.push(chip(task.project_name ? kind + ' · ' + task.project_name : kind));
      }
      if (task.status) chips.push(chip(task.status));
      // A row made from the person's own claim knows nothing of the board's assignee.
      // A row somebody has taken here is not nobody's: "Nobody yet" beside
      // "Claimed by you" would say two things, so only a real name is shown.
      if (task.assignee && task.assignee.name) {
        chips.push(chip('With ' + task.assignee.name));
      } else if (!task.not_listed && !task.claim) {
        chips.push(chip('Nobody yet'));
      }
      (task.tags || []).forEach(function (tag) { chips.push(chip(tag)); });
      if (task.story_subject) {
        chips.push(chip('Part of: ' + task.story_subject));
      }
      if (typeof task.points === 'number' && task.points > 0 && task.claim !== undefined) {
        chips.push(chip(worth(task.points), 'points'));
      }
      return chips;
    }

    // What a person can do with a task from the board. The work is done on the
    // board, so the link to it stays. Here a volunteer says they have taken it,
    // and, once the board shows it closed, that they finished it. A row from a
    // server that sends no `claim` offers nothing to press.
    boardActions(task) {
      var host = this;
      var row = document.createElement('div');
      row.className = 'next-actions';
      // Given to somebody else on the board: the "With" chip says who, and there is
      // nothing to press.
      if (task.claim === null && !task.assigned_elsewhere) {
        var claim = document.createElement('button');
        claim.type = 'button';
        claim.textContent = 'Claim this task';
        if (this.limited(task, true)) {
          // The limit is reached: the button stays, so the row reads the same,
          // and the line under it says why it cannot be pressed.
          claim.className = 'btn next-claimed next-limited';
          claim.disabled = true;
          row.appendChild(claim);
          row.appendChild(this.noteLine(this.limit.reason));
        } else {
          claim.className = 'btn next-claim';
          claim.addEventListener('click', function () { host.claimBoard(task); });
          row.appendChild(claim);
        }
      } else if (task.claim && task.claim.mine && task.claim.done) {
        var finished = document.createElement('span');
        finished.className = 'next-done-note';
        finished.textContent = 'Done';
        row.appendChild(finished);
      } else if (task.claim && task.claim.mine) {
        var yours = document.createElement('button');
        yours.type = 'button';
        yours.className = 'btn next-claimed';
        yours.textContent = 'Claimed by you';
        yours.disabled = true;
        row.appendChild(yours);
        var letGo = quietButton('Let it go', function () { host.releaseBoard(task); });
        letGo.classList.add('next-release');
        row.appendChild(letGo);
        var finish = document.createElement('button');
        finish.type = 'button';
        finish.className = 'btn next-done';
        finish.textContent = 'I finished it';
        finish.addEventListener('click', function () { host.finishBoard(task); });
        row.appendChild(finish);
      } else if (task.claim) {
        var held = document.createElement('span');
        held.className = task.claim.done ? 'next-done-note' : 'next-taken';
        var who = task.claim.holder || 'another volunteer';
        held.textContent = task.claim.done ? 'Done by ' + who : 'Held by ' + who;
        row.appendChild(held);
      }
      if (task.not_listed && task.claim && task.claim.mine && !task.claim.done) {
        // The board lists open work only, so this is no longer in its list. It may be
        // closed: the press asks the board, and only a closed item earns the points.
        var unlisted = document.createElement('p');
        unlisted.className = 'next-note next-unlisted';
        unlisted.textContent = 'The board no longer lists this as open. Press "I finished it" and the board is checked.';
        row.appendChild(unlisted);
      }
      if (task.note && !(this.limited(task, true) && task.note === this.limit.reason)) {
        row.appendChild(this.noteLine(task.note));
      }
      // The task's own page on the board, when the board gave us one.
      var where = task.url || this.board;
      if (where) {
        var open = document.createElement('a');
        open.className = 'next-alt next-board-link';
        open.href = where;
        // The board is another place: it opens in a tab of its own, and the
        // dashboard stays where the person left it.
        open.target = '_blank';
        open.rel = 'noopener noreferrer';
        open.textContent = 'Open it on the task board';
        row.appendChild(open);
      }
      return row;
    }

    actions(task) {
      var host = this;
      var row = document.createElement('div');
      row.className = 'next-actions';
      // Why the claim button cannot be pressed, when the limit is the reason.
      var closed = '';

      if (task.claimed) {
        var done = document.createElement('button');
        done.type = 'button';
        done.className = 'btn next-claimed';
        done.textContent = 'Claimed by you';
        done.disabled = true;
        row.appendChild(done);
        if (!task.completed) {
          // A task that is done stays done: only an open one can be let go.
          var release = quietButton('Let it go', function () { host.release(task); });
          release.classList.add('next-release');
          row.appendChild(release);
          var finish = document.createElement('button');
          finish.type = 'button';
          finish.className = 'btn next-done';
          finish.textContent = 'I finished it';
          finish.addEventListener('click', function () { host.complete(task); });
          row.appendChild(finish);
        } else {
          var finished = document.createElement('span');
          finished.className = 'next-done-note';
          finished.textContent = 'Done';
          row.appendChild(finished);
          // A done marked by mistake can be taken back; the task stays the holder's.
          var undo = quietButton('undo done', function () { host.undo(task); });
          undo.classList.add('next-undo');
          row.appendChild(undo);
        }
      } else if (task.claimed_by) {
        // Somebody else has it: there is nothing to press. It is a fact, so it
        // is quiet grey text where the button was.
        // Once it is done, everyone is told so, with the name of who did it.
        if (task.completed) {
          var name = task.completed_by && task.completed_by.name;
          var did = document.createElement('span');
          did.className = 'next-done-note';
          did.textContent = name ? 'Done by ' + name : 'Done';
          row.appendChild(did);
        } else {
          var taken = document.createElement('span');
          taken.className = 'next-taken';
          taken.textContent = 'Taken by ' + (task.claimed_by.name || 'another volunteer');
          row.appendChild(taken);
        }
      } else {
        var claim = document.createElement('button');
        claim.type = 'button';
        if (task.full) {
          // Every place is taken: the button stays, so the row reads the same,
          // and says why it cannot be pressed.
          claim.className = 'btn next-claimed next-full';
          claim.textContent = 'Full';
          claim.disabled = true;
        } else if (this.limited(task, false)) {
          // The limit is reached: the button stays and cannot be pressed, and
          // the line under the row's controls says why.
          claim.className = 'btn next-claimed next-limited';
          claim.textContent = 'Claim this task';
          claim.disabled = true;
          closed = this.limit.reason;
        } else {
          claim.className = 'btn next-claim';
          claim.textContent = 'Claim this task';
          claim.addEventListener('click', function () { host.claim(task); });
        }
        row.appendChild(claim);
        // The board is where the other tasks are: the volunteer is told where
        // to look, and the link is only there when the board has an address.
        if (this.board) {
          var other = document.createElement('a');
          other.className = 'next-alt next-other';
          other.href = this.board;
          other.target = '_blank';
          other.rel = 'noopener noreferrer';
          other.textContent = 'or pick another from the board';
          row.appendChild(other);
        }
      }

      // What the server said about a press it refused, in the row that was pressed.
      if (closed) row.appendChild(this.noteLine(closed));
      if (task.note && task.note !== closed) row.appendChild(this.noteLine(task.note));

      // An event's step: where its work is done, the link the events card gives
      // it, under the same words. It opens in its own tab.
      var step = task.step_link;
      if (step && typeof step.url === 'string' && /^https:\/\/\S+$/i.test(step.url) && step.label) {
        var go = document.createElement('a');
        go.className = 'next-alt';
        go.href = step.url;
        go.target = '_blank';
        go.rel = 'noopener noreferrer';
        go.textContent = step.label;
        if (task.title) go.setAttribute('aria-label', step.label + ': ' + task.title);
        row.appendChild(go);
      }

      // The task's own page: what it is, how long it takes, what it earns, and
      // who holds it. The board is one click from there.
      if (task.page_url) {
        var open = document.createElement('a');
        open.className = 'next-alt';
        open.href = task.page_url;
        open.rel = 'noopener';
        open.textContent = 'open the task';
        // Every row has the same words; the task's name tells them apart.
        if (task.title) open.setAttribute('aria-label', 'open the task: ' + task.title);
        row.appendChild(open);
      }

      // The editor's own controls, on a row of their own: they are not the
      // volunteer's actions, and they sit apart from them.
      if (this.canEdit) {
        var edit = document.createElement('span');
        edit.className = 'next-item-edit';
        var change = quietButton('Edit this task', function () { host.openForm(task); });
        change.setAttribute('aria-label', 'Edit this task: ' + task.title);
        edit.appendChild(change);
        var remove = quietButton('Delete this task', function () {
          host.openForm(task);
          host.askDelete();
        });
        remove.classList.add('next-remove');
        remove.setAttribute('aria-label', 'Delete this task: ' + task.title);
        edit.appendChild(remove);
        row.appendChild(edit);
      }

      return row;
    }

    // What the server said about a press the row could not finish. It is in the
    // row that was pressed, so it is read where the eye is; the status line at
    // the foot of the card says it too, for a screen reader.
    noteLine(text) {
      var note = document.createElement('p');
      note.className = 'next-note';
      note.textContent = text;
      return note;
    }

    // A refusal for the day's or the week's limit is about the person, not the
    // row: once they let a task go it is no longer true, so it leaves every row.
    forgetLimit() {
      this.boardTasks.concat(this.tasks).forEach(function (one) {
        if (!one.limited) return;
        one.limited = false;
        one.note = '';
      });
    }

    // The server refused a claim for the limit, so the limit is reached now,
    // whatever the page last heard: every row it holds back says so. Only where
    // the server speaks of the limit at all, so it can say when it is over.
    reach(reason) {
      if (!this.limit) return;
      this.limit.reached = true;
      this.limit.reason = reason;
    }

    // The callout at the bottom of the card: who to ask, and where.
    helpLine() {
      var help = this.help;
      var box = document.createElement('p');
      box.className = 'next-help';
      box.appendChild(document.createTextNode('Stuck or not sure? Ask '));
      var who = document.createElement('strong');
      who.textContent = help.name ? '@' + help.name : 'the team';
      if (help.chat_url && /^https:\/\//i.test(help.chat_url)) {
        var link = document.createElement('a');
        link.href = help.chat_url;
        link.rel = 'noopener';
        link.textContent = who.textContent;
        box.appendChild(link);
      } else {
        box.appendChild(who);
      }
      box.appendChild(document.createTextNode(' in the team chat. It knows the cases, the board, and who does what.'));
      return box;
    }

    claim(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.say('Claiming the task…');
      this.kit.request(this, 'POST', '/api/tasks/' + pkOf(task) + '/claim/', {})
        .then(function () {
          task.pending = false;
          task.claimed = true;
          task.taken = (task.taken || 0) + 1;
          task.full = false;
          task.note = '';
          task.limited = false;
          host.say('The task is yours.');
          host.paint();
          if (task.claim_limited !== false) host.refreshLimit();
        })
        .catch(function (error) {
          task.pending = false;
          // The reason is said twice: in the row that was pressed, where the
          // person is looking, and in the status line.
          task.note = '';
          task.limited = false;
          if (error.status === 429 && error.data && error.data.detail) {
            task.note = String(error.data.detail);
            task.limited = true;
            host.reach(task.note);
            host.say(task.note, true);
          } else if (error.status === 409 && task.capacity > 1) {
            // The last place went while the page was open: only counts are told,
            // and the row's own button turns to "Full".
            task.full = true;
            if (error.data && typeof error.data.taken === 'number') task.taken = error.data.taken;
            host.say('This task is full.', true);
          } else if (error.status === 409) {
            // Somebody else has it. The server says who, and the row says so too.
            var who = error.data && error.data.claimed_by ? error.data.claimed_by.name : '';
            task.claimed_by = { name: who };
            host.say('Taken by ' + (who || 'another volunteer') + '.', true);
          } else if (error.status === 403) {
            task.note = 'You cannot claim this task.';
            host.say(task.note, true);
          } else {
            task.note = 'The task was not claimed. Try again in a moment.';
            host.say('The task was not claimed.', true);
          }
          host.paint();
        });
    }

    // Take a task of the board on. The server decides: it must show the board's
    // item open, and nobody else may hold it.
    claimBoard(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.say('Claiming the task…');
      this.kit.request(this, 'POST', '/api/board-claims/', { id: task.id })
        .then(function (answer) {
          task.pending = false;
          var data = answer && answer.data ? answer.data : {};
          task.claim = { id: data.id, holder: data.holder || '', mine: true, done: !!data.done };
          task.note = '';
          task.limited = false;
          host.say('The task is yours.');
          host.paint();
          host.refreshLimit();
        })
        .catch(function (error) {
          task.pending = false;
          task.limited = false;
          if (error.status === 429 && error.data && error.data.detail) {
            task.note = String(error.data.detail);
            task.limited = true;
            host.reach(task.note);
            host.say(task.note, true);
          } else if (error.status === 409) {
            var who = error.data && error.data.holder ? error.data.holder : '';
            task.claim = { id: null, holder: who, mine: false, done: false };
            task.note = '';
            host.say('Taken by ' + (who || 'another volunteer') + '.', true);
          } else if (error.status === 404) {
            task.note = 'The board does not show this as open any more.';
            host.say('The task was not claimed.', true);
          } else {
            task.note = 'The task was not claimed. Try again in a moment.';
            host.say('The task was not claimed.', true);
          }
          host.paint();
        });
    }

    // "I finished it": the server asks the board. Only a task the board shows
    // closed earns the points.
    finishBoard(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.say('Asking the board…');
      this.kit.request(this, 'POST', '/api/board-claims/' + task.claim.id + '/done/', {})
        .then(function (answer) {
          task.pending = false;
          var data = answer && answer.data ? answer.data : {};
          task.claim.done = true;
          task.note = '';
          host.say(typeof data.points === 'number' && data.points > 0
            ? 'Done. ' + worth(data.points).replace('Worth', 'You earned') + '.'
            : 'Done.');
          host.paint();
          // The points beside the name are older than this finish: the bar reads them again.
          host.kit.changed('points', task.id);
        })
        .catch(function (error) {
          task.pending = false;
          if (error.status === 409) {
            task.note = 'The board still shows it open.';
            host.say('The board still shows it open.', true);
          } else if (error.status === 503) {
            task.note = 'The board could not be reached. Nothing was awarded. Try again in a moment.';
            host.say('The board could not be reached.', true);
          } else {
            host.say('The task was not marked as done.', true);
          }
          host.paint();
        });
    }

    // Let go of a task of the board that is not finished.
    releaseBoard(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.kit.request(this, 'DELETE', '/api/board-claims/' + task.claim.id + '/', {})
        .then(function () {
          task.pending = false;
          task.claim = null;
          task.held_until = null;
          task.last_day = false;
          task.note = '';
          host.forgetLimit();
          // A row made from the claim is not in the board's open list, so once it is
          // let go there is nothing left to show.
          if (task.not_listed) {
            host.boardTasks = host.boardTasks.filter(function (one) { return one !== task; });
          }
          host.say('The task is free again.');
          host.paint();
          host.refreshLimit();
        })
        .catch(function (error) {
          task.pending = false;
          if (error.status === 409) {
            task.claim.done = true;
            host.say('The task is done and stays done.', true);
            host.paint();
          } else {
            host.say('The task was not let go.', true);
          }
        });
    }

    complete(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.say('Marking the task as done…');
      this.kit.request(this, 'POST', '/api/tasks/' + pkOf(task) + '/complete/', {})
        .then(function () {
          task.pending = false;
          task.completed = true;
          task.overdue = false;
          task.done_count = (task.done_count || 0) + 1;
          host.say('The task is done.');
          host.paint();
          host.kit.changed('points', task.id);
        })
        .catch(function (error) {
          task.pending = false;
          host.say(error.status === 403 ? 'You cannot mark this task as done.' : 'The task was not marked as done.', true);
        });
    }

    undo(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.kit.request(this, 'DELETE', '/api/tasks/' + pkOf(task) + '/complete/', {})
        .then(function () {
          task.pending = false;
          task.completed = false;
          task.completed_by = null;
          task.overdue = !!task.past_due;
          task.done_count = Math.max(0, (task.done_count || 0) - 1);
          host.say('The task is not marked as done any more.');
          host.paint();
          host.kit.changed('points', task.id);
        })
        .catch(function (error) {
          task.pending = false;
          host.say(error.status === 403 ? 'You cannot undo this.' : 'The task was not changed.', true);
        });
    }

    release(task) {
      var host = this;
      if (task.pending) return;
      task.pending = true;
      this.kit.request(this, 'DELETE', '/api/tasks/' + pkOf(task) + '/claim/', {})
        .then(function () {
          task.pending = false;
          task.claimed = false;
          // The days of the claim that was let go are not those of the next one.
          task.held_until = null;
          task.last_day = false;
          task.taken = Math.max(0, (task.taken || 0) - 1);
          task.note = '';
          host.forgetLimit();
          host.say('The task is free again.');
          host.paint();
          host.refreshLimit();
        })
        .catch(function (error) {
          task.pending = false;
          if (error.status === 409) {
            host.say('The task is done and stays done.', true);
            host.paint();
          } else {
            host.say('The task was not let go.', true);
          }
        });
    }

    // The editor's form: add a task, change one, or delete one.
    wire() {
      var host = this;
      var add = this.section ? this.section.querySelector('[data-next-add]') : null;
      if (add) add.addEventListener('click', function () { host.openForm(null); });
      if (!this.form) return;
      this.form.addEventListener('submit', function (event) {
        event.preventDefault();
        host.save();
      });
      var cancel = this.form.querySelector('[data-next-cancel]');
      if (cancel) cancel.addEventListener('click', function () { host.closeForm(); });
      var close = this.form.querySelector('[data-next-close]');
      if (close) close.addEventListener('click', function () { host.closeForm(); });
      var remove = this.form.querySelector('[data-next-delete]');
      if (remove) remove.addEventListener('click', function () { host.askDelete(); });
      var yes = this.form.querySelector('[data-next-delete-yes]');
      if (yes) yes.addEventListener('click', function () { host.remove(); });
      var no = this.form.querySelector('[data-next-delete-no]');
      if (no) no.addEventListener('click', function () { host.hideConfirm(); });
      // The escape key closes the dialog on its own. This puts the form back as
      // it was, so the next time it opens it is not half a delete.
      this.dialog.addEventListener('close', function () { host.editing = null; });
      // A click on the backdrop, outside the dialog, closes it too.
      this.dialog.addEventListener('click', function (event) {
        if (event.target !== host.dialog) return;
        var box = host.dialog.getBoundingClientRect();
        var outside = event.clientX < box.left || event.clientX > box.right
          || event.clientY < box.top || event.clientY > box.bottom;
        if (outside) host.closeForm();
      });
    }

    // The form's heading, and the line under it.
    setTitle(title, sub) {
      var heading = this.dialog.querySelector('#next-dialog-title');
      if (heading) heading.textContent = title;
      var under = this.form.querySelector('[data-next-sub]');
      if (under) under.textContent = sub;
    }

    openForm(task) {
      var form = this.form;
      if (!form) return;
      this.editing = task || null;
      this.clearErrors();
      this.setTitle(task ? 'Edit the task' : 'Add a task',
        'What a volunteer is to do, and what it takes.');
      var save = form.querySelector('[data-next-save]');
      if (save) save.textContent = task ? 'Save changes' : 'Save the task';
      form.querySelector('.next-fields').hidden = false;
      form.querySelector('.next-dialog-actions').hidden = false;
      this.confirm.hidden = true;
      form.querySelector('[data-next-delete]').hidden = !task;
      var set = function (name, value) {
        var input = form.querySelector('[name="' + name + '"]');
        if (input) input.value = value;
      };
      set('title', task ? task.title : '');
      set('description', task ? task.description : '');
      set('team', task ? task.team : '');
      set('tags', task ? (task.tags || []).join(', ') : '');
      set('minutes', task ? task.minutes : 30);
      set('capacity', task ? task.capacity : 1);
      set('points', task ? task.points : 1);
      var goodFirst = form.querySelector('[name="good_first"]');
      if (goodFirst) goodFirst.checked = !!(task && task.good_first);
      set('due_on', task && task.due_on ? task.due_on : '');
      // The earliest day the picker offers: a hint, since the server decides.
      var due = form.querySelector('[name="due_on"]');
      if (due) due.min = todayHint();
      set('url', task ? task.url : '');
      this.fillCertificates(form, task ? task.certificate : null);
      this.dialog.showModal();
      var first = form.querySelector('[name="title"]');
      if (first) first.focus();
    }

    // The certificates a task can count toward, as the editor's list says them.
    // With none to choose, the field is not on the form and a task counts toward
    // none. A task that counts toward one that is no longer offered keeps it: it
    // is still a choice, so saving the form does not quietly take it away.
    fillCertificates(form, chosen) {
      var field = form.querySelector('[data-next-certificate-field]');
      var select = form.querySelector('[name="certificate"]');
      if (!field || !select) return;
      var options = [{ slug: '', name: 'No certificate' }].concat(
        (this.certificates || []).map(function (one) { return { slug: one.slug, name: one.name }; }));
      if (chosen && !options.some(function (one) { return one.slug === chosen; })) {
        options.push({ slug: chosen, name: chosen });
      }
      select.replaceChildren();
      options.forEach(function (one) {
        var option = document.createElement('option');
        option.value = one.slug;
        option.textContent = one.name;
        select.appendChild(option);
      });
      select.value = chosen || '';
      field.hidden = options.length < 2;
    }

    closeForm() {
      if (this.dialog && this.dialog.open) this.dialog.close();
      this.editing = null;
    }

    askDelete() {
      this.setTitle('Take the task off the board', 'It is deleted, or archived if anyone took it. What was finished stays on record.');
      this.form.querySelector('.next-fields').hidden = true;
      this.form.querySelector('.next-dialog-actions').hidden = true;
      this.confirm.hidden = false;
      var yes = this.form.querySelector('[data-next-delete-yes]');
      if (yes) yes.focus();
    }

    hideConfirm() {
      this.setTitle(this.editing ? 'Edit the task' : 'Add a task',
        'What a volunteer is to do, and what it takes.');
      this.form.querySelector('.next-fields').hidden = false;
      this.form.querySelector('.next-dialog-actions').hidden = false;
      this.confirm.hidden = true;
    }

    remove() {
      var host = this;
      var task = this.editing;
      if (!task || this.removing) return;
      this.removing = true;
      this.kit.request(this, 'DELETE', '/api/tasks/' + pkOf(task) + '/')
        .then(function (answer) {
          host.removing = false;
          host.closeForm();
          var archived = answer && answer.data && answer.data.archived;
          host.say(archived ? 'The task was archived. What was finished stays on record.'
                            : 'The task was deleted.');
          host.reload();
        })
        .catch(function () {
          host.removing = false;
          host.notSaved('The task was not taken off the board.');
        });
    }

    save() {
      var host = this;
      if (this.saving) return;
      this.saving = true;
      var done = function () { host.saving = false; };
      var values = readForm(this.form);
      this.clearErrors();
      this.schema().then(function (schema) {
        var parsed = schema.taskSchema.safeParse(values);
        if (!parsed.success) {
          host.showErrors(schema.fieldErrors(parsed.error));
          return;
        }
        var editing = host.editing;
        var path = editing ? '/api/tasks/' + pkOf(editing) + '/' : '/api/tasks/';
        return host.kit.request(host, editing ? 'PUT' : 'POST', path, parsed.data)
          .then(function (answer) {
            host.closeForm();
            host.say(editing ? 'The task was changed.' : 'The task was added.');
            // The saved task is the one on offer, so it is there to be read.
            host.reload(answer.data);
          })
          .catch(function (error) {
            host.notSaved('The task was not saved.');
            if (error.status === 400 && error.data) host.showErrors(error.data);
          });
      }, function () {
        host.notSaved('The task was not saved. What you wrote is still here. Try again.');
      }).then(done, done);
    }

    // Said in the form as well: while the dialog is open it covers the card's own line.
    notSaved(text) {
      this.say(text, true);
      if (this.form) this.showErrors({ form: text });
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

    reload(focus) {
      var host = this;
      return this.kit.getJSON(this, '/api/tasks/')
        .then(function (data) {
          host.take(data, focus);
          host.paint();
        })
        .catch(function () {
          host.say('The tasks could not be loaded.', true);
        });
    }

    say(text, isError) {
      this.status.textContent = text;
      this.status.classList.toggle('next-status-error', !!isError);
    }
  });
})();
