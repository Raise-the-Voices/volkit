// The browser's own frame.
//
// Work that the grid does again and again — packing the cards, measuring the
// rows — is asked for many times over: the cards come at different moments,
// as their data arrives, and each one that arrives changes what the grid
// should show.
//
// Doing the work for each of them means the grid is packed and repacked many
// times over, and the page moves under the person's eye while they watch it.
//
// So the request is remembered and the work is done once, on the next frame:
// however many cards arrive together, the grid is packed once for them. The
// frame is the browser's own, so the work is done when the browser is about to
// draw, and the person sees the result and not the steps on the way to it.

// A piece of work that is done once, on the next frame, however many times it
// is asked for.
export class Frame {
  constructor(run) {
    this.run = run;
    this.pending = false;
  }

  // Ask for the work to be done. It is done on the next frame, and every ask
  // before that frame is the same work.
  ask() {
    var self = this;
    if (this.pending) return;
    this.pending = true;
    var go = function () {
      self.pending = false;
      self.run();
    };
    if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
      window.requestAnimationFrame(go);
    } else {
      go();
    }
  }
}
