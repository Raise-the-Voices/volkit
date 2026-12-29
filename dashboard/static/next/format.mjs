// The words of a task's row: what it is worth, how long it takes, when it is due.
// Text in, text out: nothing here touches the page.

var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function worth(value) {
  return 'Worth ' + value + (value === 1 ? ' point' : ' points');
}

export function minutes(value) {
  return 'About ' + value + (value === 1 ? ' minute' : ' minutes');
}

// "2027-01-14" as "14 Jan 2027". The date is read as written, so no clock
// or time zone can move it a day.
export function dayLabel(iso) {
  var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
  if (!m || !MONTHS[Number(m[2]) - 1]) return '';
  return Number(m[3]) + ' ' + MONTHS[Number(m[2]) - 1] + ' ' + m[1];
}

export function dueLabel(iso) {
  var day = dayLabel(iso);
  return day ? 'Due ' + day : '';
}

// Today as the picker writes it. Only a hint for the date input; the server
// checks the date against its own.
export function todayHint() {
  var now = new Date();
  var pad = function (n) { return (n < 10 ? '0' : '') + n; };
  return now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate());
}

// How many places a task of several has taken, and how many are done. A task
// of one place says nothing here: its holder is named instead. Nor does a
// task the server says is open to everyone: its count tells nobody anything.
export function places(task) {
  if (!(task.capacity > 1) || task.open_to_all) return '';
  var text = (task.taken || 0) + ' of ' + task.capacity + ' taken';
  if (task.done_count > 0) text += ' · ' + task.done_count + ' done';
  return text;
}
