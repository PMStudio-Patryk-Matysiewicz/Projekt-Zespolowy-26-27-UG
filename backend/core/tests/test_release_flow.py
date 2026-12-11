"""One player goes through everything v1.0 offers, only through the HTTP endpoints (SCRUM-126).

The other test files check one app at a time. This one checks that the apps work together:
the wallet, the Blackjack table with bots, the races, the history and the ranking
all read and write the same ledger, and the balance at the end matches it to the chip.
"""

from unittest import mock

from django.db.models import Sum
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from blackjack.tests.test_services import stack_shoe
from games.models import GameSession
from racing import services as racing_services
from wallet.models import Transaction, Wallet
from wallet.services import STARTING_POOL

PASSWORD = 'Zaq12wsx!'
# Seats 1 and 2 are bots, the player sits on seat 3. Deal order: seats 1, 2, 3, the dealer up card,
# then seats 1, 2, 3 and the dealer hole card. The bots have 20 and 19, the player 16, the dealer
# 6 + K = 16 and draws the padding 2 to stand on 18.
TWO_BOTS_STAND = ['KH', 'KD', '9H', '6C', 'QH', '9D', '7S', 'KC']
BONUS = 500
BLACKJACK_BET = 100
RACE_BET = 100


class ReleaseFlowTests(APITestCase):
    def setUp(self):
        patcher = mock.patch.object(racing_services, 'ODDS_SIMULATIONS', 100)
        patcher.start()
        self.addCleanup(patcher.stop)

    def balance(self):
        response = self.client.get(reverse('wallet'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.json()['balance']

    def test_a_new_player_registers_plays_both_games_and_the_books_balance(self):
        # Registration logs the player in and opens a wallet with the starting pool.
        response = self.client.post(
            reverse('auth-register'),
            {'username': 'mistrz', 'email': 'mistrz@example.com', 'display_name': 'Mistrz', 'password': PASSWORD},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        self.assertEqual(self.balance(), STARTING_POOL)

        # The daily bonus can be claimed once.
        self.assertEqual(self.client.post(reverse('wallet-bonus')).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(reverse('wallet-bonus')).status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(self.balance(), STARTING_POOL + BONUS)

        # Blackjack against two MEDIUM bots on a fixed deck: the player has 16, the dealer 18.
        opened = self.client.post(
            reverse('blackjack-table'), {'seat': 3, 'bot_count': 2, 'difficulty': 'medium'}, format='json',
        )
        self.assertEqual(opened.status_code, status.HTTP_201_CREATED, opened.content)
        stack_shoe(GameSession.objects.get(status=GameSession.Status.ACTIVE), TWO_BOTS_STAND)
        self.client.post(reverse('blackjack-bet'), {'amount': BLACKJACK_BET}, format='json')
        stood = self.client.post(reverse('blackjack-action', kwargs={'action': 'stand'}), {'hand': 0}, format='json')
        self.assertEqual(stood.json()['hands']['3'][0]['result'], 'loss')
        self.assertEqual(self.client.post(reverse('blackjack-leave')).status_code, status.HTTP_204_NO_CONTENT)

        # A race: two bets on the same horse, then the run pays them.
        race = self.client.post(reverse('racing-race-create'))
        self.assertEqual(race.status_code, status.HTTP_201_CREATED, race.content)
        race_id = race.json()['id']
        entry_id = race.json()['entries'][0]['id']
        for bet_type in ('win', 'place'):
            placed = self.client.post(
                reverse('racing-race-bets', kwargs={'pk': race_id}),
                {'bet_type': bet_type, 'entry': entry_id, 'amount': RACE_BET},
                format='json',
            )
            self.assertEqual(placed.status_code, status.HTTP_201_CREATED, placed.content)
        ran = self.client.post(reverse('racing-race-run', kwargs={'pk': race_id}))
        self.assertEqual(ran.status_code, status.HTTP_200_OK, ran.content)
        self.assertEqual(self.client.post(reverse('racing-race-run', kwargs={'pk': race_id})).status_code, 409)

        # The history lists the round and both bets, and its totals add up.
        history = self.client.get(reverse('history')).json()
        self.assertEqual(history['count'], 3)
        self.assertEqual({entry['game'] for entry in history['results']}, {'blackjack', 'racing'})
        summary = history['summary']
        self.assertEqual(summary['games'], 3)
        self.assertEqual(summary['staked'], BLACKJACK_BET + 2 * RACE_BET)
        self.assertEqual(summary['net'], summary['paid_out'] - summary['staked'])

        # The books balance: the wallet equals the starting pool, the bonus, the stakes and payouts.
        wallet = Wallet.objects.get(user__username='mistrz')
        self.assertEqual(self.balance(), wallet.balance)
        self.assertEqual(wallet.balance, Transaction.objects.filter(wallet=wallet).aggregate(total=Sum('amount'))['total'])
        self.assertEqual(wallet.balance, STARTING_POOL + BONUS + summary['net'])

        # The ranking shows the player with the balance from the books.
        ranking = self.client.get(reverse('leaderboard')).json()
        mine = [row for row in ranking if row['is_current_player']]
        self.assertEqual([(row['display_name'], row['balance']) for row in mine], [('Mistrz', wallet.balance)])

        # After logging out the player's data is closed, the ranking stays public.
        self.client.post(reverse('auth-logout'))
        self.assertIn(self.client.get(reverse('wallet')).status_code, (401, 403))
        self.assertEqual(self.client.get(reverse('leaderboard')).status_code, status.HTTP_200_OK)
