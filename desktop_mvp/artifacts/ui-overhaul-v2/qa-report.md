# UI Overhaul v2 QA Report

## Production Protection

- Worktree: `C:\Users\ctszs\OneDrive\桌面\自動訂場app\New project-ui-overhaul-v2`
- Branch: `ui-overhaul-v2`
- Base: `pre-ui-overhaul-2026-05-04` / `2ae1e0c`
- Production exe under `desktop_mvp/dist` was not modified.
- Existing `mvp_tool` production logic was left intact; new UI is isolated under `desktop_mvp/app/`.

## Research Principles Applied

- Use a persistent left navigation shell with predictable page switching.
- Preserve content space on narrow windows by reducing nav width and reflowing dense panels.
- Keep logical heading hierarchy, visible focus states, and left-to-right / top-to-bottom tab flow.
- Use AA-oriented contrast choices: dark text on light surfaces, clear blue primary actions, green/orange/red status colors.
- Prefer scrollable tables and reflowed detail panels over clipped text.

Reference URLs:

- https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/navigationview
- https://fluent2.microsoft.design/accessibility
- https://learn.microsoft.com/en-us/windows/apps/design/basics/
- https://learn.microsoft.com/en-us/windows/apps/develop/input/focus-navigation

## Imagegen Artifact

- `desktop_mvp/artifacts/imagegen/ui-direction-board.png`

## A/B/C Visual Comparison

Version A:

- Compact profile, highest information density.
- Best narrow-window density, but feels more operational and less forgiving for non-technical users.

Version B:

- Balanced profile and selected default.
- Best mix of readability, table density, spacing, and narrow-window behavior.
- Default profile when `CUIBANG_THEME_PROFILE` is not set.

Version C:

- Comfortable profile with more generous spacing.
- Good for readability, but narrow windows need more vertical scrolling and action rows feel heavier.

## Screenshot Artifacts

- `desktop_mvp/artifacts/ui-overhaul-v2/version-a/desktop.png`
- `desktop_mvp/artifacts/ui-overhaul-v2/version-a/narrow.png`
- `desktop_mvp/artifacts/ui-overhaul-v2/version-b/desktop.png`
- `desktop_mvp/artifacts/ui-overhaul-v2/version-b/narrow.png`
- `desktop_mvp/artifacts/ui-overhaul-v2/version-c/desktop.png`
- `desktop_mvp/artifacts/ui-overhaul-v2/version-c/narrow.png`
- Extra core-flow checks:
  - `desktop_mvp/artifacts/ui-overhaul-v2/version-b/coordinate-desktop.png`
  - `desktop_mvp/artifacts/ui-overhaul-v2/version-b/coordinate-narrow.png`

## Vision Findings

P0 fixed:

- Chinese text rendered as square glyphs in offscreen screenshots. Fixed by loading Noto Sans TC / Microsoft JhengHei application fonts.
- Execute page narrow layout clipped status metadata, action buttons, and schedule inputs. Fixed by vertical status metadata, wrapped action grid, and responsive schedule/preflight layout.
- Coordinate page narrow layout pushed detail panel offscreen. Fixed by switching the splitter to vertical on small widths.

P1 fixed:

- Coordinate detail panel compressed coordinate buttons to one-character labels. Fixed with two-line coordinate item rows and fixed button widths.
- Coordinate table did not show all seven columns on desktop without horizontal movement. Fixed by reducing table column widths and balancing splitter sizes.
- Sidebar footer clipped timestamp in narrow mode. Fixed with multi-line footer text.

P2 remaining:

- Password reveal uses a text button because no native icon library is bundled in this PySide app.
- True global mouse-click capture remains future service wiring; current coordinate capture uses a usable cursor-position/manual X/Y dialog.

## Interaction QA

`python app\tools\run_interaction_qa.py` passed:

- Execute page to coordinate page navigation.
- Coordinate row selection/detail sync.
- Account dropdown update.
- Coordinate capture placeholder update.
- Add/delete position.
- Add account and refresh coordinate dropdown.
- Results filter/export.
- Logs filter/export/clear.
- Settings save/persist.

## Validation Commands

- `python -m unittest discover -s tests`
- `python tests\internal_poc.py`
- `python -m py_compile app.py app\main.py app\ui\*.py app\stores\*.py app\tools\*.py mvp_tool\ui\*.py`
- source scan for the forbidden old product name
- `git diff --check`
