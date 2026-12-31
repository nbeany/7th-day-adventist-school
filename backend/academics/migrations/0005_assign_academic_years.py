from datetime import date

from django.db import migrations


def forwards(apps, schema_editor):
    Term = apps.get_model('academics', 'Term')
    AcademicYear = apps.get_model('academics', 'AcademicYear')

    # Same August-to-July rule as AcademicYear.for_date().
    for term in Term.objects.filter(academic_year__isnull=True):
        first = term.start_date.year if term.start_date.month >= 8 else term.start_date.year - 1
        year, _ = AcademicYear.objects.get_or_create(
            name=f"{first}/{first + 1}",
            defaults={'start_date': date(first, 8, 1), 'end_date': date(first + 1, 7, 31)}
        )
        term.academic_year = year
        term.save(update_fields=['academic_year'])

    # Several terms could be active at once; keep the latest.
    latest = Term.objects.filter(is_active=True).order_by('-start_date', '-id').first()
    if latest:
        Term.objects.filter(is_active=True).exclude(pk=latest.pk).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [('academics', '0004_academicyear_alter_section_grade_level_and_more')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
