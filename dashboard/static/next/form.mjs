// The editor's form as fields: what is put in them, what is read out of them,
// and the messages under the ones that are wrong. The rules are in schema.mjs.

import { el } from './dom.mjs';
import { todayHint } from './format.mjs';

export function field(form, name) {
  return form.querySelector('[name="' + name + '"]');
}

// The words of a list, typed with commas between them. A list nobody touched goes back as it
// was: one of its own words may hold a comma, and splitting it would make two of it.
function listed(text, kept) {
  if (kept && text === kept.join(', ')) return kept.slice();
  return text.split(',').map(function (word) { return word.trim(); }).filter(Boolean);
}

// What the form holds, in the shape the checker wants. `task` is the one being changed.
export function readForm(form, task) {
  var text = function (name) {
    var input = field(form, name);
    return input ? input.value : '';
  };
  var goodFirst = field(form, 'good_first');
  return {
    title: text('title'),
    description: text('description'),
    team: text('team'),
    tags: listed(text('tags'), task && task.tags),
    minutes: Number(text('minutes')),
    capacity: Number(text('capacity')),
    points: Number(text('points')),
    good_first: !!(goodFirst && goodFirst.checked),
    due_on: text('due_on'),
    certificate: text('certificate') || null,
    url: text('url'),
  };
}

// What is in the fields now, as one string: two that are equal say that nothing was typed between.
export function written(form) {
  return JSON.stringify(Array.prototype.map.call(form.querySelectorAll('[name]'), function (input) {
    return input.type === 'checkbox' ? input.checked : input.value;
  }));
}

// The task's own values, or a new task's.
export function fillForm(form, task, certificates) {
  var values = task || { title: '', description: '', team: '', minutes: 30, capacity: 1, points: 1, url: '' };
  var set = function (name, value) {
    var input = field(form, name);
    if (input) input.value = value;
  };
  ['title', 'description', 'team', 'minutes', 'capacity', 'points', 'url'].forEach(function (name) {
    set(name, values[name]);
  });
  set('tags', (values.tags || []).join(', '));
  set('due_on', values.due_on || '');
  var goodFirst = field(form, 'good_first');
  if (goodFirst) goodFirst.checked = !!values.good_first;
  // The earliest day the picker offers: a hint, since the server decides.
  var due = field(form, 'due_on');
  if (due) due.min = todayHint();
  fillCertificates(form, certificates || [], values.certificate);
}

// The certificates a task can count toward, as the editor's list says them.
// With none to choose, the field is not on the form and a task counts toward
// none. A task that counts toward one that is no longer offered keeps it: it
// is still a choice, so saving the form does not quietly take it away.
function fillCertificates(form, certificates, chosen) {
  var box = form.querySelector('[data-next-certificate-field]');
  var select = field(form, 'certificate');
  if (!box || !select) return;
  var options = [{ slug: '', name: 'No certificate' }].concat(certificates);
  if (chosen && !options.some(function (one) { return one.slug === chosen; })) {
    options.push({ slug: chosen, name: chosen });
  }
  select.replaceChildren();
  options.forEach(function (one) {
    var option = el('option', '', one.name);
    option.value = one.slug;
    select.appendChild(option);
  });
  select.value = chosen || '';
  box.hidden = options.length < 2;
}

export function showErrors(form, messages) {
  var first = null;
  Object.keys(messages).forEach(function (name) {
    var slot = form.querySelector('[data-error="' + name + '"]');
    if (!slot) return;
    var message = messages[name];
    slot.hidden = false;
    slot.textContent = Array.isArray(message) ? message[0] : String(message);
    var input = field(form, name);
    if (!input) return;
    input.setAttribute('aria-invalid', 'true');
    if (!first) first = input;
  });
  // The person is sent to the field that is wrong, not left to find it.
  if (first) first.focus();
}

export function clearErrors(form) {
  form.querySelectorAll('[data-error]').forEach(function (slot) {
    slot.textContent = '';
    slot.hidden = true;
  });
  form.querySelectorAll('[aria-invalid]').forEach(function (input) {
    input.removeAttribute('aria-invalid');
  });
}
