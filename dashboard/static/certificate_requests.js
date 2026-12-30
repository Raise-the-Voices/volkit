// The staff's list of certificate requests: pasting the link and pressing Issue (or, with
// LinkedTrust set up and no link, "Issue and publish").
//
// A form posts the link to this app's own issue endpoint. It says X-Embed, as the
// cards do, and not the page's CSRF token: a sign-in in another tab makes that token
// old, and the press after it would be refused. The server checks the link, where the
// request came from and who is asking; this only says what it answered. When it is
// issued the page is read again, so the row moves to the list of what was issued.
//
// Vanilla JS, no framework, no build step.

(function () {
  'use strict';

  // The session has ended (401). What was typed stays on the page.
  var SIGNED_OUT = 'You are signed out. Sign in in another tab, then try again.';

  function say(form, words) {
    var slot = form.querySelector('.creq-error');
    if (!slot) return;
    slot.textContent = words;
    slot.hidden = !words;
  }

  // What went wrong, in the words the server gave, or plain ones.
  function reason(status, data) {
    if (status === 401) return SIGNED_OUT;
    if (data && typeof data.link === 'string') return data.link;
    if (data && typeof data.detail === 'string') return data.detail;
    return 'It was not issued. Try again.';
  }

  function issue(form) {
    var button = form.querySelector('.creq-submit');
    var link = form.querySelector('input[name="link"]');
    say(form, '');
    button.disabled = true;
    fetch('/api/certificates/requests/' + encodeURIComponent(form.getAttribute('data-issue')) + '/issue/', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Embed': '1' },
      body: JSON.stringify({ link: link.value }),
    }).then(function (response) {
      return response.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (error) { data = null; }
        if (response.ok) {
          window.location.reload();
          return;
        }
        say(form, reason(response.status, data));
        button.disabled = false;
      });
    }).catch(function () {
      say(form, 'It was not issued. Try again.');
      button.disabled = false;
    });
  }

  function reject(form) {
    var button = form.querySelector('.creq-reject');
    var why = form.querySelector('input[name="reason"]');
    say(form, '');
    if (!why.value.trim()) {
      say(form, 'Write why it is rejected.');
      why.focus();
      return;
    }
    button.disabled = true;
    fetch('/api/certificates/requests/' + encodeURIComponent(form.getAttribute('data-issue')) + '/reject/', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Embed': '1' },
      body: JSON.stringify({ reason: why.value }),
    }).then(function (response) {
      if (response.ok) {
        window.location.reload();
        return;
      }
      say(form, response.status === 401 ? SIGNED_OUT : 'It was not rejected. Reload the page and try again.');
      button.disabled = false;
    }).catch(function () {
      say(form, 'It was not rejected. Try again.');
      button.disabled = false;
    });
  }

  // With LinkedTrust set up the button publishes when the link is empty, and issues
  // when a link was pasted. The server decides; this only says which will happen.
  function label(form) {
    var button = form.querySelector('.creq-submit');
    var link = form.querySelector('input[name="link"]');
    button.textContent = link.value.trim() ? 'Issue' : 'Issue and publish';
  }

  // An issued certificate is not taken back, and a published claim is public.
  function question(form) {
    var publishes = form.hasAttribute('data-publish')
      && !form.querySelector('input[name="link"]').value.trim();
    return publishes
      ? 'Issue this certificate and publish it on LinkedTrust? The claim is public.'
      : 'Issue this certificate?';
  }

  document.querySelectorAll('form[data-issue]').forEach(function (form) {
    if (form.hasAttribute('data-publish')) {
      form.querySelector('input[name="link"]').addEventListener('input', function () { label(form); });
    }
    var turnDown = form.querySelector('.creq-reject');
    if (turnDown) turnDown.addEventListener('click', function () { reject(form); });
    // Enter in a field presses the form's submit button, and that one issues and may
    // publish. In the reason it means Reject.
    var why = form.querySelector('input[name="reason"]');
    if (why) {
      why.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' || event.isComposing) return;
        event.preventDefault();
        if (!turnDown.disabled) reject(form);
      });
    }
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      if (window.confirm(question(form))) issue(form);
    });
  });
})();
