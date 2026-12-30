// The Amplify section: the posts a volunteer can share — who they are from, the
// facts they hold, and where they point. It is this app's own list, and it
// talks to this app's own backend, given as data-up.
//
// A post holds the link and the facts. The words are the volunteer's: the share
// buttons hand over the post's own page and no words of ours.
//
// Every post has a page of its own here, /amplify/<id>/, and that is the link
// the buttons carry: a real page, with the facts on it. It is worked out by the
// server from the request, so it is right on whatever host this app answers on.
//
// The list is the posts written by hand in this app and the site's own latest
// posts, read from Ghost, in one list: the server merges them, newest first. A
// post of the site's carries Ghost's own address as its share link.
//
// The list of posts and the editor's form are here. The rules of the form live
// in amplify/schema.mjs; this file shows what the server says, and keeps out of
// the way of what a person reads.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SCHEMA = new URL('amplify/schema.mjs', HERE).href;
  var SLUG = 'volkit-amplify';
  var VISIBLE = 3;  // the posts on show to begin with
  var COUNT = 0;    // the lists on the page, each with a name of its own

  // The placeholder for a post: a badge and a name, the text of the post, and
  // the row of share buttons under it. The page holds its shape while the posts
  // are coming.
  var PLACEHOLDER = [
    [{ bars: ['28%', '18%'] }],
    [{ bars: ['78%'] }],
    [{ bars: ['22%', '16%'] }],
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

  function chip(text) {
    var span = document.createElement('span');
    span.className = 'amp-fact';
    span.textContent = text;
    return span;
  }

  // How old a post is, the way the mock shows it: "2h", "Tue", "24 Jul".
  function when(iso) {
    var then = Date.parse(iso);
    if (isNaN(then)) return null;
    var minutes = Math.floor((Date.now() - then) / 60000);
    if (minutes < 1) return 'now';
    if (minutes < 60) return minutes + 'm';
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return hours + 'h';
    var days = Math.floor(hours / 24);
    if (days < 7) return new Date(then).toLocaleDateString(undefined, { weekday: 'short' });
    return new Date(then).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  }

  // The post's own page, which the server built from the request: an address,
  // http or https, and nothing else.
  function isWebLink(url) {
    return typeof url === 'string' && /^https?:\/\/\S+$/i.test(url);
  }

  // The places a post can be shared. These are links a person follows, not a
  // backend this app reads.
  function destinations(link) {
    return [
      { name: 'Bluesky', href: 'https://bsky.app/intent/compose?text=' + encodeURIComponent(link) },
      { name: 'X', href: 'https://x.com/intent/tweet?url=' + encodeURIComponent(link) },
      { name: 'LinkedIn', href: 'https://www.linkedin.com/sharing/share-offsite/?url=' + encodeURIComponent(link) },
      { name: 'WhatsApp', href: 'https://api.whatsapp.com/send?text=' + encodeURIComponent(link) },
    ];
  }

  // Put the link on the clipboard. The browser's own way first; the old way
  // when the browser will not let a page near the clipboard.
  function writeClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var field = document.createElement('textarea');
      field.value = text;
      field.setAttribute('readonly', 'readonly');
      field.style.position = 'fixed';
      field.style.opacity = '0';
      document.body.appendChild(field);
      field.select();
      var copied = false;
      try { copied = document.execCommand('copy'); } catch (error) { copied = false; }
      field.remove();
      if (copied) resolve();
      else reject(new Error('the clipboard is not reachable'));
    });
  }

  // The words of a list, typed with commas between them. A list nobody touched goes back as it
  // was: one of its own words may hold a comma, and splitting it would make two of it.
  function listed(text, kept) {
    if (kept && text === kept.join(', ')) return kept.slice();
    return text.split(',').map(function (word) { return word.trim(); }).filter(Boolean);
  }

  // What the form holds, in the shape the checker wants. `post` is the one being changed.
  function readForm(form, post) {
    var field = function (name) {
      return form.querySelector('[name="' + name + '"]');
    };
    var text = function (name) {
      var input = field(name);
      return input ? input.value : '';
    };
    return {
      author: text('author'),
      initials: text('initials'),
      handle: text('handle'),
      summary: text('summary'),
      facts: listed(text('facts'), post && post.facts),
      source_url: text('source_url'),
    };
  }

  // What is sent for a row that was there: with the version the editor read, so the server can
  // refuse a save over somebody else's change. An older server gives none, and none is sent.
  function versioned(values, editing) {
    if (!editing || editing.version === undefined) return values;
    return Object.assign({}, values, { version: editing.version });
  }

  // What is in the fields now, as one string: two that are equal say that nothing was typed between.
  function written(form) {
    return JSON.stringify(Array.prototype.map.call(form.querySelectorAll('[name]'), function (input) {
      return input.value;
    }));
  }

  // The row of what a person can do with a post: share it, or take the link.
  // It is one element, so the post's own page and the card of the dashboard
  // have the same buttons.
  customElements.define('volkit-share', class extends HTMLElement {
    connectedCallback() {
      if (this.started) return;
      this.started = true;
      var host = this;
      var link = isWebLink(this.dataset.url) ? this.dataset.url : '';
      var title = this.dataset.title || '';
      if (!link) return;

      var share = document.createElement('button');
      share.type = 'button';
      share.className = 'btn amp-share-btn';
      share.textContent = 'Share…';
      share.addEventListener('click', function () { host.share(title, link); });
      this.appendChild(share);

      destinations(link).forEach(function (target) {
        var go = document.createElement('a');
        go.className = 'amp-share-btn';
        go.href = target.href;
        go.target = '_blank';
        go.rel = 'noopener noreferrer';
        go.textContent = target.name;
        // Every post has the same three links; the post's name tells them apart.
        if (title) go.setAttribute('aria-label', target.name + ': ' + (title.length > 80 ? title.slice(0, 80) + '…' : title));
        // The person has the link and is on their way with it: it is written
        // down that they shared the post.
        go.addEventListener('click', function () { host.record(); });
        host.appendChild(go);
      });

      var copy = document.createElement('button');
      copy.type = 'button';
      copy.className = 'amp-share-btn amp-copy';
      copy.textContent = 'Copy link';
      copy.addEventListener('click', function () { host.copy(link); });
      this.appendChild(copy);

      // On the page before anything is copied: a screen reader reads a change to
      // a status it already knows, and may miss one that arrives with its words.
      this.copied = document.createElement('span');
      this.copied.className = 'amp-copied';
      this.copied.setAttribute('role', 'status');
      this.appendChild(this.copied);
    }

    // The share button: the phone's own share sheet where there is one, and
    // the link on the clipboard where there is not.
    share(title, link) {
      var host = this;
      if (!navigator.share) {
        this.copyLink(link);
        return;
      }
      navigator.share({ title: title, url: link }).then(function () {
        host.record();
      }).catch(function (error) {
        // The person closed the sheet: nothing went wrong, so nothing is said.
        if (error && error.name === 'AbortError') return;
        host.copyLink(link);
      });
    }

    // The copy button: the link, and a word that says it worked.
    copy(link) {
      var host = this;
      writeClipboard(link).then(function () {
        host.copied.textContent = 'Copied ✓';
        setTimeout(function () { host.copied.textContent = ''; }, 1600);
        host.record();
      }).catch(function () {
        host.say('The link could not be copied.', true);
      });
    }

    // No share sheet: the link goes on the clipboard instead.
    copyLink(link) {
      var host = this;
      writeClipboard(link).then(function () {
        host.say('The link is on the clipboard.');
        host.record();
      }).catch(function () {
        host.say('The link could not be copied.', true);
      });
    }

    // That this person shared the post. It is one person's: nobody else sees
    // it, and nobody else can take it away.
    record() {
      var host = this;
      var postId = this.dataset.postId;
      if (!postId) return;
      loadKit().then(function (kit) {
        return kit.request(host, 'POST', '/api/amplify/' + postId + '/share/', {})
          .then(function () {
            kit.changed('shared', postId);
            // On the post's own page there is no card to say it: the page says
            // it here.
            if (!host.closest('volkit-amplify')) host.markShared();
          });
      }).catch(function () {
        // The person has the link and is sharing it. A share that could not be
        // written down is not worth a word on the page.
      });
    }

    // That the post has been shared, said where there is no card to say it in.
    markShared() {
      var note = document.createElement('span');
      note.className = 'amp-shared-note';
      note.setAttribute('role', 'status');
      note.textContent = 'Shared ✓';
      this.appendChild(note);
      setTimeout(function () { note.remove(); }, 1600);
    }

    // What it says, where a person reads it: under the list on the card, and
    // beside the buttons on the post's own page.
    say(text, isError) {
      var card = this.closest('volkit-amplify');
      if (card && card.say) {
        card.say(text, isError);
        return;
      }
      var note = document.createElement('span');
      note.className = 'amp-share-note' + (isError ? ' amp-status-error' : '');
      note.setAttribute('role', 'status');
      note.textContent = text;
      this.appendChild(note);
      setTimeout(function () { note.remove(); }, 1600);
    }
  });

  customElements.define('volkit-amplify', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once: the list is already there
      // the second time, and the buttons are wired once.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.posts = [];
      this.canEdit = false;
      this.editing = null;
      // Which opening of the dialog this is. It moves on when the form opens and when it
      // closes, so an answer that comes late knows the form is no longer the one it is for.
      this.turn = 1;
      this.fresh = null;
      this.expanded = false;
      this.listId = 'volkit-amplify-list-' + (++COUNT);
      this.schemaPromise = null;
      this.status = document.createElement('p');
      this.status.className = 'amp-status';
      this.status.setAttribute('role', 'status');
      this.section = this.closest('.amplify-section');
      this.dialog = this.section ? this.section.querySelector('#amplify-dialog') : null;
      this.form = this.dialog ? this.dialog.querySelector('#amplify-form') : null;
      this.confirm = this.form ? this.form.querySelector('[data-amplify-confirm]') : null;
      this.wire();
      // A post that has been shared says so, on the card.
      document.addEventListener(SLUG + ':changed', function (event) {
        var detail = event.detail || {};
        if (detail.type !== 'shared') return;
        var post = host.posts.find(function (one) { return String(one.id) === String(detail.id); });
        if (!post) return;
        post.shared = true;
        host.markShared(post.id);
        host.countWaiting();
      });
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the posts
        // that are coming: the page does not jump when they arrive.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        return kit.getJSON(host, '/api/amplify/');
      }).then(function (data) {
        host.take(data);
        host.paint();
      }).catch(function () {
        // The line takes the placeholder's place: the card is not still waiting.
        host.replaceChildren(host.status);
        host.removeAttribute('aria-busy');
        if (host.kit) host.kit.busy(host, false);
        host.count(0);  // nothing to count that can be seen
        host.say('The posts could not be loaded.', true);
      });
    }

    // What the server said: the posts there are, and whether this person may
    // change them. Every post is in the list, in the order the server gives
    // them. A post that was just saved is the one the eye goes to.
    take(data, focus) {
      this.canEdit = !!(data && data.can_edit);
      this.posts = (data && Array.isArray(data.posts)) ? data.posts : [];
      this.fresh = (focus && focus.id) ? focus.id : null;
    }

    // The posts there are to share. Each one says who it is from, what it holds
    // and where it points, and what a person can do with it. The first few are
    // on show to begin with, and the rest is one click away: a long list does
    // not stretch the page down.
    paint() {
      var host = this;
      if (!this.posts.length) {
        var empty = document.createElement('p');
        empty.className = 'amp-empty';
        empty.textContent = this.canEdit
          ? 'There is no post yet. Add one.'
          : 'There is no post to share right now.';
        this.replaceChildren(empty, this.status);
        if (this.kit) this.kit.busy(this, false);
        this.count(0);
        return;
      }
      // The post that was just saved is on top of the list. If it is not among
      // the ones on show, the list opens: it is there to be read.
      if (this.fresh && !this.posts.slice(0, VISIBLE).some(function (post) { return post.id === host.fresh; })) {
        this.expanded = true;
      }
      var list = document.createElement('div');
      list.className = 'amp-list';
      list.id = this.listId;
      // The posts that are on show are always there. The rest is a group of
      // their own, and the group opens and closes: the list grows and shrinks
      // smoothly rather than snapping between two sets of rows.
      var shown = document.createElement('div');
      shown.className = 'vk-list-rows';
      shown.setAttribute('role', 'list');
      this.posts.slice(0, VISIBLE).forEach(function (post) { shown.appendChild(host.item(post)); });
      list.appendChild(shown);
      if (this.posts.length > VISIBLE) {
        var rest = document.createElement('div');
        rest.className = 'vk-list-rest';
        var restRows = document.createElement('div');
        restRows.className = 'vk-list-rows';
        restRows.setAttribute('role', 'list');
        this.posts.slice(VISIBLE).forEach(function (post) { restRows.appendChild(host.item(post)); });
        rest.appendChild(restRows);
        if (this.expanded) rest.classList.add('vk-list-open');
        list.appendChild(rest);
      }
      var parts = [list];
      if (this.posts.length > VISIBLE) parts.push(this.moreButton());
      parts.push(this.status);
      this.replaceChildren.apply(this, parts);
      if (this.kit) this.kit.busy(this, false);
      this.countWaiting();
      this.fresh = null;
    }

    // The button that opens the rest of the list, and closes it again. It says
    // how many posts are waiting.
    moreButton() {
      var host = this;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'amp-alt amp-more';
      button.setAttribute('aria-expanded', this.expanded ? 'true' : 'false');
      button.setAttribute('aria-controls', this.listId);
      var hidden = this.posts.length - VISIBLE;
      button.textContent = this.expanded ? 'Show fewer' : 'Read more (' + hidden + ' more)';
      button.addEventListener('click', function () {
        host.expanded = !host.expanded;
        // The group that holds the rest of the rows opens and closes where it
        // stands: the rows are already on the page, so the list grows and
        // shrinks rather than being built again.
        var rest = host.querySelector('.vk-list-rest');
        if (rest) rest.classList.toggle('vk-list-open', host.expanded);
        button.setAttribute('aria-expanded', host.expanded ? 'true' : 'false');
        button.textContent = host.expanded ? 'Show fewer' : 'Read more (' + hidden + ' more)';
      });
      return button;
    }

    // That this person shared the post: the card says so, beside the time.
    markShared(id) {
      var li = this.querySelector('[data-post="' + id + '"]');
      if (!li) return;
      var head = li.querySelector('.amp-post-head');
      if (!head || head.querySelector('.amp-shared')) return;
      var shared = document.createElement('span');
      shared.className = 'amp-shared';
      shared.textContent = 'Shared';
      head.appendChild(shared);
    }

    // Waiting are the posts this person has not shared yet.
    countWaiting() {
      this.count(this.posts.filter(function (post) { return !post.shared; }).length);
    }

    // The count of posts waiting, beside the card's title. With no posts there
    // is nothing waiting, so the count is not there either.
    count(waiting) {
      var title = this.section ? this.section.querySelector('.amplify-card-title') : null;
      if (!title) return;
      var count = title.querySelector('.amplify-count');
      if (!waiting) {
        if (count) count.remove();
        return;
      }
      if (!count) {
        count = document.createElement('span');
        count.className = 'amplify-count';
        count.setAttribute('data-amplify-count', '');
        title.appendChild(count);
      }
      count.textContent = waiting + ' waiting';
    }

    // One post: who it is from, what it holds, where it points, and what a
    // person can do with it.
    item(post) {
      var li = document.createElement('li');
      li.setAttribute('role', 'listitem');
      li.className = 'amp-post';
      li.setAttribute('data-post', post.id);
      if (this.fresh === post.id) li.classList.add('amp-post-new');

      var head = document.createElement('div');
      head.className = 'amp-post-head';

      var badge = document.createElement('span');
      badge.className = 'amp-badge';
      badge.textContent = post.badge || '';
      badge.setAttribute('aria-hidden', 'true');
      head.appendChild(badge);

      var name = document.createElement('span');
      name.className = 'amp-name';
      name.textContent = post.author;
      head.appendChild(name);

      if (post.handle) {
        var handle = document.createElement('span');
        handle.className = 'amp-handle';
        handle.textContent = post.handle;
        head.appendChild(handle);
      }

      var spacer = document.createElement('span');
      spacer.className = 'amp-spacer';
      head.appendChild(spacer);

      // Where the post comes from, said quietly: the site's own posts are read
      // from Ghost, the others are written by hand in this app.
      var source = document.createElement('span');
      source.className = 'amp-source';
      source.textContent = post.source === 'ghost' ? 'Ghost' : 'By hand';
      head.appendChild(source);

      var text = when(post.created_at);
      if (text) {
        var time = document.createElement('time');
        time.className = 'amp-when';
        time.dateTime = post.created_at;
        time.textContent = text;
        head.appendChild(time);
      }

      // A post this person has shared says so.
      if (post.shared) {
        var shared = document.createElement('span');
        shared.className = 'amp-shared';
        shared.textContent = 'Shared';
        head.appendChild(shared);
      }
      li.appendChild(head);

      var summary = document.createElement('p');
      summary.className = 'amp-post-text';
      summary.textContent = post.summary;
      li.appendChild(summary);

      if ((post.facts || []).length) {
        var facts = document.createElement('div');
        facts.className = 'amp-facts';
        post.facts.forEach(function (fact) { facts.appendChild(chip(fact)); });
        li.appendChild(facts);
      }

      li.appendChild(this.actions(post));
      return li;
    }

    // The row of what a person can do with a post: the ways to share it, and
    // the editor's own controls at the other end of it.
    actions(post) {
      var host = this;
      var row = document.createElement('div');
      row.className = 'amp-share';

      var share = document.createElement('volkit-share');
      share.dataset.up = this.dataset.up || '';
      share.dataset.url = post.share_url || '';
      share.dataset.title = post.title || post.summary || '';
      share.dataset.postId = post.id;
      row.appendChild(share);

      // The editor's own controls, away from the volunteer's. A post of the
      // site's is read from Ghost and is changed there, so it has none.
      if (this.canEdit && post.source !== 'ghost') {
        var edit = document.createElement('span');
        edit.className = 'amp-post-edit';
        edit.appendChild(this.quiet('Edit this post', function () { host.openForm(post); }));
        var remove = this.quiet('Delete this post', function () {
          host.openForm(post);
          host.askDelete();
        });
        remove.classList.add('amp-remove');
        edit.appendChild(remove);
        row.appendChild(edit);
      }

      return row;
    }

    // A quiet text button, like the rest of the card.
    quiet(text, onClick) {
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'amp-alt';
      button.textContent = text;
      button.addEventListener('click', onClick);
      return button;
    }

    // The editor's form: add a post, change one, or delete one.
    wire() {
      var host = this;
      var add = this.section ? this.section.querySelector('[data-amplify-add]') : null;
      if (add) add.addEventListener('click', function () { host.openForm(null); });
      if (!this.form) return;
      this.form.addEventListener('submit', function (event) {
        event.preventDefault();
        host.save();
      });
      var cancel = this.form.querySelector('[data-amplify-cancel]');
      if (cancel) cancel.addEventListener('click', function () { host.askLeave(); });
      var close = this.form.querySelector('[data-amplify-close]');
      if (close) close.addEventListener('click', function () { host.askLeave(); });
      var remove = this.form.querySelector('[data-amplify-delete]');
      if (remove) remove.addEventListener('click', function () { host.askDelete(); });
      var yes = this.form.querySelector('[data-amplify-delete-yes]');
      if (yes) yes.addEventListener('click', function () { host.remove(); });
      var no = this.form.querySelector('[data-amplify-delete-no]');
      if (no) no.addEventListener('click', function () {
        host.hideConfirm();
        host.form.querySelector('[data-amplify-delete]').focus();
      });
      // The escape key, and a phone's back, close a dialog on their own; what was typed is asked about first.
      this.dialog.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') return;
        event.preventDefault();
        host.askLeave();
      });
      this.dialog.addEventListener('cancel', function (event) {
        event.preventDefault();
        host.askLeave();
      });
      // However it closed, the form is put back as it was, so the next time it opens it is not half a delete.
      this.dialog.addEventListener('close', function () { host.left(); });
      // A click on the backdrop, outside the dialog, closes it too. The press has to begin
      // there: selecting text and letting go outside the dialog is a click on it as well.
      var pressed = false;
      this.dialog.addEventListener('mousedown', function (event) { pressed = host.onBackdrop(event); });
      this.dialog.addEventListener('click', function (event) {
        if (pressed && host.onBackdrop(event)) host.askLeave();
        pressed = false;
      });
    }

    // Whether the pointer is on the backdrop: the dialog itself is what it met, outside its box.
    onBackdrop(event) {
      if (event.target !== this.dialog) return false;
      var box = this.dialog.getBoundingClientRect();
      return event.clientX < box.left || event.clientX > box.right
        || event.clientY < box.top || event.clientY > box.bottom;
    }

    // The form's heading, and the line under it.
    setTitle(title, sub) {
      var heading = this.dialog.querySelector('#amplify-dialog-title');
      if (heading) heading.textContent = title;
      var under = this.form.querySelector('[data-amplify-sub]');
      if (under) under.textContent = sub;
    }

    openForm(post) {
      var form = this.form;
      if (!form) return;
      this.turn += 1;
      this.editing = post || null;
      this.clearErrors();
      this.setTitle(post ? 'Edit the post' : 'Add a post',
        "The link and the facts. The words are the volunteer's.");
      var save = form.querySelector('[data-amplify-save]');
      if (save) save.textContent = post ? 'Save changes' : 'Save the post';
      this.show(null);
      form.querySelector('[data-amplify-delete]').hidden = !post;
      var set = function (name, value) {
        var input = form.querySelector('[name="' + name + '"]');
        if (input) input.value = value;
      };
      set('author', post ? post.author : '');
      set('initials', post ? post.initials : '');
      set('handle', post ? post.handle : '');
      set('summary', post ? post.summary : '');
      set('facts', post ? (post.facts || []).join(', ') : '');
      set('source_url', post ? (post.source_url || '') : '');
      this.opened = written(form);
      this.dialog.showModal();
      var first = form.querySelector('[name="author"]');
      if (first) first.focus();
    }

    // The dialog holds the fields, or one question: before a delete, or before
    // what was typed is thrown away. `question` is the block that asks, or none.
    show(question) {
      this.form.querySelector('.amplify-fields').hidden = !!question;
      this.form.querySelector('.amplify-dialog-actions').hidden = !!question;
      this.confirm.hidden = question !== this.confirm;
      if (this.question) this.question.hidden = question !== this.question;
    }

    // Leave the form. With something typed and not saved it asks first.
    askLeave() {
      if (this.question && !this.question.hidden) {
        this.stay();
        return;
      }
      if (written(this.form) === this.opened) {
        this.closeForm();
        return;
      }
      if (!this.question) this.question = this.leaveQuestion();
      this.setTitle('Leave without saving?', 'What you wrote here is not saved.');
      this.show(this.question);
      this.question.querySelector('.amplify-quiet').focus();
    }

    // Back to the fields, with what was typed in them.
    stay() {
      this.hideConfirm();
      var first = this.form.querySelector('[name="author"]');
      if (first) first.focus();
    }

    leaveQuestion() {
      var host = this;
      var box = document.createElement('div');
      box.className = 'amplify-confirm';
      var words = document.createElement('p');
      words.className = 'amplify-confirm-text';
      words.textContent = 'Close the form? What you wrote will be lost.';
      var close = document.createElement('button');
      close.type = 'button';
      close.className = 'btn amplify-danger';
      close.textContent = 'Close without saving';
      close.addEventListener('click', function () { host.closeForm(); });
      var keep = document.createElement('button');
      keep.type = 'button';
      keep.className = 'btn amplify-quiet';
      keep.textContent = 'Keep writing';
      keep.addEventListener('click', function () { host.stay(); });
      box.appendChild(words);
      box.appendChild(close);
      box.appendChild(keep);
      this.form.appendChild(box);
      return box;
    }

    closeForm() {
      if (this.dialog && this.dialog.open) this.dialog.close();
      this.left();
    }

    // The control of the list that has the keyboard now. Drawing the list again takes it
    // off the page, so it is remembered and given back.
    held() {
      var active = document.activeElement;
      if (!active || !this.contains(active)) return null;
      var row = active.closest('[data-post]');
      return { row: row && row.getAttribute('data-post'), text: active.textContent };
    }

    // Back to the same control of the same row; with the row gone, to the button that adds one.
    giveBack(held) {
      if (!held) return;
      var row = Array.prototype.filter.call(this.querySelectorAll('[data-post]'), function (one) {
        return one.getAttribute('data-post') === held.row;
      })[0];
      var all = Array.prototype.slice.call((row || this).querySelectorAll('button, a, summary'));
      var same = all.filter(function (one) { return one.textContent === held.text; })[0];
      var target = (held.row && !row) ? this.section && this.section.querySelector('[data-amplify-add]') : same || all[0];
      if (target) target.focus({ preventScroll: true });
    }

    // The form is closed: what was in it is let go. A row somebody else changed meanwhile
    // is read again, so opening it once more gives the row as it is now.
    left() {
      this.turn += 1;
      this.editing = null;
      if (!this.outdated) return;
      this.outdated = false;
      this.reload();
    }

    askDelete() {
      this.setTitle('Delete the post', 'It goes off the board, and its link says it is no longer offered.');
      this.show(this.confirm);
      var yes = this.form.querySelector('[data-amplify-delete-yes]');
      if (yes) yes.focus();
    }

    hideConfirm() {
      this.setTitle(this.editing ? 'Edit the post' : 'Add a post',
        "The link and the facts. The words are the volunteer's.");
      this.show(null);
    }

    remove() {
      var host = this;
      var post = this.editing;
      var turn = this.turn;
      if (!post || this.removing) return;
      this.removing = true;
      this.kit.request(this, 'DELETE', '/api/amplify/' + post.id + '/')
        .then(function () {
          host.removing = false;
          if (turn === host.turn) host.closeForm();
          host.say('The post was deleted.');
          host.reload();
        })
        .catch(function (error) {
          host.removing = false;
          host.notSaved(error.signedOut || 'The post was not deleted.', turn);
        });
    }

    save() {
      var host = this;
      // Those of the press: the form may close, and another open, before the answer comes.
      var turn = this.turn;
      var editing = this.editing;
      // A press while this form's save is on its way does nothing; the next form's may be sent.
      if (this.saving === turn) return;
      this.saving = turn;
      var done = function () { if (host.saving === turn) host.saving = 0; };
      var values = readForm(this.form, editing);
      this.clearErrors();
      this.schema().then(function (schema) {
        // Closed while the rules were coming: nothing is sent, and the card says so.
        if (turn !== host.turn) {
          host.notSaved('The post was not saved.', turn);
          return;
        }
        var parsed = schema.postSchema.safeParse(values);
        if (!parsed.success) {
          host.showErrors(schema.fieldErrors(parsed.error));
          return;
        }
        var path = editing ? '/api/amplify/' + editing.id + '/' : '/api/amplify/';
        return host.kit.request(host, editing ? 'PUT' : 'POST', path, versioned(parsed.data, editing))
          .then(function (answer) {
            if (turn === host.turn) host.closeForm();
            host.say(editing ? 'The post was changed.' : 'The post was added.');
            // The saved post is the one on offer, so it is there to be read.
            host.reload(answer.data);
          })
          .catch(function (error) {
            if (error.status === 409 && error.data && error.data.detail) {
              host.changedMeanwhile(String(error.data.detail), turn);
              return;
            }
            host.notSaved(error.signedOut || 'The post was not saved.', turn);
            if (turn === host.turn && error.status === 400 && error.data) host.showErrors(error.data);
          });
      }, function () {
        host.notSaved(turn === host.turn
          ? 'The post was not saved. What you wrote is still here. Try again.' : 'The post was not saved.', turn);
      }).then(done, done);
    }

    // Somebody else changed the row while this form was open. The server says so, and what
    // to do; it is said in the form alone, over the words it is about.
    changedMeanwhile(text, turn) {
      if (turn !== this.turn) {
        this.notSaved('The post was not saved: someone changed it meanwhile.', turn);
        this.reload();
        return;
      }
      this.outdated = true;
      if (this.question && !this.question.hidden) this.hideConfirm();
      this.showErrors({ form: text });
    }

    // Said in the form as well: while the dialog is open it covers the card's own line.
    notSaved(text, turn) {
      this.say(text, true);
      if (!this.form || turn !== this.turn) return;
      // Asked whether to leave meanwhile: the fields come back, with the message in them.
      if (this.question && !this.question.hidden) this.hideConfirm();
      this.showErrors({ form: text });
    }

    // The rules of the form, fetched the first time an editor needs them.
    schema() {
      var host = this;
      if (!this.schemaPromise) {
        // A browser may remember that an address failed, so a retry has its own.
        var url = this.schemaFails ? SCHEMA + '?retry=' + this.schemaFails : SCHEMA;
        this.schemaPromise = import(url).catch(function (error) {
          // A failed fetch is forgotten: the next press of Save tries again.
          host.schemaPromise = null;
          host.schemaFails = (host.schemaFails || 0) + 1;
          throw error;
        });
      }
      return this.schemaPromise;
    }

    showErrors(messages) {
      var form = this.form;
      var first = null;
      Object.keys(messages).forEach(function (field) {
        var slot = form.querySelector('[data-error="' + field + '"]');
        if (!slot) return;
        var message = messages[field];
        slot.hidden = false;
        slot.textContent = Array.isArray(message) ? message[0] : String(message);
        var input = form.querySelector('[name="' + field + '"]');
        if (!input) return;
        input.setAttribute('aria-invalid', 'true');
        if (!first) first = input;
      });
      // The person is sent to the field that is wrong, not left to find it.
      if (first) first.focus();
    }

    clearErrors() {
      if (!this.form) return;
      this.form.querySelectorAll('[data-error]').forEach(function (slot) {
        slot.textContent = '';
        slot.hidden = true;
      });
      this.form.querySelectorAll('[aria-invalid]').forEach(function (input) {
        input.removeAttribute('aria-invalid');
      });
    }

    reload(focus) {
      var host = this;
      return this.kit.getJSON(this, '/api/amplify/')
        .then(function (data) {
          host.take(data, focus);
          var held = host.held();
          host.paint();
          host.giveBack(held);
        })
        .catch(function () {
          host.say('The posts could not be loaded.', true);
        });
    }

    say(text, isError) {
      this.status.textContent = text;
      this.status.classList.toggle('amp-status-error', !!isError);
    }
  });
})();
