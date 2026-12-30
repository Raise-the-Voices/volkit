// The rules of a task, for the form in the browser: what a task may say, and what
// is refused. The numbers are the model's own (dashboard/models.py): a test holds
// the two together, so the form and the server agree on what a task may be.
//
// Zod does the checking. The messages are the ones the person reads under the
// field that is wrong.

import { z } from '../vendor/zod.mjs';

export const LIMITS = {
  titleMax: 120,
  descriptionMax: 1000,
  teamMax: 60,
  tagMax: 24,
  tagsMax: 5,
  minutesMin: 1,
  minutesMax: 480,
  capacityMin: 1,
  capacityMax: 500,
  pointsMin: 1,
  pointsMax: 100,
  certificateSlugMax: 50,
};

// A tag: letters of any script with their marks (and the joiners Persian and Hindi write with),
// numbers, spaces and dashes. Nothing that could carry a meaning. A comma is only
// in one that was made elsewhere: the form splits what is typed at it.
const TAG = /^[\p{L}\p{N}][\p{L}\p{M}\p{N}\u200c\u200d ,-]*$/u;

// A link a volunteer follows: https, and something after it.
const LINK = /^https:\/\/\S+$/i;

export const taskSchema = z.object({
  title: z.string({ required_error: 'Say what the task is.' })
    .trim()
    .min(1, 'Say what the task is.')
    .max(LIMITS.titleMax, `At most ${LIMITS.titleMax} characters.`),
  description: z.string({ required_error: 'Say what the volunteer is to do.' })
    .trim()
    .min(1, 'Say what the volunteer is to do.')
    .max(LIMITS.descriptionMax, `At most ${LIMITS.descriptionMax} characters.`),
  team: z.string()
    .trim()
    .max(LIMITS.teamMax, `At most ${LIMITS.teamMax} characters.`),
  tags: z.array(
    z.string({ required_error: 'A tag is a few words.' })
      .trim()
      .min(1, 'A tag is a few words.')
      .max(LIMITS.tagMax, `A tag is at most ${LIMITS.tagMax} characters.`)
      .regex(TAG, 'A tag is words, numbers and dashes.')
  ).max(LIMITS.tagsMax, `At most ${LIMITS.tagsMax} tags.`),
  minutes: z.number({ invalid_type_error: 'Say how many minutes it takes.' })
    .int('Say the whole minutes.')
    .min(LIMITS.minutesMin, `At least ${LIMITS.minutesMin} minute.`)
    .max(LIMITS.minutesMax, `At most ${LIMITS.minutesMax} minutes.`),
  capacity: z.number({ invalid_type_error: 'Say how many people can take it.' })
    .int('Say a whole number of people.')
    .min(LIMITS.capacityMin, `At least ${LIMITS.capacityMin} person.`)
    .max(LIMITS.capacityMax, `At most ${LIMITS.capacityMax} people.`),
  points: z.number({ invalid_type_error: 'Say what it is worth.' })
    .int('Say a whole number of points.')
    .min(LIMITS.pointsMin, `At least ${LIMITS.pointsMin} point.`)
    .max(LIMITS.pointsMax, `At most ${LIMITS.pointsMax} points.`),
  // Whether the editor marks it as a good first task: a tick, on or off.
  good_first: z.boolean().optional(),
  // The day it is due, as the date input writes it. Whether it is in the past is
  // the server's to say, by its own date.
  due_on: z.string({ required_error: 'Choose a deadline.' })
    .regex(/^\d{4}-\d{2}-\d{2}$/, 'Choose a deadline.'),
  // The certificate the task counts toward: its slug, or none.
  certificate: z.string().max(LIMITS.certificateSlugMax).nullable(),
  url: z.string()
    .trim()
    .refine((value) => value === '' || LINK.test(value),
      'Use a link that starts with https://.'),
});

// The messages for the fields that are wrong, one per field: the first problem
// the checker found is the one the person reads. A tag is part of the tags
// field, so a tag's message goes under the tags.
export function fieldErrors(error) {
  const messages = {};
  (error.issues || []).forEach((issue) => {
    const field = issue.path.length ? String(issue.path[0]) : '';
    if (field && !(field in messages)) messages[field] = issue.message;
  });
  return messages;
}
