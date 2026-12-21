import argparse
import sys
import tempfile
import traceback
from pathlib import Path

from . import __version__, audio, console, update
from .pipeline import Options, batch, make_edit
from .style import Copy

COMMANDS = {"render", "update", "selftest"}
GLOBAL_FLAGS = {"-h", "--help", "--version"}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="konnect-edit",
        description="Beat-synced vertical rave teaser generator for TikTok.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    r = sub.add_parser("render", help="build a vertical video from a track and photos")
    r.add_argument("track", type=Path, help="audio file (mp3, wav, m4a, ...)")
    r.add_argument("-p", "--photos", type=Path, default=Path("media"), help="folder with photos and videos (default: media)")
    r.add_argument("--poster", type=Path, help="image shown in full on the end card")
    r.add_argument("-o", "--output", type=Path, default=None, help="output mp4 (default: output/<track>.mp4)")
    r.add_argument("--preview", action="store_true", help="render at 540x960 for quick checks")
    r.add_argument("--fps", type=int, default=30)
    r.add_argument("--seed", type=int, default=None, help="repeat a specific variant (default: random)")
    r.add_argument("--count", type=int, default=1, help="number of different videos to render")

    c = r.add_argument_group("clip")
    c.add_argument("--start", type=float, default=None, help="clip start in seconds (default: a few bars before the drop)")
    c.add_argument("--length", type=float, default=24.0, help="source seconds to use")
    c.add_argument("--pre-drop", type=float, default=4.0, help="seconds of build-up kept before the drop")
    c.add_argument("--bpm", type=float, default=None, help="force a tempo instead of detecting it")
    c.add_argument("--beat-offset", type=float, default=0.0, help="shift the beat grid in seconds")
    c.add_argument("--max-div", type=int, choices=(1, 2, 4), default=4, help="max cuts per beat")
    c.add_argument("--no-strobe", action="store_true", help="disable strobe bursts and flash frames")

    s = r.add_argument_group("slowdown")
    s.add_argument("--slow", action=argparse.BooleanOptionalAction, default=False, help="end with a slowdown section")
    s.add_argument("--slow-at", type=float, default=None, help="source second where the slowdown starts")
    s.add_argument("--slow-length", type=float, default=4.0, help="source seconds covered by the slowdown")
    s.add_argument("--slow-to", type=float, default=0.3, help="final playback speed (0.3 = 30%%)")
    s.add_argument("--slow-ramp", type=float, default=2.0, help="seconds the speed takes to fall")

    t = r.add_argument_group("text")
    t.add_argument("--headline", default="KONNECT")
    t.add_argument("--artist", default=Copy.artist)
    t.add_argument("--city", default="ПЕРМЬ")
    t.add_argument("--date", default=Copy.date)
    t.add_argument("--venue", default=Copy.venue)
    t.add_argument("--words", nargs="*", default=["LIVE"], help="extra words for the type patterns")
    t.add_argument("--card", type=float, default=4.0, help="seconds of the final title card (0 to disable)")
    r.add_argument("--no-update-check", action="store_true", help="do not update the binary before rendering")

    sub.add_parser("update", help="download the latest release and replace this binary")
    sub.add_parser("selftest", help="render a tiny synthetic clip to verify the install")
    return parser


def options_from(args):
    output = args.output or Path("output") / f"{args.track.stem}.mp4"
    return Options(
        track=args.track,
        output=output,
        photos=args.photos,
        poster=args.poster,
        width=540 if args.preview else 1080,
        fps=args.fps,
        start=args.start,
        length=args.length,
        pre_drop=args.pre_drop,
        bpm=args.bpm,
        beat_offset=args.beat_offset,
        slow=args.slow,
        slow_at=args.slow_at,
        slow_length=args.slow_length,
        slow_to=args.slow_to,
        slow_ramp=args.slow_ramp,
        card=args.card,
        max_div=args.max_div,
        strobe=not args.no_strobe,
        seed=args.seed or 0,
        copy=Copy(args.headline, args.artist, args.city, args.date, args.venue, tuple(args.words)),
    )


def selftest():
    with tempfile.TemporaryDirectory(prefix="konnect_self_") as work:
        work = Path(work)
        track = work / "click.wav"
        audio.write_wav(track, audio.click_track(138, 12.0), audio.SAMPLE_RATE)
        out = make_edit(
            Options(track=track, output=work / "out.mp4", width=270, fps=24, start=0.0, slow=True,
                    length=10.0, slow_length=3.0, card=1.0, log=lambda *_: None)
        )
        size = out.stat().st_size
    if size < 1000:
        print("selftest failed: output is empty")
        return 1
    print(f"selftest ok ({size} bytes)")
    return 0


def wants_update(argv):
    if argv and argv[0] in ("update", "selftest"):
        return False
    return not (GLOBAL_FLAGS | {"--no-update-check"}) & set(argv)


def wants_window(argv, owns_console):
    if not argv:
        return True
    return owns_console and len(argv) == 1 and Path(argv[0]).is_file()


def open_window(argv, owns_console):
    try:
        from . import gui

        return gui.run(argv, owns_console)
    except Exception:
        console.show()
        traceback.print_exc()
        build_parser().print_help()
        if owns_console:
            console.pause()
        return 1


def dispatch(argv):
    update.cleanup()
    if argv[0] not in COMMANDS | GLOBAL_FLAGS:
        argv = ["render", *argv]
    args = build_parser().parse_args(argv)
    if args.command == "update":
        return update.run_update()
    if args.command == "selftest":
        return selftest()
    if not args.track.is_file():
        print(f"track not found: {args.track}", file=sys.stderr)
        return 2
    try:
        for options in batch([options_from(args)], max(1, args.count), args.seed):
            make_edit(options)
    except (RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    owns_console = console.own_console()
    if wants_window(argv, owns_console):
        return open_window(argv, owns_console)
    if owns_console:
        console.show()
    if wants_update(argv) and update.auto():
        return update.relaunch(argv, owns_console)
    try:
        code = dispatch(argv)
    except KeyboardInterrupt:
        code = 130
    except SystemExit as stop:
        code = stop.code
    except Exception:
        if not owns_console:
            raise
        traceback.print_exc()
        code = 1
    if owns_console:
        console.pause()
    return code
