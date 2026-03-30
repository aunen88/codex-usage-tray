# Codex Usage Tray — UI Redesign Design
Date: 2026-03-30

## Goal
Bring `codex_usage_tray` to the same visual polish as `claude_tray`: dark glass popup flyout, DWM acrylic blur, rounded corners, dynamic two-line tray icon.

## Approach
Full clone of claude_tray UI layer, adapted for Codex session data.

## File Structure

```
codex_usage_tray/
  main.py          — restructured: left-click opens popup, right-click = slim menu
  scanner.py       — unchanged
  icon_renderer.py — copied from claude_tray, adapted for 5hr%/7d% two-line display
  popup.py         — new: DetailWindow flyout showing layout A
  win32_ui.py      — copied from claude_tray as-is
```

## Tray Icon
- Render at 128×128, downscale to 64×64 (LANCZOS), same as claude_tray
- Dark slate background (#0f172a)
- Top line: 5-hour rate limit % — green/orange/red by threshold
- Divider line at midpoint
- Bottom line: 7-day rate limit % — same colour logic
- Error/no-data state: grey background with "?"

## DetailWindow (popup flyout)
- Borderless tkinter window, anchored bottom-right above taskbar
- Acrylic blur + DWM rounded corners via win32_ui
- Dark/light theme detection via win32_ui.is_light_theme()
- Layout A:
  - Header: Codex icon + "Codex Usage" title + model name right-aligned
  - Rate limit section: 5-hr and 7-day progress bars with % and reset countdown
  - Divider
  - Token grid (2×2): INPUT / OUTPUT / CACHED / REASONING
  - Footer: "Updated HH:MM:SS"
- Opens on left-click, closes on focus-out or second left-click

## Right-click Menu
Three items only: **Open**, **Refresh**, **Quit**

## Colour Thresholds
- Green:  < 70% used
- Orange: 70–89% used
- Red:    ≥ 90% used

## Data Flow
Same as claude_tray: background scan thread → queue → main thread drains queue → updates icon + popup if open.
