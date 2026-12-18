// The staff's list of certificate requests: pasting the link and pressing Issue.
//
// A form posts the link to this app's own issue endpoint with the page's CSRF
// token. The server checks the link and who is asking; this only says what it
// answered. When it is issued the page is read again, so the row moves to the
// list of what was issued.
//
// Vanilla JS, no framework, no build step.

(function () {
  'use strict';

  function token(form) {
    var input = form.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : '';
  }

  function say(form, words) {
    var slot = form.querySelector('.creq-error');
    if (!slot) return;
    slot.textContent = words;
    slot.hidden = !words;
  }

  // What went wrong, in the words the server gave, or plain ones.
  function reason(status, data) {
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
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token(form) },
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

  document.querySelectorAll('form[data-issue]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      issue(form);
    });
  });
})();
