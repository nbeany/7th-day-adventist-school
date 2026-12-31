import re
import secrets

from django.contrib.auth import get_user_model


def ensure_profile_exists(user):
    from sis.models import StudentProfile, GuardianProfile
    if user.role == 'STUDENT':
        StudentProfile.objects.get_or_create(user=user)
    elif user.role == 'PARENT':
        GuardianProfile.objects.get_or_create(user=user)


def _username_for(first_name, last_name):
    """first.last, with a number added when somebody already has it."""
    parts = [re.sub(r'\W', '', name.lower()) for name in (first_name, last_name)]
    base = '.'.join(p for p in parts if p)[:140] or 'user'
    taken = {
        name.lower() for name in
        get_user_model().objects.filter(username__istartswith=base).values_list('username', flat=True)
    }
    username, number = base, 2
    while username in taken:
        username, number = f'{base}{number}', number + 1
    return username


def create_account(role, first_name, last_name, **fields):
    """The user, and the sign-in details to hand over (shown only once)."""
    password = secrets.token_urlsafe(9)
    user = get_user_model()(
        username=_username_for(first_name, last_name), role=role, first_name=first_name, last_name=last_name,
        must_change_password=True, **fields
    )
    user.set_password(password)
    user.save()
    return user, {
        'name': user.get_full_name(), 'role': user.get_role_display(),
        'username': user.username, 'temporary_password': password,
    }
