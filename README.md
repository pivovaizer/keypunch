# keypunch

Terminal typing speed game built with Python & Textual.

## Install

```bash
git clone https://github.com/pivovaizer/keypunch.git
cd keypunch
```

With [uv](https://docs.astral.sh/uv/):

```bash
uv sync
```

Or with pip:

```bash
pip install textual
```

## Run

```bash
python main.py
```

Or directly:

```bash
python app.py
```

## Flags

| Flag | Description | Default |
|------|-------------|---------|
| `-t`, `--time` | Game duration in seconds | `30` |
| `--theme` | Color theme | `dracula` |

Available themes: `dracula`, `catppuccin-mocha`, `nord`, `gruvbox`, `tokyo-night`, `monokai`.

### Examples

```bash
python app.py -t 60
python app.py --theme nord
python app.py -t 15 --theme gruvbox
```

## Controls

| Key | Action |
|-----|--------|
| `Space` | Next word |
| `Backspace` | Delete character / go back to previous word |
| `Ctrl+W` | Clear current word |
| `Tab` | Restart |
| `Esc` | Quit |
| `Ctrl+T` | Switch theme |
