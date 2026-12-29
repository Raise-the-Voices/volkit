// The editor's dialog: add a task, change one, or take one off the board. It is
// on the page only for a person who may edit; without it the editor does nothing.

import { clearErrors, fillForm, readForm, showErrors } from './form.mjs';
import { pkOf } from './tasks.mjs';

var SUB = 'What a volunteer is to do, and what it takes.';

export class TaskEditor {
  // `host` is the card: it sends the requests, says what happened, and reads the
  // list again. `rules` is the address of the form's rules.
  constructor(host, section, rules) {
    this.host = host;
    this.rules = rules;
    this.editing = null;
    this.schemaPromise = null;
    this.dialog = section ? section.querySelector('#next-dialog') : null;
    this.form = this.dialog ? this.dialog.querySelector('#next-form') : null;
    this.confirm = this.form ? this.form.querySelector('[data-next-confirm]') : null;
    this.wire(section);
  }

  wire(section) {
    var self = this;
    var onClick = function (root, selector, act) {
      var node = root ? root.querySelector(selector) : null;
      if (node) node.addEventListener('click', act);
    };
    onClick(section, '[data-next-add]', function () { self.openForm(null); });
    if (!this.form) return;
    this.form.addEventListener('submit', function (event) {
      event.preventDefault();
      self.save();
    });
    onClick(this.form, '[data-next-cancel]', function () { self.closeForm(); });
    onClick(this.form, '[data-next-close]', function () { self.closeForm(); });
    onClick(this.form, '[data-next-delete]', function () { self.askDelete(); });
    onClick(this.form, '[data-next-delete-yes]', function () { self.remove(); });
    onClick(this.form, '[data-next-delete-no]', function () { self.hideConfirm(); });
    // The escape key closes the dialog on its own. This puts the form back as
    // it was, so the next time it opens it is not half a delete.
    this.dialog.addEventListener('close', function () { self.editing = null; });
    // A click on the backdrop, outside the dialog, closes it too.
    this.dialog.addEventListener('click', function (event) {
      if (event.target === self.dialog && isOutside(self.dialog, event)) self.closeForm();
    });
  }

  // The form's heading, and the line under it.
  setTitle(title, sub) {
    var heading = this.dialog.querySelector('#next-dialog-title');
    if (heading) heading.textContent = title;
    var under = this.form.querySelector('[data-next-sub]');
    if (under) under.textContent = sub;
  }

  // The dialog holds the fields or the question before a delete, never both.
  askingDelete(asking) {
    this.form.querySelector('.next-fields').hidden = asking;
    this.form.querySelector('.next-dialog-actions').hidden = asking;
    this.confirm.hidden = !asking;
  }

  openForm(task) {
    var form = this.form;
    if (!form) return;
    this.editing = task || null;
    clearErrors(form);
    this.hideConfirm();
    var save = form.querySelector('[data-next-save]');
    if (save) save.textContent = task ? 'Save changes' : 'Save the task';
    form.querySelector('[data-next-delete]').hidden = !task;
    fillForm(form, task, this.host.certificates);
    this.dialog.showModal();
    var first = form.querySelector('[name="title"]');
    if (first) first.focus();
  }

  closeForm() {
    if (this.dialog && this.dialog.open) this.dialog.close();
    this.editing = null;
  }

  askDelete() {
    this.setTitle('Take the task off the board', 'It is deleted, or archived if anyone took it. What was finished stays on record.');
    this.askingDelete(true);
    var yes = this.form.querySelector('[data-next-delete-yes]');
    if (yes) yes.focus();
  }

  hideConfirm() {
    this.setTitle(this.editing ? 'Edit the task' : 'Add a task', SUB);
    this.askingDelete(false);
  }

  remove() {
    var self = this;
    var host = this.host;
    var task = this.editing;
    if (!task || this.removing) return;
    this.removing = true;
    host.kit.request(host, 'DELETE', '/api/tasks/' + pkOf(task) + '/')
      .then(function (answer) {
        self.removing = false;
        self.closeForm();
        var archived = answer && answer.data && answer.data.archived;
        host.say(archived ? 'The task was archived. What was finished stays on record.'
                          : 'The task was deleted.');
        host.reload();
      })
      .catch(function () {
        self.removing = false;
        self.notSaved('The task was not taken off the board.');
      });
  }

  save() {
    var self = this;
    if (this.saving) return;
    this.saving = true;
    var done = function () { self.saving = false; };
    var values = readForm(this.form);
    clearErrors(this.form);
    this.schema().then(function (schema) {
      var parsed = schema.taskSchema.safeParse(values);
      if (!parsed.success) {
        showErrors(self.form, schema.fieldErrors(parsed.error));
        return;
      }
      return self.send(parsed.data);
    }, function () {
      self.notSaved('The task was not saved. What you wrote is still here. Try again.');
    }).then(done, done);
  }

  send(values) {
    var self = this;
    var host = this.host;
    var editing = this.editing;
    var path = editing ? '/api/tasks/' + pkOf(editing) + '/' : '/api/tasks/';
    return host.kit.request(host, editing ? 'PUT' : 'POST', path, values)
      .then(function (answer) {
        self.closeForm();
        host.say(editing ? 'The task was changed.' : 'The task was added.');
        // The saved task is the one on offer, so it is there to be read.
        host.reload(answer.data);
      })
      .catch(function (error) {
        self.notSaved('The task was not saved.');
        if (error.status === 400 && error.data) showErrors(self.form, error.data);
      });
  }

  // Said in the form as well: while the dialog is open it covers the card's own line.
  notSaved(text) {
    this.host.say(text, true);
    if (this.form) showErrors(this.form, { form: text });
  }

  // The rules of the form, fetched the first time an editor needs them.
  schema() {
    var self = this;
    if (!this.schemaPromise) {
      // A browser may remember that an address failed, so a retry has its own.
      var url = this.schemaFails ? this.rules + '?retry=' + this.schemaFails : this.rules;
      this.schemaPromise = import(url).catch(function (error) {
        // A failed fetch is forgotten: the next press of Save tries again.
        self.schemaPromise = null;
        self.schemaFails = (self.schemaFails || 0) + 1;
        throw error;
      });
    }
    return this.schemaPromise;
  }
}

function isOutside(dialog, event) {
  var box = dialog.getBoundingClientRect();
  return event.clientX < box.left || event.clientX > box.right
    || event.clientY < box.top || event.clientY > box.bottom;
}
