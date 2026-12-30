// The rules of a post, for the form in the browser: what a post may say, and what
// is refused. The numbers are the model's own (dashboard/models.py): a test holds
// the two together, so the form and the server agree on what a post may be.
//
// Zod does the checking. The messages are the ones the person reads under the
// field that is wrong.

import { z } from '../vendor/zod.mjs';

export const LIMITS = {
  authorMax: 80,
  initialsMax: 4,
  handleMax: 60,
  summaryMax: 300,
  factMax: 60,
  factsMax: 5,
  urlMax: 200,
};

// A fact: letters of any script with their marks (and the joiners Persian and Hindi write with),
// numbers, spaces and the punctuation a fact carries ("2 min. read", "40% of families", "$20 a day"). Nothing that could carry a meaning.
const FACT = /^[\p{L}\p{N}$€][\p{L}\p{M}\p{N}\u200c\u200d .,'’:()\-\/&%$€،]*$/u;

// The letters on the badge: the author's own initials.
const INITIALS = /^[\p{L}\p{M}]*$/u;

// Where a post points: https, and something after it. It is optional: a post
// may have no source of its own.
const LINK = /^https:\/\/\S+$/i;

export const postSchema = z.object({
  author: z.string({ required_error: 'Say who the post is from.' })
    .trim()
    .min(1, 'Say who the post is from.')
    .max(LIMITS.authorMax, `At most ${LIMITS.authorMax} characters.`),
  initials: z.string()
    .trim()
    .max(LIMITS.initialsMax, `At most ${LIMITS.initialsMax} letters.`)
    .regex(INITIALS, 'The badge letters are letters.'),
  handle: z.string()
    .trim()
    .max(LIMITS.handleMax, `At most ${LIMITS.handleMax} characters.`),
  summary: z.string({ required_error: 'Say what the post is about.' })
    .trim()
    .min(1, 'Say what the post is about.')
    .max(LIMITS.summaryMax, `At most ${LIMITS.summaryMax} characters.`),
  facts: z.array(
    z.string({ required_error: 'A fact is a few words.' })
      .trim()
      .min(1, 'A fact is a few words.')
      .max(LIMITS.factMax, `A fact is at most ${LIMITS.factMax} characters.`)
      .regex(FACT, 'A fact is words, numbers and the punctuation between them.')
  ).max(LIMITS.factsMax, `At most ${LIMITS.factsMax} facts.`),
  source_url: z.string()
    .trim()
    .max(LIMITS.urlMax, `At most ${LIMITS.urlMax} characters.`)
    .refine((value) => value === '' || LINK.test(value), 'Use a link that starts with https://.')
    .optional(),
});

// The messages for the fields that are wrong, one per field: the first problem
// the checker found is the one the person reads. A fact is part of the facts
// field, so a fact's message goes under the facts.
export function fieldErrors(error) {
  const messages = {};
  (error.issues || []).forEach((issue) => {
    const field = issue.path.length ? String(issue.path[0]) : '';
    if (field && !(field in messages)) messages[field] = issue.message;
  });
  return messages;
}
