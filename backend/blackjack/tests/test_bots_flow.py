"""Whole rounds with bots, played through the HTTP endpoints on a fixed deck (SCRUM-100).

test_bots.py checks the pieces of the bot logic one service call at a time. These tests play the
table the way the frontend does: open it, bet, act, read the table again, leave.
"""

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from blackjack.services import BOT_CHIPS, MIN_BET
from blackjack.tests.test_bots import set_bot_chips
from blackjack.tests.test_services import balance, make_player, stack_shoe
from games.models import GameMove, GameRound, GameSession
from wallet.models import Transaction
from wallet.services import STARTING_POOL

TABLE = reverse('blackjack-table')
BET = reverse('blackjack-bet')
LEAVE = reverse('blackjack-leave')
STAND = reverse('blackjack-action', kwargs={'action': 'stand'})

# Seats 1 and 2 are bots, the player is on seat 3. Deal order: seats 1, 2, 3, the dealer up card,
# then seats 1, 2, 3 and the dealer hole card. The bots stand on 20 and 19, the player has 16,
# the dealer has 6 + K = 16 and draws the padding 2 to stand on 18.
TWO_BOTS_STAND = ['KH', 'KD', '9H', '6C', 'QH', '9D', '7S', 'KC']
# Seat 1 is a bot, the player is on seat 3. The bot has 16 against a king, hits and busts on the
# queen; the player has 18 against the dealer's 17.
BOT_BUSTS = ['KH', '9D', 'KC', '6S', '9C', '7D', 'QD']


class BotTableFlowTests(APITestCase):
    def setUp(self):
        self.user = make_player()
        self.client.force_authenticate(self.user)

    def open(self, bot_count, difficulty='medium'):
        response = self.client.post(TABLE, {'seat': 3, 'bot_count': bot_count, 'difficulty': difficulty}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        return GameSession.objects.get(user=self.user, status=GameSession.Status.ACTIVE)

    def bet(self, amount=100):
        response = self.client.post(BET, {'amount': amount}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        return response.json()

    def stand(self):
        response = self.client.post(STAND, {'hand': 0}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        return response.json()

    def test_a_full_round_with_two_medium_bots_on_a_fixed_deck(self):
        session = self.open(bot_count=2)
        stack_shoe(session, TWO_BOTS_STAND)

        dealt = self.bet()

        self.assertEqual(dealt['phase'], 'player_turns')
        self.assertEqual(dealt['seats'], ['1', '2', '3'])
        self.assertEqual(dealt['turn'], {'seat': '3', 'hand': 0})
        self.assertEqual(dealt['hands']['1'][0]['cards'], ['KH', 'QH'])
        self.assertEqual(dealt['hands']['2'][0]['cards'], ['KD', '9D'])
        self.assertEqual(dealt['bot_difficulty'], 'medium')

        settled = self.stand()

        self.assertEqual(settled['phase'], 'settled')
        self.assertEqual(settled['dealer']['total'], 18)
        self.assertEqual([settled['hands'][s][0]['result'] for s in ('1', '2', '3')], ['win', 'win', 'loss'])
        self.assertEqual(settled['bots'], {s: {'chips': BOT_CHIPS + MIN_BET} for s in ('1', '2')})
        self.assertEqual(settled['balance'], STARTING_POOL - 100)

        # Reloading the table gives the same picture, so nothing lives only in the response.
        reloaded = self.client.get(TABLE)
        self.assertEqual(reloaded.status_code, status.HTTP_200_OK)
        self.assertEqual(reloaded.json(), settled)

    def test_the_history_and_the_ledger_hold_only_the_player_money(self):
        session = self.open(bot_count=2)
        stack_shoe(session, TWO_BOTS_STAND)
        self.bet()
        self.stand()

        moves = GameMove.objects.filter(game_round__game_session=session)
        self.assertEqual(moves.filter(actor='bot-1').count(), 2)
        self.assertEqual(moves.filter(actor='bot-2').count(), 2)
        self.assertEqual(list(moves.filter(actor='bot-1').values_list('action', flat=True)), ['bet', 'stand'])
        # The player has one bet and no payout; the bots never touch a wallet.
        self.assertEqual(Transaction.objects.filter(wallet__user=self.user).count(), 2)
        self.assertEqual(Transaction.objects.exclude(wallet__user=self.user).count(), 0)
        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        game_round = GameRound.objects.get(game_session=session)
        self.assertEqual((game_round.stake, game_round.payout, game_round.result), (100, 0, 'loss'))

    def test_a_bot_that_runs_out_of_chips_leaves_and_the_game_goes_on(self):
        session = self.open(bot_count=1)
        set_bot_chips(session, '1', MIN_BET)
        stack_shoe(session, BOT_BUSTS)

        self.bet()
        settled = self.stand()

        self.assertEqual(settled['hands']['1'][0]['result'], 'loss')
        self.assertEqual(settled['hands']['3'][0]['result'], 'win')
        self.assertEqual((settled['seats'], settled['bots']), (['3'], {}))

        # The next round is played by the player alone, and the leaving bot does not come back.
        stack_shoe(session, ['KH', '6D', 'QH', 'KD'])
        second = self.bet()
        self.assertEqual(second['round_no'], 2)
        self.assertEqual(list(second['hands']), ['3'])
        self.assertEqual(second['bots'], {})

    def test_a_table_opened_after_leaving_starts_with_fresh_bots(self):
        session = self.open(bot_count=1, difficulty='easy')
        set_bot_chips(session, '1', 40)

        self.assertEqual(self.client.post(LEAVE).status_code, status.HTTP_204_NO_CONTENT)
        self.open(bot_count=1, difficulty='easy')

        table = self.client.get(TABLE).json()
        self.assertEqual(table['bots'], {'1': {'chips': BOT_CHIPS}})
        self.assertEqual(table['round_no'], 0)
