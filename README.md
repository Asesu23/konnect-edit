# konnect-edit

Beat-synced vertical video generator for TikTok. Feed it a track and a folder of party photos and videos, get back a 1080x1920 teaser cut in the style of an underground rave poster: strobing red, neon magenta, black and white, grainy flash photography, giant repeating type, hard cuts locked to the beat and a heavy tape-style slowdown at the end.

Defaults are set up for the KONNECT concert teaser in Perm on 22.01, but every piece of text is configurable.

> **Photosensitivity warning:** the output contains rapid flashing and strobing. Use `--no-strobe` to tone it down.

## Features

- **Beat detection without heavy dependencies.** Spectral flux onset detection, tempo estimation by autocorrelation and a drift-free beat grid fit, all in plain NumPy.
- **Cuts strictly on the beat.** Cut density follows the energy of the music: one cut per beat in quiet parts, up to four per beat in fills before a downbeat.
- **Poster aesthetic.** Photos are turned into high-contrast flash shots with film grain and toned black and white, red or magenta. Text segments are justified rows of wide grotesque (Unbounded) mixed with a high contrast italic serif (Playfair Display) and ultra condensed type (Sofia Sans Extra Condensed), with inverted bars and accent rows.
- **Hard cuts only.** No crossfades. Colour inversion, solid colour flashes, strobe bursts, zoom blur hits, glitch bands, camera jitter and lens aberration carry the rhythm. The optional slowdown tears the picture into red and magenta channels.
- **Optional mega slowdown.** When enabled, the audio is resampled along a speed curve (like a tape machine winding down), and the beat grid is remapped through the same curve, so the cuts stretch with the music. The video ends on a title card.\n- **Unique variants.** Every render picks a random seed that changes the cut order, colour palette, text layouts, photo motion and poster entrance. Render several videos in one run, and existing files are never overwritten.\n- **Poster reveal.** Close-up shots of the poster cut on the beat, then the full poster flies in as a 3D card with motion blur, a light sweep, a soft shadow and a pulse on every beat.
- **Photos and clips.** Drop images or videos into a folder. Videos play as moving shots starting at random points, and run in slow motion during the slowdown. A poster (the Poster field, `--poster`, or a file named `poster` or `afisha` in the media folder) is shown in full on the end card. Separate several artists with commas to give each one its own line. With no media it falls back to generated flash frames so you can still preview the pacing.
- **Desktop window.** Start the binary without arguments to pick one or more tracks and the media folder, set the number of videos, edit the event text and watch the render progress. The last used settings are remembered.
- **Automatic updates.** Every commit publishes a release. The binary checks for it on start, verifies the SHA-256 checksum, replaces itself and continues with the new version.

## Quick start

### Download a binary

Download `konnect-edit-windows-x64.exe` from the [latest release](../../releases/latest). ffmpeg is bundled, nothing else to install.

On Windows just double-click the file: a window opens where you choose the track and the photos folder. Videos are saved to an `output` folder next to the program, or to any folder set in the Save to field. Dropping a track onto the `.exe` opens the window with that track already selected. The first launch takes a few seconds while the single-file binary unpacks itself.

The same file also works from a terminal. The examples below call it `konnect-edit`, use the full file name of your download instead.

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
python main.py track.mp3 --slow --no-strobe --seed 12
python main.py track.mp3 --count 5
```

| Option | Default | Meaning |
| --- | --- | --- |
| `-p, --photos` | `media` | Folder with photos and video clips |
| `-o, --output` | `output/<track>.mp4` | Output file |
| `--preview` | off | Render at 540x960 |
| `--seed` | random | Repeat a specific variant, the seed is printed during rendering |
| `--count` | 1 | Number of different videos to render |
| `--start` | auto | Clip start in seconds, snapped to the beat grid. Auto picks a few bars before the loudest entry of the track |
| `--length` | 24 | Seconds of the source track to use |
| `--pre-drop` | 4 | Build-up kept before the drop in auto mode |
| `--bpm`, `--beat-offset` | auto | Override the detected tempo or nudge the grid |
| `--max-div` | 4 | Maximum cuts per beat (1, 2 or 4) |
| `--no-strobe` | off | Disable strobe bursts and flash frames |
| `--slow` | off | End with a slowdown section |
| `--slow-at` | end minus `--slow-length` | Source second where the slowdown begins |
| `--slow-length` | 4 | Source seconds covered by the slowdown |
| `--slow-to` | 0.3 | Final playback speed |
| `--slow-ramp` | 2 | Seconds the speed takes to fall |
| `--headline`, `--artist`, `--city` | KONNECT, ШАЙНИ, FLOCKAA + 2 SECRET GUESTS, ПЕРМЬ | Main text |
| `--date`, `--venue` | 22.01, CONCERT HALL "СВОБОДА" | Shown in the patterns and on the title card |
| `--words` | LIVE | Extra words for the type patterns |
| `--card` | 4 | Seconds of the final title card, 0 disables it |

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
| `konnect_edit/render.py` | Photo treatment, grain, flashes, ffmpeg encoder |
| `konnect_edit/effects.py` | Zoom blur, chromatic aberration, channel split, glitch bands, bloom |
| `konnect_edit/poster.py` | Animated poster reveal |
| `konnect_edit/pipeline.py` | Ties the steps together |
| `konnect_edit/gui.py` | Desktop window (Tkinter) |
| `konnect_edit/console.py` | Double-click handling and default paths |
| `konnect_edit/update.py` | Automatic updates from GitHub Releases |

## CI/CD

`.github/workflows/release.yml` runs a single Windows job on every push to `main`, except changes to Markdown files only:

1. Runs the pytest suite.
2. Builds a one-file binary with PyInstaller and smoke tests it with `--version` and `selftest`, which renders a tiny synthetic clip through the whole pipeline.
3. Publishes a GitHub Release tagged `v1.0.<run number>` with the binary, `SHA256SUMS.txt` and generated release notes.

The version and repository are stamped into the binary at build time, so a release knows how to find its successor.

## Updates

Release binaries update themselves. Before rendering, the program asks GitHub for the latest release. If there is a newer one, it downloads it, checks it against `SHA256SUMS.txt`, swaps the file in place and restarts with the same arguments. If you are offline, the checksum does not match or the folder is read-only, the current version keeps working.

Set `KONNECT_EDIT_NO_UPDATE_CHECK=1` or pass `--no-update-check` to turn this off. To update manually:

```bash
konnect-edit update
```

Running from source never updates anything, use `git pull`.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
python main.py selftest
```

## Credits

Fonts are bundled under the SIL Open Font License: [Unbounded](https://fonts.google.com/specimen/Unbounded), [Playfair Display](https://fonts.google.com/specimen/Playfair+Display) and [Sofia Sans Extra Condensed](https://fonts.google.com/specimen/Sofia+Sans+Extra+Condensed). License texts are in `konnect_edit/assets/fonts`.
