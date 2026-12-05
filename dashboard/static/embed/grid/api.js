// The layout endpoint: the person's own arrangement, in the dashboard app.
//
// It is theirs: nobody else writes it, and this app copies nothing from it.

export class LayoutApi {
  constructor(up, dashboard) {
    this.up = up;
    this.dashboard = dashboard;
  }

  url() {
    return this.up + '/api/me/layouts/' + encodeURIComponent(this.dashboard) + '/';
  }

  // The saved arrangement, or null when there is none to keep: signed out, or
  // the dashboard app unreachable.
  load() {
    if (!this.up) return Promise.resolve(null);
    return fetch(this.url(), { credentials: 'include' })
      .then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then(function (data) {
        var l = (data && data.layout) || {};
        return {
          items: l.items && typeof l.items === 'object' && !Array.isArray(l.items) ? l.items : {},
          // Kept even for cards not on this page today, so the choice holds when they return.
          hidden: Array.isArray(l.hidden) ? l.hidden.filter(function (id) { return typeof id === 'string'; }) : [],
          view: l.view === 'one' ? 'one' : 'grid',
          current: typeof l.current === 'string' ? l.current : '',
        };
      })
      .catch(function () { return null; });
  }

  put(layout) {
    return fetch(this.url(), {
      method: 'PUT',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-Embed': '1' },
      body: JSON.stringify({ layout: layout }),
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); });
  }

  remove() {
    return fetch(this.url(), {
      method: 'DELETE', credentials: 'include', headers: { 'X-Embed': '1' },
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); });
  }
}
