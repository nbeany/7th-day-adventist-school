from django.db import models
from django.conf import settings
from academics.models import AcademicYear, Section, Term

class StudentProfile(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        WITHDRAWN = 'WITHDRAWN', 'Withdrawn'
        GRADUATED = 'GRADUATED', 'Graduated'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='student_profile')
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=[('M', 'Male'), ('F', 'Female'), ('O', 'Other')], null=True, blank=True)
    address = models.TextField(blank=True)
    medical_notes = models.TextField(blank=True)
    admission_date = models.DateField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    left_on = models.DateField(null=True, blank=True)
    leaving_reason = models.TextField(blank=True)

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name} ({self.user.username})"

class GuardianProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='guardian_profile')
    relationship_to_student = models.CharField(max_length=50, blank=True)
    emergency_contact_number = models.CharField(max_length=20, blank=True)
    occupation = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name}"

class StudentGuardianRelation(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='guardian_relations')
    guardian = models.ForeignKey(GuardianProfile, on_delete=models.CASCADE, related_name='student_relations')
    # On the link, not the guardian: someone can be one child's mother and
    # another's aunt.
    relationship = models.CharField(max_length=50, blank=True)
    is_primary_contact = models.BooleanField(default=False)

    class Meta:
        unique_together = ('student', 'guardian')

    def __str__(self):
        return f"{self.guardian} -> {self.student}"

class StudentEnrollment(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='enrollments')
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name='enrolled_students')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='enrollments')
    enrollment_date = models.DateField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=[('ACTIVE', 'Active'), ('DROPPED', 'Withdrawn'), ('COMPLETED', 'Completed')], default='ACTIVE')

    class Meta:
        unique_together = ('student', 'section', 'term')

    def __str__(self):
        return f"{self.student} in {self.section.name} ({self.term.name})"


class AcademicDecision(models.Model):
    """The year-end outcome for a student: promoted, repeating or graduated."""
    class Decision(models.TextChoices):
        PROMOTED = 'PROMOTED', 'Promoted'
        REPEATED = 'REPEATED', 'Repeats the year'
        GRADUATED = 'GRADUATED', 'Graduated'

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='decisions')
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name='decisions')
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name='decisions')
    average = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    decision = models.CharField(max_length=10, choices=Decision.choices)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    decided_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('student', 'academic_year')

    def __str__(self):
        return f"{self.student} - {self.academic_year}: {self.get_decision_display()}"
