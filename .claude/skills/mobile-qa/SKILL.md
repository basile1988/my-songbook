---
name: mobile-qa
description: Automatic visual QA of My Songbook on phones. Use after every UI/CSS/layout change (and when the user reports a mobile UI problem) — runs Chrome via Playwright with touch emulation, deviceScaleFactor 3 and real safe areas at 360x800, 390x844 and 440x956, checks the DOM for layout bugs, takes screenshots of every main screen and modal, then fix → re-check → report. So the user does not have to send screenshots.
---

# Mobile visual QA

## When
- Every time you build or fix anything visible (CSS, layout, a screen, a modal, a menu).
- When the user reports something that looks wrong on a phone: reproduce it here first.
- Before pushing a UI change (together with the `node --check` of the inline script).

## How to run
From the project folder:

```bash
python .claude/skills/mobile-qa/qa.py
```

- `--only home,list,editor` runs a few screens; `--sizes 390x844` one size.
- Output goes to `.qa-out/` (git-ignored): `report.json`, `<size>/<screen>.png`, and one contact sheet per size `sheet-<size>.png`.
- Needs: Python Playwright (`python -m pip install --user playwright`) and the installed Google Chrome (`channel='chrome'`, no browser download). Run it with plain `python` (not `-I`, which hides user site-packages).
- It serves this folder on a random local port, blocks the service worker, starts in "no GitHub" mode and fills the app with made-up demo data in memory. Nothing is written to GitHub or to the real data, and no token is used.

## The three phones (always all three)
| size | what | safe area top / bottom |
|---|---|---|
| 360x800 | small Android | 0 / 0 |
| 390x844 | typical iPhone | 47 / 34 |
| 440x956 | big phone, iPhone 17 Pro Max | 62 / 34 |

Every page: `is_mobile`, `has_touch`, `deviceScaleFactor: 3`, iPhone user agent, dark theme, `el-GR`. Safe areas are emulated with CDP `Emulation.setSafeAreaInsetsOverride`, so `env(safe-area-inset-*)` gives the real values (the Dynamic Island and home-indicator zones are real in the screenshots).

## Screens covered
home (Λίστες), list with packs, list in edit mode, library (Τραγούδια), song, song without lyrics, editor, Settings sheet, item menu sheet, key picker sheet, stage setlist, stage song, stage with the Aa panel. Add a screen to `SCREENS` in `qa.py` whenever a new screen or modal is built.

## DOM checks (in report.json, per size and screen)
- `hscroll`: horizontal scroll (`documentElement.scrollWidth > innerWidth`). Must be empty.
- `clipped`: elements that stick out on the right, and text cut without an ellipsis.
- `small`: touch targets under 44×40 px. The invisible `::after` hit areas (in `@media (pointer:coarse)` in index.html) count as part of the target.
- `covered`: a tappable element whose centre is covered by something else (rows scrolling under a fixed or sticky bar are normal and ignored). When a menu/sheet is open only what is in it is checked.
- `unsafe`: tappable parts of fixed/sticky bars that sit inside the safe-area zones (under the Dynamic Island or the home indicator).
- `errors`: page errors and console errors.

## Look at the pictures
Open the three contact sheets with Read (`.qa-out/sheet-360x800.png`, `sheet-390x844.png`, `sheet-440x956.png`) and look at every tile. Open a single screen image (`.qa-out/<size>/<screen>.png`) when a detail needs a closer look. Look for: overlaps, text cut or wrapping badly, things hidden under the status bar / Dynamic Island / home indicator / tab bar / stage bar, sheets that do not fit, misaligned fields, empty gaps, wrong colours.

## Fix loop
1. Something wrong on any of the three sizes → fix the CSS/layout in index.html.
2. Run the script again (at least `--only` the affected screens, all three sizes) and look at the new pictures.
3. Repeat until clean. Remaining "small" items that are a deliberate design (e.g. ▲▼ pairs stacked in edit mode) are fine to leave; say so.
4. Then syntax-check, commit, push (standing permission for the app repo) and tell the user in Greek what was wrong, what changed, and on which sizes it was checked.

## Limits (say them when relevant)
Chrome is not iPhone Safari: the on-screen keyboard, iOS standalone (home-screen) viewport bugs, rubber-band scrolling and real touch feel cannot be reproduced here. For those, reason from the code and ask the user to confirm on the device.
