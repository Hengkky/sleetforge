# Changelog

## 0.1.0 - Local MVP (unreleased)

- Loopback-only Studio web UI with wallpaper upload, three-way palette
  comparison, desktop/terminal/code mockups, hue lock, and ZIP export.
- Original sample landscape, local static assets, bounded temporary jobs,
  request limits, and same-origin/token checks for Studio generation.
- Simple `studio.sh` launcher and Studio HTTP integration tests.
- Deterministic FFmpeg sampling and weighted color clustering.
- Cool, warm, and source accent preferences plus explicit hue seed.
- Uniform/grayscale input support without treating zero-chroma hue as red.
- Seven application renderers: DMS, Kitty, OpenCode, btop, Starship, Hyprland,
  and Fastfetch.
- SVG preview at an explicit 1600x900 size.
- Palette contrast checks and checksummed bundle validation.
- Staged generation with backups for replacement of valid bundles.
- Regression tests and a prepared Python 3.11/3.12/3.14 CI matrix.

No release or desktop installation has been made. The project source is now
published at `https://github.com/Hengkky/sleetforge`.
