# Design

**Who it is for:** owners and managers of shops and small companies who look at their figures a few times a week, on a computer and on a phone.

**What it must do:** make a number easy to find, and easy to believe. Every figure can be traced to rows of the company's own files. That is the product's promise, so it is also the one thing that stands out.

## The idea: an account book and a highlighter

- **The rail** at the side is deep bottle green, like the cloth cover of an account book. It is the only large area of colour.
- **The marker** is marigold, like an auditor's highlighter. A figure that can be traced has a thin marker line under it. Pointing at it or reaching it with the keyboard paints the marker behind the number. The panel that explains the number shows it with the same marker.
- **Everything else is quiet:** paper, ink, hairlines. No shadows, no gradients as decoration, no coloured cards.

The marker is used for traceable figures and nowhere else. Warnings are burnt orange, so the two are never confused.

## Colour

| Token | Light | Dark | Use |
|---|---|---|---|
| `--page` | `#f1f4ef` | `#0f1613` | Behind everything |
| `--panel` | `#ffffff` | `#17201c` | Tables, figures, forms |
| `--ink`, `--ink-soft` | `#17231d`, `#4b5b52` | `#e7eee9`, `#a7b7ae` | Text |
| `--rail` | `#12372c` | `#0a241c` | The side rail, the sign-in page |
| `--accent` | `#146049` | `#7fcfae` | Links, main buttons, charts |
| `--marker`, `--marker-line` | `#ffdc66`, `#b37d00` | `#66500f`, `#e0b040` | Traceable figures only |
| `--good`, `--bad` | `#1b7043`, `#b3261e` | `#6fce9a`, `#ff9d93` | Always with an arrow or an icon, never colour alone |
| `--warn-ground`, `--warn-ink` | `#fdeee4`, `#7a3a10` | `#3a2415`, `#f5c3a0` | What could make a figure wrong |

## Type

[Anek](https://github.com/EkType/Anek), by Ek Type in Mumbai, for everything. It is drawn for Indian scripts and Latin together, so a product called చెక్క పళ్ళెం or ऊनी कंबल sits well beside one called Wool throw, and the ₹ sign belongs to the digits. Digits have equal widths, so columns of numbers line up. Titles are a little wider than text.

| Size | Use |
|---|---|
| 3.25rem | The one leading figure of a screen |
| 1.875rem | Title of the screen |
| 1.5rem | Figures in a row |
| 1.1875rem | Title of a section |
| 1rem, 0.9375rem, 0.875rem | Text, tables, notes |

The part after the decimal point is smaller, so long amounts read faster. It is never left out.

## Layout

- Left-aligned everywhere. Numbers in tables are right-aligned.
- The Overview and the Forecast open like a page of accounts: the leading figure and its chart on the left, and next to it a ledger with a name on the left and an amount on the right. Other screens start with a row of figures.
- An action has two halves: what to do on the left, the figures that say so on the right.
- Forms and long texts keep to a narrow column. Tables use the whole width.
- Sections are white sheets with a hairline. Corners: 8px for sheets, 5px for controls.
- Navigation in three groups: what happened, what to do, and the company's own files and settings.
- On a phone the rail becomes a bar at the top, and the main screens move to a bar at the bottom.

## The drawing

A page of accounts with one total and the three rows behind it marked. It stands on the sign-in page and on the empty Overview, because it explains the product before there are any figures. It has blocks where the digits would be: an invented amount may not be shown anywhere, not even in a drawing.

## Movement

As an answer to an action: the marker sweeps behind a figure, and the panel slides in. The drawing marks its rows once when it appears. Nothing moves for people who ask their system for less movement.

## Where the styles are

`apps/web/src/styles`, in plain CSS: `tokens` (colours and sizes, the only place with colour values), `fonts`, `base`, `controls`, `shell` (rail and bars), `sheets` (sections, notices, dialogs), `figures`, `charts`, `tables`, `pages` (what one screen needs).

## Every screen has

Loading in the shape of what will come, an empty state that says what to do next, an error in plain words with "Try again", and a check at 320, 390, 768, 1024 and 1440 pixels, light and dark, with the keyboard alone.
