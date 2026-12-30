// The "Ask a company to help" card: the asks a volunteer can put to a company,
// and the three things they can do with one.
//
// An ask holds the company, the facts and a quote that is a starting point. The
// words that go out are the volunteer's: they change the quote in their own
// words, and what they write is theirs alone — nobody else sees it, and it
// never changes the ask other volunteers read.
//
// The card is inside the Amplify section. It stays with nothing to show, and
// says so.
//
// It talks to this app's own backend, given as data-up. The two places an ask
// can be posted to are links a person follows, not a backend this app reads.
//
// Vanilla JS, no framework, no build step, no shadow DOM.

(function () {
  'use strict';

  var HERE = document.currentScript.src;
  var KIT = new URL('embed/kit.js', HERE).href;
  var SCHEMA = new URL('ask/schema.mjs', HERE).href;
  var SLUG = 'volkit-company-ask';

  // The placeholder for an ask: the company, the quote, and the row of buttons
  // under them. The page holds its shape while the asks are coming.
  var PLACEHOLDER = [
    [{ bars: ['40%'] }],
    [{ bars: ['84%'] }],
    [{ bars: ['26%', '22%'] }],
  ];

  // The places an ask can be put to. These are links a person follows, not a
  // backend this app reads.
  var POSTS = {
    bluesky: 'https://bsky.app/intent/compose?text=',
    x: 'https://x.com/intent/post?text=',
  };

  var ASKED = 'You asked this company.';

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

  // Put the words on the clipboard: the way to post them anywhere with no link
  // that takes text (LinkedIn, email). The old way when the browser refuses.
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

  // "@name" for a handle written with or without the @; "" for none.
  function at(handle) {
    return handle ? '@' + String(handle).replace(/^@/, '') : '';
  }

  // The words with the company mentioned under them, unless they already are.
  function mentioning(text, handle) {
    var name = at(handle);
    if (!name) return text;
    // The whole handle only: "@acme" is not in "@acme.com" or "@acmecorp".
    var there = new RegExp(name.replace(/[.]/g, '\\.') + '(?![A-Za-z0-9_-]|\\.[A-Za-z0-9])', 'i');
    if (there.test(text)) return text;
    return text + '\n\n' + name;
  }

  function line(cls, text) {
    var p = document.createElement('p');
    p.className = cls;
    p.textContent = text;
    return p;
  }

  // The day the facts were checked, written as the other cards write a date
  // (day and short month), with the year when it is not this year. The day is
  // read as a local date: a date has no time to shift it.
  function checkedOn(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    if (!m) return '';
    var then = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    if (isNaN(then.getTime())) return '';
    var options = { day: 'numeric', month: 'short' };
    if (then.getFullYear() !== new Date().getFullYear()) options.year = 'numeric';
    return then.toLocaleDateString(undefined, options);
  }

  function chip(text) {
    var span = document.createElement('span');
    span.className = 'ask-fact';
    span.textContent = text;
    return span;
  }

  customElements.define('volkit-company-ask', class extends HTMLElement {
    connectedCallback() {
      // The grid moves a card when it arranges the page, and a card that moves
      // is connected again. The work is done once.
      if (this.started) return;
      this.started = true;
      var host = this;
      this.asks = [];
      this.editing = null;
      this.schemaPromise = null;
      this.loginUrl = '';
      this.status = document.createElement('p');
      this.status.className = 'ask-status';
      this.status.setAttribute('role', 'status');
      // The message does not stay on the page for ever: it goes when it is
      // read, or when the person does something about it.
      this.statusTimer = null;
      this.statusDelay = 6000;
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the ask
        // that is coming: the page does not jump when it arrives.
        host.replaceChildren(kit.skeleton(host, kit.shapeOf(host, PLACEHOLDER)));
        kit.busy(host, true);
        return kit.getJSON(host, '/api/asks/');
      }).then(function (data) {
        host.take(data);
        if (!host.asks.length) {
          host.hide();
          return;
        }
        host.paint();
      }).catch(function () {
        host.hide('The asks could not be loaded.');
      });
    }

    // What the server said: the asks there are, each with the words this
    // person wrote for it, if they wrote any.
    take(data) {
      this.asks = (data && Array.isArray(data.asks)) ? data.asks : [];
      this.loginUrl = (data && data.login_url) || '';
    }

    // The asks, one under the other.
    paint() {
      var host = this;
      // The list is built again and put in place of what was there, so the
      // editor that stood in the page is gone. Forget it here, where it
      // happens, rather than hold on to a node that is no longer on the page.
      this.editor = null;
      this.editing = null;
      var list = document.createElement('ul');
      list.className = 'ask-list';
      this.asks.forEach(function (ask) { list.appendChild(host.item(ask)); });
      this.replaceChildren(list, this.status);
      if (this.kit) this.kit.busy(this, false);
    }

    // One ask: who the company is, what it holds, the quote to start from, and
    // what a person can do with it.
    item(ask) {
      var host = this;
      var li = document.createElement('li');
      li.className = 'ask-item';
      li.setAttribute('data-ask', ask.id);

      var name = document.createElement('h4');
      name.className = 'ask-company';
      name.textContent = ask.company;
      li.appendChild(name);

      // Where the company operates: a quiet line under its name.
      if (ask.region) li.appendChild(line('ask-region', ask.region));

      if ((ask.facts || []).length) {
        var facts = document.createElement('div');
        facts.className = 'ask-facts';
        ask.facts.forEach(function (fact) { facts.appendChild(chip(fact)); });
        li.appendChild(facts);
      }

      // When the editor last checked the facts, and where they came from.
      var checked = checkedOn(ask.facts_checked_on);
      var source = /^https:\/\//.test(ask.link || '') ? ask.link : '';
      if (checked || source) {
        var proof = document.createElement('p');
        proof.className = 'ask-proof';
        if (checked) {
          var when = document.createElement('span');
          when.className = 'ask-checked';
          when.textContent = 'Facts checked ' + checked;
          proof.appendChild(when);
        }
        if (source) {
          var a = document.createElement('a');
          a.className = 'ask-source';
          a.href = source;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.textContent = 'Source';
          proof.appendChild(a);
        }
        li.appendChild(proof);
      }

      // Why the editor asks this company: context for the volunteer, set apart
      // from the quote so it is never taken for words to post. It is not part
      // of what the share links carry.
      if (ask.reason) li.appendChild(line('ask-reason', ask.reason));

      // The quote: the starting point an editor wrote. It is what goes out
      // when this person has not written their own words.
      var text = ask.draft || ask.quote;

      var quote = document.createElement('blockquote');
      quote.className = 'ask-quote';
      quote.textContent = text;
      li.appendChild(quote);

      // What the quote is: the editor's to start from, or this person's own.
      var note = document.createElement('p');
      note.className = 'ask-note';
      note.textContent = ask.draft
        ? 'Your own words. Other volunteers and editors do not see them.'
        : 'A starting point. Change it in your own words.';
      li.appendChild(note);

      // Which account each post will mention, so nothing is added unseen.
      var mentions = [];
      if (ask.x_handle) mentions.push(at(ask.x_handle) + ' on X');
      if (ask.bluesky_handle) mentions.push(at(ask.bluesky_handle) + ' on Bluesky');
      if (mentions.length) li.appendChild(line('ask-note ask-mentions', 'Your post will mention ' + mentions.join(' and ') + '.'));

      li.appendChild(this.actions(ask, text));
      if (ask.asked) li.appendChild(line('ask-note ask-asked', ASKED));
      return li;
    }

    // The row of what a person can do with an ask: post it, or change it
    // first. The two links carry the words that will be posted — this person's
    // own when they have written some, the starting point otherwise.
    actions(ask, text) {
      var host = this;
      var row = document.createElement('div');
      row.className = 'ask-actions';

      var bluesky = document.createElement('a');
      bluesky.className = 'ask-btn ask-primary';
      bluesky.href = POSTS.bluesky + encodeURIComponent(mentioning(text, ask.bluesky_handle));
      bluesky.target = '_blank';
      bluesky.rel = 'noopener noreferrer';
      bluesky.textContent = 'Post to Bluesky';
      bluesky.addEventListener('click', function () { host.record(ask); });
      row.appendChild(bluesky);

      var x = document.createElement('a');
      x.className = 'ask-btn';
      x.href = POSTS.x + encodeURIComponent(mentioning(text, ask.x_handle));
      x.target = '_blank';
      x.rel = 'noopener noreferrer';
      x.textContent = 'Post to X';
      x.addEventListener('click', function () { host.record(ask); });
      row.appendChild(x);

      var copy = document.createElement('button');
      copy.type = 'button';
      copy.className = 'ask-btn ask-copy';
      copy.textContent = 'Copy text';
      copy.addEventListener('click', function () {
        writeClipboard(text)
          .then(function () {
            host.say('The text is copied.');
            host.record(ask);
          })
          .catch(function () { host.say('The text could not be copied.', true); });
      });
      row.appendChild(copy);

      var edit = document.createElement('button');
      edit.type = 'button';
      edit.className = 'ask-btn ask-edit';
      edit.textContent = 'Edit the draft';
      edit.addEventListener('click', function () { host.openEditor(ask, text); });
      row.appendChild(edit);

      // With words of their own, the way back to the editor's starting point.
      // Their words are deleted, so it takes a second press.
      if (ask.draft) {
        var back = document.createElement('button');
        back.type = 'button';
        back.className = 'ask-btn ask-back';
        back.textContent = 'Back to the suggested words';
        var sure = false;
        back.addEventListener('click', function () {
          // The card is read again after this, and with it goes an open editor.
          if (host.backToUnsaved()) return;
          if (!sure) {
            sure = true;
            back.textContent = 'Yes, remove my words';
            return;
          }
          host.kit.request(host, 'DELETE', '/api/asks/' + ask.id + '/draft/')
            .then(function () { return host.reload(); })
            .then(function () { host.toItem(ask.id); })
            .catch(function (error) { host.say(error.signedOut || 'Your words were not removed.', true); });
        });
        row.appendChild(back);
      }

      return row;
    }

    // That this person put the ask to the company. The note is added where it
    // stands: painting again would close an editor that is open.
    record(ask) {
      var host = this;
      this.kit.request(this, 'POST', '/api/asks/' + ask.id + '/share/', {})
        .then(function () {
          ask.asked = true;
          var li = host.querySelector('[data-ask="' + ask.id + '"]');
          if (li && !li.querySelector('.ask-asked')) li.appendChild(line('ask-note ask-asked', ASKED));
        })
        .catch(function () {
          // The words are on their way; a note that was not written is not
          // worth interrupting for.
        });
    }

    // With words in the editor that are not saved, the person is sent back to them, and
    // what they pressed waits. Says whether there were any.
    backToUnsaved() {
      var field = this.editor && this.editor.querySelector('[name="text"]');
      if (!field || field.value === this.editingText) return false;
      this.say('Save or cancel the draft you are writing first.', true);
      field.focus();
      return true;
    }

    // The editor, in place of the quote: the person writes their own words
    // where the quote was, with Save and Cancel under it. No modal, no jump.
    openEditor(ask, text) {
      var host = this;
      // One editor at a time. Words not yet saved are not thrown away: the
      // person is sent back to them.
      if (this.editor) {
        if (this.editing === ask) {
          this.editor.querySelector('[name="text"]').focus();
          return;
        }
        if (this.backToUnsaved()) return;
        this.closeEditor();
      }
      this.editing = ask;
      // The words the quote had when the editor opened. Cancel puts them back,
      // so the quote is as it was.
      this.editingText = text || '';

      var box = document.createElement('div');
      box.className = 'ask-editor';

      var label = document.createElement('label');
      label.className = 'ask-editor-label';
      label.setAttribute('for', 'ask-editor-text');
      label.textContent = 'Your own words';
      box.appendChild(label);

      var field = document.createElement('textarea');
      field.className = 'ask-editor-field';
      field.id = 'ask-editor-text';
      field.setAttribute('name', 'text');
      field.setAttribute('maxlength', '1200');
      field.setAttribute('dir', 'auto');
      field.setAttribute('aria-label', 'Your own words');
      field.setAttribute('aria-describedby', 'ask-editor-hint ask-editor-error');
      field.value = text || '';
      // Writing again means the message that was there is being read.
      field.addEventListener('input', function () { host.clearStatus(); });
      box.appendChild(field);

      var hint = document.createElement('p');
      hint.className = 'ask-editor-hint';
      hint.id = 'ask-editor-hint';
      hint.textContent = 'Write it in your own words. This is yours alone.';
      box.appendChild(hint);

      var error = document.createElement('p');
      error.className = 'ask-editor-error';
      error.id = 'ask-editor-error';
      error.setAttribute('data-error', 'text');
      error.setAttribute('role', 'alert');
      error.hidden = true;
      box.appendChild(error);

      // Shown only when the session has ended: the words are still here, and
      // this is how the person gets back in.
      var session = document.createElement('p');
      session.className = 'ask-session';
      session.setAttribute('role', 'alert');
      session.hidden = true;
      box.appendChild(session);

      var row = document.createElement('div');
      row.className = 'ask-editor-actions';

      var save = document.createElement('button');
      save.type = 'button';
      save.className = 'btn ask-save';
      save.textContent = 'Save my words';
      save.addEventListener('click', function () { host.save(); });
      row.appendChild(save);

      var cancel = document.createElement('button');
      cancel.type = 'button';
      cancel.className = 'btn ask-quiet';
      cancel.textContent = 'Cancel';
      cancel.addEventListener('click', function () {
        host.closeEditor();
        host.toItem(ask.id);
      });
      row.appendChild(cancel);

      // The way back in, for when the session has ended. It stays out of the
      // way until it is needed.
      var signin = document.createElement('a');
      signin.className = 'ask-signin';
      // In a tab of its own: the words are only in this one, and leaving it loses them.
      signin.textContent = 'Sign in in a new tab';
      signin.target = '_blank';
      signin.rel = 'noopener noreferrer';
      signin.hidden = true;
      row.appendChild(signin);

      box.appendChild(row);

      // The editor takes the quote's place: the box is where the quote was.
      var item = this.querySelector('[data-ask="' + ask.id + '"]');
      var quote = item && item.querySelector('.ask-quote');
      if (quote) quote.replaceWith(box);
      else this.appendChild(box);
      this.editor = box;
      field.focus();
    }

    // The edit is let go: the quote is as it was. The quote was taken out of
    // the page when the editor opened, so it is built again and put in the
    // editor's place.
    closeEditor() {
      var box = this.editor;
      if (!box) return;
      // The errors go before the editor does: they belong to it. So does the
      // message: the person has let go of the edit.
      this.clearErrors();
      this.clearStatus();
      this.editor = null;
      this.editing = null;
      var quote = this.quoteFor(this.editingText);
      quote.classList.add('ask-quote-back');
      box.replaceWith(quote);
      this.editingText = null;
    }

    // What the person pressed has left the page: the keyboard goes to the ask's own
    // "Edit the draft", unless they have moved on.
    toItem(id) {
      var active = document.activeElement;
      if (active && active !== document.body) return;
      var item = this.querySelector('[data-ask="' + id + '"]');
      var edit = item && item.querySelector('.ask-edit');
      if (edit) edit.focus({ preventScroll: true });
    }

    // The quote, as it is drawn: the same shape, the same words.
    quoteFor(text) {
      var quote = document.createElement('blockquote');
      quote.className = 'ask-quote';
      quote.textContent = text;
      return quote;
    }

    // The rules of the form, fetched the first time it is needed.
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

    save() {
      var host = this;
      var ask = this.editing;
      if (!ask || !this.editor || this.saving) return;
      this.saving = true;
      var done = function () { host.saving = false; };
      var field = this.editor.querySelector('[name="text"]');
      var values = { text: field ? field.value : '' };
      this.schema().then(function (schema) {
        var parsed = schema.draftSchema.safeParse(values);
        if (!parsed.success) {
          host.showErrors(schema.fieldErrors(parsed.error));
          return;
        }
        host.clearErrors();
        return host.kit.request(host, 'POST', '/api/asks/' + ask.id + '/draft/', parsed.data)
          .then(function () {
            host.say('Your words are saved.');
            // The links carry what this person wrote, so the card is read again.
            host.reload().then(function () { host.toItem(ask.id); });
          })
          .catch(function (error) {
            host.say('Your words were not saved.', true);
            if (error.status === 401) {
              // The session has ended. The words are still in the box: the
              // person signs in and saves them again.
              host.showSessionEnded();
              return;
            }
            if (error.status === 400 && error.data) host.showErrors(error.data);
          });
      }, function () {
        host.say('Your words were not saved. They are still in the box. Try again.', true);
      }).then(done, done);
    }

    showErrors(messages) {
      var slot = this.editor ? this.editor.querySelector('[data-error="text"]') : null;
      if (!slot) return;
      var message = messages.text;
      slot.textContent = Array.isArray(message) ? message[0] : String(message || '');
      slot.hidden = !slot.textContent;
      var field = this.editor.querySelector('[name="text"]');
      if (field) {
        field.setAttribute('aria-invalid', 'true');
        field.focus();
      }
    }

    clearErrors() {
      if (!this.editor) return;
      var slot = this.editor.querySelector('[data-error="text"]');
      if (slot) {
        slot.textContent = '';
        slot.hidden = true;
      }
      var field = this.editor.querySelector('[name="text"]');
      if (field) field.removeAttribute('aria-invalid');
    }

    reload() {
      var host = this;
      return this.kit.getJSON(this, '/api/asks/')
        .then(function (data) {
          host.take(data);
          host.paint();
        })
        .catch(function () {
          host.say('The asks could not be loaded.', true);
        });
    }

    // Nothing to show: the card stays, and says so in one quiet line.
    hide(message) {
      if (this.kit) {
        this.kit.empty(this, message || 'No companies to ask right now.');
      } else {
        this.replaceChildren();
      }
    }

    // What the card says under the asks. It does not stay there for ever: it
    // goes on its own, so a message that is no longer true does not sit on
    // the page.
    say(text, isError) {
      this.clearStatus();
      this.status.textContent = text;
      this.status.classList.toggle('ask-status-error', !!isError);
      var host = this;
      this.statusTimer = setTimeout(function () { host.clearStatus(); }, this.statusDelay);
    }

    clearStatus() {
      if (this.statusTimer) {
        clearTimeout(this.statusTimer);
        this.statusTimer = null;
      }
      this.status.textContent = '';
      this.status.classList.remove('ask-status-error');
    }

    // The session has ended: the words are still in the box, and this is how
    // the person gets back in to save them.
    showSessionEnded() {
      if (!this.editor) return;
      var session = this.editor.querySelector('.ask-session');
      if (session) {
        session.textContent = 'Your session has ended. Sign in to save your words.';
        session.hidden = false;
      }
      var signin = this.editor.querySelector('.ask-signin');
      if (signin) {
        signin.href = this.signInUrl();
        signin.hidden = false;
      }
    }

    // Where to sign in, back to the page the person is on.
    signInUrl() {
      var base = this.loginUrl || '';
      if (!base) return '';
      return base + '?next=' + encodeURIComponent(location.href);
    }
  });
})();
