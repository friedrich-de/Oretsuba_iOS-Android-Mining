#!/usr/bin/env python3
"""Plays eight routes of the story from the title to their end and checks each.

    python3 tools/test_routes.py SET_UP [--routes 1,4] [--autosave 5] [--out DIR] [--jobs N]

The routes reach all five credits (SR_00 to SR_04) and the three ends without
credits. build/host/playthrough (build/host-linux/playthrough on Linux) plays
them with clicks alone. Routes 1 to 5 are one player's: they share a save
folder, since the good ends of S01, S02 and S03 open the choice that leads to
the true end. Routes 6 to 8 start with an empty folder each. A route passes
when it comes back to the title through the expected scripts, with the expected
choices open and the expected marks set, and the engine had nothing to warn of.

--routes plays only these; without route 1 the shared save folder of the last
run is used again. --autosave keeps the reader's place every so many lines, as
the app's switch does. SET_UP is only read, and a mining.txt in it is left out.
Reports, logs and the pictures of the choices go to --out. The choices and marks
of each route come from galhack/Oretsuba_iOS.
"""
import argparse
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOSTS = [ROOT / "build/host/playthrough", ROOT / "build/host-linux/playthrough"]

ROUTES = [
    {
        "id": "1-s02",
        "title": "S02, Hiyoko's good end",
        "args": ["--policy", "first"],
        "visited": ["S00_00", "S01_01A", "S02_01A", "S03_01A", "S03C_01A", "S04_01A",
                    "S04_06J1", "S04_06K", "S02_10A", "SR_02", "S02_17A", "GAMERESET"],
        "globals": {"G1": 0, "G2": 1, "G3": 0, "G4": 0},
        "ui": {"S03_03B": (1, [False, True]), "S04_05I": (0, [True, False])},
    },
    {
        "id": "2-s03",
        "title": "S03, Naru's good end",
        "args": ["--choices", "0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0"],
        "visited": ["S00_00", "S03_03B", "S03_03I", "S03_05C", "S04_06J1", "S03_16A",
                    "SR_03", "S03_23A", "GAMERESET"],
        "not_visited": ["SR_04", "S04_07A"],
        "globals": {"G1": 0, "G2": 1, "G3": 1, "G4": 0},
        "ui": {"S03_03B": (0, [True, True]), "S04_05I": (0, [True, False])},
    },
    {
        "id": "3-s01-asuka",
        "title": "S01, Asuka's good end",
        "args": ["--choices", "1,1,0,1,1,0,0,1,0,1,1,0,0,0,0,0,0,0,0,0,0"],
        "visited": ["S01_05A", "S01_08C0", "S01_13B", "S01_14I", "S01_15B", "SR_00",
                    "S01_16A", "S01_19A", "S03_24", "GAMERESET"],
        "globals": {"G1": 1, "G2": 1, "G3": 1, "G4": 0, "G791": 4, "G792": 1,
                    "G795": 1, "G798": 0, "G800": 1},
        "ui": {"S03_03B": (1, [False, True]), "S04_05I": (0, [True, False])},
    },
    {
        "id": "4-s04-true",
        "title": "S04, the true end",
        "args": ["--choices", "0,0,0,0,0,0,0,0,0,0,0,0,0,0,1"],
        "visited": ["S04_05I", "S04_06J2", "S04_07A", "S04_27A", "SR_04", "S04_28A",
                    "S04_28B", "S04_29A", "GAMERESET"],
        "not_visited": ["S04_06L"],
        "globals": {"G1": 1, "G2": 1, "G3": 1, "G4": 1, "G707": 1, "G708": 1, "G801": 1},
        "ui": {"S03_03B": (1, [False, True]), "S04_05I": (1, [True, True])},
    },
    {
        "id": "5-s01-kyou",
        "title": "S01, Miyako's good end",
        # In the order they come: five in S01, seven in S02, one in S03, two in
        # S04, then those of S01 after S04_06K has gone on to S01_05A.
        "args": ["--choices", "1,1,0,1,1,0,0,0,0,0,0,0,0,0,0,2,2,0,2,0,0"],
        "visited": ["S01_05A", "S01_08C0", "S01_10G1", "S01_14G", "S01_14G1", "S01_14H",
                    "S01_17A", "SR_01", "S01_18A", "S01_19A", "GAMERESET"],
        "globals": {"G1": 1, "G2": 1, "G3": 1, "G4": 1, "G791": 2, "G792": 2,
                    "G798": 1, "G799": 2, "G800": 1},
        "ui": {"S03_03B": (1, [False, True]), "S04_05I": (0, [True, True])},
    },
    {
        "id": "6-s04-bad",
        "title": "S04, the bad end",
        "profile": "extra-bad-s04",
        "args": ["--choices", "0,0,0,0,0,0,0,0,0,0,1,0,1,1,0,0,0"],
        "visited": ["S02_06F", "S03_03B", "S03_03I", "S03_05C", "S04_05I", "S04_06J1",
                    "S04_06L", "GAMERESET", "TITLE"],
        "not_visited": ["S04_06K", "S01_05A", "S04_07A", "SR_00", "SR_01", "SR_02", "SR_03", "SR_04"],
        "globals": {"G1": 0, "G2": 0, "G3": 0, "G4": 0, "G681": 0, "G707": 1, "G708": 0,
                    "G709": 0, "G710": 1, "G791": 1, "G793": 2, "G794": 1, "G795": 0, "G796": 0,
                    "G797": 1,
                    "G801": 1, "G802": 1},
        "ui": {"S02_06F": (1, [True, True]), "S03_03B": (1, [True, True]),
               "S04_05I": (0, [True, False])},
    },
    {
        "id": "7-s01-bad-kyo",
        "title": "S01, the early end S01_14G2",
        "profile": "extra-bad-s01-kyo",
        "args": ["--choices", "1,1,0,1,1,0,0,0,0,0,0,0,0,0,0,2,2,0,2,1,1"],
        "visited": ["S01_05A", "S01_08C0", "S01_14G", "S01_14G2"],
        "not_visited": ["S01_14G1", "S01_14H", "S01_17A", "SR_01", "S01_18A", "S01_19A", "SR_00"],
        "globals": {"G1": 0, "G2": 0, "G3": 0, "G4": 0, "G470": 1, "G474": 0, "G787": 0,
                    "G681": 0, "G707": 1, "G708": 0, "G709": 1, "G710": 0, "G791": 2,
                    "G792": 2, "G795": 1, "G798": 1, "G799": 0, "G800": 1, "G801": 1},
        "ui": {"S03_03B": (1, [False, True]), "S04_05I": (0, [True, False]),
               "S01_12B": (1, [True, True]), "S01_13B": (1, [True, True])},
    },
    {
        "id": "8-s01-bad-asuka",
        "title": "S01, the early end S01_14J2",
        "profile": "extra-bad-s01-asuka",
        "args": ["--choices", "1,1,0,1,1,0,0,1,0,1,1,0,0,0,0,0,0,0,2"],
        "visited": ["S01_05A", "S01_08C0", "S01_14G", "S01_14I", "S01_14J2"],
        "not_visited": ["S01_14J1", "S01_14K", "S01_15B", "SR_00", "S01_16A", "S01_19A"],
        "globals": {"G1": 0, "G2": 0, "G3": 0, "G4": 0, "G474": 1, "G787": 2, "G470": 0,
                    "G681": 0, "G707": 1, "G708": 0, "G709": 1, "G710": 0, "G791": 3,
                    "G792": 1, "G795": 1, "G798": 0, "G799": 0, "G800": 1, "G801": 1},
        "ui": {"S03_03B": (1, [False, True]), "S04_05I": (0, [True, False]),
               "S01_09C0": (2, [True, True, True])},
    },
]


def warnings_in(log, has_voices):
    """The engine's warnings; without VOICE.LPK every spoken line misses its file."""
    found = [line for line in log.splitlines() if line.startswith("[warn]")]
    if not has_voices:
        found = [line for line in found if "missing VOICE\\" not in line]
    return found


def faults(route, report, log, code, has_voices):
    """What is wrong with one run, as a list of sentences."""
    wrong = []
    if code != 0:
        wrong.append(f"exit code {code}")
    if report.get("reason") != "returned_to_title":
        wrong.append(f"ended with {report.get('reason')} {report.get('detail') or ''} at {report.get('final_where')}")
    if "unimplemented native" in log:
        wrong.append("a native without a handler was called")
    warnings = warnings_in(log, has_voices)
    wrong += sorted(set(warnings))[:20]
    visited = set(report.get("visited_scripts", []))
    wrong += [f"{name} was not reached" for name in route["visited"] if name not in visited]
    wrong += [f"{name} was reached" for name in route.get("not_visited", []) if name in visited]
    marks = report.get("final_globals", {})
    wrong += [f"{name} is {marks.get(name)}, not {value}" for name, value in route["globals"].items()
              if marks.get(name) != value]
    for script, (selected, enabled) in route["ui"].items():
        choices = [c for c in report.get("choices", []) if c["script"] == script]
        if not choices:
            wrong.append(f"no choice came up in {script}")
            continue
        if choices[-1]["selected"] != selected:
            wrong.append(f"{script}: option {choices[-1]['selected']} was taken, not {selected}")
        is_open = [option["enabled"] for option in choices[-1]["options"]]
        if is_open != enabled:
            wrong.append(f"{script}: open options {is_open}, not {enabled}")
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("data", type=Path, metavar="SET_UP")
    parser.add_argument("--routes", default="", help="numbers, such as 1,4 (all eight if not given)")
    parser.add_argument("--autosave", type=int, default=0, metavar="LINES")
    parser.add_argument("--click-interval", type=int, default=3, metavar="FRAMES")
    parser.add_argument("--jobs", type=int, default=4, help="save folders played at the same time")
    parser.add_argument("--out", type=Path, default=ROOT / "build/routes")
    args = parser.parse_args()
    host = next((h for h in HOSTS if h.is_file()), None)
    if not host:
        sys.exit("build the player first: make -C engine tests (on Linux with -f Makefile.linux)")
    wanted = {int(n) for n in args.routes.split(",") if n} or set(range(1, len(ROUTES) + 1))

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    game = out / "game"  # links to the game's files, without the mining settings beside them
    shutil.rmtree(game, ignore_errors=True)
    game.mkdir()
    for file in args.data.resolve().iterdir():
        if file.name.lower() != "mining.txt":
            (game / file.name).symlink_to(file)
    has_voices = any(file.name.upper() == "VOICE.LPK" for file in game.iterdir())
    if not has_voices:
        print("There is no VOICE.LPK: the lines are silent and their missing voices are not counted.", flush=True)

    results = {}
    say = threading.Lock()

    def play(number, route, saves):
        report_path = out / f"{route['id']}.json"
        report_path.unlink(missing_ok=True)
        command = [str(host), str(game), "--click-interval", str(args.click_interval), "--max-frames", "1000000",
                   "--autosave", str(args.autosave), "--save", str(saves), "--report", str(report_path),
                   "--shots", str(out / f"{route['id']}-pictures")] + route["args"]
        started = time.monotonic()
        run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        (out / f"{route['id']}.log").write_text(run.stdout)
        report = json.loads(report_path.read_text()) if report_path.is_file() else {}
        wrong = faults(route, report, run.stdout, run.returncode, has_voices)
        if args.autosave and not (saves / "DATA1200.SAV").is_file():
            wrong.append("no place was kept")
        results[number] = not wrong
        with say:
            print(f"{'ok  ' if not wrong else 'FAIL'} {number} {route['title']}: {report.get('frames')} frames, "
                  f"{report.get('messages')} lines, {report.get('choices_made')} choices, "
                  f"up to {report.get('peak_rss_bytes', 0) / 2**20:.0f} MiB, {time.monotonic() - started:.0f} s", flush=True)
            for fault in wrong:
                print(f"       {fault}", flush=True)

    folders = {}
    for number, route in enumerate(ROUTES, 1):
        if number in wanted:
            folders.setdefault(route.get("profile", "shared"), []).append((number, route))
    slots = threading.Semaphore(max(1, args.jobs))

    def play_folder(name, routes):
        with slots:
            saves = out / f"saves-{name}"
            if name != "shared" or routes[0][0] == 1:
                shutil.rmtree(saves, ignore_errors=True)
            saves.mkdir(exist_ok=True)
            for number, route in routes:
                play(number, route, saves)

    threads = [threading.Thread(target=play_folder, args=item) for item in folders.items()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    good = sum(results.values())
    print(f"{good} of {len(wanted)} routes passed; reports in {out}")
    return 0 if good == len(wanted) else 1


if __name__ == "__main__":
    sys.exit(main())
