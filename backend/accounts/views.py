from django.contrib.auth import login, logout, update_session_auth_hash
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    LoginSerializer,
    PasswordChangeSerializer,
    PlayerSerializer,
    ProfileSerializer,
    RegisterSerializer,
)


class IsAnonymous(BasePermission):
    message = 'You are already logged in.'

    def has_permission(self, request, view):
        return not request.user.is_authenticated


class EnforceCsrfMixin:
    """DRF checks CSRF only for logged-in users; login and register need it for anonymous ones too."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        SessionAuthentication().enforce_csrf(request)


@extend_schema(
    tags=['auth'],
    summary='Set the CSRF cookie',
    description='Sets the csrftoken cookie. Send its value in the X-CSRFToken header with every POST.',
    responses={204: None},
)
@method_decorator(ensure_csrf_cookie, name='dispatch')
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(
    tags=['auth'],
    summary='Create an account',
    description='Creates the player, opens a wallet with the starting pool of 5,000 chips and logs the player in.',
    responses={201: PlayerSerializer},
)
class RegisterView(EnforceCsrfMixin, generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [IsAnonymous]

    def perform_create(self, serializer):
        user = serializer.save()
        login(self.request, user)


@extend_schema(
    tags=['auth'],
    summary='Log in',
    description='Logs in with a username or e-mail (case-insensitive) and password; starts a session.',
    request=LoginSerializer,
    responses={200: PlayerSerializer},
)
class LoginView(EnforceCsrfMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        login(request, user)
        return Response(PlayerSerializer(user).data)


@extend_schema(tags=['auth'], summary='Log out', request=None, responses={204: None})
class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=['auth'], summary='Current player', responses={200: PlayerSerializer})
class MeView(generics.RetrieveAPIView):
    serializer_class = PlayerSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


@extend_schema(tags=['auth'])
class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_object(self):
        return self.request.user

    @extend_schema(summary='The player profile', responses={200: ProfileSerializer})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary='Change the display name',
        description=(
            'Only `display_name` can be changed. It is trimmed, needs 3 to 50 characters and must be used by '
            'nobody else, as a display name or as a username, ignoring case. An empty value clears it, and '
            'the ranking then shows the username.'
        ),
        responses={200: ProfileSerializer},
    )
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)


@extend_schema(
    tags=['auth'],
    summary='Change the password',
    description=(
        'Needs the current password. The new one must pass the same checks as at registration and differ '
        'from the current one. The player stays logged in on this device.'
    ),
    request=PasswordChangeSerializer,
    responses={204: None},
)
class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save(update_fields=['password'])
        update_session_auth_hash(request, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
