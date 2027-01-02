# Design

**Who it is for:** owners and managers of shops and small companies who look at their figures a few times a week, on a computer and on a phone.

**What it must do:** make a number easy to find, and easy to believe. Every figure can be traced to rows of the company's own files.

**Direction:** dark glass. Calm, dense and quick to scan, like the tools engineers use to watch a system. The colour stands for data and for what can be pressed, never for decoration. A light look is there for bright rooms and for people who read it better.

## What each screen is checked against

| Point | Rule |
|---|---|
| Job | Answer "how are we doing, what is wrong, what do I do next" in the first window |
| Main action | On every screen one: refresh, open the rows behind a figure, add a file, make a report |
| Widths | 1920, 1440, 1366, 1024, 768, 390 and 360 pixels, without sideways scrolling of the page |
| Keyboard | Everything can be reached and left again, the focus is always visible |
| Changes | A change that is written as 0.0 has no sign, no arrow and no colour |
| Contrast | Text 4.5 to 1, edges of controls and marks in charts 3 to 1, in both looks |
| Motion | Under 0.3 s, only as an answer or when a chart arrives. None for people who switched it off |

| State | What the screen does |
|---|---|
| Loading | Keeps the place of what will come, in its shape. While a demo company is being prepared, the line above every page says so, and the open page fills by itself |
| Empty | Says what is missing and offers the file that fills it |
| Error | Says what went wrong, and "Try again" asks only for that part |
| Partial | Shows what there is, and names what was left out and how many rows that is |
| Success | Says what was done and what can be done now, or how to undo it |
| No permission | Says which role can do it and whom to ask |

## Colour

Each token has a dark and a light value in [`tokens.css`](../apps/web/src/styles/tokens.css).

| Token | Dark | Light | Use |
|---|---|---|---|
| `--page` | `#080d1b` | `#eef2fa` | Behind everything, with a soft blue and purple light |
| `--panel` | white at 5.5% | white at 78% | Glass: panels, cards, menus |
| `--solid` | `#151b2b` | `#f9fbff` | Where text scrolls under it and glass would not be readable |
| `--ink`, `--ink-soft` | `#f8fafc`, `#94a3b8` | `#0f172a`, `#475569` | Text |
| `--accent` | `#60a5fa` | `#1d5fd6` | Links, main buttons, focus |
| `--cyan`, `--purple` | `#22d3ee`, `#a78bfa` | `#0b7285`, `#6d3fd1` | What can be traced, and what is predicted |
| `--good`, `--warn`, `--bad` | `#34d399`, `#fbbf24`, `#fb7185` | `#08734f`, `#8a5300`, `#b91c48` | Always with an icon or a word, never colour alone |

Charts use steps of the same hues that stay apart for people who see colours differently, checked by program for both looks:

| Token | Dark | Light | Use |
|---|---|---|---|
| `--sold` | `#12a9c4` | `#0086ad` | What happened: a solid line |
| `--expected` | `#9673f5` | `#7c3aed` | What is predicted: a dashed line, and its likely range |
| `--part-1` to `--part-6` | `#3b82f6` `#0e9f6e` `#8b5cf6` `#c98500` `#0891b2` `#e0557a` | `#2563eb` `#0e8a5f` `#7c3aed` `#b45309` `#0086ad` `#be2f5c` | Parts of a whole, always in this order, with their name and number beside the chart |

