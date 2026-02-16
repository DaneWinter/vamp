# Fix Incomplete Theme Migration, Jazz Removal & Yazi Integration

**Goal:** Complete the three partially-implemented changes from the Catppuccin/yazi plan.

---

## 1. Tmux Window Theming

Fix `bin/vamp` tmux session options to use Catppuccin Macchiato colors instead of leftover Brown/Blue Note values.

| Setting | Current (broken) | Fix |
|---------|-----------------|-----|
| `window-style bg` | `#1c1712` (brown) | `#1e2030` (Mantle) |
| `window-active-style bg` | `#241e17` (brown) | `#24273a` (Base) |
| `pane-active-border-style` | `#d4943a` (gold) | `#c6a0f6` (Mauve) |
| `message-style` | missing | `bg=#1e2030,fg=#cad3f5` |
| `message-command-style` | missing | `bg=#1e2030,fg=#c6a0f6` |
| `mode-style` | missing | `bg=#494d64,fg=#cad3f5` |

## 2. Remove Music Symbology

Replace music note status icons with neutral Unicode in sidebar source:

| Status | Current | Replacement |
|--------|---------|-------------|
| running | `\u{2669}` (♩) | `\u{25cf}` (●) |
| waiting | `\u{1d13e}` (𝄾) | `\u{25c6}` (◆) |

Files: `players.rs`, `metrics.rs`, `ui.rs` footer.

Remove jazz/Blue Note references from `README.md` and `CLAUDE.md`.

## 3. Yazi as tmux Popup

Replace `tmux send-keys` approach with `tmux display-popup`:

```bash
tmux display-popup -E -w 80% -h 80% -d "$project_dir" -t "${session_name}" "yazi"
```

Overlays yazi at 80% size, proper terminal environment, clean exit.
