// What the server said about the tasks, and the rules for which are on show.
// Nothing here touches the page.

import { limitOf } from './limit.mjs';

// How many tasks of each kind are shown before the rest is opened. One of
// each kind is enough to show what a task looks like: the board's, and this
// app's own. The rest is one click away.
export var VISIBLE = 1;

function listOf(value) {
  return Array.isArray(value) ? value : [];
}

// The server's answer in the card's own names: the two lists, whether this
// person may change the local one, and who to ask for help.
//
// The board's tasks are read-only and are kept in their own list, so a
// reader is never shown one for the other.
export function readAnswer(data) {
  data = data || {};
  return {
    canEdit: !!data.can_edit,
    help: data.help || null,
    tasks: listOf(data.tasks),
    certificates: listOf(data.certificates),
    boardTasks: listOf(data.board_tasks),
    // Where the board is: the address a volunteer picks another task from.
    // The board owns the tasks, so the link points there. No address, no link.
    board: typeof data.board_url === 'string' && /^https:\/\//i.test(data.board_url)
      ? data.board_url : '',
    limit: limitOf(data),
  };
}

// The number a task of this app's own has, for the addresses that take one.
//
// A row's id names where it came from ("local:12"), and only the number
// after the colon addresses a task of this app's own.
export function pkOf(task) {
  var id = task && typeof task.id === 'string' ? task.id : '';
  var parts = id.split(':');
  return parts.length > 1 ? parts[parts.length - 1] : id;
}

// Whether the reader holds this task and has not finished it: their own
// claim, never somebody else's.
export function holds(task, isBoard) {
  return isBoard ? !!(task.claim && task.claim.mine && !task.claim.done)
    : !!(task.claimed && !task.completed);
}

// A group's tasks in two parts: the ones on show, and the rest behind
// "Read more". A task the reader holds and has not finished is always on
// show, however many there are: it is their own work, and it is never
// folded away. A group where they hold nothing shows its first VISIBLE.
// Each part keeps the order the server gave.
export function split(tasks, isBoard) {
  var held = tasks.filter(function (task) { return holds(task, isBoard); });
  if (held.length >= VISIBLE) {
    return { shown: held, rest: tasks.filter(function (task) { return !holds(task, isBoard); }) };
  }
  return { shown: tasks.slice(0, VISIBLE), rest: tasks.slice(VISIBLE) };
}

// Whether a task is among the ones that are one click away.
export function folded(host, id) {
  return split(host.boardTasks, true).rest.concat(split(host.tasks, false).rest)
    .some(function (task) { return task.id === id; });
}
