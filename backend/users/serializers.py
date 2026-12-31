from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password
from core.people import normalize_phone
from .models import User

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'phone_number', 'must_change_password', 'is_active']
        read_only_fields = ['id', 'must_change_password', 'is_active']

    def validate_phone_number(self, value):
        # Same form as registration, so phone search keeps finding them.
        return normalize_phone(value) or value

class CreateUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'phone_number', 'password']
        read_only_fields = ['id']

    def validate(self, attrs):
        password = attrs['password']
        try:
            validate_password(password, user=User(**{k: v for k, v in attrs.items() if k != 'password'}))
        except DjangoValidationError as e:
            raise serializers.ValidationError({'password': e.messages})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        # Someone else typed this password, so the owner replaces it.
        user = User(**validated_data, must_change_password=True)
        user.set_password(password)
        user.save()
        return user

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['first_name'] = user.first_name
        token['role'] = user.role
        token['must_change_password'] = user.must_change_password
        return token


class PortalTokenRefreshSerializer(TokenRefreshSerializer):
    """
    Swaps a refresh token for a new pair, once. The account is looked up
    again each time, so a deactivated account or an old password can't be
    kept alive, and a changed role takes effect.
    """

    def validate(self, attrs):
        old = RefreshToken(attrs['refresh'])  # refuses expired and used tokens
        user = User.objects.filter(id=old[api_settings.USER_ID_CLAIM], is_active=True).first()
        if user is None or old.get(api_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(user.password):
            raise AuthenticationFailed('Please sign in again.')
        old.blacklist()
        new = CustomTokenObtainPairSerializer.get_token(user)
        return {'access': str(new.access_token), 'refresh': str(new)}
