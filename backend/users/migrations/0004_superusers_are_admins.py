from django.db import migrations


def forwards(apps, schema_editor):
    # Superusers made before create_superuser set the role are STUDENTs.
    apps.get_model('users', 'User').objects.filter(is_superuser=True, role='STUDENT').update(role='ADMIN')


class Migration(migrations.Migration):
    dependencies = [('users', '0003_alter_user_managers')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
