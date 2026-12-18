from unittest import TestCase

from game_engine.makao_tournament import jobs_for, run_match


class TournamentTests(TestCase):
    def test_seats_rotate_and_games_are_counted(self):
        jobs = jobs_for(('easy', 'medium'), 4, iterations=5)
        self.assertEqual([seats for _, seats, _ in jobs], [('easy', 'medium'), ('medium', 'easy')] * 2)
        wins, unfinished = run_match(('easy', 'medium'), 6, iterations=5)
        self.assertEqual((sum(wins.values()), unfinished), (6, 0))
