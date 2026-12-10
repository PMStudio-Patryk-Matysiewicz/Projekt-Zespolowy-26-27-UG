from django.contrib import admin

from .models import Bet, BetSelection, Horse, Race, RaceEntry, RaceEvent


@admin.register(Horse)
class HorseAdmin(admin.ModelAdmin):
    list_display = ('name', 'running_style', 'preferred_track', 'speed', 'stamina', 'consistency', 'is_active')
    list_filter = ('running_style', 'preferred_track', 'is_active')
    search_fields = ('name',)


class RaceEntryInline(admin.TabularInline):
    model = RaceEntry
    extra = 0
    fields = ('lane', 'horse', 'day_form', 'win_odds', 'place_odds', 'status', 'final_position', 'finish_time')


@admin.register(Race)
class RaceAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'distance', 'track_condition', 'status', 'created_at', 'finished_at')
    list_filter = ('status', 'track_condition')
    search_fields = ('user__username',)
    inlines = [RaceEntryInline]


@admin.register(RaceEvent)
class RaceEventAdmin(admin.ModelAdmin):
    list_display = ('race', 'race_entry', 'tick', 'type')
    list_filter = ('type',)


class BetSelectionInline(admin.TabularInline):
    model = BetSelection
    extra = 0


@admin.register(Bet)
class BetAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'race', 'bet_type', 'amount', 'odds_at_bet', 'status', 'payout', 'created_at')
    list_filter = ('bet_type', 'status')
    search_fields = ('user__username',)
    inlines = [BetSelectionInline]
