"""Stream-sample games from a Lichess .pgn.zst archive.

The script performs reservoir sampling, so every game in the archive has the
same probability of landing in the final sample while only keeping the sampled
games in memory.
"""

from __future__ import annotations

import argparse
import random
import subprocess
import sys
from pathlib import Path
from typing import Iterator

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hpcai.parse_lichess_pgn import parse_game, write_csv


def iter_games_from_zst(archive_path: Path) -> Iterator[str]:
    process = subprocess.Popen(
        ["zstd", "-dc", str(archive_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    assert process.stdout is not None
    current: list[str] = []

    try:
        for line in process.stdout:
            if line.startswith("[Event ") and current:
                yield "".join(current).strip()
                current = []
            current.append(line)

        if current:
            yield "".join(current).strip()
    finally:
        if process.stdout is not None:
            process.stdout.close()
        return_code = process.wait()
        if return_code != 0:
            stderr = ""
            if process.stderr is not None:
                stderr = process.stderr.read().strip()
                process.stderr.close()
            raise RuntimeError(
                f"zstd failed while reading {archive_path} with exit code {return_code}: {stderr}"
            )
        if process.stderr is not None:
            process.stderr.close()


def reservoir_sample_games(
    archive_path: Path, sample_size: int, seed: int
) -> tuple[list[str], int]:
    rng = random.Random(seed)
    sample: list[str] = []
    total_games = 0

    for game_text in iter_games_from_zst(archive_path):
        if not game_text:
            continue

        total_games += 1
        if len(sample) < sample_size:
            sample.append(game_text)
            continue

        replacement_index = rng.randint(1, total_games)
        if replacement_index <= sample_size:
            sample[replacement_index - 1] = game_text

    return sample, total_games


def write_sample_pgn(sample_games: list[str], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for index, game_text in enumerate(sample_games):
            if index:
                handle.write("\n\n")
            handle.write(game_text.strip())
            handle.write("\n")


def sample_to_rows(sample_games: list[str], source_file: str) -> list[dict[str, str | int]]:
    return [
        parse_game(game_text, source_file=source_file, game_number=index)
        for index, game_text in enumerate(sample_games, start=1)
    ]


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/raw/lichess_db_standard_rated_2019-08.pgn.zst"),
        help="Path to the Lichess .pgn.zst archive.",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=1000,
        help="Number of games to sample uniformly at random.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible sampling.",
    )
    parser.add_argument(
        "--output-pgn",
        type=Path,
        default=Path("data/interim/lichess_sample_1000.pgn"),
        help="Path for the sampled PGN output.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("data/interim/lichess_sample_1000.csv"),
        help="Path for the sampled CSV output.",
    )
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    sample_games, total_games = reservoir_sample_games(args.input, args.sample_size, args.seed)
    write_sample_pgn(sample_games, args.output_pgn)
    rows = sample_to_rows(sample_games, source_file=args.input.name)
    write_csv(rows, args.output_csv)
    print(
        f"Sampled {len(sample_games)} games from {total_games} total games in {args.input} "
        f"into {args.output_pgn} and {args.output_csv}"
    )


if __name__ == "__main__":
    main()
