from django.db import migrations


def forwards(apps, schema_editor):
    # Families could already see every computed result, so keep those visible.
    TermGrade = apps.get_model('grades', 'TermGrade')
    ResultPublication = apps.get_model('grades', 'ResultPublication')
    for section_id, term_id in TermGrade.objects.order_by().values_list('section_id', 'term_id').distinct():
        ResultPublication.objects.get_or_create(
            section_id=section_id, term_id=term_id, defaults={'is_published': True}
        )


class Migration(migrations.Migration):
    dependencies = [('grades', '0002_grade_is_excused_alter_assignment_section_and_more')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
