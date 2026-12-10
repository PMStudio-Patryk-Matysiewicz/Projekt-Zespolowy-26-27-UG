from django.db import migrations

# name, speed, stamina, consistency, running style, preferred track. Four horses per style.
HORSES = [
    ('Błyskawica', 88, 62, 70, 'front_runner', 'dry'),
    ('Kaszubski Grom', 84, 66, 75, 'front_runner', 'wet'),
    ('Stary Lis', 76, 74, 82, 'front_runner', 'muddy'),
    ('Złota Podkowa', 80, 70, 68, 'front_runner', 'dry'),
    ('Cień Północy', 78, 86, 72, 'closer', 'muddy'),
    ('Srebrny Szlak', 74, 90, 80, 'closer', 'wet'),
    ('Burza Piaskowa', 82, 80, 64, 'closer', 'dry'),
    ('Mazurski Huragan', 70, 92, 77, 'closer', 'muddy'),
    ('Lord Gdański', 80, 78, 85, 'stalker', 'dry'),
    ('Różana Dama', 77, 82, 88, 'stalker', 'wet'),
    ('Kometa', 85, 72, 66, 'stalker', 'wet'),
    ('Bałtycki Wiatr', 79, 76, 79, 'stalker', 'muddy'),
]


def add_horses(apps, schema_editor):
    Horse = apps.get_model('racing', 'Horse')
    for name, speed, stamina, consistency, style, track in HORSES:
        Horse.objects.get_or_create(
            name=name,
            defaults={
                'speed': speed,
                'stamina': stamina,
                'consistency': consistency,
                'running_style': style,
                'preferred_track': track,
            },
        )


def remove_horses(apps, schema_editor):
    # Horses that already run in a race cannot be deleted (PROTECT), so they stay.
    Horse = apps.get_model('racing', 'Horse')
    Horse.objects.filter(name__in=[h[0] for h in HORSES], entries__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [('racing', '0001_initial')]

    operations = [migrations.RunPython(add_horses, remove_horses)]
