// Watching the cards: a card fills in, empties itself or hides itself, and the
// grid follows.
//
// change(card): the card's shape changed.
// resize(card): the card's size changed.

export class CardWatchers {
  constructor(change, resize) {
    this.change = change;
    this.resize = resize;
    this.observers = [];
  }

  watch(card) {
    var self = this;
    var sync = function () { self.change(card); };
    var attributes = new MutationObserver(sync);
    attributes.observe(card.node, {
      attributes: true, attributeFilter: ['hidden'], childList: true, subtree: true,
    });
    this.observers.push(attributes);
    var children = new MutationObserver(sync);
    children.observe(card.content, { childList: true });
    this.observers.push(children);
    if (window.ResizeObserver) {
      var size = new ResizeObserver(function () { self.resize(card); });
      size.observe(card.node);
      this.observers.push(size);
    }
  }
}
