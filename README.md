# 🎄 xmas-lights

Twinkling Christmas lights around the edge of your screen, plus falling snow, for Omarchy / Hyprland. It's a click-through overlay, so it never gets in the way of your mouse or keyboard.

## Usage

Run these commands in a terminal.

1. Download `xmas-lights.py` and `xmas-toggle` into the same folder.
2. Install the dependencies:
   ```
   sudo pacman -S --needed gtk4-layer-shell python-gobject python-cairo

3. From that folder, run:
   ```
   chmod +x xmas-toggle
   ./xmas-toggle


Run `./xmas-toggle` again to turn it off.

## Options


./xmas-toggle --no-snow     # lights only

./xmas-toggle --no-lights   # snow only
