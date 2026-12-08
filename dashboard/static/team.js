// The "Your team" section: the team the signed-in person is in, the people on
// it, the role each one has, and the team's next call.
//
// The rows come from this app's own backend, given as data-up. The task board
// keeps the members and decides who they are; this file shows what it is
// given and decides nothing about what may be seen.
//
// The call is a chip of words, and only when the task board sends one. A card
// must not make a call up.
//
// Vanilla JS, no framework, no build step, no shadow DOM: the host page
// styles it by tag name and by class name.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SLUG = 'volkit-team';

  // How many people the list shows before it is opened. A long list stretches
  // the page down; the rest is one click away.
  var VISIBLE = 4;

  // The list's own id, so the button that opens it can point at it.
  var COUNT = 0;

  // The placeholder for a person on the team: a badge, a name and a role.
  var PLACEHOLDER = [
    [{ bars: ['38%', '22%'] }],
    [{ bars: ['58%'] }],
    [{ bars: ['28%'] }],
  ];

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

  customElements.define('volkit-team', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once: the list is already there
      // the second time.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.members = [];
      this.expanded = false;
      this.call = '';
      this.listId = 'volkit-team-list-' + (++COUNT);
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the people
        // that are coming: the page does not jump when they arrive.
        host.replaceChildren(kit.skeleton(host, PLACEHOLDER));
        kit.busy(host, true);
        host.show();
        return kit.getJSON(host, '/api/team/');
      }).then(function (data) {
        host.take(data);
        if (!host.members.length) {
          host.hide();
          return;
        }
        host.paint();
      }).catch(function () {
        // The task board is down, or the answer was not read. The card hides:
        // it is not shown broken.
        host.hide();
      });
    }

    // What the server said: the team, the people on it, and the next call.
    take(data) {
      var team = data && data.team;
      if (!team) {
        this.members = [];
        this.name = '';
        this.call = '';
        return;
      }
      this.name = team.name || '';
      this.members = Array.isArray(team.members) ? team.members : [];
      // The call, when the task board sent one. Nothing else is read from it.
      var call = team.next_call;
      this.call = (call && typeof call.label === 'string') ? call.label.trim() : '';
    }

    // The heading names the team the person is on.
    heading() {
      var card = this.closest('.team-section');
      var slot = card ? card.querySelector('.team-sub') : null;
      if (slot) slot.textContent = this.name || '';
    }

    // The people, one under the other. The first few are on show to begin with,
    // and the rest is one click away: a long list does not stretch the page
    // down. With nobody to show, the card leaves the page.
    paint() {
      var host = this;
      var list = document.createElement('ul');
      list.className = 'team-list';
      list.id = this.listId;
      // The people who are on show are always there. The rest is a group of
      // their own, and the group opens and closes: the list grows and shrinks
      // smoothly rather than snapping between two sets of rows.
      var shown = document.createElement('div');
      shown.className = 'vk-list-rows';
      this.members.slice(0, VISIBLE).forEach(function (one) { shown.appendChild(host.item(one)); });
      list.appendChild(shown);
      if (this.members.length > VISIBLE) {
        var rest = document.createElement('div');
        rest.className = 'vk-list-rest';
        var restRows = document.createElement('div');
        restRows.className = 'vk-list-rows';
        this.members.slice(VISIBLE).forEach(function (one) { restRows.appendChild(host.item(one)); });
        rest.appendChild(restRows);
        if (this.expanded) rest.classList.add('vk-list-open');
        list.appendChild(rest);
      }
      var parts = [list];
      if (this.members.length > VISIBLE) parts.push(this.moreButton());
      if (this.call) parts.push(this.callChip());
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.heading();
      this.show();
    }

    // The button that opens the rest of the list, and closes it again. It says
    // how many people are on the team.
    moreButton() {
      var host = this;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'team-more';
      button.setAttribute('aria-expanded', this.expanded ? 'true' : 'false');
      button.setAttribute('aria-controls', this.listId);
      var hidden = this.members.length - VISIBLE;
      button.textContent = this.expanded ? 'Show fewer' : 'See the rest of the people (' + hidden + ' more)';
      button.addEventListener('click', function () {
        host.expanded = !host.expanded;
        // The group that holds the rest of the rows opens and closes where it
        // stands: the rows are already on the page, so the list grows and
        // shrinks rather than being built again.
        var rest = host.querySelector('.vk-list-rest');
        if (rest) rest.classList.toggle('vk-list-open', host.expanded);
        button.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
        button.textContent = host.expanded ? 'Show fewer'
          : 'See the rest of the people (' + hidden + ' more)';
      });
      return button;
    }

    // The team's next call, as a chip of words under the list. It is there
    // only when the task board sent one: a card must not make a call up.
    callChip() {
      var chip = document.createElement('p');
      chip.className = 'team-call';
      chip.textContent = this.call;
      return chip;
    }

    // One person: the letters on a badge, their name, their role, and "You"
    // beside the person who is reading the card.
    item(one) {
      var li = document.createElement('li');
      li.className = 'team-row';

      var badge = document.createElement('span');
      badge.className = 'team-badge';
      badge.setAttribute('aria-hidden', 'true');
      badge.textContent = one.initials || '';
      li.appendChild(badge);

      var name = document.createElement('span');
      name.className = 'team-name';
      name.textContent = one.name || 'A volunteer';
      li.appendChild(name);

      if (one.is_you) {
        var you = document.createElement('span');
        you.className = 'team-you';
        you.textContent = 'You';
        li.appendChild(you);
      }

      var role = document.createElement('span');
      role.className = 'team-role';
      role.textContent = one.role_name || '';
      li.appendChild(role);

      return li;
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
