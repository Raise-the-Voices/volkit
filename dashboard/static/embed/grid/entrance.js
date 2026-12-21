// The cards coming in: held back, then brought in top to bottom, left to right,
// one after another. A card below the fold comes in when it is scrolled to.
//
// The look is the stylesheet's (`[data-enter]` in grid.css); this part only says
// which card is waiting, which one is in, and how long each waits for its turn.

var FALLBACK_STAGGER = 70;

export class Entrance {
  constructor(host) {
    this.host = host;
    this.observer = null;
  }

  // Every item waits, out of sight, until its turn.
  hold(items) {
    items.forEach(function (item) { item.dataset.enter = 'wait'; });
  }

  // The wait between one card and the next, from the theme.
  stagger() {
    var value = parseFloat(getComputedStyle(this.host).getPropertyValue('--theme-stagger'));
    return isNaN(value) ? FALLBACK_STAGGER : value;
  }

  // The items in the viewport come in one after another; the others when they
  // are scrolled to.
  play(items) {
    var self = this;
    window.requestAnimationFrame(function () {
      var gap = self.stagger();
      var seen = items.map(function (item) {
        var box = item.getBoundingClientRect();
        return { item: item, top: box.top, left: box.left };
      }).sort(function (a, b) { return a.top - b.top || a.left - b.left; });
      var inView = [];
      var below = [];
      seen.forEach(function (s) {
        (s.top < window.innerHeight ? inView : below).push(s.item);
      });
      inView.forEach(function (item, i) { self.enter(item, i * gap); });
      self.watch(below);
    });
  }

  enter(item, delay) {
    var content = item.querySelector('.grid-stack-item-content');
    if (content) content.style.transitionDelay = delay + 'ms';
    item.dataset.enter = 'in';
  }

  watch(items) {
    var self = this;
    if (!items.length) return;
    if (!window.IntersectionObserver) {
      items.forEach(function (item) { self.enter(item, 0); });
      return;
    }
    this.observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        self.enter(entry.target, 0);
        self.observer.unobserve(entry.target);
      });
    }, { rootMargin: '0px 0px -10% 0px' });
    items.forEach(function (item) { self.observer.observe(item); });
  }

  stop() {
    if (this.observer) this.observer.disconnect();
    this.observer = null;
  }
}
