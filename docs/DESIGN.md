# Design

Visual reference: `docs/design/mockup.html` (open it in a browser, resize the window, press `C` for
compact mode, `1`–`5` for tabs). It sets the direction, not pixel-perfect output: follow its hierarchy,
colors and components.

## Context of use

- Wardlight is a desktop window (Tauri) or a browser tab (Docker mode); the UI is the same.
- The player decides where the window lives: a second monitor, a corner of the main screen, or minimized
  and opened between games. Nothing assumes a specific monitor setup.
- They look for 1–2 seconds between actions. On a 1920×1080 window the whole Game tab fits without scrolling.
- The game is usually open next to it: dark theme by default, light theme available.
- Nothing pulls the eye without reason: no looping animation, no flashing, no sounds by default.

## Principles

1. **Glance hierarchy:** each card has exactly one primary piece of information.
2. **Color means state** (good, warning, bad, live). Never decorative. Every color is paired with an icon or
   text (color-blind safe).
3. **Aligned numbers:** tabular figures, target next to value ("138 / target 142").
4. **Short text:** card sentences up to ~90 characters; details in tooltips or the Post-game tab.
5. **Own identity:** do not imitate the Riot client look (required by Riot's policies). Use Data Dragon icons
   only for items, champions and runes.

## Layouts

| Width | Game tab layout |
|---|---|
| ≥ 1600 px | 12-column grid (see table below) |
| 1024–1599 px | Two columns: left = Live, Your pace, Focus; right = Build, Loadout, Plan by phase, Matchup |
| < 1024 px | One column ordered by priority: Live, Your pace, Build, Loadout, Focus, Plan by phase, Matchup |
| Compact mode (toggle, any width) | Live card + one-line pace strip + current phase. Made for small corner windows |

Wide grid:

| Row | Columns | Card |
|---|---|---|
| 1 | 1–12 | Match header: you vs lane opponent, both teams, current phase, win condition |
| 2 | 1–5 | **Live now** (largest, accent border, "updated N s ago") |
| 2 | 6–9 | Build: core path + situational branches; the favored branch highlighted |
| 2 | 10–12 | Focus: 3 points from the profile with the supporting number |
| 3 | 1–4 | Matchup: 3–5 tips |
| 3 | 5–8 | Plan by phase: 0–14, 14–25, 25+; current phase highlighted by the clock |
| 3 | 9–12 | Your pace: CS, KP, deaths, vision vs targets |
| 4 | 1–12 | Loadout strip: rune page (keystone, primary and secondary trees, stat shards), summoner spells, skill order (max order and first levels), each with Data Dragon icons, pick and win rate, a one-line reason and situational alternatives on hover or tap |

The Loadout card is display only (no import button: [`RIOT_POLICY.md`](RIOT_POLICY.md)). In champion select
it moves right below the match header, because that is when the player sets runes and spells.

Tab states: out of game (focus points and session), champion select (plan loading with skeletons),
in game (full), post-game (link to the review). The browser tab title and favicon reflect the state
("● 18:42 · Wardlight").

## Tokens

| Token | Dark | Use |
|---|---|---|
| `bg` | `#0B0F14` | page background |
| `surface` | `#121821` | cards |
| `surface-2` | `#18212D` | inner areas, table rows |
| `border` | `#243041` | 1 px borders |
| `text` | `#E6EDF3` | primary text |
| `text-muted` | `#8B98A9` | labels and secondary text |
| `accent` | `#6CB6FF` | live state, links, selection |
| `good` | `#4ADE80` | on target |
| `warn` | `#F5B942` | attention |
| `bad` | `#F87171` | off target |
| `gold` | `#D4A84B` | gold and items |

- Type: Inter (or system UI), weights 400 and 600; numbers with `font-variant-numeric: tabular-nums`.
- Sizes: card titles 12–13 px uppercase with letter spacing; body 15 px; key numbers 28–32 px; minimum 12 px.
- Spacing on a 4 px scale; cards with 12 px radius and 16 px padding; 12 px grid gap.
- Define light-theme equivalents for every token.

## Global structure

- **Top bar:** app name, state chip (Idle / Champ select / Loading / In game 18:42 / Post-game), today's
  session chip ("Today 2W 1L · game 3 of 4"), active models, compact-mode toggle.
- **Tabs:** Game · Post-game · Progress · Models & Costs · Settings. Shortcuts 1–5; `C` toggles compact mode.
  The tab bar never shows a scrollbar. Below 640 px the shortcut hints hide, and if the tabs still do
  not fit, the bar scrolls sideways with the active tab kept in view.
- **No scrollbars inside the layout:** only the window scrolls vertically, and nothing overflows
  horizontally at any width down to the 360 px minimum (checked at 1680, 1280, 800 and 360 px).
- **System page** (route `/system`, not a tab): reached from the footer, the state chip menu and the
  tray. Rows of `StatusCheck` (check, result, fix), the live probe, the "renew your Riot key" field when
  the key is rejected, and runtime metrics. The Riot API key card shows the key's state with a dot and
  text (never color alone), when Riot last answered, the fix, "Check now" and the paste field.
- **Riot key banner:** while Riot refuses the key, a quiet card with a warning border sits under the tab
  bar on every page: what happened, the paste field and "Hide" (for this session). It goes away as
  soon as a pasted key is accepted. A key set by an environment variable gets the same text without
  the field ("change it there").
- **Settings > Developer:** record, replay (1×/10×/instant), anonymize, evals, benchmark builder, open
  data folder. Collapsed by default (nothing is polled until it is opened); plain controls, no extra
  styling. Since #16: the "Record games" checkbox with what it is doing, the replay speed, the
  running replay (file, speed, position) with "Stop replay", and the recordings (name, date, length,
  size, "anonymized") with Replay, Anonymize and Delete (a second click confirms).
- **Footer:** Riot legal boilerplate, version, link to System status.

## Desktop window and tray

- **Window:** title "Wardlight"; minimum size 360×480 (compact mode fits); size, position and maximized
  state remembered per monitor; opens where it was last closed. Dark title bar follows the theme.
- **Close button hides to the tray** (first time only, a one-line hint explains it). Quit is in the tray
  menu and in Settings.
- **Single instance:** launching again focuses the existing window.
- **Tray icon** reflects the state with a small badge, never animated: idle (neutral), champion select
  (accent), in game (live dot), post-game (check). Tooltip: "Wardlight · In game 18:42".
- **Tray menu:** Open Wardlight · Pause / Resume (stops polling and LLM calls; the icon shows a pause
  badge) · Open logs folder · Quit.
- **Optional (off by default):** start with Windows (starts hidden in the tray); show the window when
  champion select starts (brings it up without stealing focus from the game).
- **Notifications:** off by default; when enabled, silent and only for post-game "review ready".
- **Starting:** while the sidecar boots the window shows a quiet skeleton with "Starting…", never a blank
  page; if it fails, an error card with "Open logs folder" and "Retry".
- **Updates:** a small top-bar chip "Update available"; installing asks first and restarts the app.

## Components

- `Card` (title, optional action, empty / loading / error states).
- `LiveRead` (situation + 2–3 `OptionCard` with title, why, applies when).
- `BuildPath` (Data Dragon icons, arrows, conditional branches).
- `MetricTile` (value, target, trend, state color + icon).
- `PhaseTimeline` (three segments with a marker at the current time).
- `FocusItem` (state icon, sentence, supporting number).
- `ModelSelect` (per feature, with estimated cost and latency), `LocalModelList` (install with progress, delete, benchmark).
- `SpendChart` (daily bars stacked by feature, Recharts) and `BudgetBar`.
- `DeathTimeline` and a simple original map drawing (do not use Riot's map art).
- `SetupWizard` steps and `StatusCheck` rows for the doctor.

## Models & Costs tab

Row 1: four `MetricTile`s (today, 30 days, this month, month projection) and `BudgetBar`.
Row 2: "Model per feature" table and daily spend chart. Row 3: local models (installed + recommended, with
install buttons), simulator, recent calls. USD plus optional second currency.

## Accessibility and quality

- AA contrast minimum, visible focus, keyboard navigation for tabs and controls.
- Test with replay data, long localized item names, narrow windows and error states.
