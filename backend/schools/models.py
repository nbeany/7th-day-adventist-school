from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

hex_color = RegexValidator(r'^#[0-9a-fA-F]{6}$', 'Enter a colour like #0d9488.')

class SchoolConfig(models.Model):
    name = models.CharField(max_length=255, default="My School")
    logo = models.ImageField(upload_to='school_logos/', null=True, blank=True)
    primary_color = models.CharField(max_length=7, default="#000000", validators=[hex_color])
    secondary_color = models.CharField(max_length=7, default="#FFFFFF", validators=[hex_color])
    principal_signature = models.ImageField(upload_to='signatures/', null=True, blank=True)
    
    class GradingScale(models.TextChoices):
        PERCENTAGE = 'PERCENTAGE', 'Percentage (0-100)'
        GPA = 'GPA', 'GPA (0.0-4.0)'
        LETTER = 'LETTER', 'Letter Grade (A, B, C...)'
        
    grading_scale = models.CharField(max_length=15, choices=GradingScale.choices, default=GradingScale.PERCENTAGE)

    class MissingScorePolicy(models.TextChoices):
        INCOMPLETE = 'INCOMPLETE', 'Keep the result incomplete until resolved'
        ZERO = 'ZERO', 'Count a missing score as zero'

    missing_score_policy = models.CharField(
        max_length=10, choices=MissingScorePolicy.choices, default=MissingScorePolicy.INCOMPLETE
    )
    pass_mark = models.DecimalField(
        max_digits=5, decimal_places=2, default=50, validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Lowest yearly average (and subject average) that counts as a pass."
    )
    max_failed_subjects = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text="A student failing more subjects than this repeats the year. Empty: only the yearly average counts."
    )
    auto_fee_reminders = models.BooleanField(
        default=False, help_text="Let the daily job remind guardians about unpaid invoices."
    )

    def __str__(self):
        return self.name

    @classmethod
    def current(cls):
        """The school's configuration, or unsaved defaults before setup."""
        return cls.objects.order_by('id').first() or cls()

    @property
    def display_name(self):
        # "My School" is the untouched default.
        return settings.SCHOOL_NAME if self.name in ('', 'My School') else self.name

    @property
    def has_custom_colors(self):
        # The untouched black/white defaults mean "use the built-in theme".
        return (self.primary_color.lower(), self.secondary_color.lower()) != ('#000000', '#ffffff')

class Announcement(models.Model):
    class TargetAudience(models.TextChoices):
        ALL = 'ALL', 'All Community'
        TEACHERS = 'TEACHERS', 'Teachers Only'
        STUDENTS = 'STUDENTS', 'Students Only'
        PARENTS = 'PARENTS', 'Parents Only'

    title = models.CharField(max_length=255)
    content = models.TextField()
    image = models.ImageField(upload_to='announcements/', null=True, blank=True)
    target_audience = models.CharField(max_length=20, choices=TargetAudience.choices, default=TargetAudience.ALL)
    created_by = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='announcements')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title
