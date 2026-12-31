from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from academics.models import GradeLevel, Section, Term
from audit.models import AuditLog
from core.people import normalize_phone
from .models import GuardianProfile, StudentEnrollment, StudentGuardianRelation, StudentProfile

User = get_user_model()
MUM = {'first_name': 'Tigist', 'last_name': 'Haile', 'phone_number': '0911 22 33 44', 'relationship': 'Mother'}


class RegistrationTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', password='x', role='ADMIN')
        self.term = Term.objects.create(name='S1', start_date='2026-09-01', end_date='2027-01-31', is_active=True)
        self.section = Section.objects.create(name='5A', grade_level=GradeLevel.objects.create(name='G5', level_order=5))
        self.client.force_authenticate(self.admin)

    def post(self, url, data, expect=201):
        resp = self.client.post(f'/api/{url}', data, format='json')
        self.assertEqual(resp.status_code, expect, resp.data)
        return resp.data

    def register(self, expect=201, guardians=(MUM,), **student):
        return self.post('students/register_family/', {
            'first_name': 'Abel', 'last_name': 'Bekele', 'section_id': self.section.id, 'guardians': list(guardians), **student
        }, expect)

    def counts(self):
        return StudentProfile.objects.count(), GuardianProfile.objects.count(), User.objects.count()

    def test_one_step_creates_everything_and_the_accounts_work(self):
        body = self.register()
        self.assertEqual([(a['role'], a['username']) for a in body['accounts']], [('Student', 'abel.bekele'), ('Parent', 'tigist.haile')])
        student = StudentProfile.objects.get(id=body['student_id'])
        link = student.guardian_relations.get()
        self.assertEqual((link.relationship, link.is_primary_contact), ('Mother', True))
        self.assertEqual(link.guardian.user.phone_number, '+251911223344')
        self.assertEqual(student.enrollments.get().term, self.term)
        self.client.force_authenticate(None)
        for account in body['accounts']:
            self.assertTrue(User.objects.get(username=account['username']).must_change_password)
            self.assertEqual(self.client.post('/api/token/', {
                'username': account['username'], 'password': account['temporary_password']
            }).status_code, 200)

    def test_passwords_never_reach_the_audit_log(self):
        accounts = self.register()['accounts']
        logged = ' '.join(f'{e.object_repr} {e.details}' for e in AuditLog.objects.all())
        for account in accounts:
            self.assertNotIn(account['temporary_password'], logged)

    def test_same_name_gets_the_next_username(self):
        self.register(guardians=[])
        self.assertEqual(self.register(guardians=[])['accounts'][0]['username'], 'abel.bekele2')

    def test_a_sibling_links_to_the_same_guardian(self):
        self.register()
        guardian = GuardianProfile.objects.get()
        body = self.register(first_name='Sara', guardians=[{'guardian_id': guardian.id, 'relationship': 'Aunt'}])
        self.assertEqual(len(body['accounts']), 1)
        self.assertEqual(list(guardian.student_relations.order_by('id').values_list('relationship', flat=True)), ['Mother', 'Aunt'])

    def test_nothing_is_saved_when_any_part_is_wrong(self):
        before = self.counts()
        self.register(400, guardians=[MUM, {'first_name': 'Dad', 'last_name': 'X', 'phone_number': '12', 'relationship': 'Father'}])
        self.register(400, guardians=[{**MUM, 'relationship': ''}])
        self.register(400, guardians=[MUM, {**MUM, 'first_name': 'Same phone'}])
        self.register(400, section_id=9999)
        Term.objects.update(is_active=False)
        self.register(400)
        self.assertEqual(self.counts(), before)
        self.assertEqual(StudentEnrollment.objects.count(), 0)

    def test_a_known_phone_is_caught_in_any_format_unless_confirmed(self):
        self.register()
        dad = {'first_name': 'Bekele', 'last_name': 'Alemu', 'phone_number': '+251 911-223344', 'relationship': 'Father'}
        self.assertEqual(self.register(400, first_name='Sara', guardians=[dad])['code'], 'shared_phone')
        self.register(first_name='Sara', guardians=[{**dad, 'allow_shared_phone': True}])

    def test_registering_the_same_child_twice_asks_first(self):
        self.register(guardians=[], date_of_birth='2015-02-01')
        self.assertEqual(self.register(400, guardians=[], date_of_birth='2015-02-01')['code'], 'duplicate_student')
        self.register(guardians=[], date_of_birth='2015-02-01', allow_duplicate=True)

    def test_always_exactly_one_primary_contact(self):
        dad = {'first_name': 'Bekele', 'last_name': 'Alemu', 'phone_number': '0922334455', 'relationship': 'Father', 'is_primary_contact': True}
        student_id = self.register(guardians=[MUM, dad])['student_id']
        primary = lambda: list(StudentGuardianRelation.objects.filter(student_id=student_id, is_primary_contact=True).values_list('relationship', flat=True))
        self.assertEqual(primary(), ['Father'])
        mother = StudentGuardianRelation.objects.get(relationship='Mother')
        self.client.patch(f'/api/student-guardian-relations/{mother.id}/', {'is_primary_contact': True})
        self.assertEqual(primary(), ['Mother'])
        self.client.patch(f'/api/student-guardian-relations/{mother.id}/', {'is_primary_contact': False})
        self.assertEqual(len(primary()), 1)
        self.client.delete(f'/api/student-guardian-relations/{mother.id}/')
        self.assertEqual(primary(), ['Father'])

    def test_adding_a_guardian_later(self):
        student_id = self.register(guardians=[])['student_id']
        self.assertEqual(len(self.post(f'students/{student_id}/add_guardian/', MUM)['accounts']), 1)
        again = {'guardian_id': GuardianProfile.objects.get().id, 'relationship': 'Mother'}
        self.assertIn('already linked', self.post(f'students/{student_id}/add_guardian/', again, 400)['error'])

    def test_search_by_full_name_and_any_phone_format(self):
        self.register()
        find = lambda text: self.client.get('/api/guardians/', {'search': text}).data['count']
        for text in ('Tigist Haile', 'haile tigist', '0911', '0911223344', '+251 911 22', '911223344'):
            self.assertEqual(find(text), 1, text)
        for text in ('Tigist Bekele', '0922', '0'):
            self.assertEqual(find(text), 0, text)
        self.assertEqual(self.client.get('/api/students/', {'search': 'abel bekele'}).data['count'], 1)

    def test_only_admins_register(self):
        student_id = self.register(guardians=[])['student_id']
        self.client.force_authenticate(User.objects.create_user('t', password='x', role='TEACHER'))
        self.register(403)
        self.post(f'students/{student_id}/add_guardian/', MUM, 403)

    def test_phone_formats(self):
        for text in ('0911223344', '911223344', '+251911223344', '251 911 22 33 44', '00251911223344'):
            self.assertEqual(normalize_phone(text), '+251911223344', text)
        self.assertEqual(normalize_phone('+1 202 555 0123'), '+12025550123')
        for text in ('', None, '12', 'abc', '09112233445566'):
            self.assertIsNone(normalize_phone(text), text)
