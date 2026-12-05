// VolKit cards. Vanilla custom elements: no framework, no build step, no shadow
// DOM. Style them from the host page by tag name. Each hides itself when it has
// nothing to show.
//
//   <volkit-team-articles data-up="<VolKit>">
//     The newest published articles (max 4), each a link to read and share.
//   <volkit-my-articles data-up="<VolKit>">
//     The signed-in person's own articles, drafts included, each a link to edit.

(function () {
  'use strict';

  var SLUG = 'volkit';
  var KIT = new URL('kit.js', document.currentScript.src).href;

  function loadKit() {
    return new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = KIT;
      script.onload = function () { resolve(window.embedKits[KIT](SLUG)); };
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
        kit.getJSON(host, '/api' + path).then(function (items) {
          if (!Array.isArray(items)) return kit.hide(host);
          var list = document.createElement('ul');
          items.forEach(function (item) {
            var li = row(item);
            if (li) list.appendChild(li);
          });
          if (!list.children.length) return kit.hide(host);
          host.replaceChildren(list);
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
  }

  loadKit().then(define, function () {
    document.querySelectorAll('volkit-team-articles, volkit-my-articles')
      .forEach(function (card) { card.hidden = true; });
  });
})();
