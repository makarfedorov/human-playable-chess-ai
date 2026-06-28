"""Parse Lichess PGN exports into a flat CSV dataset.

Expected PGN structure per game:
1. Consecutive tag lines such as ``[Event "..."]`` and ``[White "..."]``
2. A blank separator line
3. Move text in SAN, optionally with comments, NAGs, clock/eval annotations,
   and a trailing result token like ``1-0`` or ``1/2-1/2``

The script flattens one PGN game into one CSV row.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path
from typing import Iterable


TAG_PATTERN = re.compile(r'^\[(?P<key>[A-Za-z0-9_]+)\s+"(?P<value>.*)"\]$')
RESULT_TOKENS = {"1-0", "0-1", "1/2-1/2", "*"}
CSV_FIELDNAMES = [
    "source_file",
    "game_number",
    "event",
    "site",
    "date",
    "round",
    "white",
    "black",
    "result",
    "white_elo",
    "black_elo",
    "white_rating_diff",
    "black_rating_diff",
    "eco",
    "opening",
    "termination",
    "time_control",
    "utc_date",
    "utc_time",
    "variant",
    "moves",
    "ply_count",
    "extra_tags",
]


def split_games(text: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []

    for line in text.splitlines():
        if line.strip().startswith("[Event ") and current:
            blocks.append("\n".join(current).strip())
            current = []
        current.append(line)

    if current:
        blocks.append("\n".join(current).strip())

    return [block for block in blocks if block]


def parse_tag_section(lines: Iterable[str]) -> tuple[dict[str, str], int]:
    tags: dict[str, str] = {}
    consumed = 0

    for line in lines:
        if not line.strip():
            consumed += 1
            break

        match = TAG_PATTERN.match(line.strip())
        if not match:
            break

        tags[match.group("key")] = match.group("value")
        consumed += 1

    return tags, consumed


def clean_movetext(raw_movetext: str) -> str:
    movetext = re.sub(r"\{[^}]*\}", " ", raw_movetext)
    movetext = re.sub(r"\([^)]*\)", " ", movetext)
    movetext = re.sub(r"\$\d+", " ", movetext)
    movetext = re.sub(r"\s+", " ", movetext).strip()
    return movetext


def parse_game(game_text: str, source_file: str, game_number: int) -> dict[str, str | int]:
    lines = game_text.splitlines()
    tags, consumed = parse_tag_section(lines)
    movetext_raw = "\n".join(lines[consumed:]).strip()
    movetext = clean_movetext(movetext_raw)
    tokens = movetext.split()
    result = tags.get("Result", "")

    if tokens and tokens[-1] in RESULT_TOKENS:
        result = tokens[-1]
        tokens = tokens[:-1]

    ply_count = sum(
        1
        for token in tokens
        if not re.match(r"^\d+\.(\.\.)?$", token) and token not in RESULT_TOKENS
    )

    row: dict[str, str | int] = {
        "source_file": source_file,
        "game_number": game_number,
        "event": tags.get("Event", ""),
        "site": tags.get("Site", ""),
        "date": tags.get("Date", ""),
        "round": tags.get("Round", ""),
        "white": tags.get("White", ""),
        "black": tags.get("Black", ""),
        "result": result,
        "white_elo": tags.get("WhiteElo", ""),
        "black_elo": tags.get("BlackElo", ""),
        "white_rating_diff": tags.get("WhiteRatingDiff", ""),
        "black_rating_diff": tags.get("BlackRatingDiff", ""),
        "eco": tags.get("ECO", ""),
        "opening": tags.get("Opening", ""),
        "termination": tags.get("Termination", ""),
        "time_control": tags.get("TimeControl", ""),
        "utc_date": tags.get("UTCDate", ""),
        "utc_time": tags.get("UTCTime", ""),
        "variant": tags.get("Variant", ""),
        "moves": " ".join(tokens),
        "ply_count": ply_count,
    }

    extra_tags = {
        key: value
        for key, value in tags.items()
        if key
        not in {
            "Event",
            "Site",
            "Date",
            "Round",
            "White",
            "Black",
            "Result",
            "WhiteElo",
            "BlackElo",
            "WhiteRatingDiff",
            "BlackRatingDiff",
            "ECO",
            "Opening",
            "Termination",
            "TimeControl",
            "UTCDate",
            "UTCTime",
            "Variant",
        }
    }
    row["extra_tags"] = "; ".join(f"{key}={value}" for key, value in sorted(extra_tags.items()))
    return row


def discover_pgn_files(input_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in input_dir.glob("*.pgn")
        if path.is_file() and ":" not in path.name and path.stat().st_size > 0
    )


def parse_pgn_files(paths: list[Path]) -> list[dict[str, str | int]]:
    rows: list[dict[str, str | int]] = []

    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        games = split_games(text)
        for index, game_text in enumerate(games, start=1):
            rows.append(parse_game(game_text, path.name, index))

    return rows


def write_csv(rows: list[dict[str, str | int]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("data/raw"),
        help="Directory containing Lichess PGN exports.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/interim/lichess_games.csv"),
        help="Output CSV path.",
    )
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    pgn_files = discover_pgn_files(args.input_dir)
    rows = parse_pgn_files(pgn_files)
    write_csv(rows, args.output)
    print(f"Parsed {len(rows)} games from {len(pgn_files)} PGN files into {args.output}")


if __name__ == "__main__":
    main()
