from datetime import date

from django.core.exceptions import ValidationError
from django.db import models, transaction


class AcademicYear(models.Model):
    """Groups the terms/semesters whose results make up one yearly average."""
    name = models.CharField(max_length=50, unique=True) # e.g. "2026/2027"
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta:
        ordering = ['-start_date']

    def __str__(self):
        return self.name

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({'end_date': 'The end date must be after the start date.'})

    @classmethod
    def for_date(cls, day):
        """The year containing `day`, created (August to July) if missing."""
        existing = cls.objects.filter(start_date__lte=day, end_date__gte=day).first()
        if existing:
            return existing
        first = day.year if day.month >= 8 else day.year - 1
        year, _ = cls.objects.get_or_create(
            name=f"{first}/{first + 1}",
            defaults={'start_date': date(first, 8, 1), 'end_date': date(first + 1, 7, 31)}
        )
        return year


class Term(models.Model):
    name = models.CharField(max_length=100) # e.g. "Semester 1", "Term 1"
    # Filled in from start_date when left empty, see save().
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, null=True, blank=True, related_name='terms')
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    def clean(self):
        if not (self.start_date and self.end_date):
            return
        if self.end_date <= self.start_date:
            raise ValidationError({'end_date': 'The end date must be after the start date.'})
        overlapping = Term.objects.exclude(pk=self.pk).filter(
            start_date__lte=self.end_date, end_date__gte=self.start_date
        ).first()
        if overlapping:
            raise ValidationError({'start_date': f'These dates overlap with "{overlapping.name}".'})

    def save(self, *args, **kwargs):
        if self.academic_year_id is None:
            self.academic_year = AcademicYear.for_date(self._meta.get_field('start_date').to_python(self.start_date))
        with transaction.atomic():
            super().save(*args, **kwargs)
            # Only one term is ever the current one.
            if self.is_active:
                Term.objects.exclude(pk=self.pk).filter(is_active=True).update(is_active=False)


class GradeLevel(models.Model):
    name = models.CharField(max_length=50) # e.g. "Grade 9", "Grade 10"
    level_order = models.IntegerField(help_text="Order of the grade level")

    def __str__(self):
        return self.name

class Subject(models.Model):
    name = models.CharField(max_length=100) # e.g. "Mathematics", "English"
    code = models.CharField(max_length=20, blank=True, null=True)

    def __str__(self):
        return self.name

class Section(models.Model):
    name = models.CharField(max_length=50) # e.g. "Section A", "Section B"
    grade_level = models.ForeignKey(GradeLevel, on_delete=models.PROTECT, related_name="sections")
    homeroom_teacher = models.OneToOneField('users.User', on_delete=models.SET_NULL, null=True, blank=True, limit_choices_to={'role': 'TEACHER'}, related_name='homeroom_section')
    
    def __str__(self):
        return f"{self.grade_level.name} - {self.name}"

class SubjectTeacher(models.Model):
    teacher = models.ForeignKey('users.User', on_delete=models.CASCADE, limit_choices_to={'role': 'TEACHER'})
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    section = models.ForeignKey(Section, on_delete=models.CASCADE)

    class Meta:
        unique_together = ('teacher', 'subject', 'section')

    def __str__(self):
        return f"{self.teacher.username} - {self.subject.name} - {self.section.name}"
