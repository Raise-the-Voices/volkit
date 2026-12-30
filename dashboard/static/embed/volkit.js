// VolKit cards. Vanilla custom elements: no framework, no build step, no shadow
// DOM. Each says so, in one quiet line, when it has nothing to show.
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

  // How long the celebration is held before the dashboard comes by itself.
  // This is a message's worth of time to read, not an animation's: it is not a
  // duration of anything, so it is not a theme token.
  var CELEBRATION_MS = 5000;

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
    // The page's own link may name the file with a hash: volkit.1a2b3c.css.
    if (document.querySelector('link[href*="/volkit."][href*=".css"]')) return;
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

  // A list card: GET <path>, one row per item from row(item), a quiet line when empty.
  function defineList(kit, tag, path, row, more) {
    if (customElements.get(tag)) return;
    customElements.define(tag, class extends HTMLElement {
      connectedCallback() {
        // The grid moves a card when it arranges the page, and a card that moves
        // is connected again. The work is done once: the list is already there
        // the second time, and a card that said it was empty stays so. Without
        // this, every move built the skeleton and asked for the list again, and
        // the change of height made the grid move the card once more.
        if (this.started) return;
        this.started = true;
        var host = this;
        // While the answer is on its way, the card holds the shape of the list
        // that is coming: the page does not jump when it arrives.
        host.replaceChildren(kit.skeleton(host, ARTICLE_PLACEHOLDER));
        kit.busy(host, true);
        // A card with nothing to show stays, with its heading, and says so.
        function leave() {
          kit.empty(host);
        }
        // 404 is a Ghost that is not set up; any other failure is said as one.
        function fail(error) {
          if (error && error.message === 'http 404') {
            return kit.empty(host, 'Ghost is not set up on this site yet.');
          }
          if (error && error.message === 'http 403') {
            return kit.empty(host, 'These are found by your email, and it is not verified yet. '
              + 'Verify it with LinkedTrust, then sign out and in again.');
          }
          kit.empty(host, 'This list can\u2019t be loaded right now.');
        }
        kit.getJSON(host, '/api' + path).then(function (items) {
          if (items && items.no_author) {
            return kit.empty(host, 'No Ghost author uses your email, so there are no articles to show.');
          }
          if (!Array.isArray(items)) return leave();
          var list = document.createElement('ul');
          items.forEach(function (item) {
            var li = row(item);
            if (li) list.appendChild(li);
          });
          if (!list.children.length) return leave();
          host.replaceChildren(list);
          var after = more && more(items);
          if (after) host.appendChild(after);
          kit.busy(host, false);
          host.hidden = false;
        }).catch(fail);
      }
    });
  }

  function link(text, href) {
    var a = document.createElement('a');
    a.textContent = text;
    a.href = href;
    return a;
  }

  // A link to another site opens in a tab of its own, so the dashboard stays
  // where the person left it; a link to a page of this site stays in the tab.
  function away(a) {
    try {
      if (new URL(a.href, location.href).origin !== location.origin) {
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
      }
    } catch (e) { /* an address that cannot be read is left as it is */ }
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
    // The person's own posts in Ghost: the server says the order and the words
    // for each state; the title opens Ghost's editor.
    defineList(kit, 'volkit-my-articles', '/articles/mine/', function (post) {
      if (!safeUrl(post.edit_url)) return null;
      var li = document.createElement('li');
      li.appendChild(link(post.title || '(untitled)', post.edit_url));
      if (safeUrl(post.url)) {
        var view = link('View', post.url);
        view.className = 'view';
        li.appendChild(view);
      }
      if (post.label) {
        var status = document.createElement('span');
        status.className = 'badge';
        status.textContent = post.label;
        li.appendChild(status);
      }
      var t = when(post.updated_at);
      if (t) li.appendChild(t);
      return li;
    }, function (posts) {
      // The card shows the newest few; Ghost holds the rest.
      var from = posts.filter(function (post) { return safeUrl(post.edit_url) && post.edit_url.indexOf('#/editor/') !== -1; })[0];
      if (!from) return null;
      var line = document.createElement('p');
      line.className = 'vk-all';
      line.appendChild(link('All your posts in Ghost \u2192', from.edit_url.split('#')[0] + '#/posts'));
      return line;
    });
    defineGettingStarted(kit);
  }

  // The getting-started card: the steps, the person's ticks, the certificate.
  function defineGettingStarted(kit) {
    if (customElements.get('volkit-getting-started')) return;
    customElements.define('volkit-getting-started', class extends HTMLElement {
      connectedCallback() {
        var host = this;
        // The celebration is showing. The grid re-connects a card when it
        // rearranges the page, and the flow must not start over: the words
        // stay, and the timer that was running keeps its own time.
        if (host.celebrationBlock) {
          host.replaceChildren(host.celebrationBlock);
          kit.busy(host, false);
          host.hidden = false;
          return;
        }
        // While the answer is on its way, the card holds the shape of the
        // checklist that is coming: the page does not jump when it arrives.
        host.replaceChildren(kit.skeleton(host, STEP_PLACEHOLDER));
        kit.busy(host, true);
        kit.getJSON(host, '/api/me/onboarding/').then(function (data) {
          if (!data || !Array.isArray(data.steps) || !data.steps.length) return kit.empty(host);
          paintGettingStarted(host, data, kit);
        }).catch(function () { kit.empty(host, 'Getting started can\u2019t be loaded right now.'); });
      }

      // The grid re-connects a card when it rearranges the page. A running
      // timer must not outlive the element it belongs to: the volunteer may
      // have gone, and a timer that fires into a page they have left is a
      // surprise. So the timer is cleared here.
      disconnectedCallback() {
        clearCelebration(this);
      }
    });
  }

  // Which of the two renderings this is. The same steps are a checklist to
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
      var start = startHere(data);
      if (start) host.replaceChildren(start, parts.list);
      else host.replaceChildren(parts.list);
    } else {
      host.replaceChildren(parts.tree, parts.list, parts.certificate.block);
    }
    if (safeUrl(data.guide_url)) {
      var guide = away(link('Open the onboarding guide →', data.guide_url));
      guide.className = 'gs-guide';
      host.appendChild(guide);
    }
    kit.busy(host, false);
    host.hidden = false;
    var done = countDone(parts);
    countIn(host, done, parts.steps.length);
    // Every step is done, so the list on the dashboard is only there to look
    // back at: it folds away at every width, and the button brings it back.
    host.classList.toggle('gs-finished', parts.mode === 'reference' && done === parts.steps.length);
    foldIn(host);
  }

  // The line that tells a new volunteer where to begin: the first step that is
  // not done, said in words and linked to where it goes. A person who has done
  // every step gets no line. It stays on screen when the card is folded.
  function startHere(data) {
    var next = null;
    for (var i = 0; i < data.steps.length; i++) {
      if (!data.steps[i].done) { next = data.steps[i]; break; }
    }
    if (!next) return null;
    var line = document.createElement('p');
    line.className = 'gs-start';
    var lead = document.createElement('span');
    lead.className = 'gs-start-lead';
    lead.textContent = 'Start here: ';
    line.appendChild(lead);
    if (safeUrl(next.url)) line.appendChild(link(next.label, next.url));
    else line.appendChild(document.createTextNode(next.label));
    return line;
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
      if (safeUrl(step.url)) text.appendChild(away(link(step.label, step.url)));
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
      // A reference has no box and no tree, so each step says how it stands: a
      // tick on a done one, an open ring on one still to do. The mark is not a
      // control, and a screen reader gets the word.
      if (mode === 'reference') li.appendChild(stepMark(!!step.done));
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
      steps.push({ id: step.id, row: li, box: box, count: count, done: !!step.done });
    });
    var parts = {
      mode: mode,
      settled: settled,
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
      // A press on the row's free space ticks it too; the name is a link to the guide.
      one.row.addEventListener('click', function (event) {
        if (event.target === one.box || event.target.closest('a')) return;
        one.box.click();
      });
    });
    return parts;
  }

  // The mark of a step in the reference list, and what it says in words.
  function stepMark(done) {
    var mark = document.createElement('span');
    mark.className = done ? 'gs-check gs-check-done' : 'gs-check';
    var said = document.createElement('span');
    said.className = 'gs-said';
    said.textContent = done ? 'Done: ' : 'To do: ';
    mark.appendChild(said);
    return mark;
  }

  // A step is ticked. The mark answers at once, so the tree and the box never
  // disagree: they are one thing, and they say the same thing the moment the
  // person acts. The server is told, and the card is not built again.
  function tickOne(host, parts, one, index, kit) {
    var done = one.box.checked;
    setMark(parts, index, done);
    one.count.textContent = done ? '1/1' : '0/1';
    countIn(host, countDone(parts), parts.steps.length);
    // Pressed again while the write is on its way: it is sent when that one is answered.
    // The box is not disabled meanwhile: that would take the keyboard off it.
    if (one.writing) return;
    // Whether the list was finished before this tick. The celebration is for
    // the transition into a finished list, so this has to be read before the
    // write and not after it.
    var wasSettled = parts.settled;
    one.writing = true;
    // What was written after this press is newer than what its answer says.
    var pressed = parts.clock = (parts.clock || 0) + 1;
    if (parts.failed) parts.failed.remove();
    kit.post(host, '/api/me/onboarding/', { step: one.id, done: done })
      .then(function (fresh) {
        one.writing = false;
        one.written = parts.clock = parts.clock + 1;
        if (one.box.checked !== done) return tickOne(host, parts, one, index, kit);
        if (!fresh) return;
        // The server's own answer is the truth, and the card follows it: but not for
        // another step that is being written, or was since this press.
        var stale = false;
        if (fresh.steps) {
          fresh.steps.forEach(function (step, at) {
            var mine = parts.steps[at];
            if (!mine || mine.id !== step.id) return;
            if (mine !== one && (mine.writing || mine.written > pressed)) {
              stale = true;
              return;
            }
            if (mine.box) mine.box.checked = !!step.done;
            setMark(parts, at, !!step.done);
            mine.done = !!step.done;
            mine.count.textContent = step.done ? '1/1' : '0/1';
          });
        }
        var finished = isSettled(fresh) && countDone(parts) === parts.steps.length;
        if (fresh.certificate && (finished || !stale)) setCertificate(parts.certificate, fresh.certificate);
        countIn(host, countDone(parts), parts.steps.length);
        // The celebration is for the moment the list is finished, and only for
        // that moment. The list was not finished before the write and is
        // finished now, so this is the transition. A volunteer who opens a page
        // with a finished list sees the list, not a second congratulations.
        if (parts.mode === 'checklist' && !wasSettled && finished) {
          celebrate(host, parts, kit);
        }
      })
      .catch(function (error) {
        // The server did not take it. The mark goes back to where it was, so
        // the tree and the box say the same thing again.
        one.box.checked = !done;
        setMark(parts, index, !done);
        one.count.textContent = done ? '0/1' : '1/1';
        one.writing = false;
        countIn(host, countDone(parts), parts.steps.length);
        if (!parts.failed) {
          parts.failed = document.createElement('p');
          parts.failed.className = 'gs-hint';
          parts.failed.setAttribute('role', 'alert');
        }
        parts.failed.textContent = error.signedOut || 'That tick was not saved. Try again.';
        host.appendChild(parts.failed);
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

  // The closing row under the steps: a check mark, and where the list stands.
  function certificateBlock(data) {
    var cert = data.certificate || {};
    var block = document.createDocumentFragment();
    var row = document.createElement('div');
    row.className = 'gs-cert';
    var seal = document.createElement('span');
    seal.className = cert.ready ? 'gs-seal gs-done' : 'gs-seal gs-sprout';
    var title = document.createElement('span');
    title.className = 'gs-cert-title';
    title.textContent = 'Onboarding';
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

  // The celebration: the moment the last step is done.
  //
  // It takes the place of the checklist, in the same element, so the volunteer
  // sees the steps they just ticked and then the words: the tree's last leaf
  // opening is the moment.
  //
  // It says three things and no more: that the steps are done, that they are
  // ready to start on the project, and where to go next. Nothing is issued for
  // finishing, so it promises nothing.
  //
  // The dashboard comes by itself after a few seconds. The button is there from
  // the first moment, so nobody is held against their will.
  function celebrate(host, parts, kit) {
    // A re-connected element must not run this again. The grid re-connects a
    // card when it rearranges the page, and a second run would congratulate
    // the volunteer a second time for the same work.
    if (host.celebrationStarted) return;
    host.celebrationStarted = true;

    var block = document.createElement('div');
    block.className = 'gs-celebration';

    var title = document.createElement('h2');
    title.className = 'gs-celebration-title';
    var total = parts.steps.length;
    title.textContent = total === 1
      ? 'Congratulations. The step is done.'
      : 'Congratulations. All ' + total + ' steps are done.';
    block.appendChild(title);

    var said = document.createElement('p');
    said.className = 'gs-celebration-said';
    said.textContent =
      'You are ready to start on the project. The tasks waiting for you are on the dashboard, under “Do this next”.';
    block.appendChild(said);

    // The countdown is said, not shown as a bar: a bar would be a preview of
    // what is about to happen, and the flow asks for none.
    var countdown = document.createElement('p');
    countdown.className = 'gs-countdown';
    countdown.textContent = 'Taking you to the dashboard in a moment.';
    block.appendChild(countdown);

    var button = document.createElement('button');
    button.className = 'gs-celebration-go';
    button.type = 'button';
    button.textContent = 'Go to the dashboard';
    button.addEventListener('click', function () {
      // The volunteer chooses to go now, so the timer is cleared first: it
      // must not fire into a page they have left.
      clearCelebration(host);
      location.assign('/');
    });
    block.appendChild(button);

    // The checklist gives way to the words. The steps are not torn down and
    // built again: the element swaps what is in it, so what is on the page
    // when the celebration arrives is the list they just worked through.
    //
    // The words are held on the element, so a card that is re-connected — the
    // grid does that when it rearranges the page — puts them back as they
    // were, and the flow does not start over.
    host.celebrationBlock = block;
    host.replaceChildren(block);
    host.classList.add('gs-celebrating');
    kit.busy(host, false);
    host.hidden = false;
    // The box that was ticked has left the page: the keyboard goes to the words that
    // took its place, and a screen reader reads them.
    title.tabIndex = -1;
    title.focus();

    // The count in the card's heading is the checklist's own: how far the
    // person got with it. There is no list on the page now, so the count goes
    // with it.
    var card = host.closest('.card');
    var count = card && card.querySelector('.gs-count');
    if (count) count.textContent = '';

    // The timer is held on the element, so it is cleared when the element goes
    // away and when it has done its work.
    host.celebrationTimer = setTimeout(function () {
      clearCelebration(host);
      location.assign('/');
    }, CELEBRATION_MS);
  }

  // The celebration's timer, let go. It is called when the timer has fired,
  // when the volunteer chose to go, and when the element is disconnected.
  function clearCelebration(host) {
    if (host.celebrationTimer) {
      clearTimeout(host.celebrationTimer);
      host.celebrationTimer = null;
    }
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

  // The button that opens the list. On a narrow screen the card stands above
  // everything else, and an open list pushes the rest of the page down. On a
  // wide screen the list is beside the other cards and stays open, and the
  // button is not there, until every step is done: then the list is folded at
  // every width and the button is there at every width.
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
    button.classList.toggle('gs-toggle-always', host.classList.contains('gs-finished'));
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
