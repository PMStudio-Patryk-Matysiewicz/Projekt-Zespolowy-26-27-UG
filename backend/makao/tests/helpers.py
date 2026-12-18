from unittest.mock import patch

from blackjack.tests.test_services import make_player
from game_engine.tests.test_makao import rig
from makao.services import get_game, start_game

__all__ = ['make_player', 'start_player_first', 'rig_game']


def start_player_first(user, fee=100, bot_count=1, difficulty='easy'):
    """Start a game in which the player has the first turn (seed 0 modulo the number of players)."""
    with patch('makao.services.secrets.randbits', return_value=0):
        return start_game(user, fee, bot_count, difficulty)


def rig_game(user, hands, top, turn='player', pile=None):
    """Replace the cards of the player's open game with fixed hands, top card and draw pile."""
    session = get_game(user)
    game = rig(hands, top, pile=pile)
    game.turn = game.players.index(turn)
    session.state = {**game.to_dict(), 'fee': session.state['fee']}
    session.save(update_fields=['state'])
    return session
