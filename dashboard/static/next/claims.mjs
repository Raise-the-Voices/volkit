// What a volunteer does with a task: take it, let it go, finish it, take the
// finish back. The server decides each time; the row says what it answered.
//
// A task of this app's own and a task of the board have their own addresses
// and their own answers, so each act is written once for each.

import { worth } from './format.mjs';
import { forgetLimit, reach, refreshLimit } from './limit.mjs';
import { pkOf } from './tasks.mjs';

// One request for one row. While it is on its way the row's other presses do
// nothing. `saying` is the status line until the answer is in.
function send(host, task, call, done, failed) {
  if (task.pending) return;
  task.pending = true;
  if (call.saying) host.say(call.saying);
  host.kit.request(host, call.method, call.path, call.body || {})
    .then(function (answer) {
      task.pending = false;
      done((answer && answer.data) || {});
    })
    .catch(function (error) {
      task.pending = false;
      failed(error);
    });
}

function claimPath(task) { return '/api/tasks/' + pkOf(task) + '/claim/'; }
function completePath(task) { return '/api/tasks/' + pkOf(task) + '/complete/'; }
function boardPath(task) { return '/api/board-claims/' + task.claim.id + '/'; }

// The claim was refused for the day's or the week's limit: the server's own
// sentence goes in the row and in the status line.
function overLimit(host, task, error) {
  if (error.status !== 429 || !error.data || !error.data.detail) return false;
  task.note = String(error.data.detail);
  task.limited = true;
  reach(host, task.note);
  host.say(task.note, true);
  return true;
}

function takenBy(host, name) {
  host.say('Taken by ' + (name || 'another volunteer') + '.', true);
}

function notClaimed(host, task, error, note) {
  task.note = error.signedOut || note || 'The task was not claimed. Try again in a moment.';
  host.say(error.signedOut || 'The task was not claimed.', true);
}

// The days of the claim that was let go are not those of the next one.
function forgetHold(host, task) {
  task.held_until = null;
  task.last_day = false;
  task.note = '';
  forgetLimit(host);
}

export function claim(host, task) {
  send(host, task, { method: 'POST', path: claimPath(task), saying: 'Claiming the task…' }, function () {
    task.claimed = true;
    task.taken = (task.taken || 0) + 1;
    task.full = false;
    task.note = '';
    task.limited = false;
    host.say('The task is yours.');
    host.paint();
    if (task.claim_limited !== false) refreshLimit(host);
  }, function (error) {
    // The reason is said twice: in the row that was pressed, where the
    // person is looking, and in the status line.
    task.note = '';
    task.limited = false;
    if (!overLimit(host, task, error)) claimRefused(host, task, error);
    host.paint();
  });
}

function claimRefused(host, task, error) {
  if (error.status === 409 && task.capacity > 1) {
    // The last place went while the page was open: only counts are told,
    // and the row's own button turns to "Full".
    task.full = true;
    if (error.data && typeof error.data.taken === 'number') task.taken = error.data.taken;
    host.say('This task is full.', true);
  } else if (error.status === 409) {
    // Somebody else has it. The server says who, and the row says so too.
    var who = error.data && error.data.claimed_by ? error.data.claimed_by.name : '';
    task.claimed_by = { name: who };
    takenBy(host, who);
  } else if (error.status === 403) {
    task.note = 'You cannot claim this task.';
    host.say(task.note, true);
  } else {
    notClaimed(host, task, error);
  }
}

export function release(host, task) {
  send(host, task, { method: 'DELETE', path: claimPath(task) }, function () {
    task.claimed = false;
    task.taken = Math.max(0, (task.taken || 0) - 1);
    forgetHold(host, task);
    host.say('The task is free again.');
    host.paint();
    refreshLimit(host);
  }, function (error) {
    if (error.status === 409) {
      host.say('The task is done and stays done.', true);
      host.paint();
    } else {
      host.say(error.signedOut || 'The task was not let go.', true);
    }
  });
}

export function complete(host, task) {
  send(host, task, { method: 'POST', path: completePath(task), saying: 'Marking the task as done…' }, function () {
    task.completed = true;
    task.overdue = false;
    task.done_count = (task.done_count || 0) + 1;
    host.say('The task is done.');
    host.paint();
    host.kit.changed('points', task.id);
  }, function (error) {
    host.say(error.status === 403 ? 'You cannot mark this task as done.'
      : error.signedOut || 'The task was not marked as done.', true);
  });
}

export function undo(host, task) {
  send(host, task, { method: 'DELETE', path: completePath(task) }, function () {
    task.completed = false;
    task.completed_by = null;
    task.overdue = !!task.past_due;
    task.done_count = Math.max(0, (task.done_count || 0) - 1);
    host.say('The task is not marked as done any more.');
    host.paint();
    host.kit.changed('points', task.id);
  }, function (error) {
    host.say(error.status === 403 ? 'You cannot undo this.'
      : error.signedOut || 'The task was not changed.', true);
  });
}

// Take a task of the board on. The server decides: it must show the board's
// item open, and nobody else may hold it.
export function claimBoard(host, task) {
  send(host, task, {
    method: 'POST', path: '/api/board-claims/', body: { id: task.id }, saying: 'Claiming the task…',
  }, function (data) {
    task.claim = { id: data.id, holder: data.holder || '', mine: true, done: !!data.done };
    task.note = '';
    task.limited = false;
    host.say('The task is yours.');
    host.paint();
    refreshLimit(host);
  }, function (error) {
    task.limited = false;
    if (!overLimit(host, task, error)) boardClaimRefused(host, task, error);
    host.paint();
  });
}

function boardClaimRefused(host, task, error) {
  if (error.status === 409) {
    var who = error.data && error.data.holder ? error.data.holder : '';
    task.claim = { id: null, holder: who, mine: false, done: false };
    task.note = '';
    takenBy(host, who);
  } else {
    notClaimed(host, task, error, error.status === 404 ? 'The board does not show this as open any more.' : '');
  }
}

// Let go of a task of the board that is not finished.
export function releaseBoard(host, task) {
  send(host, task, { method: 'DELETE', path: boardPath(task) }, function () {
    task.claim = null;
    forgetHold(host, task);
    // A row made from the claim is not in the board's open list, so once it is
    // let go there is nothing left to show.
    if (task.not_listed) {
      host.boardTasks = host.boardTasks.filter(function (one) { return one !== task; });
    }
    host.say('The task is free again.');
    host.paint();
    refreshLimit(host);
  }, function (error) {
    if (error.status === 409) {
      task.claim.done = true;
      host.say('The task is done and stays done.', true);
      host.paint();
    } else {
      host.say(error.signedOut || 'The task was not let go.', true);
    }
  });
}

// "I finished it": the server asks the board. Only a task the board shows
// closed earns the points.
export function finishBoard(host, task) {
  send(host, task, { method: 'POST', path: boardPath(task) + 'done/', saying: 'Asking the board…' }, function (data) {
    task.claim.done = true;
    task.note = '';
    host.say(typeof data.points === 'number' && data.points > 0
      ? 'Done. ' + worth(data.points).replace('Worth', 'You earned') + '.'
      : 'Done.');
    host.paint();
    // The points beside the name are older than this finish: the bar reads them again.
    host.kit.changed('points', task.id);
  }, function (error) {
    if (error.status === 409) {
      task.note = 'The board still shows it open.';
      host.say(task.note, true);
    } else if (error.status === 503) {
      task.note = 'The board could not be reached. Nothing was awarded. Try again in a moment.';
      host.say('The board could not be reached.', true);
    } else {
      host.say(error.signedOut || 'The task was not marked as done.', true);
    }
    host.paint();
  });
}
