// The "Your certificates" section: what the signed-in person has earned, and how
// far they are on the way to what is next.
//
// The rows come from this app's own backend, given as data-up. This app keeps
// the person's own record of what they did — the onboarding steps they ticked
// and the tasks they took on — and decides what that means. Nothing is copied
// from another system.
//
// A certificate that takes tasks moves through four states, and the server says
// which: in_progress, ready (the person finished what it takes, and a button
// asks for it), requested, and issued (the staff pasted a link, and the row
// links to it). The server decides whether an ask is allowed; the card only
// asks. Issued is a recorded fact the server reads, not one worked out here.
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

  // A link the card may follow: http or https, nothing else.
  function webLink(url) {
    return typeof url === 'string' && /^https?:\/\/\S+$/i.test(url) ? url : '';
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

      var earned = one.state === 'earned' || one.state === 'issued';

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

      var when = one.state === 'issued' ? earnedOn(one.issued_at) : earnedOn(one.earned_at);
      if (when) {
        var line = document.createElement('span');
        line.className = 'cert-when';
        line.textContent = (one.state === 'issued' ? 'Issued ' : 'Finished ') + when;
        body.appendChild(line);
      }

      if (!earned && one.state !== 'requested') body.appendChild(this.meter(one));
      var action = this.action(one, li);
      if (action) body.appendChild(action);

      li.appendChild(body);
      return li;
    }

    // What a person can do about a certificate, by where it stands: ask for it
    // when they have finished what it takes, wait when they have asked, open it
    // when it is issued. Nothing otherwise.
    action(one, li) {
      var host = this;
      if (one.state === 'requested') {
        var waiting = document.createElement('span');
        waiting.className = 'cert-status';
        waiting.textContent = 'Requested';
        return waiting;
      }
      if (one.state === 'issued') {
        var href = webLink(one.link);
        if (!href) return null;
        var open = document.createElement('a');
        open.className = 'cert-link';
        open.setAttribute('href', href);
        open.setAttribute('target', '_blank');
        open.setAttribute('rel', 'noopener noreferrer');
        open.textContent = 'View certificate';
        return open;
      }
      if (one.state !== 'ready') return null;

      var wrap = document.createElement('div');
      wrap.className = 'cert-action';
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'btn cert-request';
      button.textContent = 'Request certificate';
      var problem = document.createElement('span');
      problem.className = 'cert-problem';
      problem.setAttribute('role', 'alert');
      problem.hidden = true;
      // The pressed button stays on the page until the server has answered:
      // a button that leaves the page mid-press can lose the press.
      button.addEventListener('click', function () {
        if (button.disabled) return;
        button.disabled = true;
        problem.hidden = true;
        host.kit.post(host, '/api/me/certificates/' + encodeURIComponent(one.id) + '/request/')
          .then(function (row) {
            var fresh = Object.assign({}, one, row || { state: 'requested' });
            host.rows = host.rows.map(function (r) { return r === one ? fresh : r; });
            li.replaceWith(host.item(fresh));
          })
          .catch(function (error) {
            button.disabled = false;
            problem.textContent = error && error.status === 409 && error.data && error.data.detail
              ? error.data.detail
              : 'The request was not sent. Try again.';
            problem.hidden = false;
          });
      });
      wrap.appendChild(button);
      wrap.appendChild(problem);
      return wrap;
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
