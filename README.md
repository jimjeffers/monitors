# Monitor TUI

A curses-based TUI for viewing and configuring Hyprland monitor settings.

![Screenshot](screenshot.png)

## Features

- Visual display of monitor layout with positions and scale factors
- Adjust scale with preset values (confirmation required)
- Swap monitor positions
- Reset all monitors to defaults
- Lock scale mode to adjust all monitors simultaneously

## Installation

```bash
# Clone the repository
git clone git@github.com:jimjeffers/monitors.git
cd monitors

# Make executable and symlink to PATH
chmod +x monitor_tui.py
ln -sf "$(pwd)/monitor_tui.py" ~/.local/bin/monitor
ln -sf "$(pwd)/monitor_tui.py" ~/.local/bin/mon

# Ensure ~/.local/bin is in your PATH (add to ~/.bashrc if needed)
export PATH="$HOME/.local/bin:$PATH"
```

## Usage

```bash
monitor
# or
mon
```

## Controls

| Key | Action |
|-----|--------|
| `1-9` | Select monitor by position (left to right) |
| `Tab` / `←` `→` | Cycle through monitors |
| `+` / `=` | Increase scale (selected monitor) |
| `-` / `_` | Decrease scale (selected monitor) |
| `l` | Toggle scale lock (adjust all monitors together) |
| `s` | Swap monitor positions |
| `d` | Reset all monitors to defaults |
| `r` | Refresh display |
| `q` | Quit |

## Scale Presets

Available scale values: 1.0, 1.2, 1.25, 1.333, 1.5, 1.875, 2.0, 2.4, 2.5

Default scale: 1.5

## Requirements

- Python 3
- Hyprland window manager
- `hyprctl` command available in PATH

## License

MIT
