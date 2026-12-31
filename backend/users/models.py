from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class PortalUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # The portal decides what to show from `role`, whose default is
        # STUDENT - without this, `manage.py createsuperuser` produces an
        # administrator who logs in to an empty student dashboard.
        extra_fields.setdefault('role', 'ADMIN')
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin'
        TEACHER = 'TEACHER', 'Teacher'
        PARENT = 'PARENT', 'Parent'
        STUDENT = 'STUDENT', 'Student'
        
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    must_change_password = models.BooleanField(
        default=False,
        help_text="Forces the user to set a new password before using the app further (set on bulk-created accounts)."
    )

    objects = PortalUserManager()

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
