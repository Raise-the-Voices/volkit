// The editor's dialog: add a task, change one, or take one off the board. It is
// on the page only for a person who may edit; without it the editor does nothing.

import { button, el } from './dom.mjs';
import { clearErrors, field, fillForm, readForm, showErrors, written } from './form.mjs';
import { pkOf } from './tasks.mjs';

var SUB = 'What a volunteer is to do, and what it takes.';

export class TaskEditor {
  // `host` is the card: it sends the requests, says what happened, and reads the
  // list again. `rules` is the address of the form's rules.
  constructor(host, section, rules) {
    this.host = host;
    this.rules = rules;
    this.editing = null;
    // Which opening of the dialog this is. It moves on when the form opens and when it
    // closes, so an answer that comes late knows the form is no longer the one it is for.
    this.turn = 1;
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
    onClick(this.form, '[data-next-cancel]', function () { self.askLeave(); });
    onClick(this.form, '[data-next-close]', function () { self.askLeave(); });
    onClick(this.form, '[data-next-delete]', function () { self.askDelete(); });
    onClick(this.form, '[data-next-delete-yes]', function () { self.remove(); });
    onClick(this.form, '[data-next-delete-no]', function () {
      self.hideConfirm();
      self.form.querySelector('[data-next-delete]').focus();
    });
    // The escape key, and a phone's back, close a dialog on their own; what was typed is asked about first.
    this.dialog.addEventListener('keydown', function (event) {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      self.askLeave();
    });
    this.dialog.addEventListener('cancel', function (event) {
      event.preventDefault();
      self.askLeave();
    });
    // However it closed, the form is put back as it was, so the next time it opens it is not half a delete.
    this.dialog.addEventListener('close', function () { self.left(); });
    // A click on the backdrop, outside the dialog, closes it too. The press has to begin
    // there: selecting text and letting go outside the dialog is a click on it as well.
    var pressed = false;
    this.dialog.addEventListener('mousedown', function (event) { pressed = onBackdrop(self.dialog, event); });
    this.dialog.addEventListener('click', function (event) {
      if (pressed && onBackdrop(self.dialog, event)) self.askLeave();
      pressed = false;
    });
  }

  // The form's heading, and the line under it.
  setTitle(title, sub) {
    var heading = this.dialog.querySelector('#next-dialog-title');
    if (heading) heading.textContent = title;
    var under = this.form.querySelector('[data-next-sub]');
    if (under) under.textContent = sub;
  }

  // The dialog holds the fields, or one question: before a delete, or before
  // what was typed is thrown away. `question` is the block that asks, or none.
  show(question) {
    this.form.querySelector('.next-fields').hidden = !!question;
    this.form.querySelector('.next-dialog-actions').hidden = !!question;
    this.confirm.hidden = question !== this.confirm;
    if (this.question) this.question.hidden = question !== this.question;
  }

  // Leave the form. With something typed and not saved it asks first.
  askLeave() {
    if (this.question && !this.question.hidden) return this.stay();
    if (written(this.form) === this.opened) return this.closeForm();
    if (!this.question) this.question = this.leaveQuestion();
    this.setTitle('Leave without saving?', 'What you wrote here is not saved.');
    this.show(this.question);
    this.question.querySelector('.next-quiet').focus();
  }

  // Back to the fields, with what was typed in them.
  stay() {
    this.hideConfirm();
    var first = field(this.form, 'title');
    if (first) first.focus();
  }

  leaveQuestion() {
    var self = this;
    var box = el('div', 'next-confirm');
    box.appendChild(el('p', 'next-confirm-text', 'Close the form? What you wrote will be lost.'));
    box.appendChild(button('btn next-danger', 'Close without saving', function () { self.closeForm(); }));
    box.appendChild(button('btn next-quiet', 'Keep writing', function () { self.stay(); }));
    this.form.appendChild(box);
    return box;
  }

  openForm(task) {
    var form = this.form;
    if (!form) return;
    this.turn += 1;
    this.editing = task || null;
    clearErrors(form);
    this.hideConfirm();
    var save = form.querySelector('[data-next-save]');
    if (save) save.textContent = task ? 'Save changes' : 'Save the task';
    form.querySelector('[data-next-delete]').hidden = !task;
    fillForm(form, task, this.host.certificates);
    this.opened = written(form);
    this.dialog.showModal();
    var first = form.querySelector('[name="title"]');
    if (first) first.focus();
  }

  closeForm() {
    if (this.dialog && this.dialog.open) this.dialog.close();
    this.left();
  }

  // The form is closed: what was in it is let go. A row somebody else changed meanwhile
  // is read again, so opening it once more gives the row as it is now.
  left() {
    this.turn += 1;
    this.editing = null;
    if (!this.outdated) return;
    this.outdated = false;
    this.host.reload();
  }

  askDelete() {
    this.setTitle('Take the task off the board', 'It is deleted, or archived if anyone took it. What was finished stays on record.');
    this.show(this.confirm);
    var yes = this.form.querySelector('[data-next-delete-yes]');
    if (yes) yes.focus();
  }

  hideConfirm() {
    this.setTitle(this.editing ? 'Edit the task' : 'Add a task', SUB);
    this.show(null);
  }

  remove() {
    var self = this;
    var host = this.host;
    var task = this.editing;
    var turn = this.turn;
    if (!task || this.removing) return;
    this.removing = true;
    host.kit.request(host, 'DELETE', '/api/tasks/' + pkOf(task) + '/')
      .then(function (answer) {
        self.removing = false;
        if (turn === self.turn) self.closeForm();
        var archived = answer && answer.data && answer.data.archived;
        host.say(archived ? 'The task was archived. What was finished stays on record.'
                          : 'The task was deleted.');
        host.reload();
      })
      .catch(function (error) {
        self.removing = false;
        self.notSaved(error.signedOut || 'The task was not taken off the board.', turn);
      });
  }

  save() {
    var self = this;
    var turn = this.turn;
    var editing = this.editing;
    // A press while this form's save is on its way does nothing; the next form's may be sent.
    if (this.saving === turn) return;
    this.saving = turn;
    var done = function () { if (self.saving === turn) self.saving = 0; };
    var values = readForm(this.form, editing);
    clearErrors(this.form);
    this.schema().then(function (schema) {
      // Closed while the rules were coming: nothing is sent, and the card says so.
      if (turn !== self.turn) {
        self.notSaved('The task was not saved.', turn);
        return;
      }
      var parsed = schema.taskSchema.safeParse(values);
      if (!parsed.success) {
        showErrors(self.form, schema.fieldErrors(parsed.error));
        return;
      }
      return self.send(parsed.data, editing, turn);
    }, function () {
      self.notSaved(turn === self.turn
        ? 'The task was not saved. What you wrote is still here. Try again.' : 'The task was not saved.', turn);
    }).then(done, done);
  }

  // `editing` and `turn` are those of the press: the form may have closed, and
  // another opened, before the answer comes.
  send(values, editing, turn) {
    var self = this;
    var host = this.host;
    var path = editing ? '/api/tasks/' + pkOf(editing) + '/' : '/api/tasks/';
    return host.kit.request(host, editing ? 'PUT' : 'POST', path, versioned(values, editing))
      .then(function (answer) {
        if (turn === self.turn) self.closeForm();
        host.say(editing ? 'The task was changed.' : 'The task was added.');
        // The saved task is the one on offer, so it is there to be read.
        host.reload(answer.data);
      })
      .catch(function (error) {
        if (error.status === 409 && error.data && error.data.detail) {
          self.changedMeanwhile(String(error.data.detail), turn);
          return;
        }
        self.notSaved(error.signedOut || 'The task was not saved.', turn);
        if (turn === self.turn && error.status === 400 && error.data) showErrors(self.form, error.data);
      });
  }

  // Somebody else changed the row while this form was open. The server says so, and what
  // to do; it is said in the form alone, over the words it is about.
  changedMeanwhile(text, turn) {
    if (turn !== this.turn) {
      this.notSaved('The task was not saved: someone changed it meanwhile.', turn);
      this.host.reload();
      return;
    }
    this.outdated = true;
    if (this.question && !this.question.hidden) this.hideConfirm();
    showErrors(this.form, { form: text });
  }

  // Said in the form as well: while the dialog is open it covers the card's own line.
  notSaved(text, turn) {
    this.host.say(text, true);
    if (!this.form || turn !== this.turn) return;
    // Asked whether to leave meanwhile: the fields come back, with the message in them.
    if (this.question && !this.question.hidden) this.hideConfirm();
    showErrors(this.form, { form: text });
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

// What is sent for a row that was there: with the version the editor read, so the server can
// refuse a save over somebody else's change. An older server gives none, and none is sent.
function versioned(values, editing) {
  if (!editing || editing.version === undefined) return values;
  return Object.assign({}, values, { version: editing.version });
}

// Whether the pointer is on the backdrop: the dialog itself is what it met, outside its box.
function onBackdrop(dialog, event) {
  if (event.target !== dialog) return false;
  var box = dialog.getBoundingClientRect();
  return event.clientX < box.left || event.clientX > box.right
    || event.clientY < box.top || event.clientY > box.bottom;
}
