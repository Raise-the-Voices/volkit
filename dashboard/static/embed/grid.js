// <dashboard-grid>: the file another app loads to mount the grid.
//
//   <dashboard-grid data-up="https://dashboard.example" data-dashboard="home">
//     <section class="card" data-card="pie" data-w="5"> ... </section>
//   </dashboard-grid>
//   <script src="https://dashboard.example/static/embed/grid.js" defer></script>
//
// This URL is a published shape, so it stays one file and stays a plain script.
// It is the door to the parts, which are ES modules in grid/:
//
//   element.js   the element: what it shows and when
//   state.js     the arrangement: what the person saved, and where a card sits
//   api.js       the arrangement on the server: GET, PUT, DELETE
//   toolbar.js   the row of controls
//   add-menu.js  the "Add a card" dropdown
//   tabs.js      the tabs, when the grid shows one card at a time
//   card.js      the card's heading: the drag handle and the hide control
//   notice.js    the line that says a card was hidden, and the way back
//   watchers.js  what follows the cards as they fill in and empty
//   frames.js    the browser's own frame: work asked for many times, done once
//   settle.js    when the cards have answered and the fonts are in
//   entrance.js  the cards coming in, one after another
//   dom.js       elements, textContent only
//   styles.js    the stylesheet, and the rules to stand in for it
//   grid.css     the styles
//
// This file hands the parts the directory it was served from, so they find the
// stylesheet and GridStack beside it. If the parts do not load, the cards stay
// where the page put them: a plain stack, nothing lost.

(function () {
  'use strict';

  var HERE = (document.currentScript && document.currentScript.src) || '';
  var BASE = HERE.slice(0, HERE.lastIndexOf('/') + 1);

  import(BASE + 'grid/element.js')
    .then(function (part) { part.mount(BASE); })
    .catch(function () { /* the grid stays a plain stack of cards */ });
})();
