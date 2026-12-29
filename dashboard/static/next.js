// The "Do this next" section: the task a volunteer can pick up, what it takes,
// and what it earns. It is this app's own list, and it talks to this app's own
// backend, given as data-up.
//
// This file is the door to the parts, which are ES modules in next/:
//
//   element.mjs  the element: asks for the tasks, draws them, says what happened
//   list.mjs     the two lists, the button that opens the rest, the help line
//   row.mjs      one task: its title, its chips, its dates
//   actions.mjs  what a person can do with it: the buttons and the links
//   claims.mjs   what a press sends to the server, and what its answer means
//   limit.mjs    the claim limit, as the server counts it
//   tasks.mjs    what the server said, and which tasks are on show
//   editor.mjs   the editor's dialog: add, change, delete
//   form.mjs     the form's fields and the messages under them
//   schema.mjs   the rules of the form (Zod), fetched on the first save
//   focus.mjs    the keyboard's place, kept when the list is drawn again
//   format.mjs   the words: points, minutes, days, places
//   dom.mjs      elements, textContent only

(function () {
  'use strict';

  var HERE = document.currentScript.src;

  import(new URL('next/element.mjs', HERE).href).then(function (part) { part.mount(HERE); });
})();
