// Says why something from the cases app is missing.
//
// Two of its components sit on this dashboard. "Cases you follow" answers a
// person who is signed out the same as one who follows nothing, and the case
// news hides itself whether there is nothing, nobody signed in, or no answer.
// The cases app's /api/activity/ tells these apart, so it is asked once.

(function () {
  'use strict';

  var SIGNED_OUT = 'Authentication credentials were not provided.';

  var follows = document.querySelector('rtv-my-cases');
  var news = document.querySelector('rtv-activity');
  var element = follows || news;
  if (!element || !element.getAttribute('data-up')) return;
  var up = element.getAttribute('data-up').replace(/\/+$/, '');
  var page = element.getAttribute('data-app') || up;

  // A line after the component, with a way to the cases app when there is one.
  function line(after, before, linkText, rest) {
    var p = document.createElement('p');
    p.className = 'source-note ' + before;
    if (linkText) {
      var link = document.createElement('a');
      link.href = page;
      link.textContent = linkText;
      p.append(link, rest);
    } else {
      p.textContent = rest;
    }
    after.parentNode.appendChild(p);
  }

  function signedOut() {
    if (follows) {
      line(follows, 'my-cases-signin', 'Sign in to Cases', ' to see the cases you follow.');
      follows.parentNode.classList.add('cases-signed-out');
    }
    if (news) line(news, 'case-news-note', 'Sign in to Cases', ' to see case news.');
  }

  // Only the news says this: the "follow" card has its own line for it.
  function unreadable() {
    if (news) line(news, 'case-news-note source-down', '', 'Case news can\u2019t be loaded right now.');
  }

  fetch(up + '/api/activity/', { credentials: 'include', headers: { Accept: 'application/json' } })
    .then(function (response) {
      if (response.ok) return undefined;
      if (response.status === 401) return signedOut();
      if (response.status !== 403) return unreadable();
      return response.json().then(function (body) {
        if (body && body.detail === SIGNED_OUT) signedOut();
        else unreadable();
      });
    })
    .catch(unreadable);
})();
