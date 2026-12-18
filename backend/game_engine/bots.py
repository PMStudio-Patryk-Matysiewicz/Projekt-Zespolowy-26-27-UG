from enum import StrEnum

from .blackjack import Action
from .cards import Card, Rank


class Difficulty(StrEnum):
    EASY = 'easy'
    MEDIUM = 'medium'
    HARD = 'hard'


class BasicStrategy:
    """Textbook blackjack decisions for a six-deck, dealer-soft-17 table."""

    @staticmethod
    def _cards(hand):
        if hasattr(hand, 'cards'):
            return list(hand.cards)
        if isinstance(hand, dict):
            return [Card.from_code(code) for code in hand.get('cards', [])]
        if isinstance(hand, (list, tuple)):
            return [card if isinstance(card, Card) else Card.from_code(card) for card in hand]
        raise TypeError('hand must be a BlackjackHand, card list, or view hand.')

    @staticmethod
    def _upcard_value(card):
        if isinstance(card, dict):
            card = card.get('cards', [None])[0]
        if isinstance(card, Card):
            rank = card.rank
        elif isinstance(card, str):
            rank = Card.from_code(card).rank
        elif isinstance(card, int):
            return card
        else:
            rank = card
        if rank in (Rank.JACK, Rank.QUEEN, Rank.KING, Rank.TEN):
            return 10
        if rank == Rank.ACE:
            return 11
        return int(rank.value)

    @classmethod
    def choose_action(cls, hand, dealer_upcard, legal_actions=None):
        cards = cls._cards(hand)
        dealer = cls._upcard_value(dealer_upcard)
        legal = set(legal_actions or (Action.HIT, Action.STAND, Action.DOUBLE, Action.SPLIT))
        legal = {Action(action) if not isinstance(action, Action) else action for action in legal}

        pair_action = cls._pair_action(cards, dealer)
        if pair_action and pair_action in legal:
            return pair_action

        action = cls._soft_action(cards, dealer) or cls._hard_action(cards, dealer)

        if action == Action.DOUBLE and Action.DOUBLE not in legal:
            # Doubling is only allowed on two cards. Chart: "double, otherwise stand" for soft 18 and up, else hit.
            soft_stand = cls._is_soft(cards) and cls._total(cards) >= 18
            action = Action.STAND if soft_stand else Action.HIT

        if action not in legal:
            action = Action.STAND if Action.STAND in legal else Action.HIT
        return action

    action = choose_action

    @classmethod
    def choose_move(cls, hand, dealer_upcard, legal_moves=None):
        return cls.choose_action(hand, dealer_upcard, legal_moves)

    @classmethod
    def _pair_action(cls, cards, dealer):
        if len(cards) != 2:
            return None
        ranks = [card.rank for card in cards]
        if ranks[0] not in ranks or cls._point(ranks[0]) != cls._point(ranks[1]):
            return None

        points = cls._point(ranks[0])
        if points == 11:
            return Action.SPLIT
        if points == 10:
            return None
        if points == 9:
            return Action.SPLIT if dealer in (2, 3, 4, 5, 6, 8, 9) else None
        if points == 8:
            return Action.SPLIT
        if points == 7:
            return Action.SPLIT if dealer in range(2, 8) else None
        if points == 6:
            return Action.SPLIT if dealer in range(2, 7) else None
        if points == 5:
            return None
        if points == 4:
            return Action.SPLIT if dealer in (5, 6) else None
        if points in (2, 3):
            return Action.SPLIT if dealer in range(2, 8) else None
        return None

    @classmethod
    def _hard_action(cls, cards, dealer):
        total = cls._total(cards)
        if total <= 8:
            return Action.HIT
        if total == 9:
            return Action.DOUBLE if dealer in (3, 4, 5, 6) else Action.HIT
        if total == 10:
            return Action.DOUBLE if dealer in range(2, 10) else Action.HIT
        if total == 11:
            return Action.DOUBLE if dealer in range(2, 11) else Action.HIT
        if total == 12:
            return Action.STAND if dealer in (4, 5, 6) else Action.HIT
        if 13 <= total <= 16:
            return Action.STAND if dealer in range(2, 7) else Action.HIT
        return Action.STAND

    @classmethod
    def _is_soft(cls, cards):
        """True when an ace still counts as 11, so the hand cannot bust on the next card."""
        aces = sum(card.rank == Rank.ACE for card in cards)
        if not aces:
            return False
        low_total = sum(1 if card.rank == Rank.ACE else min(cls._point(card.rank), 10) for card in cards)
        return low_total + 10 <= 21

    @classmethod
    def _soft_action(cls, cards, dealer):
        if not cls._is_soft(cards):
            return None
        total = cls._total(cards)
        if total == 12:
            return Action.HIT  # A,A that cannot be split
        if total < 13 or total > 20:
            return None
        if total in (13, 14):
            return Action.DOUBLE if dealer in (5, 6) else Action.HIT
        if total in (15, 16):
            return Action.DOUBLE if dealer in (4, 5, 6) else Action.HIT
        if total == 17:
            return Action.DOUBLE if dealer in (3, 4, 5, 6) else Action.HIT
        if total == 18:
            if dealer in (3, 4, 5, 6):
                return Action.DOUBLE
            if dealer in (2, 7, 8):
                return Action.STAND
            return Action.HIT
        return Action.STAND

    @staticmethod
    def _point(rank):
        if rank == Rank.ACE:
            return 11
        if rank in (Rank.JACK, Rank.QUEEN, Rank.KING):
            return 10
        return int(rank.value)

    @classmethod
    def _total(cls, cards):
        aces = sum(card.rank == Rank.ACE for card in cards)
        total = sum(10 if card.rank in (Rank.JACK, Rank.QUEEN, Rank.KING) else
                    11 if card.rank == Rank.ACE else int(card.rank.value)
                    for card in cards)
        while total > 21 and aces:
            total -= 10
            aces -= 1
        return total


class HiLoCounter:
    def __init__(self, running_count=0):
        self.running_count = running_count

    def observe(self, card):
        if isinstance(card, str):
            card = Card.from_code(card)
        if card.rank in (Rank.TWO, Rank.THREE, Rank.FOUR, Rank.FIVE, Rank.SIX):
            self.running_count += 1
        elif card.rank in (Rank.TEN, Rank.JACK, Rank.QUEEN, Rank.KING, Rank.ACE):
            self.running_count -= 1

    on_card_revealed = observe
    observe_card = observe

    def reset(self):
        self.running_count = 0

    on_shuffle = reset

    def true_count(self, decks_remaining):
        if decks_remaining <= 0:
            return 0.0
        return self.running_count / decks_remaining


class BlackjackBot:
    def __init__(self, difficulty=Difficulty.EASY, policy=None, min_bet=10, bet_spread=4):
        try:
            self.difficulty = Difficulty(difficulty)
        except ValueError:
            raise ValueError("difficulty must be 'easy', 'medium' or 'hard'") from None
        if policy is None and self.difficulty == Difficulty.HARD:
            from .qlearning import QTablePolicy

            policy = QTablePolicy.default()
        self.policy = policy or BasicStrategy()
        self.min_bet = min_bet
        self.bet_spread = bet_spread
        self.counter = HiLoCounter()

    def choose_bet(self, view=None, chips=None):
        if self.difficulty == Difficulty.EASY:
            return min(self.min_bet, chips) if chips is not None else self.min_bet

        decks_remaining = self._decks_remaining(view)
        true_count = self.counter.true_count(decks_remaining)
        if true_count <= 1:
            units = 1
        elif true_count >= self.bet_spread:
            units = self.bet_spread
        else:
            units = int(true_count)
        bet = self.min_bet * units
        return min(bet, chips) if chips is not None else bet

    def _decks_remaining(self, view):
        if not isinstance(view, dict):
            return 6.0
        shoe = view.get('shoe', {})
        remaining = shoe.get('remaining')
        decks = shoe.get('decks')
        if remaining is not None and decks is not None:
            return max(remaining / 52, 0.25)
        if remaining is not None:
            return max(remaining / 52, 0.25)
        return 6.0

    def observe(self, card):
        self.counter.observe(card)

    def choose_action(self, hand, dealer_upcard=None, legal_actions=None):
        if dealer_upcard is None and isinstance(hand, dict):
            dealer_upcard = hand.get('dealer_upcard')
            dealer = hand.get('dealer', {})
            dealer_cards = dealer.get('cards', []) if isinstance(dealer, dict) else []
            if dealer_upcard is None and dealer_cards:
                dealer_upcard = dealer_cards[0]
        if isinstance(hand, dict) and 'hands' in hand:
            hand_view = hand
            turn = hand_view.get('turn')
            seat = turn.get('seat') if isinstance(turn, dict) else hand_view.get('seat')
            seat_hands = hand_view.get('hands', {})
            if seat is not None:
                hands = seat_hands.get(seat) or seat_hands.get(str(seat)) or []
            else:
                hands = next(iter(seat_hands.values()), [])
            hand = hands[turn.get('hand', 0)] if isinstance(turn, dict) and hands else {}
            dealer_upcard = hand_view.get('dealer', {}).get('cards', [None])[0]
            legal_actions = hand_view.get('actions', legal_actions)
        if hasattr(self.policy, 'choose_action'):
            result = self.policy.choose_action(hand, dealer_upcard, legal_actions)
        else:
            result = self.policy.action(hand, dealer_upcard, legal_actions)
        return result

    def choose_move(self, view, legal_moves=None):
        return self.choose_action(view, legal_actions=legal_moves)


BasicStrategyBot = BasicStrategy
TextbookPolicy = BasicStrategy
CardCounter = HiLoCounter
HiLoBettingBot = BlackjackBot
BotDifficulty = Difficulty
