# Gemini UI / Packaging Prompt

Use this prompt when asking Gemini for UI design or packaging review. Keep the
answer focused on improving the existing PySide6 Windows desktop tool.

```text
You are reviewing an existing Python + PySide6 Windows local desktop tool.

Product context:
- It is a compact Windows utility for nightly login scheduling.
- The app has exactly five pages: 執行, 帳號管理, 結果記錄, 日誌, 設定.
- Do not redesign the product from scratch.
- Do not change scheduling, validation, storage schema, or automation core logic.
- Focus on UI polish, packaging readiness, and Windows desktop usability.

Main workflow:
1. User opens the app and reads a lightweight startup checklist.
2. User confirms Device Label, Language, and English Input in Settings.
3. User adds credentials in Accounts.
4. User maps credentials per slot on Run.
5. User captures points: Main Login, AC Field, PW Field, Login Button.
6. User enters Fill Time, Login Time, or both.
7. User checks slots and runs the timed schedule.

Current technical constraints:
- Runtime data is stored in %LOCALAPPDATA%\qt_scrcpy_clicker\state.json.
- Credentials are protected with Windows DPAPI.
- Credential input uses Windows clipboard paste plus Ctrl+V, not fast typing.
- PyInstaller output should be a windowed exe named TimedNightlyLoginTool.exe.
- The exe folder must not be used for mutable JSON state.
- Avoid assets or paths that depend on the source checkout location.

Please provide:
1. A compact Windows desktop UI refinement proposal for the existing tabs.
2. A startup checklist wording and layout proposal that stays lightweight.
3. Packaging readiness notes for PyInstaller on Windows.
4. Any icons/assets suggestions, but keep them optional and easy to bundle.
5. A list of changes that should NOT be made because they would alter core logic.

Output format:
- Use clear headings.
- Keep implementation notes compatible with PySide6.
- Avoid web-only UI patterns.
- Avoid heavy onboarding flows.
```
