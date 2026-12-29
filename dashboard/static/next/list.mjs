// The two lists of tasks, each under its own heading, and the lines around them.

import { button, el } from './dom.mjs';
import { taskRow } from './row.mjs';
import { split } from './tasks.mjs';

// One group of tasks under a heading of its own.
//
// Each group shows one task to begin with (and every task the reader holds),
// and the rest is one click away.
// The board's task is a fact, read here and acted on there; this app's own
// task is claimed here.
export function taskGroup(host, label, tasks, isBoard) {
  var box = el('section', 'next-group' + (isBoard ? ' next-group-board' : ' next-group-local'));
  box.appendChild(el('h3', 'next-group-label', label));
  var list = el('div', 'next-list');
  if (!isBoard) list.id = host.listId;
  var parts = split(tasks, isBoard);
  list.appendChild(rowsOf(host, parts.shown, isBoard));
  if (parts.rest.length) {
    var rest = el('div', 'vk-list-rest');
    rest.appendChild(rowsOf(host, parts.rest, isBoard));
    if (host.expanded) rest.classList.add('vk-list-open');
    list.appendChild(rest);
  }
  box.appendChild(list);
  return box;
}

function rowsOf(host, tasks, isBoard) {
  var rows = el('div', 'vk-list-rows');
  rows.setAttribute('role', 'list');
  tasks.forEach(function (task) { rows.appendChild(taskRow(host, task, isBoard)); });
  return rows;
}

// How many tasks are waiting behind the ones on show.
//
// It is the count of the tasks that are hidden, and it is counted from the
// groups themselves: each group keeps some of its tasks back (split), and
// the number is those. A group that shows all of its tasks adds nothing.
export function waitingCount(host) {
  return split(host.boardTasks, true).rest.length + split(host.tasks, false).rest.length;
}

// The button that opens the rest of the list, and closes it again. It says
// how many tasks are waiting.
export function moreButton(host) {
  var more = button('next-alt next-more', '', function () {
    host.expanded = !host.expanded;
    // Every group that holds the rest of its rows opens and closes where
    // it stands: the rows are already on the page, so the list grows and
    // shrinks rather than being built again. There is more than one group
    // — the board's tasks and this app's own — so all of them open.
    var rests = host.querySelectorAll('.vk-list-rest');
    for (var i = 0; i < rests.length; i++) {
      rests[i].classList.toggle('vk-list-open', host.expanded);
    }
    sayState();
  });
  more.setAttribute('aria-controls', host.listId);
  function sayState() {
    more.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
    more.textContent = host.expanded ? 'Show fewer' : 'Read more (' + waitingCount(host) + ' more)';
  }
  sayState();
  return more;
}

// The card with no task on it says why, in one quiet line.
export function emptyLine(host) {
  var text = 'There is no task yet.';
  if (host.canEdit) text = 'There is no task yet. Add one.';
  else if (host.dataset.board === 'down') text = 'No task to show while the task board can\u2019t be reached.';
  return el('p', 'next-empty', text);
}

// The callout at the bottom of the card: who to ask, and where.
export function helpLine(help) {
  var box = el('p', 'next-help');
  var who = help.name ? '@' + help.name : 'the team';
  box.appendChild(document.createTextNode('Stuck or not sure? Ask '));
  if (help.chat_url && /^https:\/\//i.test(help.chat_url)) {
    var link = el('a', '', who);
    link.href = help.chat_url;
    link.rel = 'noopener';
    box.appendChild(link);
  } else {
    box.appendChild(el('strong', '', who));
  }
  box.appendChild(document.createTextNode(' in the team chat. It knows the cases, the board, and who does what.'));
  return box;
}
