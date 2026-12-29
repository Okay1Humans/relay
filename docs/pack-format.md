# Pack format, version 1

A pack is one JSON file, up to 1 MB. The quickest start is to copy [the starter pack](../packs/starter/pack.json), which uses every block type. The server checks every rule in `server/relay/packs.py` at upload.

## The pack

| Field | |
|---|---|
| `format` | Always `1` |
| `id` | Lowercase words with hyphens. It belongs to whoever uploads it first. |
| `version` | Whole number. Raise it for every change. |
| `title`, `summary` | |
| `language` | Such as `en` or `zh`. Chinese packs also switch the participant buttons to Chinese. |
| `level` | `beginner`, `intermediate` or `advanced` |
| `topics`, `authors` | Lists |
| `license` | Such as `CC-BY-4.0` |
| `adapted_from`, `notes` | Optional. Shown under "About this pack". |
| `quiz` | Optional. See below. |
| `days` | Each has `id`, `title`, `minutes` and `blocks`, with at least one exercise |

## Blocks

**`text`** has a `body`. Blank lines separate paragraphs. You can use `**bold**`, `*italic*`, `` `code` ``, `- ` lists, `### ` headings, `> ` for a formula, and `[links](https://...)`.

**`trace`** draws a recorded curve: `title`, `x_label`, `y_label`, `points` as `[x, y]` pairs, and `source`. Optional: `marks` (`at`, `label`), `spans` (`start`, `end`, `label`), and `until`, which leaves room after the curve stops.

Any block can have `after` with the id of an earlier exercise of the same day. It stays hidden until that exercise is solved.

Every exercise has an `id` (unique in the whole pack), a `prompt`, an `explain` shown after a right answer, and an optional `hint`.

**`choice`** has `options` (each with `id`, `text` and optional `feedback` for that wrong answer) and `answer`, the right option's id.

**`number`** has `answer`, `tolerance` (in the same unit, so `100` with `3` accepts 97 to 103) and an optional `unit`.

**`explore`** gives people sliders and live results:

- `sliders`: `name`, `label`, `min`, `max`, `step`, `start`, `unit`
- `outputs`: `name`, `label`, `formula`, `unit`, `decimals`
- `goals`: `output`, `min`, `max`. All must be met.

## A quiz before and after

`quiz` is a list of 3 to 20 topics. Each has a `topic` name and two questions, `a` and `b`, that test the same skill at the same difficulty. Everyone gets one of them before day 1 and the other after the last day, so nobody sees a question twice.

Questions are `choice` or `number` blocks without `hint` or `feedback`. Everyone gets one try, and answers are shown only after the final quiz.

## Formulas

Formulas use slider names, numbers, `+ - * / ^ ( )`, `pi`, and `sqrt exp ln log10 sin cos abs min max` (angles in radians). Relay refuses a pack if a formula breaks at the ends of a slider, if the goal cannot be reached, or if it is already met at the start.
