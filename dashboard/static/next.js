// The "Do this next" section: the task a volunteer can pick up, what it takes,
// and what it earns. It is this app's own list, and it talks to this app's own
// backend, given as data-up.
//
// The card, the claim, the picker and the editor's form are here. The rules of
// the form live in next/schema.mjs; this file shows what the server says, and
// keeps out of the way of what a person reads.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SCHEMA = new URL('next/schema.mjs', HERE).href;
  var SLUG = 'volkit-next';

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

  function chip(text) {
    var span = document.createElement('span');
    span.className = 'next-chip';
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
      this.tasks = [];
      this.current = null;
      this.canEdit = false;
      this.help = null;
      this.editing = null;
      this.pickerOpen = false;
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
        return kit.getJSON(host, '/api/tasks/');
      }).then(function (data) {
        host.take(data);
        host.paint();
      }).catch(function () {
        host.say('The tasks could not be loaded.', true);
      });
    }

    // What the server said: the list, whether this person may change it, and who
    // to ask for help. The task on offer stays on offer, and is the server's own
    // version of it.
    take(data) {
      this.canEdit = !!(data && data.can_edit);
      this.help = (data && data.help) || null;
      this.tasks = (data && Array.isArray(data.tasks)) ? data.tasks : [];
      var onOffer = this.current ? this.current.id : null;
      this.current = this.tasks.filter(function (task) { return task.id === onOffer; })[0]
        || this.tasks[0] || null;
    }

    paint() {
      var task = this.current;
      if (!task) {
        var empty = document.createElement('p');
        empty.className = 'next-empty';
        empty.textContent = 'There is no task yet. Add one.';
        this.replaceChildren(empty, this.status);
        return;
      }
      var card = document.createElement('div');
      card.className = 'next-card';

      var title = document.createElement('div');
      title.className = 'next-task-title';
      title.textContent = task.title;
      card.appendChild(title);

      var why = document.createElement('div');
      why.className = 'next-task-why';
      why.textContent = task.description;
      card.appendChild(why);

      var meta = document.createElement('div');
      meta.className = 'next-meta';
      if (task.team) meta.appendChild(chip(task.team));
      (task.tags || []).forEach(function (tag) { meta.appendChild(chip(tag)); });
      meta.appendChild(chip(minutes(task.minutes)));
      if (task.counts_toward_certificate) meta.appendChild(chip('Counts toward your certificate'));
      card.appendChild(meta);

      card.appendChild(this.actions(task));
      if (this.tasks.length > 1) card.appendChild(this.picker(task));
      if (this.help) card.appendChild(this.helpLine());
      if (this.canEdit) card.appendChild(this.editRow(task));

      this.replaceChildren(card, this.status);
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
      } else {
        var claim = document.createElement('button');
        claim.type = 'button';
        claim.className = 'btn';
        claim.textContent = 'Claim this task';
        claim.addEventListener('click', function () { host.claim(task); });
        row.appendChild(claim);
      }

      if (task.url && /^https:\/\//i.test(task.url)) {
        var open = document.createElement('a');
        open.className = 'next-alt';
        open.href = task.url;
        open.rel = 'noopener';
        open.textContent = 'open the task';
        row.appendChild(open);
      }

      if (this.tasks.length > 1) {
        var pick = quietButton('or pick another from the board', function () {
          host.pickerOpen = !host.pickerOpen;
          host.paint();
        });
        pick.classList.add('next-pick');
        pick.setAttribute('aria-expanded', this.pickerOpen ? 'true' : 'false');
        row.appendChild(pick);
      }

      return row;
    }

    // The other tasks, to pick from: the board, in the page.
    picker(task) {
      var host = this;
      var box = document.createElement('div');
      box.className = 'next-picker';
      box.hidden = !this.pickerOpen;
      var list = document.createElement('ul');
      list.className = 'next-picker-list';
      this.tasks.forEach(function (other) {
        if (other.id === task.id) return;
        var li = document.createElement('li');
        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'next-picker-item';
        button.textContent = other.title;
        var time = document.createElement('span');
        time.className = 'next-picker-time';
        time.textContent = minutes(other.minutes);
        button.appendChild(time);
        button.addEventListener('click', function () {
          host.pickerOpen = false;
          host.current = other;
          host.paint();
        });
        li.appendChild(button);
        list.appendChild(li);
      });
      box.appendChild(list);
      return box;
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

    editRow(task) {
      var host = this;
      var row = document.createElement('div');
      row.className = 'next-edit-row';
      var edit = quietButton('Edit this task', function () { host.openForm(task); });
      edit.classList.add('next-edit');
      row.appendChild(edit);
      var remove = quietButton('Delete this task', function () {
        host.openForm(task);
        host.askDelete();
      });
      remove.classList.add('next-remove');
      row.appendChild(remove);
      return row;
    }

    claim(task) {
      var host = this;
      this.say('Claiming the task…');
      this.kit.request(this, 'POST', '/api/tasks/' + task.id + '/claim/', {})
        .then(function () {
          task.claimed = true;
          host.say('The task is yours.');
          host.paint();
        })
        .catch(function (error) {
          host.say(error.status === 403 ? 'You cannot claim this task.' : 'The task was not claimed.', true);
        });
    }

    release(task) {
      var host = this;
      this.kit.request(this, 'DELETE', '/api/tasks/' + task.id + '/claim/', {})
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
      var remove = this.form.querySelector('[data-next-delete]');
      if (remove) remove.addEventListener('click', function () { host.askDelete(); });
      var yes = this.form.querySelector('[data-next-delete-yes]');
      if (yes) yes.addEventListener('click', function () { host.remove(); });
      var no = this.form.querySelector('[data-next-delete-no]');
      if (no) no.addEventListener('click', function () { host.hideConfirm(); });
    }

    openForm(task) {
      var form = this.form;
      if (!form) return;
      this.editing = task || null;
      this.pickerOpen = false;
      this.clearErrors();
      var heading = this.dialog.querySelector('#next-dialog-title');
      if (heading) heading.textContent = task ? 'Edit the task' : 'Add a task';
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
      var heading = this.dialog.querySelector('#next-dialog-title');
      if (heading) heading.textContent = 'Delete the task';
      this.form.querySelector('.next-fields').hidden = true;
      this.form.querySelector('.next-dialog-actions').hidden = true;
      this.confirm.hidden = false;
    }

    hideConfirm() {
      var heading = this.dialog.querySelector('#next-dialog-title');
      if (heading) heading.textContent = this.editing ? 'Edit the task' : 'Add a task';
      this.form.querySelector('.next-fields').hidden = false;
      this.form.querySelector('.next-dialog-actions').hidden = false;
      this.confirm.hidden = true;
    }

    remove() {
      var host = this;
      var task = this.editing;
      if (!task) return;
      this.kit.request(this, 'DELETE', '/api/tasks/' + task.id + '/')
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
        var path = editing ? '/api/tasks/' + editing.id + '/' : '/api/tasks/';
        host.kit.request(host, editing ? 'PUT' : 'POST', path, parsed.data)
          .then(function () {
            host.closeForm();
            host.say(editing ? 'The task was changed.' : 'The task was added.');
            host.reload();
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
      Object.keys(messages).forEach(function (field) {
        var slot = form.querySelector('[data-error="' + field + '"]');
        if (!slot) return;
        var message = messages[field];
        slot.textContent = Array.isArray(message) ? message[0] : String(message);
        slot.hidden = false;
      });
    }

    clearErrors() {
      if (!this.form) return;
      this.form.querySelectorAll('[data-error]').forEach(function (slot) {
        slot.textContent = '';
        slot.hidden = true;
      });
    }

    reload() {
      var host = this;
      return this.kit.getJSON(this, '/api/tasks/')
        .then(function (data) {
          host.take(data);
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
