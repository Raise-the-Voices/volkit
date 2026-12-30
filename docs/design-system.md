# The design system

Where the tokens live: **`dashboard/static/embed/theme.css`**. It is the one place a colour, a
size, a space or a duration is written down. Every rule in every stylesheet names a
`--theme-*` variable; `tests/test_theme.py` holds them to that, and holds the published
components' fallbacks to the theme's own values.

The look is a white page with white cards held by a hairline, a deep purple bar across the
top, one typeface, and one block of colour on the page: the task in hand. It replaced the warm
page of the mock, and the shapes, the marks and the team badges are still the mock's
(`UI/Work on the visual styling of the... (1).png` in this repo, and
`demos.linkedtrust.us/i/rtv-volunteer-dash/`, Taiga #1).

## The light and the dark

Each colour of the page has two values: the one on the light page and the one on the dark
page. Both are written down once, in `theme.css`:

- the **light half** is the `:root` block, under the `--theme-*` names;
- the **dark half** is the same block, under the `--theme-dark-*` names.

Two rules put the dark half in place:

- `:root[data-theme="dark"]` — the person chose the dark page;
- `@media (prefers-color-scheme: dark)` with `:root:not([data-theme="light"])` — the reader's
  own system asks for the dark page and the person has not said otherwise.

A page of this app loads `theme.js`, which shows the light page until the person chooses;
only a page without it follows the reader's system. A choice is kept whatever the system asks
for afterwards. The choice is held in the browser's own storage and
read before the page is painted, so there is no flash of the light page on the way to the
dark one.

The dark half's names carry the prefix `theme-dark-` and the light half's do not: a rule that
names `--theme-bg` is a rule that reads whichever page is on, and a rule that names
`--theme-dark-bg` is a rule that reads the dark half itself.

## Colours

### Surfaces and ink

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-bg` | `#ffffff` | `#17111d` | the page itself |
| `--theme-surface` | `#ffffff` | `#221a2a` | a card on it |
| `--theme-ink` | `#21172b` | `#f5eee5` | the text on a card |
| `--theme-ink-2` | `#4b4155` | `#c8c1b6` | the text that is not the darkest |
| `--theme-muted` | `#5f5569` | `#a49b8d` | the grey of the meta text (dates, counts, hints) |
| `--theme-border` | `rgba(33, 23, 43, 0.12)` | `rgba(243, 239, 233, 0.12)` | a border that is barely there |
| `--theme-border-strong` | `#ddd5e4` | `#3b3046` | a border you can see |
| `--theme-neutral-soft` | `#f3eef7` | `#2b2234` | the ground of a pressed row |
| `--theme-skeleton` | `#efe9f4` | `#4d3e5b` | a placeholder's bar: on the dark card it has to stand out from the card |

### The theme switch

The button in the nav bar that switches the page between the light and the dark. Its mark is
drawn, not a character, so the reader's own fonts need not have it: a sun and a moon, in the
ink of the bar.

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-toggle-ink` | `#4b4155` | `#c8c1b6` | the mark on the button |
| `--theme-toggle-ink-hover` | `#21172b` | `#f5eee5` | the mark when a finger is on it |
| `--theme-toggle-bg-hover` | `#f3eef7` | `#2b2234` | the ground under the button when a finger is on it |

### The accent

Purple. It is the fill of a button and the colour of a link.

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-accent` | `#6b3fa0` | `#b18ae0` | the fill of the primary action |
| `--theme-accent-deep` | `#5b2d91` | `#cbb0ef` | the accent as words: a heading, a link |
| `--theme-accent-soft` | `#efe6f7` | `#2c2338` | a soft accent: a mark, without shouting |
| `--theme-accent-line` | `#cdbfdd` | `#544463` | the hairline round a card of the accent |
| `--theme-accent-edge` | `#5b2d91` | `#b18ae0` | the accent as a block of colour |
| `--theme-on-accent` | `#ffffff` | `#151210` | the words on a filled accent |
| `--theme-task-bg` | `#f5f0fa` | `#2d2338` | the ground of a task in the list |

### The bar

This app's own bar across the top. `css/base.css` gives these to `<site-nav>` under the names it
reads, so another app that mounts the nav keeps its own page's colours.

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-nav-bg` | `#3b1d5e` | `#3b1d5e` | the bar, and the menus that open from it |
| `--theme-nav-raised` | `#52307a` | `#52307a` | a pill, a hover, the page you are on |
| `--theme-nav-ink` | `#ffffff` | `#ffffff` | the site's name, a place under the pointer |
| `--theme-nav-ink-2` | `#eee6f6` | `#eee6f6` | a place |
| `--theme-nav-muted` | `#cfc0df` | `#cfc0df` | the note beside a place |

### The frame

The card's border and the rule inside a card. The rail and its marks are clear: the room between
the sections does their job.

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-rail` | `transparent` | `transparent` | the rail down the content column |
| `--theme-rail-cap` | `transparent` | `transparent` | the darker cap where a section starts |
| `--theme-rail-tick` | `transparent` | `transparent` | the short bar at a section's head |
| `--theme-rail-rule` | `transparent` | `transparent` | the rule between two sections |
| `--theme-tan-hairline` | `#ddd5e4` | `#3b3046` | the border of a card and of a chip |
| `--theme-tan-rule` | `#e8e2ed` | `#332a3d` | the rule inside a card, between rows |

### The soft grounds

The chips of a task share one ground, so they stay quiet; only the points stand out.

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-chip-moss` | `#edf1ec` | `#363126` | a team |
| `--theme-chip-sand` | `#e9e2f0` | `#40334d` | a length of time |
| `--theme-chip-lilac` | `#efedf0` | `#382e2d` | what it earns |
| `--theme-chip-peach` | `#f6edea` | `#3c2d25` | the help tool's disc |
| `--theme-chip-ground` | `#e9e2f0` | `#40334d` | the badge and the pill of a plain row |
| `--theme-chip-ink` | `#4b4155` | `#d6cbe0` | the letters on that ground |
| `--theme-chip-team-bg` | `#e9e2f0` | `#40334d` | the ground of a team chip |
| `--theme-chip-team-line` | `#e9e2f0` | `#40334d` | the hairline round it |
| `--theme-chip-team-ink` | `#4b4155` | `#d6cbe0` | the words in it |
| `--theme-chip-time-bg` | `#e9e2f0` | `#40334d` | the ground of a time chip |
| `--theme-chip-time-ink` | `#4b4155` | `#d6cbe0` | the words in it |
| `--theme-chip-time-line` | `#e9e2f0` | `#40334d` | the hairline round it |
| `--theme-chip-cert-bg` | `#e9e2f0` | `#40334d` | the ground of a certificate chip |
| `--theme-chip-cert-ink` | `#4b4155` | `#d6cbe0` | the words in it |
| `--theme-chip-cert-line` | `#e9e2f0` | `#40334d` | the hairline round it |
| `--theme-quote-bg` | `#f5f0fa` | `#2d2338` | the ground of a quote |
| `--theme-quote-ink` | `#33283d` | `#d6cbe0` | the words in it |
| `--theme-note-bg` | `transparent` | `transparent` | the ground of the callout under a task: the card's own, so the callout is a clean ground with a rule beside it |
| `--theme-note-ink` | `#4b4155` | `#c8c1b6` | the words in it |
| `--theme-note-rule` | `#ded5e9` | `#443642` | the rule beside it |
| `--theme-pill-active` | `#efe6f7` | `#2c2338` | the nav bar's place that is the page you are on |

### The marks

The kind of thing an entry was: the colours of the logo's leaves. Every one of them is named
beside the row too, so they are a mark and not the whole of the meaning.

| Token | Light | Dark | What it is |
|---|---|---|---|
| `--theme-cat-0` | `#3f759e` | `#5399cf` | a kind of thing |
| `--theme-cat-1` | `#ad5362` | `#e66e82` | a kind of thing |
| `--theme-cat-2` | `#407a53` | `#55a36f` | a kind of thing |
| `--theme-cat-3` | `#9e529c` | `#d46ed0` | a kind of thing |
| `--theme-cat-4` | `#ab5b1f` | `#e07828` | a kind of thing |
| `--theme-cat-5` | `#387a72` | `#4aa195` | a kind of thing |
| `--theme-team-ra` | `#8a5b00` | `#e8b65d` | the badge on a team member: the first |
| `--theme-team-nk` | `#4f7440` | `#a9c58e` | the second |
| `--theme-team-sb` | `#a84c2d` | `#e2a17d` | the third |
| `--theme-team-you` | `#624c70` | `#aa84d6` | the person's own place |
| `--theme-tree-leaf` | `#4f7440` | `#a9c58e` | the leaf of a step that is done |
| `--theme-tree-sprout` | `#8a5b00` | `#e8b65d` | the plant on a step that is not done yet |
| `--theme-tree-stem` | `#a7b99f` | `#4a5a42` | the stem the leaves sit on |
| `--theme-cases-urgent` | `#9b3033` | `#d78071` | a case that has gone quiet a long time |
| `--theme-cases-warn` | `#8a5b00` | `#e8b65d` | a case that has gone quiet |
| `--theme-cases-rail` | `#c4ad7f` | `#9b7a42` | the stem the case's dots sit on |
| `--theme-cert-seal-bg` | `#eeeaf4` | `#332a3d` | the ground of the round mark |
| `--theme-cert-seal-line` | `#c5b6d9` | `#544463` | the hairline round it |
| `--theme-cert-seal-dash` | `#c8c5c0` | `#544463` | the same, on the seal not earned yet |
| `--theme-level-silver-bg` | `#eceef0` | `#3a3d42` | the ground of the pill, for Silver |
| `--theme-level-silver-ink` | `#4a5058` | `#d5d9de` | the word in it, for Silver |
| `--theme-level-silver-line` | `#b9bec5` | `#6a7078` | the hairline round it, for Silver |
| `--theme-level-gold-bg` | `#f8ecc8` | `#4a3a14` | the ground of the pill, for Gold |
| `--theme-level-gold-ink` | `#6b4d00` | `#f0d58a` | the word in it, for Gold |
| `--theme-level-gold-line` | `#d9b858` | `#8a6f2c` | the hairline round it, for Gold |
| `--theme-level-platinum-bg` | `#e6e3f2` | `#3a3358` | the ground of the pill, for Platinum |
| `--theme-level-platinum-ink` | `#3f3470` | `#d4cdf0` | the word in it, for Platinum |
| `--theme-level-platinum-line` | `#b0a7d6` | `#6b6196` | the hairline round it, for Platinum |
| `--theme-ok` / `--theme-warn` / `--theme-bad` | `#1d7a16` `#80690d` `#bf3c2e` | `#2cba22` `#bf9d13` `#fc7147` | done, stale, wrong |

## Type

| Token | Stack |
|---|---|
| `--theme-font-head` | `"Commissioner", system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` |
| `--theme-font-body` | `"Commissioner", system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` |
| `--theme-font-mono` | `ui-monospace, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace` |

### The scale

A ladder: the steps go down, one step per job. A rule names the job, not the size.

| Token | Size | Job |
|---|---|---|
| `--theme-size-welcome` | 40px | the front page's own heading |
| `--theme-size-section` | 29px | the dashboard's title, a section's heading |
| `--theme-size-page` | 26px | a page's own heading |
| `--theme-size-wordmark` | 19px | the site name in the nav bar |
| `--theme-size-dialog-title` | 19px | the editor form's own title |
| `--theme-size-card-title` | 19px | a card's title |
| `--theme-size-task-title` | 19px | the title of a task |
| `--theme-size-side-title` | 17px | a card's title in the narrow sidebar |
| `--theme-size-body` | 16px | the page's text |
| `--theme-size-row` | 15px | a row's text |
| `--theme-size-nav` | 14px | the nav bar, the grid's tabs |
| `--theme-size-control` | 14px | a control's label, a small chip |
| `--theme-size-meta` | 14px | dates, counts, hints |
| `--theme-size-label` | 13px | an eyebrow, a small caption |
| `--theme-size-badge` | 13px | a badge |

Weights: `--theme-weight-bold` 700, `--theme-weight-medium` 600, `--theme-weight-regular` 400.
Tracking: `--theme-track-tight` -0.015em, `--theme-track-eyebrow` 0.
Leading: `--theme-leading` 1.5, `--theme-leading-tight` 1.3.

### The words people write

A title, a description, a name or a reason comes in any language and holds anything somebody pasted. `css/text.css`
lists the places that show one and says two things of them all: a word with no space breaks at the edge of its card
(`overflow-wrap: anywhere`), and each line reads in the direction of its own first letters (`unicode-bidi: plaintext`),
so an Arabic line keeps its full stop and its numbers in place. A new place goes on the list. A field where words are
typed says `dir="auto"`. A name beside its mark starts at the mark, whichever way it reads.

## Space

The steps go up, so a step is found by how big it is. The same step means the same room
wherever it is used.

| Token | Value | What it is |
|---|---|---|
| `--theme-space-2` | 2px | |
| `--theme-space-4` | 4px | |
| `--theme-space-6` | 6px | the block padding of a menu item |
| `--theme-space-8` | 8px | |
| `--theme-space-9` | 9px | the block padding of an article row, a badge |
| `--theme-space-10` | 10px | |
| `--theme-space-12` | 12px | |
| `--theme-space-14` | 14px | the row gap of the grid's own controls |
| `--theme-space-16` | 16px | |
| `--theme-space-20` | 20px | |
| `--theme-space-24` | 24px | |
| `--theme-space-32` | 32px | |
| `--theme-space-44` | 44px | the height of a thing a finger presses: the least a finger can hit without missing |
| `--theme-space-48` | 48px | |

## Shapes

| Token | Value | What it is |
|---|---|---|
| `--theme-radius` | 9px | a control |
| `--theme-radius-card` | 14px | a card |
| `--theme-radius-pill` | 999px | a chip |
| `--theme-hairline` | 1px | a border between things |
| `--theme-hairline-strong` | 1.5px | an emphasised border |
| `--theme-focus-ring` | 2px | the ring round the thing being used |
| `--theme-shadow` | `none` | `none` | under a card: none, a hairline holds it |
| `--theme-shadow-menu` | `0 6px 20px rgba(31, 26, 22, 0.10)` | `0 6px 20px rgba(0, 0, 0, 0.45)` | under a menu: a menu floats over the page, so in the dark its shadow spreads into the dark |

## Widths and sizes of things

| Token | Value | What it is |
|---|---|---|
| `--theme-width-page` | 1400px | the page itself |
| `--theme-width-side` | 252px | the sidebar's column |
| `--theme-width-gutter` | 30px | the room at the page's edge |
| `--theme-width-dialog` | 520px | the editor's form |
| `--theme-width-post` | 640px | the post's own page |
| `--theme-width-onboarding` | 520px | the onboarding page's own column |
| `--theme-width-field` | 130px | the short field beside a long one |
| `--theme-width-act-date` | 46px | the date column of an activity row |
| `--theme-width-fact` | 100px | the label column of a task's facts |
| `--theme-width-cases-why` | 110px | the status column of a case's row |
| `--theme-width-menu` | 12rem | the add menu of the grid's controls |
| `--theme-width-menu-account` | 9rem | the menu under the person's own initials |
| `--theme-width-menu-notes` | 22rem | the bell's list of what is new |
| `--theme-height-menu-notes` | 26rem | how tall the bell's list grows before it scrolls |
| `--theme-width-tour` | 34rem | the guided tour's card, fixed at the foot of the page |
| `--theme-height-bar` | 60px | the nav bar's height |
| `--theme-height-tools` | 22px | the row of the grid's own controls |
| `--theme-height-step` | 44px | a row of the getting-started list |
| `--theme-indent-step` | 58px | the room at the left of a step's row |
| `--theme-indent-step-settled` | 46px | the room at the left of a step's row in a finished list |
| `--theme-control-box` | 28px | a square control |
| `--theme-control-min` | 24px | the least a pointer is given to press |
| `--theme-control-check` | 16px | a checkbox |
| `--theme-control-avatar` | 26px | the badge on a post |
| `--theme-control-seal` | 46px | the round mark beside a certificate's name |
| `--theme-control-tap` | 36px | the room around a small mark that a finger presses |
| `--theme-size-dot` | 8px | the dot that marks an entry's kind |
| `--theme-size-meter` | 8px | the height of a meter |

## The placeholder

A card holds the shape of the rows that are coming while its answer is on the
way. A bar stands in for a line of text, and it is as tall as that line, so
the card is as tall as the rows that are coming and the page does not move
when they arrive.

| Token | Value | What it is |
|---|---|---|
| `--theme-height-line-text` | 19.6px | a line of a row's text |
| `--theme-height-line-title` | 21.5px | a line of a title |
| `--theme-height-line-body` | 21px | a line of the page's text |
| `--theme-height-skeleton-row` | 43.6px | a row in a list |
| `--theme-height-skeleton-task` | 93.1px | a task's own card |
| `--theme-height-skeleton-cert` | 103.9px | a certificate |
| `--theme-height-skeleton-post` | 85.1px | a post to share |
| `--theme-height-skeleton-ask` | 147.2px | an ask |
| `--theme-height-skeleton-entry` | 27.6px | an entry in the feed |
| `--theme-height-skeleton-tasks` | 194px | the placeholder a card of tasks holds |
| `--theme-height-skeleton-cases` | 95px | the placeholder a card of cases holds |
| `--theme-height-skeleton-certificates` | 103.9px | the placeholder a card of certificates holds |
| `--theme-height-skeleton-team` | 95px | the placeholder a card of the team holds |
| `--theme-height-skeleton-posts` | 85.1px | the placeholder a card of posts holds |
| `--theme-height-skeleton-asks` | 147.2px | the placeholder a card of asks holds |
| `--theme-height-skeleton-activity` | 63px | the placeholder a card of the feed holds |
| `--theme-height-boot` | 60vh | the room the grid holds while its cards answer |

## Motion

| Token | Value | What it is |
|---|---|---|
| `--theme-duration-quick` | 150ms | a press, a hover |
| `--theme-duration` | 200ms | a state change, a list opening |
| `--theme-duration-grow` | 400ms | a leaf takes to open |
| `--theme-duration-mark` | 2.6s | a task that was just saved |
| `--theme-skeleton-pulse` | 1.6s | the placeholder's breathing |
| `--theme-duration-enter` | 500ms | a card takes to come in |
| `--theme-stagger` | 70ms | the wait between one card and the next |
| `--theme-enter-distance` | 14px | how far under its place a card starts |
| `--theme-boot-limit` | 6s | the longest the page stays behind its placeholder |
| `--theme-wait-app` | 3s | another app's script may be on its way before its card says it did not come |
| `--theme-ease` | `cubic-bezier(0.2, 0, 0, 1)` | how a change moves |

## The mock's own shapes

The tree marks and the leaf shapes are sizes of shapes, not steps of the type scale, so they
are named as themselves.

| Token | Value | What it is |
|---|---|---|
| `--theme-shape-leaf` | 18px | the leaf's own height |
| `--theme-shape-stem` | 2px | the stem a leaf sits on |
| `--theme-shape-branch` | 12px | the branch that holds a leaf |
| `--theme-shape-trunk` | 2px | the trunk the branches grow from |
| `--theme-shape-tree-leaf-w` | 17px | the leaf, from its point to its tip |
| `--theme-shape-tree-leaf-h` | 11px | the leaf's own height |
| `--theme-shape-tree-stem` | 2px | the stem the leaves sit on |
| `--theme-shape-tree-sprout` | 16px | the plant on a step not yet done |
| `--theme-shape-tree-sprout-w` | 12px | the plant's own width |
| `--theme-shape-tree-sprout-h` | 14px | the plant's own height |
| `--theme-shape-tree-sprout-leaf-w` | 4.6px | the upper leaf of the plant |
| `--theme-shape-tree-sprout-leaf-h` | 6.4px | that leaf's own height |
| `--theme-shape-tree-sprout-leaf-x` | 7px | that leaf, across the plant |
| `--theme-shape-tree-sprout-leaf-y` | -0.25px | that leaf, down the plant |
| `--theme-shape-tree-sprout-leaf-turn` | 40deg | the angle it leans at |
| `--theme-shape-tree-sprout-leaf-edge` | 1.25px | the thickness of its edge |
| `--theme-shape-tree-sprout-leaf2-w` | 7.5px | the lower leaf of the plant |
| `--theme-shape-tree-sprout-leaf2-h` | 5px | that leaf's own height |
| `--theme-shape-tree-sprout-leaf2-x` | -0.25px | that leaf, across the plant |
| `--theme-shape-tree-sprout-leaf2-y` | 4px | that leaf, down the plant |
| `--theme-shape-tree-sprout-leaf2-turn` | 25deg | the angle it leans at |
| `--theme-shape-tree-sprout-leaf2-edge` | 1.5px | the thickness of its edge |
| `--theme-shape-tree-sprout-stem-h` | 3px | the stem below the leaves |
| `--theme-shape-tree-sprout-stem-x` | 5px | the stem, across the plant |
| `--theme-shape-tree-ground-w` | 12px | the line of ground under it |
| `--theme-shape-tree-ground-h` | 2px | the ground's own thickness |
| `--theme-shape-check-tick-x` | 4.5px | the tick on an earned seal, across it |
| `--theme-shape-check-tick-y` | 1.5px | the tick, down the seal |
| `--theme-shape-check-tick-w` | 4px | the tick's own width |
| `--theme-shape-check-tick-h` | 8px | the tick's own height |
| `--theme-shape-check-tick-stroke` | 2px | the thickness of the tick's stroke |
| `--theme-shape-sprout-nudge` | 0.5px | the plant's half-pixel nudge off the branch's centre |
| `--theme-shape-toggle-sun` | 15px | the sun on the theme button |
| `--theme-shape-toggle-sun-disc` | 8px | the disc in the middle of the sun |
| `--theme-shape-toggle-ray` | 1.5px | the thickness of a ray |
| `--theme-shape-toggle-moon` | 13px | the moon on the theme button |
| `--theme-shape-toggle-moon-bite` | 4px | how far the bite is set from the moon's centre |
| `--theme-shape-toggle-moon-bite-disc` | 15px | the size of the disc that bites into the moon |
| `--theme-shape-bell-width` | 14px | the width of the bell's body on the nav bar |
| `--theme-shape-bell-height` | 12px | the height of the bell's body |
| `--theme-shape-bell-clapper` | 5px | the width of the bell's clapper |
| `--theme-shape-bell-badge` | 18px | the round count on the bell |

The round marks: `--theme-shape-badge` 32px (an author), `--theme-shape-badge-post` 34px (a
post), `--theme-shape-badge-team` 36px (a team member), `--theme-shape-clock` 12px (a case's
row).

The calendar on the team's call line: `--theme-shape-calendar` 14px (the calendar's own
width), `--theme-shape-calendar-band` 4px (the band's height across its top),
`--theme-shape-calendar-rings` 3px (the two rings it hangs on), and
`--theme-radius-mark` 3px (the corner of a small mark).

## Where the mock and the working tree differ

Two places where the mockup in `UI/` and the working tree did not agree. The theme now follows
the mock, and these are the notes of that.

- **The team badges.** The mock's light panel shows the badge on a team member in amber
  `#8a5b00`, green `#4f7440`, coral `#a84c2d`, and the person's own place in plum `#624c70`.
  Its dark panel shows the same four, each lifted: `#e8b65d`, `#a9c58e`, `#e2a17d`, `#aa84d6`.
  The badge tells the people on the team apart by where they stand in the list, so the colour
  follows the place in the list and not the team a person is on. The theme holds the mock's
  four in both halves.
- **The callout under a task.** The mock's light callout has no fill (the card's white shows
  through) with a lilac rule `#ded5e9`. The theme's `--theme-note-bg` was `#f7f4fb`, a pale
  lilac fill that read as a heavy block over the card. It is `transparent` now, in the light
  and in the dark: the callout is the card's own ground with a rule down its left side, and
  the words sit on it.

## Adding to the system

A value two files need is written once and read from there. So:

- a new colour, size, space or duration goes in `theme.css`, as a `--theme-*` variable with a
  comment saying what it is, and the rule names it;
- a new room is a step of the spacing ladder (`--theme-space-*`), and it goes in the ladder
  between the steps it sits between; a new drawn shape's own size is a `--theme-shape-*`
  token, and a new width or height of something is a `--theme-width-*` or `--theme-height-*`
  token;
- a published component (`embed/nav.js`, `embed/grid/grid.css`, `embed/volkit.css`) carries the
  theme's value as a `var()` fallback, because a page may load the component and no theme.css;
- `embed/grid/grid.css` and `embed/grid/styles.js` keep the same rules: the script's copy is
  for a page that loads only the script, so a change to one of those rules is made in both;
- `tests/test_theme.py` then holds the fallback to the theme's value, holds every stylesheet
  to naming tokens rather than writing colours or sizes, and holds the type scale and the
  spacing ladder to being ladders.
