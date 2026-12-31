from datetime import timedelta
from django.contrib.auth import get_user_model
from django.utils import timezone
from academics.models import Section, SubjectTeacher, Term
from attendance.models import AttendanceRecord
from core.test_school_flow import SchoolCase
from grades.models import Grade
from sis.models import StudentEnrollment
from timetable.models import ClassSchedule, Period

User = get_user_model()


class TeacherAccessTests(SchoolCase):
    """A teacher works with their own classes, and only their own subjects."""

    def setUp(self):
        super().setUp()
        self.other_class = self.student('elsewhere', section=self.a6)
        self.parent_of(self.abel)
        self.parent_of(self.other_class)
        self.abel.medical_notes = 'Asthma'
        self.abel.save()

    def count(self, user, url):
        return self.call(user, 'get', url)['count']

    def test_teachers_read_only_their_own_students(self):
        for s, section in ((self.abel, self.a5), (self.other_class, self.a6)):
            self.final(s, 70, section=section)
            AttendanceRecord.objects.create(student=s, section=section, term=self.sem1, date='2025-10-01')
        for url, everyone in (('students/', 4), ('guardians/', 2), ('student-guardian-relations/', 2), ('term-grades/', 2),
                              ('attendance/', 2), ('student-enrollments/', 4)):
            self.assertEqual(self.count(self.admin, url), everyone, url)
            self.assertEqual(self.count(self.teacher, url), everyone - 1, url)
            self.assertEqual(self.count(self.outsider, url), 0, url)
        self.call(self.teacher, 'get', f'term-grades/summary/?student_id={self.other_class.id}&term_id={self.sem1.id}', expect=403)

    def test_medical_notes_are_for_the_homeroom_teacher(self):
        notes = lambda user: self.call(user, 'get', f'students/{self.abel.id}/')['medical_notes']
        self.assertEqual([notes(u) for u in (self.admin, self.homeroom, self.abel.user, self.teacher)], ['Asthma', 'Asthma', 'Asthma', ''])

    def test_scores_belong_to_the_subject_teacher(self):
        a = self.assignment()
        entry = {'assignment_id': a.id, 'grades': [{'student_id': self.abel.id, 'score': 50}]}
        self.call(self.homeroom, 'post', 'grades/bulk_update/', entry, 403)
        self.call(self.teacher, 'post', 'grades/bulk_update/', entry)
        self.assertEqual(self.count(self.homeroom, 'grades/'), 1)

    def test_attendance_belongs_to_the_homeroom_teacher(self):
        data = {'section_id': self.a5.id, 'term_id': self.sem1.id, 'date': '2025-10-06',
                'records': [{'student_id': self.abel.id, 'status': 'PRESENT'}]}
        self.call(self.teacher, 'post', 'attendance/bulk_update/', data, 403)
        self.call(self.homeroom, 'post', 'attendance/bulk_update/', data)


class TeacherManagementTests(SchoolCase):
    def register(self, expect=201, **data):
        return self.call(self.admin, 'post', 'teachers/', {
            'first_name': 'Hanna', 'last_name': 'Girma', 'phone_number': '0911 22 33 44',
            'homeroom_id': self.a6.id, 'courses': [{'subject_id': self.english.id, 'section_ids': [self.a5.id, self.a6.id]}], **data
        }, expect)

    def slot(self, teacher, day='MON', section=None, subject=None):
        period, _ = Period.objects.get_or_create(name='P1', defaults={'start_time': '08:00', 'end_time': '09:00'})
        return ClassSchedule.objects.create(
            section=section or self.a5, subject=subject or self.math, teacher=teacher, period=period, day_of_week=day
        )

    def test_one_step_registration_and_first_login(self):
        account = self.register()['accounts'][0]
        teacher = User.objects.get(username='hanna.girma')
        self.assertEqual((teacher.role, teacher.phone_number, teacher.homeroom_section), ('TEACHER', '+251911223344', self.a6))
        self.assertEqual(SubjectTeacher.objects.filter(teacher=teacher, subject=self.english).count(), 2)
        self.client.force_authenticate(None)
        token = self.client.post('/api/token/', {'username': account['username'], 'password': account['temporary_password']})
        self.assertEqual(token.status_code, 200)
        self.assertTrue(teacher.must_change_password)

    def test_registration_is_all_or_nothing(self):
        users = User.objects.count()
        self.register(400, homeroom_id=self.a5.id)
        self.register(400, courses=[{'subject_id': self.math.id, 'section_ids': [self.a5.id]}])
        self.register(400, courses=[{'subject_id': self.math.id, 'section_ids': [9999]}])
        self.register(400, phone_number='12')
        self.assertEqual(User.objects.count(), users)
        self.register()
        self.assertEqual(self.register(400, homeroom_id=None, courses=[])['code'], 'duplicate_teacher')

    def test_a_course_has_one_teacher_and_replacing_moves_the_timetable(self):
        slot = self.slot(self.teacher)
        data = {'subject_id': self.math.id, 'section_ids': [self.a5.id]}
        self.assertEqual(self.call(self.admin, 'post', f'teachers/{self.outsider.id}/assign/', data, 400)['code'], 'course_taken')
        self.call(self.admin, 'post', f'teachers/{self.outsider.id}/assign/', {**data, 'replace': True})
        slot.refresh_from_db()
        self.assertEqual(slot.teacher, self.outsider)
        self.assertEqual(SubjectTeacher.objects.get(section=self.a5, subject=self.math).teacher, self.outsider)

    def test_replacing_stops_when_the_new_teacher_is_busy(self):
        self.slot(self.teacher)
        self.slot(self.outsider, section=self.a6)
        body = self.call(self.admin, 'post', f'teachers/{self.outsider.id}/assign/', {
            'subject_id': self.math.id, 'section_ids': [self.a5.id], 'replace': True}, 400)
        self.assertIn('Monday P1', body['error'])
        self.assertEqual(SubjectTeacher.objects.get(section=self.a5, subject=self.math).teacher, self.teacher)

    def test_removing_a_course_clears_only_its_timetable(self):
        self.slot(self.teacher)
        self.slot(self.teacher, day='TUE', subject=self.english)
        self.call(self.admin, 'delete', f'subject-teachers/{SubjectTeacher.objects.get().id}/', expect=204)
        self.assertEqual(ClassSchedule.objects.get().subject, self.english)

    def test_homeroom_moves_and_asks_before_replacing(self):
        url = f'teachers/{self.teacher.id}/homeroom/'
        self.assertEqual(self.call(self.admin, 'post', url, {'section_id': self.a5.id}, 400)['code'], 'homeroom_taken')
        self.call(self.admin, 'post', url, {'section_id': self.a5.id, 'replace': True})
        self.call(self.admin, 'post', url, {'section_id': self.a6.id})
        self.assertEqual(list(Section.objects.order_by('id').values_list('homeroom_teacher', flat=True)), [None, self.teacher.id])
        self.call(self.admin, 'post', url, {'section_id': None})
        self.assertFalse(Section.objects.filter(homeroom_teacher=self.teacher).exists())

    def test_a_leaving_teacher_hands_everything_over(self):
        self.slot(self.teacher)
        self.call(self.admin, 'delete', f'users/{self.teacher.id}/', expect=400)
        self.call(self.admin, 'post', f'teachers/{self.teacher.id}/hand_over/', {'to_teacher_id': self.teacher.id}, 400)
        self.call(self.admin, 'post', f'teachers/{self.teacher.id}/hand_over/', {'to_teacher_id': self.outsider.id})
        self.assertEqual(ClassSchedule.objects.get().teacher, self.outsider)
        self.call(self.admin, 'delete', f'users/{self.teacher.id}/', expect=204)
        self.assertEqual(SubjectTeacher.objects.get().teacher, self.outsider)

    def test_only_active_teachers_get_classes_and_only_admins_give_them(self):
        data = {'subject_id': self.english.id, 'section_ids': [self.a5.id]}
        self.call(self.admin, 'post', f'teachers/{self.abel.user_id}/assign/', data, 404)
        self.call(self.admin, 'post', f'users/{self.outsider.id}/deactivate/')
        self.call(self.admin, 'post', f'teachers/{self.outsider.id}/assign/', data, 400)
        for url in ('teachers/', f'teachers/{self.teacher.id}/assign/'):
            self.call(self.teacher, 'post', url, data, 403)
        self.call(self.teacher, 'get', 'teachers/', expect=403)

    def test_teacher_list_does_not_run_a_query_per_teacher(self):
        for i in range(10):
            t = self.user(f't{i}', 'TEACHER')
            SubjectTeacher.objects.create(teacher=t, subject=self.english, section=self.a6)
        self.client.force_authenticate(self.admin)
        with self.assertNumQueries(5):
            self.assertEqual(self.client.get('/api/teachers/').data['count'], 13)


class TeacherDashboardTests(SchoolCase):
    def test_it_shows_what_is_left_to_do(self):
        today = timezone.localdate()
        term = Term.objects.create(name='Now', start_date=today - timedelta(days=5), end_date=today + timedelta(days=5), is_active=True)
        for s in (self.abel, self.sara):
            StudentEnrollment.objects.create(student=s, section=self.a5, term=term)
        a = self.assignment(term=term)
        Grade.objects.create(student=self.abel, assignment=a, score=50)

        body = self.call(self.teacher, 'get', 'dashboard/teacher/')
        self.assertIsNone(body['homeroom'])
        course, = body['courses']
        self.assertEqual((course['students'], course['assignments'], course['missing_scores'], course['is_locked']), (2, 1, 1, False))

        self.assertFalse(self.call(self.homeroom, 'get', 'dashboard/teacher/')['homeroom']['marked_today'])
        AttendanceRecord.objects.create(student=self.abel, section=self.a5, term=term, date=today)
        self.assertTrue(self.call(self.homeroom, 'get', 'dashboard/teacher/')['homeroom']['marked_today'])
