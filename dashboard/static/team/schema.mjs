// The rules of the form that puts a person on the team: what may be written in
// it, and what is refused. The numbers are the server's own
// (dashboard/members.py): a test holds the two together, so the form and the
// server agree on what may be written.
//
// Zod does the checking. The messages are the ones the person reads under the
// field that is wrong.

import { z } from '../vendor/zod.mjs';

export const LIMITS = {
  emailMax: 254,
  nameMax: 256,
  roleMax: 200,
};

export const memberSchema = z.object({
  email: z.string({ required_error: 'An email address is needed.' })
    .trim()
    .min(1, 'An email address is needed.')
    .max(LIMITS.emailMax, `At most ${LIMITS.emailMax} characters.`)
    .email('That is not an email address.'),
  name: z.string()
    .trim()
    .max(LIMITS.nameMax, `At most ${LIMITS.nameMax} characters.`)
    .optional()
    .default(''),
  role: z.string()
    .trim()
    .max(LIMITS.roleMax, `At most ${LIMITS.roleMax} characters.`)
    .optional()
    .default(''),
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
