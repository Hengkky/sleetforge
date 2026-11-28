# Sleetforge

**Compile one image into an entire desktop color system.**

Sleetforge is a dependency-light theme compiler for Linux rice setups. Give it
a wallpaper and it extracts a usable palette, checks contrast, renders a visual
preview, and generates matching themes for:

- DMS
- Kitty
- OpenCode
- btop
- Starship
- Hyprland
- Fastfetch

It is designed for reproducible themes rather than hand-editing the same colors
across many configuration formats.

## Status

Local MVP under active development. The source is published at
`https://github.com/Hengkky/sleetforge`; releases and desktop installation are
still intentionally out of scope for this MVP.

Generation does **not** install anything, reload applications, change your
wallpaper, or touch your active desktop configuration. GRUB generation and
desktop install/restore are not implemented in this MVP.

Requirements: Python 3.11 or newer and FFmpeg on `PATH`. Run the commands below
from this project directory; no pip installation is necessary.

## Studio: use it in your browser

For the easiest way to try Sleetforge:

```bash
cd ~/Projects/sleetforge
bash studio.sh
```

Keep that terminal open. The launcher starts Studio and opens the default
browser at `http://127.0.0.1:8765`. If the browser does not open, visit that
address yourself. Stop the server with **Ctrl+C** in the terminal.

1. Choose or drop a PNG, JPEG, or WebP wallpaper, up to 12 MiB. Alternatively,
   click **Coba Glacial Pass** to try the original, generated sample image.
2. Set a theme name. Optionally enable **Kunci warna utama** and choose a hue
   seed; this constrains the primary hue in all three variants.
3. Click **Find my palette** to generate **Follow Wallpaper**, **Icy Glass**,
   and **Warm Ember**. Icy/Ember use fixed teal/amber hue seeds by default,
   while Follow Wallpaper has no temperature preference or default seed.
4. Switch between variants and the Desktop, Terminal, and Code mockups.
   Click a palette color to copy its hex value.
5. Click **Export theme .zip**. Unzip the download to get the same validated,
   checksummed seven-app bundle as the CLI. No desktop settings are applied.

Changing the image, name, or seed disables export until you generate again,
so you do not accidentally export an outdated preview. Mockups illustrate
colors; they do not execute or reproduce the target applications exactly.

Studio runs on **127.0.0.1 only**, uses no CDN, external fonts, or telemetry,
and does not upload your wallpaper to an external service. It stores preview
jobs in a temporary local directory; jobs expire after one hour or when more
than six are retained, and a normal server shutdown removes the directory.
Uploaded source bytes are deleted after processing. A resized JPEG preview
remains in that temporary job until expiry; the exported ZIP includes neither
the wallpaper nor its preview JPEG. Studio is a personal local development
server, not a service intended for exposure to a LAN or the Internet.

To choose a different port, or start without opening the browser:

```bash
bash studio.sh --port 8766
PYTHONPATH=src python3 -m sleetforge studio --port 8765
```

## Try it

```bash
PYTHONPATH=src python3 -m sleetforge generate wallpaper.jpg \
  --name "Glacial Signal" \
  --output build/glacial-signal
```

Sleetforge prefers available cyan/blue/teal accents by default. Use
`--temperature source` to select accents without a temperature preference, or
`--temperature warm` to prefer warm source colors. Lightness and saturation are
still adapted for the UI; neither mode reproduces the input colors exactly.
If the preferred temperature is absent, available source colors are used.
Fully grayscale images use a neutral palette in source mode and a documented
teal/amber fallback in cool/warm mode.

```bash
PYTHONPATH=src python3 -m sleetforge generate wallpaper.jpg \
  --temperature source \
  --output build/source-palette
```

To preserve a brand direction on a nearly monochrome wallpaper, supply an
explicit primary hue seed:

```bash
PYTHONPATH=src python3 -m sleetforge generate wallpaper.jpg \
  --name "Glacial Signal" \
  --seed '#70c8cf' \
  --output build/glacial-signal
```

Inspect the dominant colors without generating files:

```bash
PYTHONPATH=src python3 -m sleetforge inspect wallpaper.jpg
```

Validate generated output:

```bash
PYTHONPATH=src python3 -m sleetforge validate build/glacial-signal
```

Open `build/glacial-signal/preview.svg` to see the generated palette without
installing it. The SVG is a 1600x900 UI mockup, not an application screenshot.

## Generated bundle

```text
glacial-signal/
  palette.json
  preview.svg
  manifest.json
  dms/glacial-signal.json
  kitty/glacial-signal.conf
  opencode/glacial-signal.json
  btop/glacial-signal.theme
  starship/starship.toml
  hypr/glacial-signal.lua
  fastfetch/config.json
```

The manifest records the source **filename**, the temperature preference, the
optional seed, and SHA-256 checksums. It never embeds the wallpaper itself or
its absolute path. Checksums detect accidental edits; they are not signatures
and do not prove that a bundle came from a trusted author.

Validation checks bundle structure, checksums, palette values, main text
contrast, JSON/TOML syntax, and SVG XML. It does not launch the target apps or
guarantee runtime compatibility with every version. Hyprland output uses the
Lua configuration API, and OpenCode output targets the V2 theme format.

## Regeneration and backups

Existing directories are left alone by default. To regenerate an existing,
valid Sleetforge bundle:

```bash
PYTHONPATH=src python3 -m sleetforge generate wallpaper.jpg \
  --name "Glacial Signal" --output build/glacial-signal --force
```

The old bundle is moved to a sibling `glacial-signal.before-*/bundle` directory
before the new bundle is published. Symlinks, corrupt bundles, and unrelated
folders are rejected even with `--force`. To keep manually edited themes,
generate into a new directory instead. This backup protects generated output,
not installed desktop settings.

## Development

Run tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Design goals

- Standard-library Python; FFmpeg is the only runtime dependency for images.
- Deterministic extraction: the same image produces the same palette.
- Readable output: foreground/background contrast is validated.
- Whole-image sampling, including edges rather than a center-only crop.
- Portable generated files with no personal absolute paths.
- Component renderers remain small and easy to extend.

## Planned

- Install and restore commands with manifests.
- GRUB renderer and preview templates.
- Template/plugin API for third-party applications.
- Additional palette strategies and light-theme generation controls.
- Persistent theme library and release packaging.

## License

MIT. Input images and generated themes remain subject to the rights attached to
their source media and templates.
