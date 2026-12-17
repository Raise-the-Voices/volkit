// The "Your certificates" section: what the signed-in person has earned, and how
// far they are on the way to what is next.
//
// The rows come from this app's own backend, given as data-up. This app keeps
// the person's own record of what they did — the onboarding steps they ticked
// and the tasks they took on — and decides what that means. Nothing is copied
// from another system.
//
// The credentials themselves are issued through LinkedTrust. This app holds no
// record of one, so there is nothing to link to: the card says what has been
// earned and when, and offers nothing else.
//
// Vanilla JS, no framework, no build step, no shadow DOM: the host page
// styles it by tag name and by class name.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-certificates';

  // The placeholder for a certificate: a mark, a name, and a line under it.
  // The page holds its shape while the answer is on its way.
  var PLACEHOLDER = [
    [{ bars: ['42%', '24%'] }],
    [{ bars: ['38%'] }],
  ];

  // The months a person reads: January, February, and the rest of them.
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
                'August', 'September', 'October', 'November', 'December'];

  function loadKit() {
    return new Promise(function (resolve, reject) {
      if (window.embedKits && window.embedKits[KIT]) return resolve(window.embedKits[KIT](SLUG));
      var script = document.createElement('script');
      script.src = KIT;
      script.onload = function () { resolve(window.embedKits[KIT](SLUG)); };
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  // When a certificate was earned, the way a person reads it: "Finished March
  // 2026". A date that cannot be read is no date: the line is left out.
  function earnedOn(iso) {
    if (typeof iso !== 'string' || !iso) return '';
    var when = new Date(iso);
    if (isNaN(when.getTime())) return '';
    return MONTHS[when.getMonth()] + ' ' + when.getFullYear();
  }

  customElements.define('volkit-certificates', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once: the list is already there
      // the second time.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.rows = [];
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the
        // certificates that are coming: the page does not jump when they land.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        host.show();
        return kit.getJSON(host, '/api/me/certificates/');
      }).then(function (data) {
        host.take(data);
        if (!host.rows.length) {
          host.hide();
          return;
        }
        host.paint();
      }).catch(function () {
        // The answer was not read. The card hides: it is not shown broken.
        host.hide();
      });
    }

    // What the server said: the certificates there are, in the order it gave
    // them.
    take(data) {
      var rows = (data && Array.isArray(data.certificates)) ? data.certificates : [];
      this.rows = rows.filter(function (row) {
        return row && typeof row.name === 'string' && row.name;
      });
    }

    // The certificates, one under the other. With none to show, the card leaves
    // the page.
    paint() {
      var host = this;
      var list = document.createElement('ul');
      list.className = 'cert-list';
      this.rows.forEach(function (one) { list.appendChild(host.item(one)); });
      this.replaceChildren(list);
      if (this.kit) this.kit.busy(this, false);
      this.show();
    }

    // One certificate: the mark beside it, its name, what it means, when it was
    // earned, and — while it is not earned — how far along it is.
    item(one) {
      var li = document.createElement('li');
      li.className = 'cert-item';
      li.setAttribute('data-cert', one.id || '');

      var earned = one.state === 'earned';

      var seal = document.createElement('span');
      seal.className = 'cert-seal';
      if (!earned) seal.classList.add('cert-seal-pending');
      seal.setAttribute('aria-hidden', 'true');
      li.appendChild(seal);

      var body = document.createElement('div');
      body.className = 'cert-body';

      var name = document.createElement('span');
      name.className = 'cert-name';
      name.textContent = one.name;
      body.appendChild(name);

      var note = document.createElement('span');
      note.className = 'cert-note';
      note.textContent = one.note || '';
      body.appendChild(note);

      var when = earnedOn(one.earned_at);
      if (when) {
        var line = document.createElement('span');
        line.className = 'cert-when';
        line.textContent = 'Finished ' + when;
        body.appendChild(line);
      }

      if (!earned) body.appendChild(this.meter(one));

      li.appendChild(body);
      return li;
    }

    // How far along the certificate is: a bar and the count behind it. A
    // certificate with no steps of its own has no meter.
    meter(one) {
      var wrap = document.createElement('div');
      wrap.className = 'cert-progress-wrap';

      var track = document.createElement('div');
      track.className = 'cert-meter';
      var fill = document.createElement('div');
      fill.className = 'cert-meter-fill';
      var target = typeof one.target === 'number' && one.target > 0 ? one.target : 0;
      var done = typeof one.progress === 'number' && one.progress > 0 ? one.progress : 0;
      var share = target > 0 ? Math.min(100, Math.round((done / target) * 100)) : 0;
      fill.style.width = share + '%';
      track.appendChild(fill);
      wrap.appendChild(track);

      var count = document.createElement('span');
      count.className = 'cert-progress';
      count.textContent = done + ' of ' + target + ' done';
      wrap.appendChild(count);

      return wrap;
    }

    // Nothing to show: the element and the card it is in leave the page.
    hide() {
      if (this.kit) {
        this.kit.busy(this, false);
        this.kit.hide(this);
      } else {
        this.replaceChildren();
        this.hidden = true;
      }
      var card = this.closest('.card');
      if (card) card.hidden = true;
    }

    // There is something to show: the card comes back to the page.
    show() {
      this.hidden = false;
      var card = this.closest('.card');
      if (card) card.hidden = false;
    }
  });
})();
