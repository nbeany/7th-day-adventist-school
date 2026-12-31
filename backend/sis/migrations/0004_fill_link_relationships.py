from django.db import migrations
from django.db.models import OuterRef, Subquery


def forwards(apps, schema_editor):
    Relation = apps.get_model('sis', 'StudentGuardianRelation')
    Guardian = apps.get_model('sis', 'GuardianProfile')
    Relation.objects.filter(relationship='').update(relationship=Subquery(
        Guardian.objects.filter(id=OuterRef('guardian_id')).values('relationship_to_student')[:1]
    ))

    # Exactly one primary contact per student: keep the first one marked,
    # or the first guardian when none is.
    seen = set()
    for relation in Relation.objects.order_by('student_id', '-is_primary_contact', 'id'):
        should_be = relation.student_id not in seen
        seen.add(relation.student_id)
        if relation.is_primary_contact != should_be:
            relation.is_primary_contact = should_be
            relation.save(update_fields=['is_primary_contact'])


class Migration(migrations.Migration):
    dependencies = [('sis', '0003_guardian_link_relationship')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
