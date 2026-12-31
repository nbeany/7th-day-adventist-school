from django.conf import settings
from django.db import models
from sis.models import StudentProfile
from academics.models import Subject, Section, Term

class Assignment(models.Model):
    name = models.CharField(max_length=200)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='assignments')
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name='assignments')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='assignments')
    max_score = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    weight = models.DecimalField(max_digits=4, decimal_places=2, default=1.0, help_text="Weight for grade aggregation (e.g. 0.30 = 30%)")
    date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['-date', 'name']

    def __str__(self):
        return f"{self.name} ({self.subject.name} - {self.section.name})"

class Grade(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='grades')
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name='grades')
    # Empty only for an excused student.
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    is_excused = models.BooleanField(default=False, help_text="Leave this assignment out of the student's average.")
    comment = models.TextField(blank=True)

    class Meta:
        unique_together = ('student', 'assignment')

    def __str__(self):
        return f"{self.student} - {self.assignment.name}: {self.score}/{self.assignment.max_score}"

class TermGrade(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='term_grades')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='term_grades')
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name='term_grades')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='term_grades')
    # Empty while the result is incomplete (a score is still missing).
    final_score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    letter_grade = models.CharField(max_length=5, blank=True)
    teacher_comment = models.TextField(blank=True)

    class Meta:
        unique_together = ('student', 'subject', 'term')

    def __str__(self):
        return f"{self.student} - {self.subject.name} ({self.term.name}): {self.final_score} ({self.letter_grade})"


class ResultPublication(models.Model):
    """
    State of one class's results for one term. Locked: scores can no longer
    change. Published: students and parents can see term results and report
    cards. No row means open and unpublished.
    """
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='result_publications')
    term = models.ForeignKey(Term, on_delete=models.CASCADE, related_name='result_publications')
    is_locked = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('section', 'term')

    def __str__(self):
        return f"{self.section} - {self.term}"


class ConductRecord(models.Model):
    """The homeroom teacher's conduct mark and general remark for a term."""
    CONDUCT_CHOICES = [
        ('A', 'Excellent'),
        ('B', 'Very good'),
        ('C', 'Good'),
        ('D', 'Needs improvement'),
    ]

    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='conduct_records')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='conduct_records')
    conduct = models.CharField(max_length=1, choices=CONDUCT_CHOICES, blank=True)
    remark = models.TextField(blank=True)

    class Meta:
        unique_together = ('student', 'term')

    def __str__(self):
        return f"{self.student} - {self.term}: {self.conduct}"
