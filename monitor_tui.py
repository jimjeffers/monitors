#!/usr/bin/env python3
"""Simple TUI to display and configure Hyprland monitor state."""

import curses
import json
import subprocess
import sys


def get_monitors():
    """Fetch monitor data from hyprctl."""
    try:
        result = subprocess.run(
            ["hyprctl", "monitors", "-j"],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        print(f"Error running hyprctl: {e}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON: {e}", file=sys.stderr)
        sys.exit(1)


def build_monitor_config(name, width, height, refresh, x, y, scale):
    """Build a monitor config string."""
    # Format scale to remove trailing zeros (1.0 -> 1, 1.333 -> 1.333)
    scale_str = f"{scale:.3f}".rstrip('0').rstrip('.')
    return f"{name},{width}x{height}@{refresh:.0f},{x}x{y},{scale_str}"


def apply_monitor_config(name, width, height, refresh, x, y, scale):
    """Apply monitor configuration using hyprctl."""
    config = build_monitor_config(name, width, height, refresh, x, y, scale)
    subprocess.run(
        ["hyprctl", "keyword", "monitor", config],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def get_swap_preview(monitors):
    """Get a preview of what swap will do. Returns (left, right, new_left_x, new_right_x) or None."""
    if len(monitors) < 2:
        return None

    sorted_mons = sorted(monitors, key=lambda m: m["x"])
    left = sorted_mons[0]
    right = sorted_mons[1]

    right_effective_w = int(right["width"] / right["scale"])

    # After swap: right goes to 0, left goes to right_effective_w
    return (left, right, right_effective_w, 0)


def swap_monitors(monitors):
    """Swap the positions of monitors."""
    preview = get_swap_preview(monitors)
    if not preview:
        return

    left, right, new_left_x, new_right_x = preview

    # Calculate effective widths
    left_effective_w = int(left["width"] / left["scale"])
    right_effective_w = int(right["width"] / right["scale"])

    # Step 1: Move left monitor far right (to avoid overlap)
    temp_x = left_effective_w + right_effective_w + 1000
    apply_monitor_config(
        left["name"], left["width"], left["height"],
        left["refreshRate"], temp_x, 0, left["scale"]
    )

    # Step 2: Move right monitor to position 0
    apply_monitor_config(
        right["name"], right["width"], right["height"],
        right["refreshRate"], 0, 0, right["scale"]
    )

    # Step 3: Move left monitor to its final position (after right)
    apply_monitor_config(
        left["name"], left["width"], left["height"],
        left["refreshRate"], right_effective_w, 0, left["scale"]
    )


VALID_SCALES = [1.0, 1.2, 1.25, 1.333, 1.5, 1.875, 2.0, 2.4, 2.5]
DEFAULT_SCALE = 1.5
ENTER_KEYS = [10, 13, curses.KEY_ENTER]  # Enter key codes


def reset_monitors(monitors):
    """Reset all monitors to default scale and arrange left to right."""
    if not monitors:
        return

    # Sort by current x position to maintain relative order
    sorted_mons = sorted(monitors, key=lambda m: m["x"])

    # Build all configs with default scale, arranged left to right
    configs = []
    x_pos = 0
    for mon in sorted_mons:
        config = build_monitor_config(
            mon["name"], mon["width"], mon["height"],
            mon["refreshRate"], x_pos, 0, DEFAULT_SCALE
        )
        configs.append(f"keyword monitor {config}")
        # Next monitor starts after this one's effective width
        x_pos += int(mon["width"] / DEFAULT_SCALE)

    # Apply all atomically
    batch_cmd = " ; ".join(configs)
    subprocess.run(
        ["hyprctl", "--batch", batch_cmd],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def get_next_scale(current, direction):
    """Get the next valid scale value in the given direction."""
    if direction > 0:
        for scale in VALID_SCALES:
            if scale > current + 0.001:
                return scale
        return VALID_SCALES[-1]
    else:
        for scale in reversed(VALID_SCALES):
            if scale < current - 0.001:
                return scale
        return VALID_SCALES[0]


def get_scale_preview(monitors, target_monitor, direction, locked=False):
    """Get a preview of scale change. Returns list of (name, old_pos, new_pos, old_scale, new_scale)."""
    new_scale = get_next_scale(target_monitor["scale"], direction)

    # Sort monitors by x position
    sorted_mons = sorted(monitors, key=lambda m: m["x"])

    # Calculate new positions
    preview = []
    x_pos = 0
    for mon in sorted_mons:
        if locked or mon["name"] == target_monitor["name"]:
            scale = new_scale
            old_scale = mon["scale"]
        else:
            scale = mon["scale"]
            old_scale = mon["scale"]

        preview.append({
            "name": mon["name"],
            "old_x": mon["x"],
            "old_y": mon["y"],
            "new_x": x_pos,
            "new_y": 0,
            "old_scale": old_scale,
            "new_scale": scale,
            "width": mon["width"],
            "height": mon["height"],
            "refresh": mon["refreshRate"],
        })
        x_pos += int(mon["width"] / scale)

    return preview


def apply_scale_change(preview):
    """Apply a scale change from preview data."""
    configs = []
    for mon in preview:
        config = build_monitor_config(
            mon["name"], mon["width"], mon["height"],
            mon["refresh"], mon["new_x"], mon["new_y"], mon["new_scale"]
        )
        configs.append(f"keyword monitor {config}")

    batch_cmd = " ; ".join(configs)
    subprocess.run(
        ["hyprctl", "--batch", batch_cmd],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def draw_confirmation(stdscr, message_lines):
    """Draw a confirmation dialog."""
    term_height, term_width = stdscr.getmaxyx()

    # Calculate box dimensions
    box_width = max(len(line) for line in message_lines) + 4
    box_height = len(message_lines) + 4
    start_y = (term_height - box_height) // 2
    start_x = (term_width - box_width) // 2

    # Draw box
    curses.init_pair(20, curses.COLOR_WHITE, curses.COLOR_BLUE)
    box_attr = curses.color_pair(20) | curses.A_BOLD

    for row in range(box_height):
        y = start_y + row
        if row == 0 or row == box_height - 1:
            line = "+" + "-" * (box_width - 2) + "+"
        else:
            line = "|" + " " * (box_width - 2) + "|"
        try:
            stdscr.addstr(y, start_x, line, box_attr)
        except curses.error:
            pass

    # Draw message lines
    for i, msg in enumerate(message_lines):
        try:
            stdscr.addstr(start_y + 2 + i, start_x + 2, msg, box_attr)
        except curses.error:
            pass

    stdscr.noutrefresh()
    curses.doupdate()


def draw_monitor_layout(stdscr, monitors, selected_idx, scale_locked=False):
    """Draw a visual representation of monitor layout."""
    curses.curs_set(0)
    stdscr.clear()

    # Find bounds
    min_x = min(m["x"] for m in monitors)
    min_y = min(m["y"] for m in monitors)
    max_x = max(m["x"] + m["width"] / m["scale"] for m in monitors)
    max_y = max(m["y"] + m["height"] / m["scale"] for m in monitors)

    total_width = max_x - min_x
    total_height = max_y - min_y

    # Get terminal size
    term_height, term_width = stdscr.getmaxyx()

    # Reserve space for header and info
    header_lines = 3
    info_lines = len(monitors) * 4 + 4
    available_height = term_height - header_lines - info_lines - 2
    available_width = term_width - 4

    # Calculate scale to fit
    scale_x = available_width / total_width if total_width > 0 else 1
    scale_y = (available_height * 2) / total_height if total_height > 0 else 1
    draw_scale = min(scale_x, scale_y, 0.05)

    # Header
    title = "Hyprland Monitor Layout"
    stdscr.attron(curses.A_BOLD)
    stdscr.addstr(0, (term_width - len(title)) // 2, title)
    stdscr.attroff(curses.A_BOLD)
    stdscr.addstr(1, 0, "=" * (term_width - 1))

    # Draw monitors
    colors = [curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW, curses.COLOR_MAGENTA]
    curses.start_color()
    for i, color in enumerate(colors):
        curses.init_pair(i + 1, color, curses.COLOR_BLACK)
    # Selection highlight pair
    curses.init_pair(10, curses.COLOR_BLACK, curses.COLOR_WHITE)

    start_y = header_lines

    # Sort monitors by x position for consistent display indexing
    display_monitors = sorted(enumerate(monitors), key=lambda x: x[1]["x"])

    for display_idx, (orig_idx, monitor) in enumerate(display_monitors):
        # Calculate scaled dimensions
        scaled_x = int((monitor["x"] - min_x) * draw_scale) + 2
        scaled_y = int((monitor["y"] - min_y) * draw_scale / 2) + start_y
        scaled_w = max(int((monitor["width"] / monitor["scale"]) * draw_scale), 12)
        scaled_h = max(int((monitor["height"] / monitor["scale"]) * draw_scale / 2), 5)

        color_pair = curses.color_pair((orig_idx % len(colors)) + 1)
        is_selected = orig_idx == selected_idx

        # Draw box
        for row in range(scaled_h):
            y_pos = scaled_y + row
            if y_pos >= term_height - info_lines - 1:
                break

            if row == 0 or row == scaled_h - 1:
                # Top/bottom border
                if is_selected:
                    line = "#" + "=" * (scaled_w - 2) + "#"
                else:
                    line = "+" + "-" * (scaled_w - 2) + "+"
            else:
                # Side borders with label in middle
                border = "#" if is_selected else "|"
                if row == scaled_h // 2 - 1:
                    label = monitor["name"]
                    padding = scaled_w - 2 - len(label)
                    left_pad = padding // 2
                    right_pad = padding - left_pad
                    line = border + " " * left_pad + label + " " * right_pad + border
                elif row == scaled_h // 2:
                    pos_label = f"({monitor['x']}, {monitor['y']})"
                    padding = scaled_w - 2 - len(pos_label)
                    left_pad = padding // 2
                    right_pad = padding - left_pad
                    line = border + " " * left_pad + pos_label + " " * right_pad + border
                elif row == scaled_h // 2 + 1:
                    scale_label = f"{monitor['scale']}x"
                    padding = scaled_w - 2 - len(scale_label)
                    left_pad = padding // 2
                    right_pad = padding - left_pad
                    line = border + " " * left_pad + scale_label + " " * right_pad + border
                else:
                    line = border + " " * (scaled_w - 2) + border

            attr = color_pair | curses.A_BOLD if is_selected else color_pair
            try:
                stdscr.addstr(y_pos, scaled_x, line[:term_width - scaled_x - 1], attr)
            except curses.error:
                pass

    # Monitor info section
    info_start = term_height - info_lines
    stdscr.addstr(info_start, 0, "-" * (term_width - 1))
    stdscr.addstr(info_start + 1, 0, "Monitor Details:", curses.A_BOLD)

    for display_idx, (orig_idx, monitor) in enumerate(display_monitors):
        color_pair = curses.color_pair((orig_idx % len(colors)) + 1)
        base_y = info_start + 2 + display_idx * 4
        is_selected = orig_idx == selected_idx

        selected_marker = " >> " if is_selected else "    "
        focused = " [FOCUSED]" if monitor.get("focused") else ""
        effective_w = int(monitor["width"] / monitor["scale"])
        effective_h = int(monitor["height"] / monitor["scale"])

        attr = color_pair | curses.A_BOLD if is_selected else color_pair

        try:
            stdscr.addstr(base_y, 0, selected_marker)
            stdscr.addstr(base_y, 4, f"[{display_idx + 1}] {monitor['name']}", attr)
            stdscr.addstr(base_y, 4 + len(f"[{display_idx + 1}] {monitor['name']}"), f" - {monitor['model']}{focused}")
            stdscr.addstr(base_y + 1, 6, f"Position: ({monitor['x']}, {monitor['y']})")
            stdscr.addstr(base_y + 2, 6, f"Scale: {monitor['scale']:.2f}x  |  "
                         f"Native: {monitor['width']}x{monitor['height']}  |  "
                         f"Effective: {effective_w}x{effective_h}")
        except curses.error:
            pass

    # Controls footer
    try:
        lock_status = "LOCKED" if scale_locked else "unlocked"
        controls1 = f"[1-9] Select  |  [+/-] Scale  |  [l] Lock ({lock_status})  |  [s] Swap"
        controls2 = "[d] Reset defaults  |  [r] Refresh  |  [q] Quit"
        stdscr.addstr(term_height - 3, 0, "-" * (term_width - 1))
        stdscr.addstr(term_height - 2, (term_width - len(controls1)) // 2, controls1, curses.A_DIM)
        stdscr.addstr(term_height - 1, (term_width - len(controls2)) // 2, controls2, curses.A_DIM)
    except curses.error:
        pass

    stdscr.noutrefresh()
    curses.doupdate()


def is_confirm_key(key):
    """Check if key is a confirmation key (y, Y, or Enter)."""
    return key == ord("y") or key == ord("Y") or key in ENTER_KEYS


def is_cancel_key(key):
    """Check if key is a cancel key (n, N, or ESC)."""
    return key == ord("n") or key == ord("N") or key == 27


def main(stdscr):
    """Main TUI loop."""
    selected_idx = 0
    scale_locked = False
    needs_redraw = True

    while True:
        if needs_redraw:
            monitors = get_monitors()

            # Keep selection in bounds
            if selected_idx >= len(monitors):
                selected_idx = 0

            draw_monitor_layout(stdscr, monitors, selected_idx, scale_locked)
            needs_redraw = False

        key = stdscr.getch()
        if key == ord("q") or key == ord("Q"):
            break
        elif key == ord("r") or key == ord("R"):
            needs_redraw = True
        elif key == ord("l") or key == ord("L"):
            scale_locked = not scale_locked
            needs_redraw = True
        elif key == ord("s") or key == ord("S"):
            preview = get_swap_preview(monitors)
            if preview:
                left, right, new_left_x, new_right_x = preview
                message = [
                    "Swap Monitor Positions",
                    "",
                    f"  {right['name']}: ({right['x']}, {right['y']}) -> ({new_right_x}, 0)",
                    f"  {left['name']}: ({left['x']}, {left['y']}) -> ({new_left_x}, 0)",
                    "",
                    "Press [Enter/y] to confirm, [n/Esc] to cancel",
                ]
                draw_confirmation(stdscr, message)

                while True:
                    confirm_key = stdscr.getch()
                    if is_confirm_key(confirm_key):
                        swap_monitors(monitors)
                        break
                    elif is_cancel_key(confirm_key):
                        break
            needs_redraw = True
        elif key == ord("d") or key == ord("D"):
            reset_monitors(monitors)
            needs_redraw = True
        elif key == ord("+") or key == ord("="):
            if monitors:
                preview = get_scale_preview(monitors, monitors[selected_idx], 1, scale_locked)
                message = ["Scale Change Preview", ""]
                for mon in preview:
                    if mon["old_scale"] != mon["new_scale"]:
                        message.append(f"  {mon['name']}: scale {mon['old_scale']}x -> {mon['new_scale']}x")
                    if mon["old_x"] != mon["new_x"]:
                        message.append(f"  {mon['name']}: pos ({mon['old_x']}, {mon['old_y']}) -> ({mon['new_x']}, {mon['new_y']})")
                message.append("")
                message.append("Press [Enter/y] to confirm, [n/Esc] to cancel")
                draw_confirmation(stdscr, message)

                while True:
                    confirm_key = stdscr.getch()
                    if is_confirm_key(confirm_key):
                        apply_scale_change(preview)
                        break
                    elif is_cancel_key(confirm_key):
                        break
                needs_redraw = True
        elif key == ord("-") or key == ord("_"):
            if monitors:
                preview = get_scale_preview(monitors, monitors[selected_idx], -1, scale_locked)
                message = ["Scale Change Preview", ""]
                for mon in preview:
                    if mon["old_scale"] != mon["new_scale"]:
                        message.append(f"  {mon['name']}: scale {mon['old_scale']}x -> {mon['new_scale']}x")
                    if mon["old_x"] != mon["new_x"]:
                        message.append(f"  {mon['name']}: pos ({mon['old_x']}, {mon['old_y']}) -> ({mon['new_x']}, {mon['new_y']})")
                message.append("")
                message.append("Press [Enter/y] to confirm, [n/Esc] to cancel")
                draw_confirmation(stdscr, message)

                while True:
                    confirm_key = stdscr.getch()
                    if is_confirm_key(confirm_key):
                        apply_scale_change(preview)
                        break
                    elif is_cancel_key(confirm_key):
                        break
                needs_redraw = True
        elif key == 9:  # Tab
            selected_idx = (selected_idx + 1) % len(monitors) if monitors else 0
            needs_redraw = True
        elif key == curses.KEY_LEFT or key == curses.KEY_RIGHT:
            selected_idx = (selected_idx + 1) % len(monitors) if monitors else 0
            needs_redraw = True
        elif ord("1") <= key <= ord("9"):
            # Number keys select monitor by display position (sorted by x)
            display_idx = key - ord("1")
            sorted_mons = sorted(enumerate(monitors), key=lambda x: x[1]["x"])
            if display_idx < len(sorted_mons):
                selected_idx = sorted_mons[display_idx][0]
                needs_redraw = True
        elif key == curses.KEY_RESIZE:
            needs_redraw = True


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
