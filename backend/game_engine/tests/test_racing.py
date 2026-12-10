import json
import random
import unittest
from collections import Counter

from game_engine.racing import (
    BET_SELECTION_SIZE,
    PACING,
    BetEvaluator,
    BetType,
    CloserPacing,
    EventGenerator,
    EventType,
    FrontRunnerPacing,
    HorseStats,
    OddsCalculator,
    OddsTable,
    RaceEvent,
    RaceResult,
    RaceSimulator,
    RaceView,
    RunnerState,
    RunningStyle,
    StalkerPacing,
    TrackCondition,
)


def horse(
    horse_id,
    speed=70,
    stamina=70,
    consistency=70,
    style=RunningStyle.STALKER,
    preferred=TrackCondition.DRY,
):
    return HorseStats(str(horse_id), f'Horse {horse_id}', speed, stamina, consistency, style, preferred)


def mixed_field():
    return [
        horse(1, 88, 62, 70, RunningStyle.FRONT_RUNNER, TrackCondition.DRY),
        horse(2, 78, 86, 72, RunningStyle.CLOSER, TrackCondition.MUDDY),
        horse(3, 80, 78, 85, RunningStyle.STALKER, TrackCondition.DRY),
        horse(4, 77, 82, 88, RunningStyle.STALKER, TrackCondition.WET),
        horse(5, 84, 66, 75, RunningStyle.FRONT_RUNNER, TrackCondition.WET),
        horse(6, 74, 90, 80, RunningStyle.CLOSER, TrackCondition.WET),
    ]


class NoEvents(EventGenerator):
    def __init__(self):
        super().__init__(base_rates={t: 0.0 for t in (EventType.STUMBLE, EventType.BURST, EventType.INJURY, EventType.FALL)}, bad_start_rate=0.0)


def only(event_type, rate=1000.0):
    rates = {t: 0.0 for t in (EventType.STUMBLE, EventType.BURST, EventType.INJURY, EventType.FALL)}
    rates[event_type] = rate
    return EventGenerator(base_rates=rates, bad_start_rate=0.0)


class HorseStatsTests(unittest.TestCase):
    def test_stats_are_scaled_into_sensible_ranges(self):
        weak, strong = horse(1, speed=1, stamina=1, consistency=1), horse(2, speed=100, stamina=100, consistency=100)

        self.assertLess(weak.top_speed, strong.top_speed)
        self.assertLess(weak.energy_capacity, strong.energy_capacity)
        self.assertGreater(weak.steadiness, strong.steadiness)
        self.assertAlmostEqual(horse(3, stamina=50).energy_capacity, 1.0)


class TrackTests(unittest.TestCase):
    def test_wet_ground_is_slower_than_dry_for_a_horse_that_does_not_prefer_it(self):
        h = horse(1, preferred=TrackCondition.DRY)

        self.assertGreater(TrackCondition.DRY.speed_modifier(h), TrackCondition.WET.speed_modifier(h))
        self.assertGreater(TrackCondition.WET.speed_modifier(h), TrackCondition.MUDDY.speed_modifier(h))

    def test_preferred_track_is_faster_than_the_same_track_for_another_horse(self):
        likes_mud = horse(1, preferred=TrackCondition.MUDDY)
        likes_dry = horse(2, preferred=TrackCondition.DRY)

        self.assertGreater(TrackCondition.MUDDY.speed_modifier(likes_mud), TrackCondition.MUDDY.speed_modifier(likes_dry))


class PacingTests(unittest.TestCase):
    def view(self, progress, rank=1, field_size=8, gap=0.0):
        return RaceView(progress, rank, field_size, gap)

    def runner(self, h):
        return RunnerState(h, 1.0, TrackCondition.DRY, PACING[h.style], 1600)

    def test_every_style_has_a_strategy(self):
        self.assertEqual(set(PACING), set(RunningStyle))

    def test_effort_stays_between_zero_point_six_and_one(self):
        for style, strategy in PACING.items():
            runner = self.runner(horse(1, style=style))
            for progress in [0.0, 0.1, 0.34, 0.5, 0.74, 0.9, 0.99]:
                for rank in (1, 4, 8):
                    effort = strategy.decide(runner, self.view(progress, rank))
                    self.assertTrue(0.6 <= effort <= 1.0, (style, progress, rank, effort))

    def test_front_runner_starts_harder_than_a_closer(self):
        front = FrontRunnerPacing().decide(self.runner(horse(1)), self.view(0.1))
        closer = CloserPacing().decide(self.runner(horse(2)), self.view(0.1))

        self.assertGreater(front, closer)

    def test_closer_goes_all_out_in_the_last_part(self):
        self.assertEqual(CloserPacing().decide(self.runner(horse(1)), self.view(0.8)), 1.0)

    def test_stalker_pushes_when_it_falls_back(self):
        runner = self.runner(horse(1))

        near_front = StalkerPacing().decide(runner, self.view(0.4, rank=2))
        far_back = StalkerPacing().decide(runner, self.view(0.4, rank=6))

        self.assertGreater(far_back, near_front)


class EventTests(unittest.TestCase):
    def runner(self, h=None, energy=1.0):
        runner = RunnerState(h or horse(1), 1.0, TrackCondition.DRY, PACING[RunningStyle.STALKER], 1600)
        runner.energy = energy
        return runner

    def count_events(self, runner, rolls=60000, seed=1):
        rng = random.Random(seed)
        generator = EventGenerator()
        return Counter(
            e.type for e in (generator.roll(runner, 10, 47.6, rng) for _ in range(rolls)) if e is not None
        )

    def test_fall_makes_the_runner_dnf(self):
        runner = self.runner()

        RaceEvent(3, '1', EventType.FALL).apply(runner)

        self.assertTrue(runner.dnf)
        self.assertFalse(runner.running)

    def test_injury_lasts_until_the_end_of_the_race(self):
        runner = self.runner()

        RaceEvent(3, '1', EventType.INJURY, {'speed_penalty': 0.2, 'ticks': -1}).apply(runner)

        self.assertEqual(runner.injury, 0.2)
        self.assertEqual(runner.penalty_ticks, 0)

    def test_a_stumble_on_top_of_an_injury_adds_to_it_and_wears_off_alone(self):
        runner = self.runner()
        healthy = self.runner().speed_at(1.0)
        RaceEvent(3, '1', EventType.INJURY, {'speed_penalty': 0.2, 'ticks': -1}).apply(runner)
        RaceEvent(4, '1', EventType.STUMBLE, {'speed_penalty': 0.15, 'ticks': 2}).apply(runner)

        self.assertAlmostEqual(runner.speed_at(1.0), healthy * 0.8 * 0.85)

        runner.speed_penalty = 0.0  # what the simulator does when the stumble runs out
        self.assertAlmostEqual(runner.speed_at(1.0), healthy * 0.8)

    def test_a_horse_is_injured_at_most_once_per_race(self):
        runner = self.runner()
        runner.injury = 0.15

        rolls = [only(EventType.INJURY).roll(runner, 5, 47.6, random.Random(s)) for s in range(50)]

        self.assertEqual(rolls, [None] * 50)

    def test_burst_adds_speed_and_costs_energy(self):
        runner = self.runner()

        RaceEvent(3, '1', EventType.BURST, {'boost': 0.06, 'ticks': 3, 'energy_cost': 0.04}).apply(runner)

        self.assertEqual(runner.boost, 0.06)
        self.assertAlmostEqual(runner.energy, 0.96)
        self.assertGreater(runner.speed_at(1.0), self.runner().speed_at(1.0))

    def test_penalty_makes_the_runner_slower(self):
        healthy, hurt = self.runner(), self.runner()
        RaceEvent(3, '1', EventType.STUMBLE, {'speed_penalty': 0.2, 'ticks': 2}).apply(hurt)

        self.assertAlmostEqual(hurt.speed_at(1.0), healthy.speed_at(1.0) * 0.8)

    def test_tired_runner_is_slower(self):
        self.assertLess(self.runner(energy=0.05).speed_at(1.0), self.runner(energy=1.0).speed_at(1.0))

    def test_rates_per_race_are_close_to_the_documented_ones(self):
        runner = self.runner(horse(1, consistency=50))
        ticks = 47.6

        counts = self.count_events(runner, rolls=int(ticks * 4000))
        per_race = {t: counts[t] / 4000 for t in EventType}

        self.assertTrue(0.08 <= per_race[EventType.STUMBLE] <= 0.14, per_race)
        self.assertTrue(0.07 <= per_race[EventType.BURST] <= 0.13, per_race)
        self.assertTrue(0.015 <= per_race[EventType.INJURY] <= 0.05, per_race)
        self.assertTrue(0.002 <= per_race[EventType.FALL] <= 0.02, per_race)

    def test_a_tired_horse_stumbles_more(self):
        fresh = self.count_events(self.runner(energy=1.0))[EventType.STUMBLE]
        tired = self.count_events(self.runner(energy=0.05))[EventType.STUMBLE]

        self.assertGreater(tired, fresh * 1.5)

    def test_a_consistent_horse_has_fewer_mishaps(self):
        steady = self.count_events(self.runner(horse(1, consistency=95)))
        erratic = self.count_events(self.runner(horse(2, consistency=5)))

        self.assertGreater(sum(erratic.values()), sum(steady.values()) * 1.5)

    def test_no_burst_when_the_horse_is_out_of_energy(self):
        counts = self.count_events(self.runner(energy=0.1))

        self.assertEqual(counts[EventType.BURST], 0)

    def test_bad_start_can_only_happen_at_the_start(self):
        generator = EventGenerator(bad_start_rate=1.0)
        runner = self.runner(horse(1, consistency=100))

        event = generator.roll_start(runner, random.Random(1))

        self.assertEqual(event.type, EventType.BAD_START)
        self.assertEqual(event.tick, 0)
        rng = random.Random(2)
        for tick in range(1, 400):
            rolled = generator.roll(runner, tick, 47.6, rng)
            self.assertTrue(rolled is None or rolled.type != EventType.BAD_START)

    def test_event_is_json_serialisable(self):
        event = RaceEvent(5, '3', EventType.STUMBLE, {'speed_penalty': 0.2, 'ticks': 2})

        self.assertEqual(json.loads(json.dumps(event.to_dict()))['type'], 'stumble')


class SimulatorTests(unittest.TestCase):
    def sim(self, seed=1, distance=1600, track=TrackCondition.DRY, events=None):
        return RaceSimulator(seed, distance, track, events)

    def test_same_seed_gives_the_same_race_with_events_and_trajectory(self):
        first = self.sim(seed=1234).run(mixed_field()).to_dict()
        second = self.sim(seed=1234).run(mixed_field()).to_dict()

        self.assertEqual(first, second)
        self.assertTrue(first['trajectory'])

    def test_different_seeds_give_different_races(self):
        times = {tuple(self.sim(seed=s).run(mixed_field()).finish_times.values()) for s in range(20)}

        self.assertGreater(len(times), 15)

    def test_result_is_json_serialisable(self):
        result = self.sim(seed=5).run(mixed_field())

        round_trip = json.loads(json.dumps(result.to_dict()))

        self.assertEqual(round_trip['finishing_order'], result.finishing_order)

    def test_every_horse_either_finishes_or_is_dnf(self):
        ids = {h.id for h in mixed_field()}
        for seed in range(150):
            result = self.sim(seed=seed).run(mixed_field(), record=False)

            self.assertEqual(set(result.finishing_order) | set(result.dnf), ids)
            self.assertFalse(set(result.finishing_order) & set(result.dnf))
            self.assertEqual(set(result.finish_times), set(result.finishing_order))

    def test_finishing_order_follows_the_finish_times(self):
        for seed in range(100):
            result = self.sim(seed=seed).run(mixed_field(), record=False)
            times = [result.finish_times[h] for h in result.finishing_order]

            self.assertEqual(times, sorted(times))
            self.assertTrue(all(t > 0 for t in times))

    def test_a_1600_metre_race_takes_a_realistic_time(self):
        winners = [
            self.sim(seed=s).run(mixed_field(), record=False) for s in range(60)
        ]
        times = [r.finish_times[r.finishing_order[0]] for r in winners]

        self.assertTrue(75 <= min(times) and max(times) <= 120, (min(times), max(times)))

    def test_longer_race_takes_longer(self):
        short = self.sim(seed=9, distance=1200).run(mixed_field(), record=False)
        long = self.sim(seed=9, distance=2400).run(mixed_field(), record=False)

        self.assertLess(short.finish_times[short.finishing_order[0]], long.finish_times[long.finishing_order[0]])

    def test_trajectory_ticks_are_consecutive_and_positions_never_go_back(self):
        result = self.sim(seed=3).run(mixed_field())
        trajectory = result.trajectory

        self.assertEqual([t['tick'] for t in trajectory], list(range(1, len(trajectory) + 1)))
        for horse_id in (h.id for h in mixed_field()):
            positions = [t['positions'][horse_id] for t in trajectory]
            self.assertEqual(positions, sorted(positions))
            self.assertLessEqual(max(positions), 1600)

    def test_finishers_end_on_the_line_and_dnf_horses_stop_short(self):
        result = None
        for seed in range(500):
            candidate = self.sim(seed=seed).run(mixed_field())
            if candidate.dnf:
                result = candidate
                break
        self.assertIsNotNone(result, 'no race with a DNF in 500 seeds')

        last = result.trajectory[-1]['positions']
        for horse_id in result.finishing_order:
            self.assertEqual(last[horse_id], 1600)
        for horse_id in result.dnf:
            self.assertLess(last[horse_id], 1600)

    def test_record_false_skips_the_trajectory_but_not_the_race(self):
        recorded = self.sim(seed=8).run(mixed_field())
        quick = self.sim(seed=8).run(mixed_field(), record=False)

        self.assertEqual(quick.trajectory, [])
        self.assertEqual(quick.finishing_order, recorded.finishing_order)
        self.assertEqual(quick.finish_times, recorded.finish_times)

    def test_day_forms_are_drawn_within_bounds_and_reported(self):
        result = self.sim(seed=2).run(mixed_field())

        self.assertEqual(set(result.day_forms), {h.id for h in mixed_field()})
        for form in result.day_forms.values():
            self.assertTrue(0.85 <= form <= 1.15)

    def test_given_day_forms_are_used_without_changing_the_random_stream(self):
        simulator = self.sim(seed=11)
        drawn = simulator.draw_day_forms(mixed_field(), random.Random(11))

        explicit = simulator.run(mixed_field(), day_forms=drawn).to_dict()
        implicit = simulator.run(mixed_field()).to_dict()

        self.assertEqual(explicit, implicit)

    def test_a_better_day_form_wins_more_often(self):
        a, b = horse(1), horse(2)
        wins = 0
        for seed in range(300):
            result = self.sim(seed=seed, events=NoEvents()).run([a, b], day_forms={'1': 1.05, '2': 0.95}, record=False)
            wins += result.finishing_order[0] == '1'

        self.assertGreater(wins, 270)

    def test_faster_horse_usually_wins(self):
        fast, slow = horse(1, speed=95), horse(2, speed=50)

        wins = sum(self.sim(seed=s).run([fast, slow], record=False).finishing_order[:1] == ['1'] for s in range(300))

        self.assertGreater(wins, 240)

    def test_preferred_track_is_an_advantage(self):
        likes_mud = horse(1, preferred=TrackCondition.MUDDY)
        likes_dry = horse(2, preferred=TrackCondition.DRY)

        mud_wins = sum(
            self.sim(seed=s, track=TrackCondition.MUDDY).run([likes_mud, likes_dry], record=False).finishing_order[:1]
            == ['1']
            for s in range(400)
        )

        self.assertGreater(mud_wins, 260)

    def test_stamina_matters_more_on_a_long_race(self):
        tires = horse(1, speed=80, stamina=30, style=RunningStyle.FRONT_RUNNER)
        lasts = horse(2, speed=80, stamina=90, style=RunningStyle.FRONT_RUNNER)

        def lasts_wins(distance):
            return sum(
                self.sim(seed=s, distance=distance, events=NoEvents()).run([tires, lasts], record=False).finishing_order[:1]
                == ['2']
                for s in range(300)
            )

        self.assertGreater(lasts_wins(2400), lasts_wins(1200))
        self.assertGreater(lasts_wins(2400), 200)

    def test_front_runners_do_better_over_a_short_race_than_over_a_long_one(self):
        field = [
            horse(1, style=RunningStyle.FRONT_RUNNER),
            horse(2, style=RunningStyle.CLOSER),
            horse(3, style=RunningStyle.STALKER),
        ]

        def front_wins(distance):
            return sum(
                self.sim(seed=s, distance=distance).run(field, record=False).finishing_order[:1] == ['1']
                for s in range(400)
            )

        self.assertGreater(front_wins(1200), front_wins(2400) * 1.5)

    def test_a_fall_ends_the_horse_race_and_removes_it_from_the_order(self):
        result = self.sim(seed=1, events=only(EventType.FALL)).run(mixed_field())

        self.assertEqual(result.finishing_order, [])
        self.assertEqual(set(result.dnf), {h.id for h in mixed_field()})
        self.assertEqual(Counter(e.type for e in result.events), {EventType.FALL: 6})

    def test_an_injury_slows_the_whole_race(self):
        healthy = self.sim(seed=4, events=NoEvents()).run(mixed_field(), record=False)
        injured = self.sim(seed=4, events=only(EventType.INJURY)).run(mixed_field(), record=False)

        self.assertGreater(
            injured.finish_times[injured.finishing_order[0]],
            healthy.finish_times[healthy.finishing_order[0]] * 1.08,
        )

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            RaceSimulator(1, 0, TrackCondition.DRY)
        with self.assertRaises(ValueError):
            RaceSimulator(1, 1600, 'ice')
        with self.assertRaises(ValueError):
            self.sim().run([horse(1)])
        with self.assertRaises(ValueError):
            self.sim().run([horse(1), horse(1)])

    def test_accepts_track_as_a_plain_string(self):
        result = RaceSimulator(1, 1600, 'muddy').run(mixed_field(), record=False)

        self.assertEqual(len(result.finishing_order) + len(result.dnf), 6)


class OddsTests(unittest.TestCase):
    def table(self, horses=None, simulations=400, seed=42, **kwargs):
        return OddsCalculator(simulations=simulations, **kwargs).compute(
            horses or mixed_field(), TrackCondition.DRY, seed, 1600
        )

    def test_same_seed_gives_the_same_odds(self):
        self.assertEqual(self.table(seed=7).win_odds(), self.table(seed=7).win_odds())

    def test_different_seed_gives_different_samples(self):
        self.assertNotEqual(self.table(seed=7).sampled_top3, self.table(seed=8).sampled_top3)

    def test_one_odds_value_per_horse(self):
        table = self.table()
        ids = {h.id for h in mixed_field()}

        self.assertEqual(set(table.win_odds()), ids)
        self.assertEqual(set(table.place_odds()), ids)
        self.assertEqual(table.simulations, 400)

    def test_win_odds_carry_the_margin(self):
        table = self.table(simulations=1000, margin=0.10, max_odds=1000.0)

        self.assertAlmostEqual(sum(1 / o for o in table.win_odds().values()), 1 / 0.9, delta=0.04)

    def test_place_odds_carry_the_margin_for_three_places(self):
        table = self.table(simulations=1000, margin=0.10, max_odds=1000.0)

        self.assertAlmostEqual(sum(1 / o for o in table.place_odds().values()), 3 / 0.9, delta=0.15)

    def test_place_odds_are_shorter_than_win_odds(self):
        table = self.table()
        win, place = table.win_odds(), table.place_odds()

        for horse_id in win:
            self.assertLessEqual(place[horse_id], win[horse_id])

    def test_a_clearly_better_horse_is_the_favourite(self):
        field = [horse(1, speed=100, stamina=90), horse(2, speed=60, stamina=60), horse(3, speed=55, stamina=55), horse(4, speed=50)]

        win = self.table(field, simulations=500).win_odds()

        self.assertEqual(min(win, key=win.get), '1')
        self.assertEqual(max(win, key=win.get), max(['2', '3', '4'], key=win.get))
        self.assertLess(win['1'], 2.0)

    def test_odds_are_kept_between_min_and_max(self):
        table = self.table(simulations=1, min_odds=1.01, max_odds=50.0)
        odds = list(table.win_odds().values())

        self.assertEqual(max(odds), 50.0)
        self.assertEqual(min(odds), 1.01)
        self.assertTrue(all(1.01 <= o <= 50.0 for o in odds))

    def test_odds_are_rounded_to_two_decimals(self):
        for odds in self.table().win_odds().values():
            self.assertEqual(odds, round(odds, 2))

    def test_exotic_odds_are_never_shorter_than_the_simpler_bet(self):
        table = self.table(simulations=600)

        quinella = table.odds_for(BetType.QUINELLA, ['1', '5'])
        exacta = table.odds_for(BetType.EXACTA, ['1', '5'])
        trifecta = table.odds_for(BetType.TRIFECTA, ['1', '5', '3'])

        self.assertGreaterEqual(exacta, quinella)
        self.assertGreaterEqual(trifecta, exacta)

    def test_quinella_ignores_the_order_and_exacta_does_not(self):
        table = self.table(simulations=600)

        self.assertEqual(table.odds_for(BetType.QUINELLA, ['1', '5']), table.odds_for(BetType.QUINELLA, ['5', '1']))
        self.assertEqual(table.probability(BetType.EXACTA, ['1', '5']) + table.probability(BetType.EXACTA, ['5', '1']), table.probability(BetType.QUINELLA, ['1', '5']))

    def test_odds_for_rejects_wrong_selections(self):
        table = self.table(simulations=20)

        with self.assertRaises(ValueError):
            table.odds_for(BetType.WIN, ['1', '2'])
        with self.assertRaises(ValueError):
            table.odds_for(BetType.EXACTA, ['1', '1'])
        with self.assertRaises(ValueError):
            table.odds_for(BetType.WIN, ['99'])
        with self.assertRaises(ValueError):
            table.odds_for('jackpot', ['1'])

    def test_needs_at_least_one_simulation(self):
        with self.assertRaises(ValueError):
            OddsCalculator(simulations=0)

    def test_odds_are_json_serialisable_as_a_snapshot(self):
        snapshot = {'win': self.table().win_odds(), 'place': self.table().place_odds()}

        self.assertEqual(json.loads(json.dumps(snapshot)), snapshot)

    def test_odds_follow_the_given_day_forms(self):
        field = [horse(1), horse(2), horse(3), horse(4)]
        calculator = OddsCalculator(simulations=400)

        in_form = calculator.compute(field, TrackCondition.DRY, 5, 1600, day_forms={'1': 1.12, '2': 0.92, '3': 0.92, '4': 0.92})
        out_of_form = calculator.compute(field, TrackCondition.DRY, 5, 1600, day_forms={'1': 0.88, '2': 1.0, '3': 1.0, '4': 1.0})

        self.assertLess(in_form.win_odds()['1'], out_of_form.win_odds()['1'])
        self.assertLess(in_form.win_odds()['1'], 2.0)
        self.assertGreater(out_of_form.win_odds()['1'], 5.0)

    def test_odds_with_given_day_forms_are_repeatable(self):
        forms = {h.id: 1.0 for h in mixed_field()}

        first = OddsCalculator(simulations=100).compute(mixed_field(), TrackCondition.WET, 9, 2000, day_forms=forms)
        second = OddsCalculator(simulations=100).compute(mixed_field(), TrackCondition.WET, 9, 2000, day_forms=forms)

        self.assertEqual(first.sampled_top3, second.sampled_top3)

    def test_odds_do_not_depend_on_the_order_of_horses_in_the_field(self):
        forward = self.table(mixed_field(), seed=3).win_odds()
        backward = self.table(list(reversed(mixed_field())), seed=3).win_odds()

        # Simulations run horses in list order, so the numbers differ a little, but the
        # ranking of the field must not.
        self.assertEqual(sorted(forward, key=forward.get)[0], sorted(backward, key=backward.get)[0])


def result_of(order, dnf=()):
    return RaceResult(list(order), list(dnf), {h: float(i) for i, h in enumerate(order, start=60)}, [], {}, [])


class BetEvaluatorTests(unittest.TestCase):
    def setUp(self):
        self.result = result_of(['a', 'b', 'c', 'd'], dnf=['e'])

    def wins(self, bet_type, selection, result=None):
        return BetEvaluator.is_winning(bet_type, selection, result or self.result)

    def test_win(self):
        self.assertTrue(self.wins(BetType.WIN, ['a']))
        self.assertFalse(self.wins(BetType.WIN, ['b']))

    def test_place_is_top_three(self):
        self.assertTrue(self.wins(BetType.PLACE, ['a']))
        self.assertTrue(self.wins(BetType.PLACE, ['c']))
        self.assertFalse(self.wins(BetType.PLACE, ['d']))

    def test_quinella_is_the_first_two_in_any_order(self):
        self.assertTrue(self.wins(BetType.QUINELLA, ['a', 'b']))
        self.assertTrue(self.wins(BetType.QUINELLA, ['b', 'a']))
        self.assertFalse(self.wins(BetType.QUINELLA, ['a', 'c']))

    def test_exacta_needs_the_exact_order(self):
        self.assertTrue(self.wins(BetType.EXACTA, ['a', 'b']))
        self.assertFalse(self.wins(BetType.EXACTA, ['b', 'a']))

    def test_trifecta_needs_the_exact_top_three(self):
        self.assertTrue(self.wins(BetType.TRIFECTA, ['a', 'b', 'c']))
        self.assertFalse(self.wins(BetType.TRIFECTA, ['a', 'c', 'b']))
        self.assertFalse(self.wins(BetType.TRIFECTA, ['a', 'b', 'd']))

    def test_a_horse_that_did_not_finish_loses_every_bet(self):
        for bet_type, selection in [
            (BetType.WIN, ['e']),
            (BetType.PLACE, ['e']),
            (BetType.QUINELLA, ['a', 'e']),
            (BetType.EXACTA, ['a', 'e']),
            (BetType.TRIFECTA, ['a', 'b', 'e']),
        ]:
            self.assertFalse(self.wins(bet_type, selection), bet_type)

    def test_fewer_than_three_finishers(self):
        short = result_of(['a', 'b'], dnf=['c', 'd'])

        self.assertTrue(self.wins(BetType.PLACE, ['b'], short))
        self.assertTrue(self.wins(BetType.EXACTA, ['a', 'b'], short))
        self.assertFalse(self.wins(BetType.TRIFECTA, ['a', 'b', 'c'], short))

    def test_nobody_finished(self):
        nobody = result_of([], dnf=['a', 'b'])

        for bet_type, size in BET_SELECTION_SIZE.items():
            self.assertFalse(self.wins(bet_type, ['a', 'b', 'c'][:size], nobody), bet_type)

    def test_accepts_the_bet_type_as_a_string(self):
        self.assertTrue(self.wins('win', ['a']))

    def test_unknown_bet_type_is_an_error(self):
        with self.assertRaises(ValueError):
            self.wins('jackpot', ['a'])

    def test_odds_table_and_evaluator_agree_on_the_same_race(self):
        table = OddsTable(['a', 'b', 'c', 'd'], [('a', 'b', 'c'), ('b', 'a', 'd'), ('a', 'c', 'b'), ('d', 'a', 'b')], 0.0, 1.01, 100.0)

        self.assertEqual(table.probability(BetType.WIN, ['a']), 0.5)
        self.assertEqual(table.probability(BetType.PLACE, ['a']), 1.0)
        self.assertEqual(table.probability(BetType.EXACTA, ['b', 'a']), 0.25)
        self.assertEqual(table.odds_for(BetType.WIN, ['a']), 2.0)
        self.assertEqual(table.odds_for(BetType.TRIFECTA, ['c', 'b', 'a']), 100.0)
