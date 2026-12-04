# canvas-cli

**Canvas, from your terminal.** `canvas` is a command-line client for students
on Canvas LMS. Hand in a PDF, a link or text with one command. See what's due
this week and what's past due and still missing, even when a teacher has
reused an old assignment. Check your current score on every learning outcome.
Get a desktop notification when a teacher comments on or grades your work. In
outcome-based programmes, where you prove competences with a portfolio, it can
also run that portfolio in a course of your own. One command creates the
assignment, builds its rubric from the outcomes the work covers, files it in
the right module and hands your document in. It works with any Canvas instance
and only needs a personal access token. Output is plain text, so it fits into
scripts and AI assistants.

| command | |
|---|---|
| `canvas assignment --name <n> [--desc <html>] [--rubric <rubric or outcomes>] [--doc <file>]... [--publish] [--indent N] [--after <header>]` | create an assignment, or continue the one with that name, and optionally hand files in |
| `canvas hand-in (--name <n> \| --id <id>) (--doc <file>... \| --url <url> \| --text <html>)` | hand in to an existing assignment |
| `canvas delete <id or name> [--yes]` | delete an assignment; asks first |
| `canvas rubric (--name <n> \| --id <id>) [--add <outcomes> \| --remove <criteria> \| --set <rubric or outcomes> \| --detach] [--yes]` | show an assignment's rubric, or change it; a shared rubric is never edited, and removing assessed criteria asks first |
| `canvas outcomes` | the current score on each learning outcome, the assessed work behind it, and work that claims an outcome but is not assessed yet |
| `canvas feedback [-N] [--read \| --unread] [--mark-read]` | comments and assessments on your submissions that you haven't marked as read; with `-N` the last N, read or not, unless `--read` or `--unread` picks one |
| `canvas deadlines [--days N]` | what is due soon, and what is past due and missing; a hand-in from before the assignment was last edited, ahead of its due date, doesn't count |
| `canvas done <id or name>` | mark an assignment done in your Canvas planner, so `deadlines` counts it as handed in |
| `canvas announcements [--days N] [--unread]` | recent announcements as text |
| `canvas mark-read (<url>... \| --all [--days N] [--min-age MINUTES])` | mark announcements as read on Canvas: the ones with those URLs, or every unread one older than a few minutes |
| `canvas courses` | your active courses with ids, terms, roles and nicknames |
| `canvas modules` | a course's modules and items, with assignment ids, and where new assignments go |

Every command but `courses` takes `-c COURSE`, before or after the
subcommand: a nickname from the settings, a course id, or the course's full
name (a name that repeats across semesters means the newest). Without `-c` a
command uses its default from the settings; `feedback`, `deadlines`,
`done`, `announcements` and `mark-read` cover every running course instead.

What you may do in a course is up to Canvas: when it refuses, the error says
so and passes on its message.

## Settings

`~/.config/canvas/settings.json`:

```json
{
  "url": "https://school.instructure.com",
  "api_key_file": "/run/secrets/canvas-api-key",
  "editor": "codium --wait",
  "courses": {
    "personal": { "id": 12345, "indent": 1 },
    "general": { "id": 23456 }
  },
  "defaults": { "assignment": "personal", "outcomes": "personal", "hand-in": "general" }
}
```

- `api_key_file` holds an access token, from Account, Settings, New access token.
- `editor` is optional and falls back to `$EDITOR`; `canvas assignment` without
  `--name` opens it for a form.
- A course's `module` (an id) is where new assignments go; without it, the
  course's first module. `indent` is the default indent of new module items,
  else 0.
- When a semester starts, `canvas courses` shows the new course ids, and
  commands warn when a nickname points at a course that has ended.

`--rubric` takes the title of a rubric the course already has, which is
attached as it is, or a list of the course's learning outcomes by title or id,
which becomes a new rubric with one criterion per outcome. Outcomes have to be
imported into the course first. An assignment that already has a rubric keeps
it; `canvas rubric` changes it.

## Install

With pip or pipx, from a checkout:

    pipx install .

With Nix, the flake exports a package, `overlays.default` and a home-manager
module:

```nix
programs.canvas = {
  enable = true;
  url = "https://school.instructure.com";
  apiKeyFile = "/run/secrets/canvas-api-key";
  courses.personal = { id = 12345; indent = 1; };
  defaults.assignment = "personal";
};
```
