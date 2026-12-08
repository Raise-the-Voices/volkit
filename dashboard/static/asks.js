// The "Ask a company to help" card: the asks a volunteer can put to a company,
// and the three things they can do with one.
//
// An ask holds the company, the facts and a quote that is a starting point. The
// words that go out are the volunteer's: they change the quote in their own
// words, and what they write is theirs alone — nobody else sees it, and it
// never changes the ask other volunteers read.
//
// The card is inside the Amplify section. It is there only when there is an ask
// to put to a company: with nothing to show, it leaves the page.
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
      this.status = document.createElement('p');
      this.status.className = 'ask-status';
      this.status.setAttribute('role', 'status');
      loadKit().then(function (kit) {
        host.kit = kit;
        // While the answer is on its way, the card holds the shape of the ask
        // that is coming: the page does not jump when it arrives.
        host.replaceChildren(kit.skeleton(host, PLACEHOLDER));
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
        host.hide();
      });
    }

    // What the server said: the asks there are, each with the words this
    // person wrote for it, if they wrote any.
    take(data) {
      this.asks = (data && Array.isArray(data.asks)) ? data.asks : [];
    }

    // The asks, one under the other.
    paint() {
      var host = this;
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

      if ((ask.facts || []).length) {
        var facts = document.createElement('div');
        facts.className = 'ask-facts';
        ask.facts.forEach(function (fact) { facts.appendChild(chip(fact)); });
        li.appendChild(facts);
      }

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
        ? 'Your own words. Nobody else sees them.'
        : 'A starting point. Change it in your own words.';
      li.appendChild(note);

      li.appendChild(this.actions(ask, text));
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
      bluesky.className = 'ask-btn';
      bluesky.href = POSTS.bluesky + encodeURIComponent(text);
      bluesky.target = '_blank';
      bluesky.rel = 'noopener noreferrer';
      bluesky.textContent = 'Post to Bluesky';
      row.appendChild(bluesky);

      var x = document.createElement('a');
      x.className = 'ask-btn';
      x.href = POSTS.x + encodeURIComponent(text);
      x.target = '_blank';
      x.rel = 'noopener noreferrer';
      x.textContent = 'Post to X';
      row.appendChild(x);

      var edit = document.createElement('button');
      edit.type = 'button';
      edit.className = 'ask-btn ask-edit';
      edit.textContent = 'Edit the draft';
      edit.addEventListener('click', function () { host.openEditor(ask, text); });
      row.appendChild(edit);

      return row;
    }

    // The editor, in place of the quote: the person writes their own words
    // where the quote was, with Save and Cancel under it. No modal, no jump.
    openEditor(ask, text) {
      var host = this;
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
      field.setAttribute('aria-label', 'Your own words');
      field.setAttribute('aria-describedby', 'ask-editor-hint ask-editor-error');
      field.value = text || '';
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
      cancel.addEventListener('click', function () { host.closeEditor(); });
      row.appendChild(cancel);

      box.appendChild(row);

      // The editor takes the quote's place: the box is where the quote was.
      var quote = this.querySelector('.ask-quote');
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
      // The errors go before the editor does: they belong to it.
      this.clearErrors();
      this.editor = null;
      this.editing = null;
      var quote = this.quoteFor(this.editingText);
      quote.classList.add('ask-quote-back');
      box.replaceWith(quote);
      this.editingText = null;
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
      if (!this.schemaPromise) this.schemaPromise = import(SCHEMA);
      return this.schemaPromise;
    }

    save() {
      var host = this;
      var ask = this.editing;
      if (!ask || !this.editor) return;
      var field = this.editor.querySelector('[name="text"]');
      var values = { text: field ? field.value : '' };
      this.schema().then(function (schema) {
        var parsed = schema.draftSchema.safeParse(values);
        if (!parsed.success) {
          host.showErrors(schema.fieldErrors(parsed.error));
          return;
        }
        host.clearErrors();
        host.kit.request(host, 'POST', '/api/asks/' + ask.id + '/draft/', parsed.data)
          .then(function () {
            host.say('Your words are saved.');
            // The links carry what this person wrote, so the card is read again.
            host.reload();
          })
          .catch(function (error) {
            host.say('Your words were not saved.', true);
            if (error.status === 400 && error.data) host.showErrors(error.data);
          });
      });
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

    say(text, isError) {
      this.status.textContent = text;
      this.status.classList.toggle('ask-status-error', !!isError);
    }
  });
})();
