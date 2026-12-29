// One task: what it is, what it takes, what it earns, and what a person can do
// with it.
//
// A task from the board is a fact, not a thing this app can act on: the
// board holds it, and it is read here and nowhere else.

import { boardActions, localActions } from './actions.mjs';
import { chip, el, linked } from './dom.mjs';
import { dayLabel, dueLabel, minutes, places, worth } from './format.mjs';
import { holds } from './tasks.mjs';

export function taskRow(host, task, isBoard) {
  var li = el('li', 'next-item' + (isBoard ? ' next-item-board' : ''));
  li.setAttribute('role', 'listitem');
  li.setAttribute('data-task', task.id);
  if (host.fresh === task.id) li.classList.add('next-item-new');
  li.appendChild(el('h3', 'next-task-title', task.title));
  // What the task is: the board's own words, when it has any. The board
  // writes them as text by now, so they are read as they are.
  if (task.description) {
    var why = el('div', 'next-task-why');
    linked(why, task.description);
    li.appendChild(why);
  }
  var chips = isBoard ? boardChips(task) : localChips(task);
  if (chips.length) {
    var meta = el('div', 'next-meta');
    chips.forEach(function (one) { meta.appendChild(one); });
    li.appendChild(meta);
  }
  if (!isBoard && dueLabel(task.due_on)) li.appendChild(dueLine(task));
  // A claim of the reader's that is not finished is not held for ever.
  if (dayLabel(task.held_until) && holds(task, isBoard)) li.appendChild(heldLine(task));
  li.appendChild(isBoard ? boardActions(host, task) : localActions(host, task));
  return li;
}

function localChips(task) {
  var chips = [];
  // The editor's word that this is a place to begin: said first, on every
  // row that has it, to everyone.
  if (task.good_first === true) chips.push(chip('Good first task', 'first'));
  if (task.team) chips.push(chip(task.team, 'team'));
  (task.tags || []).forEach(function (tag) { chips.push(chip(tag, 'tag')); });
  chips.push(chip(minutes(task.minutes), 'time'));
  if (typeof task.points === 'number' && task.points > 0) chips.push(chip(worth(task.points), 'points'));
  if (places(task)) chips.push(chip(places(task), 'places'));
  if (task.certificate) {
    chips.push(chip(task.certificate_name
      ? 'Counts toward your ' + task.certificate_name + ' certificate'
      : 'Counts toward your certificate', 'certificate'));
  }
  return chips;
}

// What the board says about one of its tasks: where it is, who has it, and
// what it is part of. These are facts, so they are quiet grey text.
function boardChips(task) {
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
  if (task.story_subject) chips.push(chip('Part of: ' + task.story_subject));
  if (typeof task.points === 'number' && task.points > 0 && task.claim !== undefined) {
    chips.push(chip(worth(task.points), 'points'));
  }
  return chips;
}

// The day it is due, and "Overdue" beside it when the server says so. A
// task with no date draws nothing.
function dueLine(task) {
  var due = el('p', 'next-due');
  // The clock is drawn, as on a case's row: not a character, not a picture.
  var clock = el('span', 'next-due-clock');
  clock.setAttribute('aria-hidden', 'true');
  due.appendChild(clock);
  due.appendChild(el('span', 'next-due-day', dueLabel(task.due_on)));
  if (task.overdue) due.appendChild(el('span', 'next-overdue', 'Overdue'));
  return due;
}

// How long the claim is held. Its last day is said so it is seen: past it the
// claim is gone, with no other word.
function heldLine(task) {
  return task.last_day
    ? el('p', 'next-note next-until next-last-day',
      'Less than a day left to finish it. After that it is free for others.')
    : el('p', 'next-note next-until',
      'Yours until ' + dayLabel(task.held_until) + '. After that it is free for others.');
}
