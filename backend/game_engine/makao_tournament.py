"""A tournament of Makao bots: many games bot against bot and a win-rate table.

    python -m game_engine.makao_tournament --games 120 --workers 2 --output ../docs/presentation/makao-tournament.md

Every match-up is played with the seats rotated, so no bot gets the first move more often than the
others. In a game with more players the fair share of wins is 1 divided by the number of players.
"""

import argparse
import sys
from multiprocessing import Pool

from .makao import MakaoGame
from .makao_bots import apply_move, make_bot
from .makao_ismcts import ITERATIONS, IsmctsMakaoBot

MATCHES = (
    ('easy', 'medium'),
    ('easy', 'hard'),
    ('medium', 'hard'),
    ('medium', 'medium', 'hard'),
    ('easy', 'medium', 'hard'),
    ('medium', 'medium', 'medium', 'hard'),
)
MAX_MOVES = 3000


def _bot(difficulty, iterations):
    return IsmctsMakaoBot(iterations) if difficulty == 'hard' else make_bot(difficulty)


def play_game(job):
    """Play one game; the job is (seed, difficulties by seat, iterations). Returns the winner's seat."""
    seed, seats, iterations = job
    players = [f'p{i}' for i in range(len(seats))]
    bots = {p: _bot(d, iterations) for p, d in zip(players, seats, strict=True)}
    game = MakaoGame(players, seed=seed)
    for _ in range(MAX_MOVES):
        if game.winner:
            break
        player = game.current
        apply_move(game, player, bots[player].choose(game, player))
    return players.index(game.winner) if game.winner else None


def jobs_for(match, games, iterations, first_seed=0):
    """`games` jobs for a match-up, rotating the seats of the players."""
    jobs = []
    for number in range(games):
        shift = number % len(match)
        seats = match[shift:] + match[:shift]
        jobs.append((first_seed + number, seats, iterations))
    return jobs


def run_match(match, games, iterations, pool=None):
    """Win counts per difficulty for one match-up (a difficulty twice in the match shares its wins)."""
    jobs = jobs_for(match, games, iterations)
    results = pool.map(play_game, jobs) if pool else [play_game(job) for job in jobs]
    wins = {d: 0 for d in match}
    unfinished = 0
    for (_, seats, _), winner in zip(jobs, results, strict=True):
        if winner is None:
            unfinished += 1
        else:
            wins[seats[winner]] += 1
    return wins, unfinished


def label(match):
    return ' vs '.join(f'{match.count(d)}x {d.upper()}' if match.count(d) > 1 else d.upper() for d in dict.fromkeys(match))


def report(games, iterations, workers=1, out=sys.stdout):
    lines = [
        '| Pojedynek | Partii | Wygrane (udział) | Uczciwy udział |',
        '| --- | --- | --- | --- |',
    ]
    pool = Pool(workers) if workers > 1 else None
    try:
        for match in MATCHES:
            wins, unfinished = run_match(match, games, iterations, pool)
            parts = []
            for difficulty in dict.fromkeys(match):
                count = match.count(difficulty)
                share = wins[difficulty] / games
                name = difficulty.upper() if count == 1 else f'{count}x {difficulty.upper()}'
                parts.append(f'{name} {wins[difficulty]} ({share:.0%})')
            note = f', {unfinished} nieukończonych' if unfinished else ''
            lines.append(f'| {label(match)} | {games} | {", ".join(parts)}{note} | {1 / len(match):.0%} na gracza |')
            print(lines[-1], file=sys.stderr, flush=True)
    finally:
        if pool:
            pool.close()
    print('\n'.join(lines), file=out)
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m game_engine.makao_tournament')
    parser.add_argument('--games', type=int, default=60, help='games per match-up')
    parser.add_argument('--iterations', type=int, default=ITERATIONS, help='ISMCTS iterations per move of HARD')
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--output', help='write the table to this file instead of the screen')
    args = parser.parse_args(argv)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as out:
            report(args.games, args.iterations, args.workers, out)
    else:
        report(args.games, args.iterations, args.workers)


if __name__ == '__main__':
    main()
