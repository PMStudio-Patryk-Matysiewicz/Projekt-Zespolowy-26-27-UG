from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from blackjack.services import (
    BOT_CHIPS,
    MIN_BET,
    InvalidBots,
    get_table,
    open_table,
    place_bet,
    play_action,
    table_view,
)
from blackjack.tests.test_services import balance, make_player, stack_shoe
from game_engine.qlearning import QTablePolicy
from games.models import GameMove, GameSession
from wallet.services import STARTING_POOL

# Deal order: every seat in seat order, then the dealer, twice. Padding after the list is '2C'.
# Bots on seats 1 and 2 stand on 20 and 19, the player on seat 3 has 16, the dealer 6 + K = 16 -> 18.
BOTS_BEFORE_PLAYER = ['KH', 'KD', '9H', '6C', 'QH', '9D', '7S', 'KC']
# Player on seat 1 has 20, the bot on seat 2 has 12 against a 10 and hits a 9; the dealer stands on 18.
BOT_AFTER_PLAYER = ['KH', '7C', 'KS', 'QH', '5D', '8D', '9S']
# Player on seat 1 has 20, the bot on seat 2 has 11 against a 6 and draws a 2; the dealer 16 -> 18.
BOT_ON_11 = ['KH', '6C', '6D', 'QH', '5C', 'KD', '2H']
DEALER_BLACKJACK = ['9H', 'KH', 'AS', '7C', '8D', 'KD']


def set_bot_chips(session, seat, chips):
    session.refresh_from_db()
    session.state['bots'][seat]['chips'] = chips
    session.save(update_fields=['state'])


def bot_moves(session, seat):
    return list(
        GameMove.objects.filter(game_round__game_session=session, actor=f'bot-{seat}').values_list('action', flat=True),
    )


class OpenTableWithBotsTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def test_bots_take_the_lowest_free_seats_with_their_own_chips(self):
        session = open_table(self.user, 2, bot_count=3, difficulty='medium')

        self.assertEqual((session.bot_count, session.bot_difficulty), (3, 'medium'))
        view = table_view(session)
        self.assertEqual(view['seats'], ['1', '2', '3', '4'])
        self.assertEqual(view['bots'], {s: {'chips': BOT_CHIPS} for s in ('1', '3', '4')})
        self.assertEqual(view['bot_difficulty'], 'medium')

    def test_a_table_without_bots_has_no_difficulty(self):
        session = open_table(self.user, 3)

        self.assertEqual((session.bot_count, session.bot_difficulty), (0, None))
        self.assertEqual(table_view(session)['bots'], {})

    def test_bot_count_and_difficulty_are_validated(self):
        with self.assertRaises(InvalidBots):
            open_table(self.user, 3, bot_count=5)
        with self.assertRaises(InvalidBots):
            open_table(self.user, 3, bot_count=1, difficulty='expert')


class BotTurnTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def test_bots_before_the_player_bet_and_play_on_the_deal(self):
        session = open_table(self.user, 3, bot_count=2)
        stack_shoe(session, BOTS_BEFORE_PLAYER)

        place_bet(self.user, 100)

        view = table_view(get_table(self.user))
        self.assertEqual(view['turn'], {'seat': '3', 'hand': 0})
        self.assertEqual(view['actions'], ['hit', 'stand', 'double'])
        self.assertEqual(view['hands']['1'][0]['bet'], MIN_BET)
        self.assertEqual(view['bots'], {'1': {'chips': BOT_CHIPS - MIN_BET}, '2': {'chips': BOT_CHIPS - MIN_BET}})
        self.assertEqual(bot_moves(session, 1), ['bet', 'stand'])
        self.assertEqual(bot_moves(session, 2), ['bet', 'stand'])

    def test_settlement_pays_the_bots_and_updates_the_count(self):
        session = open_table(self.user, 3, bot_count=2)
        stack_shoe(session, BOTS_BEFORE_PLAYER)
        place_bet(self.user, 100)

        play_action(self.user, 'stand', 0)

        view = table_view(get_table(self.user))
        self.assertEqual(view['phase'], 'settled')
        self.assertEqual([view['hands'][s][0]['result'] for s in ('1', '2', '3')], ['win', 'win', 'loss'])
        self.assertEqual(view['bots'], {'1': {'chips': BOT_CHIPS + MIN_BET}, '2': {'chips': BOT_CHIPS + MIN_BET}})
        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        # K K 9 6 Q 9 7 K and the dealer's 2: -1 -1 0 +1 -1 0 0 -1 +1
        self.assertEqual(get_table(self.user).state['count'], -2)

    def test_a_bot_after_the_player_plays_once_the_player_stands(self):
        session = open_table(self.user, 1, bot_count=1)
        stack_shoe(session, BOT_AFTER_PLAYER)
        place_bet(self.user, 100)

        play_action(self.user, 'stand', 0)

        view = table_view(get_table(self.user))
        self.assertEqual(view['phase'], 'settled')
        self.assertEqual(view['hands']['2'][0]['cards'], ['7C', '5D', '9S'])
        self.assertEqual(bot_moves(session, 2), ['bet', 'hit'])
        self.assertEqual(view['bots']['2']['chips'], BOT_CHIPS + MIN_BET)
        self.assertEqual(balance(self.user), STARTING_POOL + 100)

    def test_a_bot_doubles_on_11_and_pays_the_second_stake_from_its_chips(self):
        session = open_table(self.user, 1, bot_count=1)
        stack_shoe(session, BOT_ON_11)
        place_bet(self.user, 100)

        play_action(self.user, 'stand', 0)

        view = table_view(get_table(self.user))
        self.assertTrue(view['hands']['2'][0]['doubled'])
        self.assertEqual(bot_moves(session, 2), ['bet', 'double'])
        self.assertEqual(view['bots']['2']['chips'], BOT_CHIPS - 2 * MIN_BET)

    def test_a_bot_without_chips_for_a_double_hits_and_leaves_when_broke(self):
        session = open_table(self.user, 1, bot_count=1)
        set_bot_chips(session, '2', MIN_BET)
        stack_shoe(session, BOT_ON_11)
        place_bet(self.user, 100)

        play_action(self.user, 'stand', 0)

        view = table_view(get_table(self.user))
        self.assertEqual(bot_moves(session, 2), ['bet', 'hit', 'stand'])
        self.assertEqual(view['hands']['2'][0]['result'], 'loss')
        self.assertEqual(view['seats'], ['1'])
        self.assertEqual(view['bots'], {})

        stack_shoe(session, ['KH', '6D', 'QH', 'KD'])
        place_bet(self.user, 100)
        self.assertEqual(list(table_view(get_table(self.user))['hands']), ['1'])

    def test_a_dealer_blackjack_on_the_deal_settles_the_bots_too(self):
        session = open_table(self.user, 1, bot_count=1)
        stack_shoe(session, DEALER_BLACKJACK)

        place_bet(self.user, 100)

        view = table_view(get_table(self.user))
        self.assertEqual(view['phase'], 'settled')
        self.assertEqual(view['bots']['2']['chips'], BOT_CHIPS - MIN_BET)
        self.assertEqual(bot_moves(session, 2), ['bet'])

    def test_a_hard_bot_plays_from_the_q_table(self):
        # Basic strategy hits 12 against a 10; this table says stand.
        table = QTablePolicy({'hard:12:10:first': {'hit': -0.3, 'stand': -0.2}})
        session = open_table(self.user, 1, bot_count=1, difficulty='hard')
        stack_shoe(session, BOT_AFTER_PLAYER)
        place_bet(self.user, 100)

        with patch.object(QTablePolicy, 'default', return_value=table):
            play_action(self.user, 'stand', 0)

        view = table_view(get_table(self.user))
        self.assertEqual(view['hands']['2'][0]['cards'], ['7C', '5D'])
        self.assertEqual(bot_moves(session, 2), ['bet', 'stand'])
        self.assertEqual(view['bot_difficulty'], 'hard')


class BotBetTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def bot_bet_at_count(self, difficulty, count):
        session = open_table(self.user, 1, bot_count=1, difficulty=difficulty)
        stack_shoe(session, BOT_AFTER_PLAYER)
        session.refresh_from_db()
        session.state['count'] = count
        session.save(update_fields=['state'])
        place_bet(self.user, 100)
        return table_view(get_table(self.user))['hands']['2'][0]['bet']

    def test_a_medium_bot_raises_the_bet_on_a_high_true_count(self):
        # 107 cards left is about 2 decks, so a running count of +12 is a true count of about 6.
        self.assertEqual(self.bot_bet_at_count('medium', 12), 4 * MIN_BET)

    def test_a_medium_bot_bets_the_minimum_on_a_low_count(self):
        self.assertEqual(self.bot_bet_at_count('medium', -5), MIN_BET)

    def test_a_hard_bot_sizes_the_bet_like_a_medium_one(self):
        self.assertEqual(self.bot_bet_at_count('hard', 12), 4 * MIN_BET)

    def test_an_easy_bot_always_bets_flat(self):
        self.assertEqual(self.bot_bet_at_count('easy', 12), MIN_BET)


class OpenTableWithBotsApiTests(APITestCase):
    def setUp(self):
        self.user = make_player()
        self.client.force_authenticate(self.user)

    def open(self, **data):
        return self.client.post(reverse('blackjack-table'), {'seat': 3, **data}, format='json')

    def test_opens_a_table_with_bots(self):
        response = self.open(bot_count=2, difficulty='medium')

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['seats'], ['1', '2', '3'])
        self.assertEqual(body['bots'], {'1': {'chips': BOT_CHIPS}, '2': {'chips': BOT_CHIPS}})
        self.assertEqual(body['bot_difficulty'], 'medium')

    def test_without_bot_fields_the_player_sits_alone(self):
        body = self.open().json()

        self.assertEqual((body['seats'], body['bots'], body['bot_difficulty']), (['3'], {}, None))

    def test_rejects_too_many_bots_and_an_unknown_difficulty(self):
        for data, field in [({'bot_count': 5}, 'bot_count'), ({'bot_count': 1, 'difficulty': 'expert'}, 'difficulty')]:
            with self.subTest(data=data):
                response = self.open(**data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
        self.assertFalse(GameSession.objects.exists())
