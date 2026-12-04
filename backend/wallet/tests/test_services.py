from django.test import TestCase

from accounts.models import User
from wallet.models import Transaction
from wallet.services import STARTING_POOL, InsufficientFunds, credit, debit, open_wallet

PASSWORD = 'Zaq12wsx!'


class CreditDebitTests(TestCase):
    def setUp(self):
        user = User.objects.create_user('gracz', 'gracz@example.com', PASSWORD)
        self.wallet = open_wallet(user)

    def test_credit_adds_chips_and_records_a_positive_entry(self):
        entry = credit(self.wallet, Transaction.Type.WIN, 700, 'Blackjack: wygrana')

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + 700)
        self.assertEqual((entry.type, entry.amount, entry.balance_after), ('win', 700, STARTING_POOL + 700))
        self.assertEqual(entry.description, 'Blackjack: wygrana')

    def test_debit_takes_chips_and_records_a_negative_entry(self):
        entry = debit(self.wallet, Transaction.Type.BET, 1200, 'Blackjack: zakład')

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL - 1200)
        self.assertEqual((entry.type, entry.amount, entry.balance_after), ('bet', -1200, STARTING_POOL - 1200))

    def test_debit_more_than_the_balance_is_rejected_and_nothing_changes(self):
        with self.assertRaises(InsufficientFunds):
            debit(self.wallet, Transaction.Type.BET, STARTING_POOL + 1)

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL)
        self.assertEqual(self.wallet.transactions.count(), 1)

    def test_debit_of_the_whole_balance_is_allowed(self):
        debit(self.wallet, Transaction.Type.BET, STARTING_POOL)

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 0)

    def test_amount_must_be_positive(self):
        for function in (credit, debit):
            for amount in (0, -5):
                with self.subTest(function=function.__name__, amount=amount), self.assertRaises(ValueError):
                    function(self.wallet, Transaction.Type.REFUND, amount)

        self.assertEqual(self.wallet.transactions.count(), 1)

    def test_description_is_optional(self):
        entry = credit(self.wallet, Transaction.Type.REFUND, 100)

        self.assertEqual(entry.description, '')
