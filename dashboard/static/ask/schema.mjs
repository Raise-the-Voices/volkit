// The rules of the volunteer's own words, for the form in the browser: what an
// ask may say, and what is refused. The numbers are the model's own
// (dashboard/models.py): a test holds the two together, so the form and the
// server agree on what may be written.
//
// Zod does the checking. The messages are the ones the person reads under the
// field that is wrong.

import { z } from '../vendor/zod.mjs';

export const LIMITS = {
  draftMax: 1200,
};

export const draftSchema = z.object({
  text: z.string({ required_error: 'Write your own words.' })
    .trim()
    .min(1, 'Write your own words.')
    .max(LIMITS.draftMax, `At most ${LIMITS.draftMax} characters.`),
});

// The messages for the field that is wrong, one per field: the first problem
// the checker found is the one the person reads.
export function fieldErrors(error) {
  const messages = {};
  (error.issues || []).forEach((issue) => {
    const field = issue.path.length ? String(issue.path[0]) : '';
    if (field && !(field in messages)) messages[field] = issue.message;
  });
  return messages;
}
