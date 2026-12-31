import csv
import io
import secrets
from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from django.db import transaction
from django.db.models import Q
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from core.mixins import ProtectedDestroyMixin
from core.permissions import IsAdmin
from academics.teachers import check_can_delete
from audit.models import AuditLog
from .models import User
from .serializers import CreateUserSerializer, CustomTokenObtainPairSerializer, UserSerializer
from .services import ensure_profile_exists


class BulkUploadThrottle(UserRateThrottle):
    scope = 'bulk_upload'


class PasswordChangeThrottle(UserRateThrottle):
    scope = 'password_change'


class UserViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    protected_hint = 'Deactivate the account (or withdraw the student) instead, which keeps their history.'
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]

    def get_permissions(self):
        # Any authenticated user may change their own password; everything
        # else here (listing/creating/editing accounts, bulk upload) is
        # restricted to admins since it exposes every account's PII and
        # allows setting arbitrary roles.
        if self.action == 'change_password':
            return [permissions.IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        qs = User.objects.all().order_by('username')
        role = self.request.query_params.get('role')
        if role:
            qs = qs.filter(role=role)
        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(username__icontains=search) | Q(first_name__icontains=search) |
                Q(last_name__icontains=search) | Q(email__icontains=search)
            )
        return qs

    def get_serializer_class(self):
        if self.action == 'create':
            return CreateUserSerializer
        return UserSerializer

    def perform_create(self, serializer):
        user = serializer.save()
        ensure_profile_exists(user)

    def perform_update(self, serializer):
        old_role = serializer.instance.role
        new_role = serializer.validated_data.get('role', old_role)
        if serializer.instance == self.request.user and new_role != old_role:
            raise ValidationError({'role': "You can't change your own role."})
        user = serializer.save()
        ensure_profile_exists(user)
        if user.role != old_role:
            AuditLog.objects.log(
                self.request.user, 'user.role_change', object_repr=str(user),
                target_user_id=user.id, old_role=old_role, new_role=user.role
            )

    @transaction.atomic
    def perform_destroy(self, instance):
        if instance == self.request.user:
            raise ValidationError({'error': "You can't delete your own account."})
        if instance.role == 'TEACHER':
            check_can_delete(instance)
        AuditLog.objects.log(
            self.request.user, 'user.delete', object_repr=str(instance),
            target_user_id=instance.id, target_username=instance.username, target_role=instance.role
        )
        instance.delete()

    def _set_active(self, request, is_active):
        user = self.get_object()
        if user == request.user:
            return Response({"error": "You can't deactivate your own account."}, status=status.HTTP_400_BAD_REQUEST)
        user.is_active = is_active
        user.save(update_fields=['is_active'])
        AuditLog.objects.log(
            request.user, 'user.activate' if is_active else 'user.deactivate',
            object_repr=str(user), target_user_id=user.id
        )
        return Response(UserSerializer(user).data)

    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        """Blocks sign-in immediately (tokens already issued stop working
        too) while keeping every record the person has."""
        return self._set_active(request, False)

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        return self._set_active(request, True)

    @action(detail=False, methods=['post'], throttle_classes=[BulkUploadThrottle])
    def bulk_upload(self, request):
        if 'file' not in request.FILES:
            return Response({"error": "No file uploaded."}, status=status.HTTP_400_BAD_REQUEST)

        file = request.FILES['file']
        if not file.name.endswith('.csv'):
            return Response({"error": "File must be a CSV."}, status=status.HTTP_400_BAD_REQUEST)

        MAX_UPLOAD_BYTES = 2 * 1024 * 1024
        if file.size > MAX_UPLOAD_BYTES:
            return Response({"error": "File is too large (max 2MB)."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # utf-8-sig also accepts the invisible marker Excel puts at the
            # start of a "CSV UTF-8" file, which otherwise ends up inside the
            # first column's name.
            decoded_file = file.read().decode('utf-8-sig')
        except UnicodeDecodeError:
            return Response(
                {"error": "The file isn't UTF-8 text. In Excel, save it as 'CSV UTF-8 (Comma delimited)'."},
                status=status.HTTP_400_BAD_REQUEST
            )
        reader = csv.DictReader(io.StringIO(decoded_file))
        missing = {'username', 'email'} - {(name or '').strip() for name in reader.fieldnames or []}
        if missing:
            return Response(
                {"error": f"Missing column(s): {', '.join(sorted(missing))}. The first row must contain the column names."},
                status=status.HTTP_400_BAD_REQUEST
            )

        created = []
        errors = []

        for row_index, row in enumerate(reader, start=1):
            # A short row leaves its missing columns as None.
            values = {(key or '').strip(): (value or '').strip() for key, value in row.items() if isinstance(value, (str, type(None)))}
            username, email = values.get('username'), values.get('email')
            if not username or not email:
                errors.append(f"Row {row_index}: Missing username or email.")
                continue

            # Random per-user password, not a guessable "username123!"
            # pattern. The user must change it on first login.
            temp_password = secrets.token_urlsafe(9)
            user = User(
                username=username,
                email=email,
                first_name=values.get('first_name', ''),
                last_name=values.get('last_name', ''),
                role=(values.get('role') or 'STUDENT').upper(),
                phone_number=values.get('phone_number') or None,
                password=make_password(temp_password),
                must_change_password=True,
            )
            try:
                # Checks the role, email format and duplicate usernames.
                user.full_clean()
            except DjangoValidationError as e:
                errors.append(f"Row {row_index} ({username}): {' '.join(e.messages)}")
                continue
            with transaction.atomic():
                user.save()
                ensure_profile_exists(user)
            created.append({"username": username, "temporary_password": temp_password})

        if created:
            AuditLog.objects.log(
                request.user, 'user.bulk_create', object_repr=f"{len(created)} users",
                usernames=[c['username'] for c in created], error_count=len(errors)
            )

        return Response({
            "message": f"Successfully created {len(created)} users.",
            "created": created,
            "errors": errors
        }, status=status.HTTP_200_OK if not errors else status.HTTP_207_MULTI_STATUS)

    @action(detail=False, methods=['post'], throttle_classes=[PasswordChangeThrottle])
    def change_password(self, request):
        user = request.user

        old_password = request.data.get('old_password')
        new_password = request.data.get('new_password')

        if not old_password or not new_password:
            return Response({"error": "Both old_password and new_password are required."}, status=status.HTTP_400_BAD_REQUEST)

        if not user.check_password(old_password):
            return Response({"error": "Incorrect old password."}, status=status.HTTP_400_BAD_REQUEST)

        if new_password == old_password:
            return Response({"error": "Choose a password you haven't been using."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as e:
            return Response({"error": " ".join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.must_change_password = False
        user.save()
        # The old tokens still say "must change password", and refreshing them
        # copies that along - so hand out new ones.
        refresh = CustomTokenObtainPairSerializer.get_token(user)
        return Response({
            "message": "Password updated successfully.",
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        })

    @action(detail=True, methods=['post'])
    def reset_password(self, request, pk=None):
        """Admin-only: issue a new random temporary password for an account
        that's locked out, forgotten theirs, etc. There's no email delivery
        in this system, so the generated password is returned directly to
        the admin to hand off, and the account is forced to change it on
        next login."""
        user = self.get_object()
        temp_password = secrets.token_urlsafe(9)
        user.set_password(temp_password)
        user.must_change_password = True
        user.save()
        AuditLog.objects.log(
            request.user, 'user.password_reset', object_repr=str(user), target_user_id=user.id
        )
        return Response({"temporary_password": temp_password})
