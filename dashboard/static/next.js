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

  // How many tasks the list shows before it is opened. A long list stretches the
  // page down; the rest is one click away.
  var VISIBLE = 3;

  // The list's own id, so the button that opens it can point at it.
  var COUNT = 0;

  // The placeholder for a task: a title, a line of what it takes, and the row
  // of chips under it. The page holds its shape while the tasks are coming.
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

  function minutes(value) {
    return 'About ' + value + (value === 1 ? ' minute' : ' minutes');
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
    var certificate = field('counts_toward_certificate');
    return {
      title: text('title'),
      description: text('description'),
      team: text('team'),
      tags: tags,
      minutes: Number(text('minutes')),
      counts_toward_certificate: certificate ? certificate.checked : false,
      url: text('url'),
    };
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
        host.replaceChildren(kit.skeleton(host, PLACEHOLDER));
        kit.busy(host, true);
        return kit.getJSON(host, '/api/tasks/');
      }).then(function (data) {
        host.take(data);
        host.paint();
      }).catch(function () {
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
      this.boardTasks = (data && Array.isArray(data.board_tasks)) ? data.board_tasks : [];
      // Where the board is: the address a volunteer picks another task from.
      // The board owns the tasks, so the link points there. No address, no link.
      this.board = (data && typeof data.board_url === 'string' && /^https:\/\//i.test(data.board_url))
        ? data.board_url : '';
      this.fresh = (focus && focus.id) ? focus.id : null;
    }

    // The two lists, each under its own heading.
    //
    // The board's tasks come first: they are the tasks a volunteer is given.
    // This app's own list comes after, under a heading of its own, so an
    // urgent task added here is never mistaken for one of the board's.
    paint() {
      var host = this;
      if (!this.boardTasks.length && !this.tasks.length) {
        var empty = document.createElement('p');
        empty.className = 'next-empty';
        empty.textContent = 'There is no task yet. Add one.';
        this.replaceChildren(empty, this.status);
        if (this.kit) this.kit.busy(this, false);
        return;
      }
      // The task that was just saved is on top of the list. If it is not among
      // the ones on show, the list opens: it is there to be read.
      if (this.fresh && !this.tasks.slice(0, VISIBLE).some(function (task) { return task.id === host.fresh; })) {
        this.expanded = true;
      }
      var parts = [];
      if (this.boardTasks.length) {
        parts.push(this.group('From the task board', this.boardTasks, true));
      }
      if (this.tasks.length) {
        parts.push(this.group('Added here', this.tasks, false));
      }
      if (this.tasks.length > VISIBLE) parts.push(this.moreButton());
      if (this.help) parts.push(this.helpLine());
      parts.push(this.status);
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.fresh = null;
    }

    // One group of tasks under a heading of its own.
    //
    // The board's tasks are all on show: they are what the volunteer is given,
    // and a long list of them is the board's own business. This app's own
    // tasks show a few to begin with, and the rest is one click away.
    group(label, tasks, isBoard) {
      var host = this;
      var box = document.createElement('section');
      box.className = 'next-group' + (isBoard ? ' next-group-board' : ' next-group-local');
      var heading = document.createElement('h3');
      heading.className = 'next-group-label';
      heading.textContent = label;
      box.appendChild(heading);
      var list = document.createElement('ul');
      list.className = 'next-list';
      if (!isBoard) list.id = this.listId;
      var shown = document.createElement('div');
      shown.className = 'vk-list-rows';
      tasks.slice(0, isBoard ? tasks.length : VISIBLE).forEach(function (task) {
        shown.appendChild(host.item(task, isBoard));
      });
      list.appendChild(shown);
      if (!isBoard && tasks.length > VISIBLE) {
        var rest = document.createElement('div');
        rest.className = 'vk-list-rest';
        var restRows = document.createElement('div');
        restRows.className = 'vk-list-rows';
        tasks.slice(VISIBLE).forEach(function (task) { restRows.appendChild(host.item(task, isBoard)); });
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
      button.textContent = this.expanded ? 'Show fewer' : 'Read all (' + this.tasks.length + ')';
      button.addEventListener('click', function () {
        host.expanded = !host.expanded;
        // The group that holds the rest of the rows opens and closes where it
        // stands: the rows are already on the page, so the list grows and
        // shrinks rather than being built again.
        var rest = host.querySelector('.vk-list-rest');
        if (rest) rest.classList.toggle('vk-list-open', host.expanded);
        button.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
        button.textContent = host.expanded ? 'Show fewer' : 'Read all (' + host.tasks.length + ')';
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
      li.className = 'next-item' + (isBoard ? ' next-item-board' : '');
      li.setAttribute('data-task', task.id);
      if (this.fresh === task.id) li.classList.add('next-item-new');

      var title = document.createElement('h3');
      title.className = 'next-task-title';
      title.textContent = task.title;
      li.appendChild(title);

      if (isBoard) {
        li.appendChild(this.boardFacts(task));
        li.appendChild(this.boardActions(task));
        return li;
      }

      var why = document.createElement('div');
      why.className = 'next-task-why';
      why.textContent = task.description;
      li.appendChild(why);

      var meta = document.createElement('div');
      meta.className = 'next-meta';
      if (task.team) meta.appendChild(chip(task.team, 'team'));
      (task.tags || []).forEach(function (tag) { meta.appendChild(chip(tag, 'tag')); });
      meta.appendChild(chip(minutes(task.minutes), 'time'));
      if (task.counts_toward_certificate) meta.appendChild(chip('Counts toward your certificate', 'certificate'));
      li.appendChild(meta);

      li.appendChild(this.actions(task));
      return li;
    }

    // What the board says about one of its tasks: where it is, who has it, and
    // what it is part of. These are facts, so they are quiet grey text.
    boardFacts(task) {
      var facts = document.createElement('div');
      facts.className = 'next-meta next-board-facts';
      if (task.status) facts.appendChild(chip(task.status));
      if (task.assignee && task.assignee.name) {
        facts.appendChild(chip('With ' + task.assignee.name));
      } else {
        facts.appendChild(chip('Nobody yet'));
      }
      (task.tags || []).forEach(function (tag) { facts.appendChild(chip(tag)); });
      if (task.story_subject) {
        facts.appendChild(chip('Part of: ' + task.story_subject));
      }
      return facts;
    }

    // What a person can do with a task from the board: open it there. The
    // board is where the task is claimed and finished, so this app does not
    // offer those here.
    boardActions(task) {
      var row = document.createElement('div');
      row.className = 'next-actions';
      if (this.board) {
        var open = document.createElement('a');
        open.className = 'next-alt next-board-link';
        open.href = this.board;
        open.rel = 'noopener';
        open.textContent = 'Open it on the task board';
        row.appendChild(open);
      }
      return row;
    }

    actions(task) {
      var host = this;
      var row = document.createElement('div');
      row.className = 'next-actions';

      if (task.claimed) {
        var done = document.createElement('button');
        done.type = 'button';
        done.className = 'btn next-claimed';
        done.textContent = 'Claimed by you';
        done.disabled = true;
        row.appendChild(done);
        var release = quietButton('release it', function () { host.release(task); });
        release.classList.add('next-release');
        row.appendChild(release);
        if (!task.completed) {
          var finish = document.createElement('button');
          finish.type = 'button';
          finish.className = 'btn next-done';
          finish.textContent = 'Mark as done';
          finish.addEventListener('click', function () { host.complete(task); });
          row.appendChild(finish);
        } else {
          var finished = document.createElement('span');
          finished.className = 'next-done-note';
          finished.textContent = 'Done';
          row.appendChild(finished);
        }
      } else if (task.claimed_by) {
        // Somebody else has it: there is nothing to press. It is a fact, so it
        // is quiet grey text where the button was.
        var taken = document.createElement('span');
        taken.className = 'next-taken';
        taken.textContent = 'Taken by ' + (task.claimed_by.name || 'another volunteer');
        row.appendChild(taken);
      } else {
        var claim = document.createElement('button');
        claim.type = 'button';
        claim.className = 'btn next-claim';
        claim.textContent = 'Claim this task';
        claim.addEventListener('click', function () { host.claim(task); });
        row.appendChild(claim);
      }

      // The task's own page: what it is, how long it takes, what it earns, and
      // who holds it. The board is one click from there.
      if (task.page_url) {
        var open = document.createElement('a');
        open.className = 'next-alt';
        open.href = task.page_url;
        open.rel = 'noopener';
        open.textContent = 'open the task';
        row.appendChild(open);
      }

      // The editor's own controls, away from the volunteer's.
      if (this.canEdit) {
        var edit = document.createElement('span');
        edit.className = 'next-item-edit';
        edit.appendChild(quietButton('Edit this task', function () { host.openForm(task); }));
        var remove = quietButton('Delete this task', function () {
          host.openForm(task);
          host.askDelete();
        });
        remove.classList.add('next-remove');
        edit.appendChild(remove);
        row.appendChild(edit);
      }

      return row;
    }

    helpLine() {
      var help = this.help;
      var line = document.createElement('p');
      line.className = 'next-help';
      line.appendChild(document.createTextNode('Stuck or not sure? Ask '));
      var who = document.createElement('strong');
      who.textContent = help.name ? '@' + help.name : 'the team';
      if (help.chat_url && /^https:\/\//i.test(help.chat_url)) {
        var link = document.createElement('a');
        link.href = help.chat_url;
        link.rel = 'noopener';
        link.textContent = who.textContent;
        line.appendChild(link);
      } else {
        line.appendChild(who);
      }
      line.appendChild(document.createTextNode(' in the team chat.'));
      return line;
    }

    claim(task) {
      var host = this;
      this.say('Claiming the task…');
      this.kit.request(this, 'POST', '/api/tasks/' + pkOf(task) + '/claim/', {})
        .then(function () {
          task.claimed = true;
          host.say('The task is yours.');
          host.paint();
        })
        .catch(function (error) {
          if (error.status === 409) {
            // Somebody else has it. The server says who, and the row says so too.
            var who = error.data && error.data.claimed_by ? error.data.claimed_by.name : '';
            task.claimed_by = { name: who };
            host.say('Taken by ' + (who || 'another volunteer') + '.', true);
          } else if (error.status === 403) {
            host.say('You cannot claim this task.', true);
          } else {
            host.say('The task was not claimed.', true);
          }
          host.paint();
        });
    }

    complete(task) {
      var host = this;
      this.say('Marking the task as done…');
      this.kit.request(this, 'POST', '/api/tasks/' + pkOf(task) + '/complete/', {})
        .then(function () {
          task.completed = true;
          host.say('The task is done.');
          host.paint();
        })
        .catch(function (error) {
          host.say(error.status === 403 ? 'You cannot mark this task as done.' : 'The task was not marked as done.', true);
        });
    }

    release(task) {
      var host = this;
      this.kit.request(this, 'DELETE', '/api/tasks/' + pkOf(task) + '/claim/', {})
        .then(function () {
          task.claimed = false;
          host.say('The task is free again.');
          host.paint();
        })
        .catch(function () {
          host.say('The task was not let go.', true);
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
      set('url', task ? task.url : '');
      var certificate = form.querySelector('[name="counts_toward_certificate"]');
      if (certificate) certificate.checked = task ? !!task.counts_toward_certificate : true;
      this.dialog.showModal();
      var first = form.querySelector('[name="title"]');
      if (first) first.focus();
    }

    closeForm() {
      if (this.dialog && this.dialog.open) this.dialog.close();
      this.editing = null;
    }

    askDelete() {
      this.setTitle('Delete the task', 'This task goes off the board for good.');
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
      if (!task) return;
      this.kit.request(this, 'DELETE', '/api/tasks/' + pkOf(task) + '/')
        .then(function () {
          host.closeForm();
          host.say('The task was deleted.');
          host.reload();
        })
        .catch(function () {
          host.say('The task was not deleted.', true);
        });
    }

    save() {
      var host = this;
      var values = readForm(this.form);
      this.schema().then(function (schema) {
        var parsed = schema.taskSchema.safeParse(values);
        if (!parsed.success) {
          host.showErrors(schema.fieldErrors(parsed.error));
          return;
        }
        host.clearErrors();
        var editing = host.editing;
        var path = editing ? '/api/tasks/' + pkOf(editing) + '/' : '/api/tasks/';
        host.kit.request(host, editing ? 'PUT' : 'POST', path, parsed.data)
          .then(function (answer) {
            host.closeForm();
            host.say(editing ? 'The task was changed.' : 'The task was added.');
            // The saved task is the one on offer, so it is there to be read.
            host.reload(answer.data);
          })
          .catch(function (error) {
            host.say('The task was not saved.', true);
            if (error.status === 400 && error.data) host.showErrors(error.data);
          });
      });
    }

    // The rules of the form, fetched the first time an editor needs them.
    schema() {
      if (!this.schemaPromise) this.schemaPromise = import(SCHEMA);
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
