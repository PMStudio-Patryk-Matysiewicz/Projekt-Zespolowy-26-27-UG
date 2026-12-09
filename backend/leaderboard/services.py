from wallet.models import Wallet

TOP_LIMIT = 20


def top_players(limit=TOP_LIMIT, current_user=None):
    """Players with the most chips, best first. Equal balances keep the order of account creation.

    Rows are built from one query over wallets; inactive accounts are left out. `current_user` only
    marks that player's row, it never changes who is on the list.
    """
    wallets = (
        Wallet.objects.filter(user__is_active=True)
        .select_related('user')
        .order_by('-balance', 'id')[:limit]
    )
    current_id = current_user.pk if current_user is not None and current_user.is_authenticated else None
    return [
        {
            'rank': rank,
            'display_name': wallet.user.display_name or wallet.user.username,
            'balance': wallet.balance,
            'is_current_player': wallet.user_id == current_id,
        }
        for rank, wallet in enumerate(wallets, start=1)
    ]
