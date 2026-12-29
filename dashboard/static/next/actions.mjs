// The row of what a person can do with a task: the buttons, the links, and the
// line that says why a button cannot be pressed.

import { claim, claimBoard, complete, finishBoard, release, releaseBoard, undo } from './claims.mjs';
import { button, el, linkAway, noteLine, quietButton, stoppedButton } from './dom.mjs';
import { limited } from './limit.mjs';

function doneNote(text) {
  return el('span', 'next-done-note', text);
}

// A task the reader holds and has not finished: it is theirs, they can let it
// go, and they can say they finished it.
function addHeld(row, onRelease, onFinish) {
  row.appendChild(stoppedButton('btn next-claimed', 'Claimed by you'));
  var letGo = quietButton('Let it go', onRelease);
  letGo.classList.add('next-release');
  row.appendChild(letGo);
  row.appendChild(button('btn next-done', 'I finished it', onFinish));
}

// The button of a task that is free. With the limit reached it stays, so the
// row reads the same, and the line under the row's controls says why it cannot
// be pressed.
function claimButton(host, task, isBoard, onClaim) {
  return limited(host, task, isBoard)
    ? stoppedButton('btn next-claimed next-limited', 'Claim this task')
    : button('btn next-claim', 'Claim this task', onClaim);
}

// What a person can do with a task from the board. The work is done on the
// board, so the link to it stays. Here a volunteer says they have taken it,
// and, once the board shows it closed, that they finished it. A row from a
// server that sends no `claim` offers nothing to press.
export function boardActions(host, task) {
  var row = el('div', 'next-actions');
  var held = task.claim;
  var closed = limited(host, task, true) ? host.limit.reason : '';
  // Given to somebody else on the board: the "With" chip says who, and there is
  // nothing to press.
  if (held === null && !task.assigned_elsewhere) {
    row.appendChild(claimButton(host, task, true, function () { claimBoard(host, task); }));
    if (closed) row.appendChild(noteLine(closed));
  } else if (held && held.mine) {
    addMyBoardClaim(host, task, row);
  } else if (held) {
    var who = held.holder || 'another volunteer';
    row.appendChild(held.done ? doneNote('Done by ' + who) : el('span', 'next-taken', 'Held by ' + who));
  }
  if (task.note && !(closed && task.note === closed)) row.appendChild(noteLine(task.note));
  // The task's own page on the board, when the board gave us one.
  var where = task.url || host.board;
  if (where) row.appendChild(linkAway('next-alt next-board-link', 'Open it on the task board', where));
  return row;
}

function addMyBoardClaim(host, task, row) {
  if (task.claim.done) {
    row.appendChild(doneNote('Done'));
    return;
  }
  addHeld(row, function () { releaseBoard(host, task); }, function () { finishBoard(host, task); });
  if (task.not_listed) {
    // The board lists open work only, so this is no longer in its list. It may be
    // closed: the press asks the board, and only a closed item earns the points.
    row.appendChild(el('p', 'next-note next-unlisted',
      'The board no longer lists this as open. Press "I finished it" and the board is checked.'));
  }
}

// What a person can do with a task of this app's own.
export function localActions(host, task) {
  var row = el('div', 'next-actions');
  // Why the claim button cannot be pressed, when the limit is the reason.
  var closed = '';
  if (task.claimed) {
    addMyClaim(host, task, row);
  } else if (task.claimed_by) {
    row.appendChild(heldByAnother(task));
  } else {
    if (!task.full && limited(host, task, false)) closed = host.limit.reason;
    addFree(host, task, row);
  }
  // What the server said about a press it refused, in the row that was pressed.
  if (closed) row.appendChild(noteLine(closed));
  if (task.note && task.note !== closed) row.appendChild(noteLine(task.note));
  addStepLink(task, row);
  addPageLink(task, row);
  if (host.canEdit) row.appendChild(editorControls(host, task));
  return row;
}

function addMyClaim(host, task, row) {
  if (!task.completed) {
    // A task that is done stays done: only an open one can be let go.
    addHeld(row, function () { release(host, task); }, function () { complete(host, task); });
    return;
  }
  row.appendChild(stoppedButton('btn next-claimed', 'Claimed by you'));
  row.appendChild(doneNote('Done'));
  // A done marked by mistake can be taken back; the task stays the holder's.
  var back = quietButton('undo done', function () { undo(host, task); });
  back.classList.add('next-undo');
  row.appendChild(back);
}

// Somebody else has it: there is nothing to press. It is a fact, so it
// is quiet grey text where the button was.
// Once it is done, everyone is told so, with the name of who did it.
function heldByAnother(task) {
  if (!task.completed) {
    return el('span', 'next-taken', 'Taken by ' + (task.claimed_by.name || 'another volunteer'));
  }
  var name = task.completed_by && task.completed_by.name;
  return doneNote(name ? 'Done by ' + name : 'Done');
}

function addFree(host, task, row) {
  // Every place is taken: the button stays, so the row reads the same,
  // and says why it cannot be pressed.
  row.appendChild(task.full
    ? stoppedButton('btn next-claimed next-full', 'Full')
    : claimButton(host, task, false, function () { claim(host, task); }));
  // The board is where the other tasks are: the volunteer is told where
  // to look, and the link is only there when the board has an address.
  if (host.board) row.appendChild(linkAway('next-alt next-other', 'or pick another from the board', host.board));
}

// An event's step: where its work is done, the link the events card gives
// it, under the same words. It opens in its own tab.
function addStepLink(task, row) {
  var step = task.step_link;
  if (!step || typeof step.url !== 'string' || !/^https:\/\/\S+$/i.test(step.url) || !step.label) return;
  var go = linkAway('next-alt', step.label, step.url);
  if (task.title) go.setAttribute('aria-label', step.label + ': ' + task.title);
  row.appendChild(go);
}

// The task's own page: what it is, how long it takes, what it earns, and
// who holds it. The board is one click from there.
function addPageLink(task, row) {
  if (!task.page_url) return;
  var open = el('a', 'next-alt', 'open the task');
  open.href = task.page_url;
  open.rel = 'noopener';
  // Every row has the same words; the task's name tells them apart.
  if (task.title) open.setAttribute('aria-label', 'open the task: ' + task.title);
  row.appendChild(open);
}

// The editor's own controls, on a row of their own: they are not the
// volunteer's actions, and they sit apart from them.
function editorControls(host, task) {
  var box = el('span', 'next-item-edit');
  var change = quietButton('Edit this task', function () { host.editor.openForm(task); });
  change.setAttribute('aria-label', 'Edit this task: ' + task.title);
  box.appendChild(change);
  var remove = quietButton('Delete this task', function () {
    host.editor.openForm(task);
    host.editor.askDelete();
  });
  remove.classList.add('next-remove');
  remove.setAttribute('aria-label', 'Delete this task: ' + task.title);
  box.appendChild(remove);
  return box;
}
