import django.db.models.functions.text
from django.db import migrations, models


def rename_duplicates(apps, schema_editor):
    """Before the names must be unique: of players who chose the same name (ignoring case) the oldest
    keeps it and the others get their id appended, so no account is left without a name."""
    User = apps.get_model('accounts', 'User')
    seen = {}
    for user in User.objects.exclude(display_name='').order_by('date_joined', 'id'):
        key = user.display_name.lower()
        if key not in seen:
            seen[key] = user.pk
            continue
        suffix = f' {user.pk}'
        user.display_name = user.display_name[: 50 - len(suffix)] + suffix
        user.save(update_fields=['display_name'])
        seen[user.display_name.lower()] = user.pk


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(rename_duplicates, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='user',
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower('display_name'),
                condition=models.Q(('display_name', ''), _negated=True),
                name='accounts_user_display_name_ci_unique',
                violation_error_message='This display name is already taken.',
            ),
        ),
    ]
