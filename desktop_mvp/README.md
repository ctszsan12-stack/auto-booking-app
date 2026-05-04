# Timed Nightly Login Tool

Windows desktop app for a semi-automatic nightly flow:

1. manage slot-to-credential mapping
2. capture `主頁「登入」鍵`, `帳號輸入框`, `密碼輸入框`, and `登入鍵` for each slot
3. sync HKO reference time
4. wait until `fill_target_time` to auto-fill AC/PW
5. wait until `login_target_time - lead_time_ms` to auto-click login

The app includes:

- HKO-aligned timing
- slot / credential / mapping workflow
- Windows DPAPI password protection
- English input profile switching
- Windows clipboard-backed credential paste with typing fallback only if clipboard is unavailable
- result records and local logs
- one pending nightly schedule that restores after restart if it has not expired

## Run In Development

```powershell
cd desktop_mvp
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

If the existing `.venv` points to a missing Python install, remove it or run
`install_requirements.bat`; the script recreates an invalid virtual environment.

## Main Workflow

1. Launch the app and review the startup checklist.
2. Confirm HKO auto-sync completed, or retry HKO sync from `Settings`.
3. Configure the English input profile once.
4. Add slots and credentials.
5. Map one credential to each slot from the slot table.
6. Capture four positions per slot.
7. Set `自動輸入時間`, `自動登入時間`, or both.
8. Check the slots to use.
9. Click `開始排程`.

## Storage

Merged state is stored under:

```text
%LOCALAPPDATA%\qt_scrcpy_clicker\state.json
```

On first launch of the merged app, migration will try to import:

- legacy timed-clicker settings, logs, and run records from the same LocalAppData folder
- legacy slot-fill slots / credentials / mappings / positions from an adjacent source project during development

Packaged `.exe` builds do not scan adjacent source folders for legacy slot-fill data.

## Verification

Run the unit tests:

```powershell
cd desktop_mvp
python -m unittest discover -s tests
```

Run the internal smoke check:

```powershell
cd desktop_mvp
python tests\internal_poc.py
```

## Build Windows EXE

Use Python 3.10 where possible:

```powershell
cd desktop_mvp
python -m unittest discover -s tests
build_exe.bat
```

The build script installs `requirements.txt` and `requirements-build.txt`, runs the
unit tests, then builds with `app.spec`.

Output:

```text
dist\TimedNightlyLoginTool.exe
```

Runtime data remains in `%LOCALAPPDATA%\qt_scrcpy_clicker`; the executable folder
is not used for user JSON state.

For a ready-to-send Gemini UI / packaging prompt, see:

```text
docs\gemini_packaging_ui_prompt.md
```
