// "Cases you follow": tells a person who is signed out of the cases app to sign
// in, rather than that they follow no case.
//
// The card is the cases app's own component, and its backend answers the same
// empty list to a person who is signed out and to one who follows nothing. Its
// /api/activity/ answers a signed-out person with a refusal, so that is asked.
// Only that clear refusal changes the card: any other answer, or none, leaves
// the component as it is.

(function () {
  'use strict';

  var SIGNED_OUT = 'Authentication credentials were not provided.';

  var element = document.querySelector('rtv-my-cases');
  if (!element || !element.getAttribute('data-up')) return;
  var up = element.getAttribute('data-up').replace(/\/+$/, '');
  var page = element.getAttribute('data-app') || up;

  function say() {
    var line = document.createElement('p');
    line.className = 'source-note my-cases-signin';
    var link = document.createElement('a');
    link.href = page;
    link.textContent = 'Sign in to Cases';
    line.append(link, ' to see the cases you follow.');
    element.parentNode.appendChild(line);
    element.parentNode.classList.add('cases-signed-out');
  }

  fetch(up + '/api/activity/', { credentials: 'include', headers: { Accept: 'application/json' } })
    .then(function (response) {
      if (response.status === 401) return say();
      if (response.status !== 403) return undefined;
      return response.json().then(function (body) {
        if (body && body.detail === SIGNED_OUT) say();
      });
    })
    .catch(function () {});
})();
