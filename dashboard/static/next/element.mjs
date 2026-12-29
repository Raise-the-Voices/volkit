// <volkit-do-this-next>: the element. It asks this app's backend for the tasks,
// draws them, and says what happened. What a row holds, what a press does and
// the editor's dialog are the other files of this directory (see ../next.js).

import { TaskEditor } from './editor.mjs';
import { el } from './dom.mjs';
import { heldFocus, returnFocus } from './focus.mjs';
import { limitLine } from './limit.mjs';
import { emptyLine, helpLine, moreButton, taskGroup, waitingCount } from './list.mjs';
import { readAnswer, split } from './tasks.mjs';

var SLUG = 'volkit-next';

// The address of next.js: the kit and the form's rules are found from it.
var HERE = '';

// The list's own id, so the button that opens it can point at it.
var COUNT = 0;

// The placeholder for a task: a title, a line of what it takes, and the row
// of chips under it. The page holds its shape while the tasks are coming.
//
// This is the card's own shape, and the dashboard file names the shape it
// holds. The shape here is the one it falls back to.
var PLACEHOLDER = [
  [{ bars: ['46%'] }],
  [{ bars: ['72%'] }],
  [{ bars: ['30%', '20%'] }],
];

function loadKit() {
  var address = new URL('embed/kit.js', HERE).href;
  return new Promise(function (resolve, reject) {
    if (window.embedKits && window.embedKits[address]) return resolve(window.embedKits[address](SLUG));
    var script = document.createElement('script');
    script.src = address;
    script.onload = function () { resolve(window.embedKits[address](SLUG)); };
    script.onerror = reject;
    document.head.appendChild(script);
  });
}

class DoThisNext extends HTMLElement {
  connectedCallback() {
    // The grid moves a card when it arranges the page, and a card that moves
    // is connected again. The work is done once.
    if (this.started) return;
    this.started = true;
    Object.assign(this, readAnswer(null));
    this.fresh = null;
    this.expanded = false;
    this.listId = 'volkit-next-list-' + (++COUNT);
    this.status = el('p', 'next-status');
    this.status.setAttribute('role', 'status');
    this.editor = new TaskEditor(this, this.closest('.next-section'), new URL('next/schema.mjs', HERE).href);
    this.load();
  }

  load() {
    var host = this;
    loadKit().then(function (kit) {
      host.kit = kit;
      // While the answer is on its way, the card holds the shape of the tasks
      // that are coming: the page does not jump when they arrive.
      host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
      kit.busy(host, true);
      return kit.getJSON(host, '/api/tasks/');
    }).then(function (data) {
      host.take(data);
      host.paint();
    }).catch(function () {
      // The line takes the placeholder's place: the card is not still waiting.
      host.replaceChildren(host.status);
      host.removeAttribute('aria-busy');
      host.say('The tasks could not be loaded.', true);
    });
  }

  reload(focus) {
    var host = this;
    return this.kit.getJSON(this, '/api/tasks/')
      .then(function (data) {
        host.take(data, focus);
        host.paint();
      })
      .catch(function () {
        host.say('The tasks could not be loaded.', true);
      });
  }

  // What the server said. A task that was just saved is the one the eye goes to.
  take(data, focus) {
    Object.assign(this, readAnswer(data));
    this.fresh = (focus && focus.id) ? focus.id : null;
  }

  paint() {
    var held = heldFocus(this);
    this.draw();
    if (held) returnFocus(this, held);
  }

  // The two lists, each under its own heading.
  //
  // The board's tasks come first: they are the tasks a volunteer is given.
  // This app's own list comes after, under a heading of its own, so an
  // urgent task added here is never mistaken for one of the board's.
  draw() {
    var parts = [];
    if (!this.boardTasks.length && !this.tasks.length) {
      parts.push(emptyLine(this));
    } else {
      this.openForFresh();
      if (this.limit && this.limit.perDay) parts.push(limitLine(this.limit.perDay));
      if (this.boardTasks.length) parts.push(taskGroup(this, 'From the task board', this.boardTasks, true));
      if (this.tasks.length) parts.push(taskGroup(this, 'Added here', this.tasks, false));
      if (waitingCount(this)) parts.push(moreButton(this));
      if (this.help) parts.push(helpLine(this.help));
      this.fresh = null;
    }
    parts.push(this.status);
    this.replaceChildren.apply(this, parts);
    if (this.kit) this.kit.busy(this, false);
  }

  // The task that was just saved is on top of the list. If it is not among
  // the ones on show, the list opens: it is there to be read.
  openForFresh() {
    var host = this;
    if (!this.fresh) return;
    var onShow = split(this.tasks, false).shown.some(function (task) { return task.id === host.fresh; });
    if (!onShow) this.expanded = true;
  }

  say(text, isError) {
    this.status.textContent = text;
    this.status.classList.toggle('next-status-error', !!isError);
  }
}

export function mount(here) {
  HERE = here;
  customElements.define('volkit-do-this-next', DoThisNext);
}
