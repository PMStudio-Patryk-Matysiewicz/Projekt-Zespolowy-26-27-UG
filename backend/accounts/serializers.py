from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.functions import Lower
from rest_framework import serializers

from wallet.services import open_wallet

from .models import User

DUPLICATE_EMAIL = 'A user with that e-mail address already exists.'
INVALID_CREDENTIALS = 'Invalid login or password.'
DUPLICATE_DISPLAY_NAME = 'This display name is already taken.'
SHORT_DISPLAY_NAME = 'The display name needs at least 3 characters.'
WRONG_PASSWORD = 'The current password is wrong.'
SAME_PASSWORD = 'The new password must differ from the current one.'
MIN_DISPLAY_NAME = 3
DISPLAY_NAME_CONSTRAINT = 'accounts_user_display_name_ci_unique'


def clean_display_name(value, user=None):
    """Trims and collapses spaces. A name that is left blank is allowed (the ranking then shows the
    username); any other name is at least 3 characters and used by nobody else, as a display name
    or as a username, ignoring case. That keeps one player from posing as another in the ranking."""
    value = ' '.join(value.split())
    if not value:
        return value
    if len(value) < MIN_DISPLAY_NAME:
        raise serializers.ValidationError(SHORT_DISPLAY_NAME)
    lowered = value.lower()
    others = User.objects.exclude(pk=user.pk) if user and user.pk else User.objects.all()
    taken = others.annotate(shown=Lower('display_name'), login=Lower('username')).filter(
        Q(shown=lowered) | Q(login=lowered),
    )
    if taken.exists():
        raise serializers.ValidationError(DUPLICATE_DISPLAY_NAME)
    return value


def is_display_name_clash(error):
    return DISPLAY_NAME_CONSTRAINT in str(error)


class PlayerSerializer(serializers.ModelSerializer):
    balance = serializers.IntegerField(source='wallet.balance', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'display_name', 'balance']
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, style={'input_type': 'password'})
    balance = serializers.IntegerField(source='wallet.balance', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'display_name', 'password', 'balance']
        extra_kwargs = {'email': {'required': True, 'allow_blank': False}}

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(DUPLICATE_EMAIL)
        return value

    def validate_display_name(self, value):
        return clean_display_name(value)

    def validate(self, attrs):
        candidate = User(**{k: v for k, v in attrs.items() if k != 'password'})
        try:
            validate_password(attrs['password'], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                user = User.objects.create_user(**validated_data)
                open_wallet(user)
        except IntegrityError as error:
            if not is_display_name_clash(error):
                raise
            raise serializers.ValidationError({'display_name': [DUPLICATE_DISPLAY_NAME]}) from error
        return user


class LoginSerializer(serializers.Serializer):
    login = serializers.CharField(help_text='Username or e-mail address.')
    password = serializers.CharField(trim_whitespace=False, style={'input_type': 'password'})

    def validate(self, attrs):
        login = attrs['login']
        account = (
            User.objects.filter(username=login).first()
            or User.objects.filter(email__iexact=login).first()
        )
        user = account and authenticate(
            self.context['request'], username=account.username, password=attrs['password'],
        )
        if not user:
            raise serializers.ValidationError(INVALID_CREDENTIALS)
        attrs['user'] = user
        return attrs


class ProfileSerializer(serializers.ModelSerializer):
    balance = serializers.IntegerField(source='wallet.balance', read_only=True)

    class Meta:
        model = User
        fields = ['username', 'display_name', 'date_joined', 'balance']
        read_only_fields = ['username', 'date_joined', 'balance']

    def validate_display_name(self, value):
        return clean_display_name(value, self.instance)

    def update(self, instance, validated_data):
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError as error:
            if not is_display_name_clash(error):
                raise
            raise serializers.ValidationError({'display_name': [DUPLICATE_DISPLAY_NAME]}) from error


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, style={'input_type': 'password'})
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, style={'input_type': 'password'})

    def validate_current_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError(WRONG_PASSWORD)
        return value

    def validate(self, attrs):
        user = self.context['request'].user
        if attrs['new_password'] == attrs['current_password']:
            raise serializers.ValidationError({'new_password': [SAME_PASSWORD]})
        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'new_password': list(exc.messages)}) from exc
        return attrs
