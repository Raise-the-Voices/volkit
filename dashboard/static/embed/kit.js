// Helpers for this app's web components. The generator copied this file in; it is not
// shared with any other app. The web components file loads it from the same directory
// and finds it at window.embedKits[<this file's URL>], so two apps' kits on one
// dashboard never replace each other.
//
// Every call takes the card element (`host`) and reads its data-up.

(function () {
  'use strict';

  var HERE = document.currentScript.src;

  function embedKit(slug) {
    function up(host) {
      var base = (host.dataset.up || '').replace(/\/+$/, '');
      if (!base) throw new Error(host.tagName.toLowerCase() + ' has no data-up');
      return base;
    }

    // Any request to this app's API, with the viewer's own session. A write
    // carries X-Embed, so the server knows where it came from. The answer is
    // the status and what the server said; when the server refuses, the error
    // carries both, so the caller can say what went wrong.
    function request(host, method, path, body) {
      return Promise.resolve()
        .then(function () {
          var options = { method: method, credentials: 'include', headers: {} };
          if (method !== 'GET' && method !== 'HEAD') {
            options.headers['Content-Type'] = 'application/json';
            options.headers['X-Embed'] = '1';
            options.body = JSON.stringify(body === undefined ? {} : body);
          }
          return fetch(up(host) + path, options);
        })
        .then(function (response) {
          return response.text().then(function (text) {
            var data = null;
            if (text) {
              try { data = JSON.parse(text); } catch (error) { data = null; }
            }
            if (!response.ok) {
              var failure = new Error('http ' + response.status);
              failure.status = response.status;
              failure.data = data;
              throw failure;
            }
            return { status: response.status, data: data };
          });
        });
    }

    // GET JSON with the viewer's own session. Rejects on anything but a 200.
    function getJSON(host, path) {
      return request(host, 'GET', path).then(function (answer) {
        if (answer.status !== 200) throw new Error('http ' + answer.status);
        return answer.data;
      });
    }

    function post(host, path, body) {
      return request(host, 'POST', path, body).then(function (answer) {
        return answer.status === 204 ? null : answer.data;
      });
    }

    function hide(host) {
      host.replaceChildren();
      host.hidden = true;
    }

    function changed(type, id) {
      document.dispatchEvent(new CustomEvent(slug + ':changed', { detail: { type: type, id: id } }));
    }

    return { getJSON: getJSON, post: post, request: request, hide: hide, changed: changed };
  }

  (window.embedKits = window.embedKits || {})[HERE] = embedKit;
})();
