// VolKit cards. Vanilla custom elements: no framework, no build step, no shadow
// DOM. Each hides itself when it has nothing to show.
//
//   <volkit-team-articles data-up="<VolKit>">
//     The newest published articles (max 4), each a link to read and share.
//   <volkit-my-articles data-up="<VolKit>">
//     The signed-in person's own articles, drafts included, each a link to edit.
//   <volkit-getting-started data-up="<VolKit>">
//     VolKit's own onboarding list: the steps, what the person has done of them,
//     and the certificate's state.
//
// The cards bring their own styles with them: this file loads volkit.css, so a
// card looks the same on a page that loads no stylesheet of its own. The host
// page's own styles are still welcome; the cards do not depend on them.
//
// One thing the host page gives the getting-started card: a `.card` with a
// `.card-header` in it. The count of steps done goes in that heading, beside
// the title.

(function () {
  'use strict';

  var SLUG = 'volkit';
  var KIT = new URL('kit.js', document.currentScript.src).href;
  var CSS = new URL('volkit.css', document.currentScript.src).href;

  // Counts the cards, so each one has an id of its own.
  var SEQ = 0;

  // The placeholder for an article: its title, and the time beside it.
  var ARTICLE_PLACEHOLDER = [
    [{ bars: ['58%', '12%'] }],
    [{ bars: ['46%', '12%'] }],
  ];

  // The placeholder for a step of the checklist: the box, and the words.
  var STEP_PLACEHOLDER = [
    [{ bars: ['64%'] }],
    [{ bars: ['52%'] }],
    [{ bars: ['70%'] }],
  ];

  // The cards' own stylesheet, unless the page brought it already.
  function ensureStyles() {
    if (document.querySelector('link[href$="volkit.css"]')) return;
    var link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = CSS;
    document.head.appendChild(link);
  }

  function loadKit() {
    return new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = KIT;
      // The prefix names the classes the placeholder is built with: this
      // component styles only its own classes.
      script.onload = function () { resolve(window.embedKits[KIT](SLUG, 'gs')); };
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  function safeUrl(url) {
    return typeof url === 'string' && /^https?:\/\//i.test(url);
  }

  // A list card: GET <path>, one row per item from row(item), hide when empty.
  function defineList(kit, tag, path, row) {
    if (customElements.get(tag)) return;
    customElements.define(tag, class extends HTMLElement {
      connectedCallback() {
        var host = this;
        // While the answer is on its way, the card holds the shape of the list
        // that is coming: the page does not jump when it arrives.
        host.replaceChildren(kit.skeleton(host, ARTICLE_PLACEHOLDER));
        kit.busy(host, true);
        kit.getJSON(host, '/api' + path).then(function (items) {
          if (!Array.isArray(items)) return kit.hide(host);
          var list = document.createElement('ul');
          items.forEach(function (item) {
            var li = row(item);
            if (li) list.appendChild(li);
          });
          if (!list.children.length) return kit.hide(host);
          host.replaceChildren(list);
          kit.busy(host, false);
          host.hidden = false;
        }).catch(function () { kit.hide(host); });
      }
    });
  }

  function link(text, href) {
    var a = document.createElement('a');
    a.textContent = text;
    a.href = href;
    return a;
  }

  // How old a post is, the way the mock shows it: "2h", "3d", "24 Jul".
  function ago(iso) {
    var then = Date.parse(iso);
    if (isNaN(then)) return '';
    var minutes = Math.floor((Date.now() - then) / 60000);
    if (minutes < 1) return 'now';
    if (minutes < 60) return minutes + 'm';
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return hours + 'h';
    var days = Math.floor(hours / 24);
    if (days < 7) return days + 'd';
    return new Date(then).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  }

  function when(iso) {
    if (!iso) return null;
    var text = ago(iso);
    if (!text) return null;
    var t = document.createElement('time');
    t.dateTime = iso;
    t.textContent = text;
    return t;
  }

  function define(kit) {
    defineList(kit, 'volkit-team-articles', '/articles/team/', function (post) {
      if (!safeUrl(post.url)) return null;
      var li = document.createElement('li');
      li.appendChild(link(post.title, post.url));
      var t = when(post.published_at);
      if (t) li.appendChild(t);
      return li;
    });
    defineList(kit, 'volkit-my-articles', '/articles/mine/', function (post) {
      if (!safeUrl(post.edit_url)) return null;
      var li = document.createElement('li');
      li.appendChild(link(post.title || '(untitled)', post.edit_url));
      if (post.status) {
        var status = document.createElement('span');
        status.className = 'badge';
        status.textContent = post.status;
        li.appendChild(status);
      }
      var t = when(post.updated_at);
      if (t) li.appendChild(t);
      return li;
    });
    defineGettingStarted(kit);
  }

  // The getting-started card: the steps, the person's ticks, the certificate.
  function defineGettingStarted(kit) {
    if (customElements.get('volkit-getting-started')) return;
    customElements.define('volkit-getting-started', class extends HTMLElement {
      connectedCallback() {
        var host = this;
        // While the answer is on its way, the card holds the shape of the
        // checklist that is coming: the page does not jump when it arrives.
        host.replaceChildren(kit.skeleton(host, STEP_PLACEHOLDER));
        kit.busy(host, true);
        kit.getJSON(host, '/api/me/onboarding/').then(function (data) {
          if (!data || !Array.isArray(data.steps) || !data.steps.length) return kit.hide(host);
          paintGettingStarted(host, data, kit);
        }).catch(function () { kit.hide(host); });
      }
    });
  }

  // Which of the two renderings this is. The same four steps are a checklist to
  // work through on the onboarding page, and a list to read on the dashboard.
  // A page that says neither keeps the checklist, so a page already loading
  // this file sees no change.
  function modeOf(host) {
    return host.dataset && host.dataset.mode === 'reference' ? 'reference' : 'checklist';
  }

  // The list, the certificate and the guide, drawn from what the server says.
  function paintGettingStarted(host, data, kit) {
    var parts = buildCard(host, data, kit);
    if (parts.mode === 'reference') {
      // A reference is only the list: the steps and their links, to be read.
      // The tree is the checklist's mark and the certificate is the checklist's
      // row; a reference carries neither.
      host.replaceChildren(parts.list);
    } else {
      host.replaceChildren(parts.tree, parts.list, parts.certificate.block);
    }
    if (safeUrl(data.guide_url)) {
      var guide = link('Open the onboarding guide →', data.guide_url);
      guide.className = 'gs-guide';
      host.appendChild(guide);
    }
    kit.busy(host, false);
    host.hidden = false;
    countIn(host, countDone(parts), parts.steps.length);
    foldIn(host);
  }

  // The card's parts, and the handles on them. The card is built once, and a
  // tick changes the marks in it: the box, the plant on the tree, the count of
  // the step, and the count in the card's heading. The card itself is not
  // built again, so a tick keeps the focus the person gave it.
  //
  // A list that is finished is a reference, not a checklist: the steps are
  // read, not ticked. There is no box to press, so there is nothing that can
  // be changed by accident, and the links are still there to follow. The
  // backend still takes a write — this is what the card shows, not what the
  // server allows.
  function buildCard(host, data, kit) {
    var mode = modeOf(host);
    var list = document.createElement('ol');
    list.className = 'gs-list';
    var settled = isSettled(data);
    if (settled) list.className = 'gs-list gs-list-settled';
    if (mode === 'reference') list.className = 'gs-list gs-list-reference';
    var steps = [];
    data.steps.forEach(function (step) {
      var li = document.createElement('li');
      li.className = 'gs-step';
      var text = document.createElement('span');
      text.className = 'gs-text';
      if (safeUrl(step.url)) text.appendChild(link(step.label, step.url));
      else text.textContent = step.label;
      var box = null;
      if (!settled && mode !== 'reference') {
        box = document.createElement('input');
        box.type = 'checkbox';
        box.className = 'gs-box';
        box.checked = !!step.done;
        box.setAttribute('aria-label', step.label);
        li.appendChild(box);
      }
      li.appendChild(text);
      // How many of the step's own parts are done. A step is one thing here, so
      // it is 1 of 1 once it is ticked and 0 of 1 before. A finished list
      // leaves the count out: every row of it is 1 of 1, so saying it on every
      // row says nothing, and the room is better spent on the step's words.
      var count = document.createElement('span');
      count.className = 'gs-count-step';
      count.textContent = step.done ? '1/1' : '0/1';
      if (!settled && mode !== 'reference') li.appendChild(count);
      list.appendChild(li);
      steps.push({ id: step.id, box: box, count: count, done: !!step.done });
    });
    var parts = {
      mode: mode,
      tree: mode === 'reference' ? null : treeBlock(data),
      list: list,
      certificate: certificateBlock(data),
      steps: steps,
    };
    steps.forEach(function (one, index) {
      if (!one.box) return;
      one.box.addEventListener('change', function () {
        tickOne(host, parts, one, index, kit);
      });
    });
    return parts;
  }

  // A step is ticked. The mark answers at once, so the tree and the box never
  // disagree: they are one thing, and they say the same thing the moment the
  // person acts. The server is told, and the card is not built again.
  function tickOne(host, parts, one, index, kit) {
    var done = one.box.checked;
    setMark(parts, index, done);
    one.count.textContent = done ? '1/1' : '0/1';
    countIn(host, countDone(parts), parts.steps.length);
    // The box is held still while the write is on its way, so a second click
    // cannot write twice. It is let go again as soon as the server has said.
    one.box.disabled = true;
    kit.post(host, '/api/me/onboarding/', { step: one.id, done: done })
      .then(function (fresh) {
        one.box.disabled = false;
        if (!fresh) return;
        // The server's own answer is the truth, and the card follows it.
        if (fresh.steps) {
          fresh.steps.forEach(function (step, at) {
            var mine = parts.steps[at];
            if (!mine || mine.id !== step.id) return;
            if (mine.box) mine.box.checked = !!step.done;
            setMark(parts, at, !!step.done);
            mine.done = !!step.done;
            mine.count.textContent = step.done ? '1/1' : '0/1';
          });
        }
        if (fresh.certificate) setCertificate(parts.certificate, fresh.certificate);
        countIn(host, countDone(parts), parts.steps.length);
      })
      .catch(function () {
        // The server did not take it. The mark goes back to where it was, so
        // the tree and the box say the same thing again.
        one.box.checked = !done;
        setMark(parts, index, !done);
        one.count.textContent = done ? '0/1' : '1/1';
        one.box.disabled = false;
        countIn(host, countDone(parts), parts.steps.length);
      });
  }

  // The mark on a step's branch: a leaf for a step that is done, a plant for
  // one that is not. They are the same element, so the mark and the box are
  // always one thing and never disagree.
  function setMark(parts, index, done) {
    var slot = parts.tree.querySelectorAll('.gs-tree-slot')[index];
    if (!slot) return;
    var leaf = slot.querySelector('.gs-tree-leaf');
    if (!leaf) return;
    slot.classList.toggle('gs-tree-slot-done', done);
    leaf.className = done ? 'gs-tree-leaf' : 'gs-tree-leaf gs-sprout';
  }

  // The tree: a stem down the left of the steps, with a leaf on each step
  // that is done and a sprout on the one that is not.
  //
  // It says the same thing as the count in the card's heading, in a shape the
  // eye takes in at a glance: a leaf opens for a step that is done, and the
  // step that is not done has a sprout on it.
  //
  // It stands beside the steps rather than above them, so each leaf is on the
  // row of the step it belongs to. The steps are in the list below, and the
  // tree is drawn over the list's own left edge.
  //
  // It carries no words of its own, and it is hidden from a screen reader: the
  // list below it is the structure, and this is a quiet echo of it. A reader
  // who cannot see it is not told less than one who can.
  function treeBlock(data) {
    var tree = document.createElement('div');
    tree.className = 'gs-tree';
    tree.setAttribute('aria-hidden', 'true');
    var slots = document.createElement('div');
    slots.className = 'gs-tree-slots';
    data.steps.forEach(function (step) {
      var slot = document.createElement('span');
      slot.className = 'gs-tree-slot' + (step.done ? ' gs-tree-slot-done' : '');
      var branch = document.createElement('span');
      branch.className = 'gs-tree-branch';
      var leaf = document.createElement('span');
      leaf.className = step.done ? 'gs-tree-leaf' : 'gs-tree-leaf gs-sprout';
      branch.appendChild(leaf);
      slot.appendChild(branch);
      slots.appendChild(slot);
    });
    tree.appendChild(slots);
    return tree;
  }

  // The certificate row and what it says. The guide issues the certificate once
  // the volunteer says they are done in the volunteer Slack.
  function certificateBlock(data) {
    var cert = data.certificate || {};
    var block = document.createDocumentFragment();
    var row = document.createElement('div');
    row.className = 'gs-cert';
    var seal = document.createElement('span');
    seal.className = cert.ready ? 'gs-seal gs-done' : 'gs-seal gs-sprout';
    var title = document.createElement('span');
    title.className = 'gs-cert-title';
    title.textContent = 'Onboarding certificate';
    row.appendChild(seal);
    row.appendChild(title);
    var hint = document.createElement('p');
    hint.className = 'gs-hint';
    hint.textContent = cert.words || '';
    block.appendChild(row);
    block.appendChild(hint);
    return { block: block, seal: seal, hint: hint };
  }

  // The certificate's mark and its words.
  function setCertificate(certificate, cert) {
    if (!certificate) return;
    certificate.seal.className = cert.ready ? 'gs-seal gs-done' : 'gs-seal gs-sprout';
    certificate.hint.textContent = cert.words || '';
  }

  // Whether the list is finished: every step of it is done. The same rule the
  // server uses, read from what the server said.
  function isSettled(data) {
    var cert = (data && data.certificate) || {};
    return cert.ready === true;
  }

  // How many of the steps are done. It is counted from the boxes, so it is
  // right the moment a step is ticked, and does not wait for the server. A
  // finished list has no boxes to count, so it is counted from the steps the
  // server said were done.
  function countDone(parts) {
    var done = 0;
    parts.steps.forEach(function (one) {
      if (one.box) {
        if (one.box.checked) done++;
      } else if (one.done) {
        done++;
      }
    });
    return done;
  }

  // The count sits in the card's heading, where the mock puts the index's numbers.
  function countIn(host, done, total) {
    var card = host.closest('.card');
    if (!card) return;
    var head = card.querySelector('.card-header');
    if (!head) return;
    var count = head.querySelector('.gs-count');
    if (!count) {
      count = document.createElement('span');
      count.className = 'gs-count';
      head.appendChild(count);
    }
    count.textContent = done + '/' + total;
    count.setAttribute('title', done + ' of ' + total + ' steps done');
  }

  // The button that opens the checklist on a narrow screen. There the card
  // stands above everything else, and an open list pushes the rest of the page
  // down; on a wide screen the list is beside the other cards and stays open,
  // and the button is not there.
  function foldIn(host) {
    var card = host.closest('.card');
    if (!card) return;
    var head = card.querySelector('.card-header');
    if (!head) return;
    if (!host.id) host.id = 'volkit-getting-started-' + (++SEQ);
    // On the onboarding page the list is the page's own point: the volunteer is
    // there to work through it, so it starts open. A reference card on the
    // dashboard folds as it always did.
    if (modeOf(host) === 'checklist') host.classList.add('gs-open');
    var button = head.querySelector('.gs-toggle');
    if (!button) {
      button = document.createElement('button');
      button.type = 'button';
      button.className = 'gs-toggle';
      button.setAttribute('aria-controls', host.id);
      head.appendChild(button);
      button.addEventListener('click', function () {
        var open = host.classList.toggle('gs-open');
        button.setAttribute('aria-expanded', String(open));
        button.textContent = open ? 'Hide' : 'Show';
      });
    }
    var open = host.classList.contains('gs-open');
    button.setAttribute('aria-expanded', String(open));
    button.textContent = open ? 'Hide' : 'Show';
  }

  ensureStyles();
  loadKit().then(define, function () {
    document.querySelectorAll('volkit-team-articles, volkit-my-articles, volkit-getting-started')
      .forEach(function (card) { card.hidden = true; });
  });
})();
