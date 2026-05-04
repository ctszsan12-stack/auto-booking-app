# UI Blueprint (Penpot / PySide6)

This document defines the production UI blueprint for the timed clicker desktop tool before or alongside implementation in PySide6.

Reference tools:
- Penpot: [https://penpot.app/](https://penpot.app/)
- Qt for Python design tools: [https://doc.qt.io/qtforpython-6/tools/index.html](https://doc.qt.io/qtforpython-6/tools/index.html)
- HKO Network Time Service: [https://www.hko.gov.hk/en/nts/ntime.htm](https://www.hko.gov.hk/en/nts/ntime.htm)

## Product Positioning

This is not a web dashboard.  
This is a compact Windows operator console for time-sensitive multi-position clicking.

The UI should feel like:
- desktop utility
- mission console
- cleaned-up legacy Windows tool
- compact operational panel

The UI should avoid:
- SaaS admin layouts
- analytics cards
- decorative charts
- oversized spacing
- neon gradients or glass effects

## Window Blueprint

- Base working ratio: `500x700` to `520x760`
- Orientation: portrait-leaning desktop tool
- Theme: dark utility theme
- Density: high, but not cramped
- Primary interaction: keyboard + mouse + rapid visual scan

## Main Tab Layout Map

The `執行 / Run` tab is the operational console and should only contain:

1. Time panel
   - HKO current time
   - target time input
   - `HKO synced at ...`
   - `Check Time`

2. Execution settings
   - `lead_time_ms`
   - `click_interval_ms`
   - `dry_run`
   - `record_next_run`

3. Countdown / status
   - countdown
   - execution status

4. Click positions
   - table with fixed visible rows
   - own scrollbar
   - capture / delete / move / reset buttons

5. Action row
   - `start_now`
   - `schedule_start`
   - `stop`

6. Recent logs
   - last few runtime lines only

## Five Tab Layout Map

### 1. 執行 / Run
- compact operational console
- primary task flow

### 2. 結果記錄 / Results
- tuning review workspace
- device filter
- sorted recent records
- summary label
- detail viewer / delete actions

### 3. 帳號資料 / Accounts
- local credential reference tool
- quick copy and manual ordering

### 4. 完整日誌 / Logs
- full console history
- clear action only

### 5. 設定 / Settings
- language toggle
- save settings
- device label

## Spacing / Sizing Tokens

- Outer margins: `8-10 px`
- Inter-panel spacing: `4-8 px`
- Panel inner padding: `8 px`
- Buttons:
  - height: `26-30 px`
  - horizontal padding: `10-12 px`
- Standard text: `10.5-11 pt`
- Table text: `10.5-11 pt`
- Main time text: `22-26 px`
- Countdown text: `18-22 px`
- Table row height: `26-28 px`

## Table Rules

### Click positions table
- show only `3-4` rows by default
- vertical scrollbar only
- columns:
  - enabled
  - label
  - x
  - y
  - order

### Records table
- sorted by `recorded_at` descending
- device filter above table
- columns:
  - device
  - lead
  - interval
  - result
  - rank
  - fastest
  - note
  - trouble
  - recorded_at

## Status Colors

Use status color sparingly:
- success / ready: muted green
- waiting / caution: muted yellow
- stopped / danger: muted red
- time / precision info: cold white or pale blue

Avoid high-saturation accent abuse.

## Interaction Rules

- Hover must be visible, but understated
- Disabled state must be clearly dimmed
- Selected table row must be obvious
- Recent logs must scroll within their own region
- Main page must never grow to include records, accounts, or full logs

## Anti-Patterns

Do not introduce:
- web dashboard cards
- charts
- analytics summaries
- big empty spaces
- repeated card templates
- gradient hero sections
- floating glass containers

## Engineering Rule

When implementing this blueprint in PySide6:
- keep scheduler logic intact
- keep HKO reference scheduling intact
- keep records/accounts/logs functionality intact
- refactor widget hierarchy and styling only where needed
