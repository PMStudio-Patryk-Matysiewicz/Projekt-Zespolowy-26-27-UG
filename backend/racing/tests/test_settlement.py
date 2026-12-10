"""Paying the bets when a race is run: WIN, PLACE, horses that do not finish, a second run, a failure halfway
and two requests at the same moment. The simulator is replaced by a fixed result where the finishing order matters."""

from decimal import Decimal
from unittest import mock

from django.test import TestCase, TransactionTestCase

from game_engine.racing import RaceResult
from racing import services
from racing.models import Bet, Horse, Race, RaceEntry
from racing.services import RaceNotOpen, create_race, place_bet, run_race
from racing.tests.test_services import FastOddsMixin, make_user
from wallet.models import Transaction, Wallet
from wallet.services import STARTING_POOL, InsufficientFunds, open_wallet
from wallet.tests.test_concurrency import run_in_parallel


def fixed_result(entries, finishers, dnf=()):
    """A race result where the entries in `finishers` finish in that order and those in `dnf` do not."""
    ids = [str(entry.horse_id) for entry in finishers]
    return RaceResult(
        finishing_order=ids,
        dnf=[str(entry.horse_id) for entry in dnf],
        finish_times={horse_id: 90.0 + place for place, horse_id in enumerate(ids)},
        events=[],
        day_forms={str(entry.horse_id): float(entry.day_form) for entry in entries},
        trajectory=[{'tick': 1, 'positions': {str(entry.horse_id): 10.0 for entry in entries}}],
    )


def run_with_result(user, race, finishers, dnf=()):
    entries = list(race.entries.order_by('lane'))
    by_id = {entry.pk: entry for entry in entries}
    result = fixed_result(entries, [by_id[e.pk] for e in finishers], [by_id[e.pk] for e in dnf])
    with mock.patch.object(services, 'RaceSimulator') as simulator:
        simulator.return_value.run.return_value = result
        return run_race(user, race.pk)


class SettlementTests(FastOddsMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.wallet = open_wallet(self.user)
        self.race = create_race(self.user, seed=31)
        self.entries = list(self.race.entries.order_by('lane'))

    def balance(self):
        self.wallet.refresh_from_db()
        return self.wallet.balance

    def run_with_order(self, order, dnf=()):
        return run_with_result(self.user, self.race, order, dnf)

    def test_a_winning_win_bet_pays_stake_times_odds(self):
        winner = self.entries[2]
        RaceEntry.objects.filter(pk=winner.pk).update(win_odds=Decimal('4.00'))
        bet = place_bet(self.user, self.race.pk, 'win', winner.pk, 100)

        self.run_with_order([winner, *[e for e in self.entries if e != winner]])

        bet.refresh_from_db()
        self.assertEqual((bet.status, bet.payout), ('won', 400))
        self.assertEqual(self.balance(), STARTING_POOL - 100 + 400)
        payout = Transaction.objects.get(bet=bet, type=Transaction.Type.WIN)
        self.assertEqual((payout.amount, payout.balance_after), (400, STARTING_POOL + 300))

    def test_a_win_bet_on_the_second_horse_loses(self):
        first, second, *rest = self.entries
        bet = place_bet(self.user, self.race.pk, 'win', second.pk, 100)

        self.run_with_order([first, second, *rest])

        bet.refresh_from_db()
        self.assertEqual((bet.status, bet.payout), ('lost', 0))
        self.assertEqual(self.balance(), STARTING_POOL - 100)
        self.assertFalse(Transaction.objects.filter(bet=bet, type=Transaction.Type.WIN).exists())

    def test_a_place_bet_wins_for_the_first_three_and_loses_for_the_rest(self):
        bets = {}
        for position, entry in enumerate(self.entries[:4], start=1):
            RaceEntry.objects.filter(pk=entry.pk).update(place_odds=Decimal('1.50'))
            bets[position] = place_bet(self.user, self.race.pk, 'place', entry.pk, 100)

        self.run_with_order(self.entries)

        for position, bet in bets.items():
            bet.refresh_from_db()
            with self.subTest(position=position):
                self.assertEqual(bet.status, 'won' if position <= 3 else 'lost')
                self.assertEqual(bet.payout, 150 if position <= 3 else 0)
        self.assertEqual(self.balance(), STARTING_POOL - 400 + 3 * 150)

    def test_a_horse_that_does_not_finish_loses_win_and_place_bets(self):
        runner = self.entries[0]
        others = self.entries[1:]
        win = place_bet(self.user, self.race.pk, 'win', runner.pk, 100)
        place = place_bet(self.user, self.race.pk, 'place', runner.pk, 100)

        self.run_with_order(others, dnf=[runner])

        for bet in (win, place):
            bet.refresh_from_db()
            self.assertEqual((bet.status, bet.payout), ('lost', 0))
        runner.refresh_from_db()
        self.assertEqual((runner.status, runner.final_position, runner.finish_time), ('dnf', None, None))
        self.assertEqual(self.balance(), STARTING_POOL - 200)

    def test_the_payout_is_rounded_down_to_whole_chips(self):
        winner = self.entries[0]
        RaceEntry.objects.filter(pk=winner.pk).update(win_odds=Decimal('2.55'))
        bet = place_bet(self.user, self.race.pk, 'win', winner.pk, 33)

        self.run_with_order(self.entries)

        bet.refresh_from_db()
        self.assertEqual(bet.payout, 84)  # 33 * 2.55 = 84.15

    def test_several_bets_of_one_player_settle_into_the_right_balance(self):
        first, second, third, *_ = self.entries
        RaceEntry.objects.filter(pk=first.pk).update(win_odds=Decimal('3.00'), place_odds=Decimal('1.40'))
        RaceEntry.objects.filter(pk=second.pk).update(place_odds=Decimal('1.20'))
        place_bet(self.user, self.race.pk, 'win', first.pk, 100)  # wins 300
        place_bet(self.user, self.race.pk, 'place', first.pk, 50)  # wins 70
        place_bet(self.user, self.race.pk, 'place', second.pk, 200)  # wins 240
        place_bet(self.user, self.race.pk, 'win', third.pk, 80)  # loses

        self.run_with_order(self.entries)

        self.assertEqual(self.balance(), STARTING_POOL - 430 + 300 + 70 + 240)
        self.assertEqual(self.race.bets.filter(status=Bet.Status.PENDING).count(), 0)

    def test_the_ledger_adds_up_to_the_balance_after_settling(self):
        place_bet(self.user, self.race.pk, 'win', self.entries[0].pk, 100)
        place_bet(self.user, self.race.pk, 'place', self.entries[1].pk, 60)

        self.run_with_order(self.entries)

        total = sum(entry.amount for entry in Transaction.objects.filter(wallet=self.wallet))
        self.assertEqual(total, self.balance())

    def test_the_real_simulation_pays_exactly_the_bet_on_the_winner(self):
        for entry in self.entries:
            place_bet(self.user, self.race.pk, 'win', entry.pk, 10)

        race = run_race(self.user, self.race.pk)

        winners = list(race.bets.filter(status=Bet.Status.WON))
        first = race.entries.filter(final_position=1).first()
        if first is None:
            self.assertEqual(winners, [])
        else:
            self.assertEqual([bet.selections.get().race_entry_id for bet in winners], [first.pk])
        self.assertEqual(race.bets.filter(status=Bet.Status.LOST).count(), len(self.entries) - len(winners))

    def test_a_second_run_is_refused_and_pays_nothing_more(self):
        winner = self.entries[0]
        place_bet(self.user, self.race.pk, 'win', winner.pk, 100)
        self.run_with_order(self.entries)
        balance = self.balance()

        with self.assertRaises(RaceNotOpen):
            self.run_with_order(self.entries)

        self.assertEqual(self.balance(), balance)
        self.assertEqual(Transaction.objects.filter(type=Transaction.Type.WIN).count(), 1)

    def test_a_failure_while_paying_rolls_the_whole_run_back(self):
        place_bet(self.user, self.race.pk, 'win', self.entries[0].pk, 100)

        with mock.patch.object(services, 'credit', side_effect=RuntimeError('db went away')):
            with self.assertRaises(RuntimeError):
                self.run_with_order(self.entries)

        race = Race.objects.get(pk=self.race.pk)
        self.assertEqual(race.status, Race.Status.OPEN)
        self.assertIsNone(race.trajectory)
        self.assertEqual(set(race.entries.values_list('status', flat=True)), {'running'})
        self.assertEqual(race.bets.get().status, Bet.Status.PENDING)
        self.assertEqual(self.balance(), STARTING_POOL - 100)

    def test_a_refused_stake_leaves_no_bet_behind(self):
        self.wallet.balance = 20
        self.wallet.save(update_fields=['balance'])

        with self.assertRaises(InsufficientFunds):
            place_bet(self.user, self.race.pk, 'win', self.entries[0].pk, 100)

        self.assertEqual(Bet.objects.count(), 0)

    def test_a_player_cannot_run_the_race_of_another(self):
        other = make_user('other')
        open_wallet(other)

        with self.assertRaises(Race.DoesNotExist):
            run_race(other, self.race.pk)


class ParallelBetTests(TransactionTestCase):
    """Real connections, one per thread (see wallet/tests/test_concurrency.py)."""

    def setUp(self):
        patcher = mock.patch.object(services, 'ODDS_SIMULATIONS', 100)
        patcher.start()
        self.addCleanup(patcher.stop)
        # a TransactionTestCase flushes the tables, so the seeded horses may be gone
        if Horse.objects.filter(is_active=True).count() < 6:
            styles = Horse.RunningStyle.values
            for number in range(8):
                Horse.objects.create(
                    name=f'Test horse {number}', speed=60 + number, stamina=55 + number, consistency=50 + number,
                    running_style=styles[number % len(styles)], preferred_track='dry',
                )
        self.user = make_user()
        open_wallet(self.user)
        self.race = create_race(self.user, seed=41)
        self.entry = self.race.entries.order_by('lane').first()

    def test_two_runs_at_once_run_the_race_and_pay_once(self):
        RaceEntry.objects.filter(race=self.race).update(win_odds=Decimal('2.00'))
        for entry in self.race.entries.all():
            place_bet(self.user, self.race.pk, 'win', entry.pk, 10)

        outcomes = run_in_parallel(2, lambda i: run_race(self.user, self.race.pk).pk)

        kinds = sorted('ok' if kind == 'ok' else type(value).__name__ for kind, value in outcomes)
        self.assertEqual(kinds, ['RaceNotOpen', 'ok'])
        stakes = 10 * self.race.entries.count()
        wins = Transaction.objects.filter(type=Transaction.Type.WIN)
        self.assertLessEqual(wins.count(), 1)
        self.assertEqual(Wallet.objects.get(user=self.user).balance, STARTING_POOL - stakes + 20 * wins.count())

    def test_bets_that_together_exceed_the_balance_cannot_both_go_through(self):
        Wallet.objects.filter(user=self.user).update(balance=150)

        outcomes = run_in_parallel(2, lambda i: place_bet(self.user, self.race.pk, 'win', self.entry.pk, 100).pk)

        kinds = sorted('ok' if kind == 'ok' else type(value).__name__ for kind, value in outcomes)
        self.assertEqual(kinds, ['InsufficientFunds', 'ok'])
        self.assertTrue(any(isinstance(value, InsufficientFunds) for kind, value in outcomes if kind == 'error'))
        self.assertEqual(Wallet.objects.get(user=self.user).balance, 50)
        self.assertEqual(Bet.objects.filter(race=self.race).count(), 1)

    def test_a_bet_racing_a_run_is_either_paid_or_refused_never_lost(self):
        def job(index):
            if index == 0:
                return run_race(self.user, self.race.pk).pk
            return place_bet(self.user, self.race.pk, 'win', self.entry.pk, 100).pk

        run_in_parallel(2, job)

        bets = Bet.objects.filter(race=self.race)
        self.assertTrue(all(bet.status != Bet.Status.PENDING for bet in bets))
        paid = sum(bet.payout for bet in bets)
        self.assertEqual(Wallet.objects.get(user=self.user).balance, STARTING_POOL - 100 * bets.count() + paid)
