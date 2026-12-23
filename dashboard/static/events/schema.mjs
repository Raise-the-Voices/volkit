// The rules of an event, for the form in the browser: what an event may say, and
// what is refused. The numbers are the model's own (dashboard/models.py): a test
// holds the two together, so the form and the server agree on what an event may be.
//
// Zod does the checking. The messages are the ones the person reads under the
// field that is wrong.

import { z } from '../vendor/zod.mjs';

export const LIMITS = {
  titleMax: 120,
  speakerMax: 80,
  placeMax: 200,
  urlMax: 200,
};

export const PAST_START = 'Pick a start in the future. Past events are not shown on the card.';

// A link a volunteer follows: https, and something after it. Both links are
// optional: an event may have no page and no fundraiser.
const LINK = /^https:\/\/\S+$/i;

function link() {
  return z.string()
    .trim()
    .max(LIMITS.urlMax, `At most ${LIMITS.urlMax} characters.`)
    .refine((value) => value === '' || LINK.test(value), 'Use a link that starts with https://.')
    .optional();
}

export const eventSchema = z.object({
  title: z.string({ required_error: 'Say what the event is.' })
    .trim()
    .min(1, 'Say what the event is.')
    .max(LIMITS.titleMax, `At most ${LIMITS.titleMax} characters.`),
  // The moment it starts, as a time the browser can read. The form sends it as
  // an instant: the server keeps it, and each reader sees it in their own time.
  starts_at: z.string({ required_error: 'Choose when it starts.' })
    .trim()
    .min(1, 'Choose when it starts.')
    .refine((value) => !Number.isNaN(Date.parse(value)), 'Choose when it starts.')
    // Checked when the form is sent, against the clock then. The server says the
    // same (dashboard/events.py, PAST_START).
    .refine((value) => Number.isNaN(Date.parse(value)) || Date.parse(value) >= Date.now(), PAST_START),
  speaker: z.string()
    .trim()
    .max(LIMITS.speakerMax, `At most ${LIMITS.speakerMax} characters.`),
  place: z.string()
    .trim()
    .max(LIMITS.placeMax, `At most ${LIMITS.placeMax} characters.`)
    .optional(),
  url: link(),
  fundraiser_url: link(),
});

// The messages for the fields that are wrong, one per field: the first problem
// the checker found is the one the person reads.
export function fieldErrors(error) {
  const messages = {};
  (error.issues || []).forEach((issue) => {
    const field = issue.path.length ? String(issue.path[0]) : '';
    if (field && !(field in messages)) messages[field] = issue.message;
  });
  return messages;
}
