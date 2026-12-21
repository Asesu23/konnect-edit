# konnect-edit

Beat-synced vertical video generator for TikTok. Feed it a track and a folder of party photos, get back a 1080x1920 teaser cut in the style of an underground rave poster: strobing red, neon magenta, black and white, grainy flash photography, giant repeating type, hard cuts locked to the beat and a heavy tape-style slowdown at the end.

Defaults are set up for the KONNECT concert teaser in Perm, but every piece of text is configurable.

> **Photosensitivity warning:** the output contains rapid flashing and strobing. Use `--no-strobe` to tone it down.

## Features

- **Beat detection without heavy dependencies.** Spectral flux onset detection, tempo estimation by autocorrelation and a drift-free beat grid fit, all in plain NumPy.
- **Cuts strictly on the beat.** Cut density follows the energy of the music: one cut per beat in quiet parts, up to four per beat in fills before a downbeat.
- **Poster aesthetic.** Photos are turned into high-contrast flash shots with film grain and toned black and white, red or magenta. Text segments are justified rows of wide grotesque (Unbounded) mixed with italic didone (Playfair Display), with inverted bars and accent rows.
- **Hard cuts only.** No crossfades. Colour inversion, solid colour flashes, strobe bursts and glitch bands carry the rhythm.
- **Mega slowdown.** The audio is resampled along a speed curve (like a tape machine winding down), and the beat grid is remapped through the same curve, so the cuts stretch with the music. The video ends on a title card.
- **Photos and clips.** Drop images or videos into a folder. Frames are sampled from videos automatically. With no media it falls back to generated flash frames so you can still preview the pacing.
- **Self-updating binary.** Every commit publishes a release, and the binary can replace itself with the latest one.

## Quick start

### Download a binary

Grab the file for your platform from the [latest release](../../releases/latest):

| Platform | File |
| --- | --- |
| Windows | `konnect-edit-windows-x64.exe` |
| Linux | `konnect-edit-linux-x64` |
| macOS (Apple Silicon) | `konnect-edit-macos-arm64` |

On Linux and macOS run `chmod +x` on the file first. ffmpeg is bundled, nothing else to install. The examples below call the program `konnect-edit`, use the full file name of your download instead.

```bash
konnect-edit track.mp3 --photos media --date "21.12" --venue "CLUB NAME"
```

### Run from source

Python 3.10 or newer.

```bash
pip install -r requirements.txt
python main.py track.mp3 --photos media --date "21.12" --venue "CLUB NAME"
```

The result is written to `output/<track name>.mp4`. Use `--preview` for a fast 540x960 render while you tune the settings.

## Usage

```bash
python main.py render --help
```

```bash
python main.py track.mp3 --start 10.4 --length 20
python main.py track.mp3 --slow-at 31.0 --slow-to 0.25 --slow-ramp 2.5
python main.py track.mp3 --headline KONNECT --artist "ШАЙНИ" --city "ПЕРМЬ" --words LIVE TICKETS
python main.py track.mp3 --bpm 138 --beat-offset 0.02
python main.py track.mp3 --no-slow --no-strobe --seed 12
```

| Option | Default | Meaning |
| --- | --- | --- |
| `-p, --photos` | `media` | Folder with photos and video clips |
| `-o, --output` | `output/<track>.mp4` | Output file |
| `--preview` | off | Render at 540x960 |
| `--seed` | 7 | Different seed, different cut order and colours |
| `--start` | auto | Clip start in seconds, snapped to the beat grid. Auto picks a few bars before the loudest entry of the track |
| `--length` | 24 | Seconds of the source track to use |
| `--pre-drop` | 4 | Build-up kept before the drop in auto mode |
| `--bpm`, `--beat-offset` | auto | Override the detected tempo or nudge the grid |
| `--max-div` | 4 | Maximum cuts per beat (1, 2 or 4) |
| `--no-strobe` | off | Disable strobe bursts and flash frames |
| `--no-slow` | off | Skip the slowdown |
| `--slow-at` | end minus `--slow-length` | Source second where the slowdown begins |
| `--slow-length` | 4 | Source seconds covered by the slowdown |
| `--slow-to` | 0.3 | Final playback speed |
| `--slow-ramp` | 2 | Seconds the speed takes to fall |
| `--headline`, `--artist`, `--city` | KONNECT, ШАЙНИ, ПЕРМЬ | Main text |
| `--date`, `--venue` | empty | Shown in the patterns and on the title card |
| `--words` | LIVE | Extra words for the type patterns |
| `--card` | 2.5 | Seconds of the final title card, 0 disables it |

## How it works

```
track ──> decode (ffmpeg) ──> onset envelope ──> tempo + beat grid
                                                      │
        window around the drop ──> speed curve ───────┤
                                                      ▼
   beats remapped to output time ──> timeline of cuts (photo / text / strobe / card)
                                                      │
          frame renderer (Pillow + NumPy) ──> ffmpeg (H.264 + AAC) ──> mp4
```

| Module | Role |
| --- | --- |
| `konnect_edit/audio.py` | Decoding, onset detection, tempo and beat grid, drop detection, slowdown time map |
| `konnect_edit/timeline.py` | Turns beats and energy into a deterministic list of cuts |
| `konnect_edit/typeset.py` | Justified type patterns and the title card |
| `konnect_edit/render.py` | Photo treatment, grain, flashes, glitch, ffmpeg encoder |
| `konnect_edit/pipeline.py` | Ties the steps together |
| `konnect_edit/update.py` | Self-update from GitHub Releases |

## CI/CD

`.github/workflows/release.yml` runs on every push to `main`:

1. **test**: the pytest suite.
2. **build**: PyInstaller one-file binaries for Linux, Windows and macOS. Each binary is smoke tested with `--version` and `selftest`, which renders a tiny synthetic clip through the whole pipeline.
3. **release**: publishes a GitHub Release tagged `v1.0.<run number>` with the three binaries, `SHA256SUMS.txt` and generated release notes. It is marked as the latest release.

The version and repository are stamped into the binary at build time, so a release knows how to find its successor:

```bash
konnect-edit update
```

Binaries also print a one-line hint when a newer release exists. Set `KONNECT_EDIT_NO_UPDATE_CHECK=1` or pass `--no-update-check` to silence it.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
python main.py selftest
```

## Credits

Fonts are bundled under the SIL Open Font License: [Unbounded](https://fonts.google.com/specimen/Unbounded) and [Playfair Display](https://fonts.google.com/specimen/Playfair+Display). License texts are in `konnect_edit/assets/fonts`.
