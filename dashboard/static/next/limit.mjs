// The claim limit: how many tasks a day a person can take. The server counts;
// nothing is worked out here.

import { el } from './dom.mjs';

// What the server says about the claim limit: how many tasks a day (0: none),
// whether another ordinary task can be taken now, and its own sentence when
// not. A server that says nothing of a limit gives none.
export function limitOf(data) {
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

// Whether the claim limit keeps the reader from taking this row now. The
// limit is on ordinary tasks, the board's and this app's own together; an
// event's step is outside it, and the server says which rows those are.
export function limited(host, task, isBoard) {
  if (!host.limit || !host.limit.reached) return false;
  return isBoard || task.claim_limited !== false;
}

// The limit, said before anyone meets it: one quiet line above the lists.
// With no limit for the day there is no line.
export function limitLine(perDay) {
  return el('p', 'next-limit', 'You can take ' + perDay + (perDay === 1 ? ' task' : ' tasks') + ' a day.');
}

// A claim or a letting go changes what the limit says and how long a task is
// held, and only the server knows either: it is asked again, and only its word
// on the two is taken, so the rows stay as the person left them. Only the newest
// answer counts: an older one may be from before the last press. A server that
// never spoke of a limit is not asked.
export function refreshLimit(host) {
  if (!host.limit) return;
  var turn = host.limitTurn = (host.limitTurn || 0) + 1;
  host.kit.getJSON(host, '/api/tasks/')
    .then(function (data) {
      if (turn !== host.limitTurn) return;
      host.limit = limitOf(data);
      takeHolds(host.tasks, data && data.tasks);
      takeHolds(host.boardTasks, data && data.board_tasks);
      host.paint();
    })
    .catch(function () { /* The limit stays as it was last said. */ });
}

// The day each claim runs out, from the fresh rows to the same rows on the page.
function takeHolds(rows, fresh) {
  (Array.isArray(fresh) ? fresh : []).forEach(function (now) {
    var row = rows.filter(function (one) { return one.id === now.id; })[0];
    if (!row) return;
    row.held_until = now.held_until || null;
    row.last_day = !!now.last_day;
  });
}

// A refusal for the day's or the week's limit is about the person, not the
// row: once they let a task go it is no longer true, so it leaves every row.
export function forgetLimit(host) {
  host.boardTasks.concat(host.tasks).forEach(function (one) {
    if (!one.limited) return;
    one.limited = false;
    one.note = '';
  });
}

// The server refused a claim for the limit, so the limit is reached now,
// whatever the page last heard: every row it holds back says so. Only where
// the server speaks of the limit at all, so it can say when it is over.
export function reach(host, reason) {
  if (!host.limit) return;
  host.limit.reached = true;
  host.limit.reason = reason;
}
