"""The rules that make a school year come out right, end to end through the API."""
import io
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from academics.models import AcademicYear, GradeLevel, Section, Subject, SubjectTeacher, Term
from attendance.models import AttendanceRecord
from finance.models import FeeCategory, FeeRate, Invoice, InvoiceItem, Payment, StudentDiscount, StudentOptionalFee
from grades.models import Assignment, Grade, TermGrade
from notifications.models import Notification
from schools.models import SchoolConfig
from sis.models import AcademicDecision, GuardianProfile, StudentEnrollment, StudentGuardianRelation, StudentProfile
from timetable.models import Period

User = get_user_model()
PASSWORD = 'Sunny-Desk-42'


class SchoolCase(APITestCase):
    def setUp(self):
        self.admin = self.user('admin', 'ADMIN')
        self.homeroom = self.user('homeroom', 'TEACHER')
        self.teacher = self.user('mathteacher', 'TEACHER')
        self.outsider = self.user('outsider', 'TEACHER')
        self.sem1 = Term.objects.create(name='Semester 1', start_date='2025-09-01', end_date='2026-01-31', is_active=True)
        self.sem2 = Term.objects.create(name='Semester 2', start_date='2026-02-01', end_date='2026-06-30')
        self.next = Term.objects.create(name='Next Semester 1', start_date='2026-09-01', end_date='2027-01-31')
        for t in (self.sem1, self.sem2, self.next):
            t.refresh_from_db()
        self.grade5 = GradeLevel.objects.create(name='Grade 5', level_order=5)
        self.grade6 = GradeLevel.objects.create(name='Grade 6', level_order=6)
        self.a5 = Section.objects.create(name='5A', grade_level=self.grade5, homeroom_teacher=self.homeroom)
        self.a6 = Section.objects.create(name='6A', grade_level=self.grade6)
        self.math = Subject.objects.create(name='Math')
        self.english = Subject.objects.create(name='English')
        SubjectTeacher.objects.create(teacher=self.teacher, subject=self.math, section=self.a5)
        self.abel, self.sara, self.dawit = (self.student(n) for n in ('abel', 'sara', 'dawit'))

    def user(self, username, role):
        return User.objects.create_user(username, f'{username}@example.com', PASSWORD, role=role, first_name=username.title())

    def student(self, username, section=None, term=None):
        profile = StudentProfile.objects.create(user=self.user(username, 'STUDENT'))
        StudentEnrollment.objects.create(student=profile, section=section or self.a5, term=term or self.sem1)
        return profile

    def parent_of(self, *students):
        profile = GuardianProfile.objects.create(user=self.user(f'parent{GuardianProfile.objects.count()}', 'PARENT'))
        for s in students:
            StudentGuardianRelation.objects.create(student=s, guardian=profile)
        return profile.user

    def call(self, user, method, url, data=None, expect=200):
        self.client.force_authenticate(user)
        resp = getattr(self.client, method)(f'/api/{url}', data, format='json')
        body = getattr(resp, 'data', None)
        self.assertEqual(resp.status_code, expect, body)
        return body

    def assignment(self, name='Exam', subject=None, term=None, max_score=100, weight='0.5'):
        a = Assignment.objects.create(
            name=name, subject=subject or self.math, section=self.a5, term=term or self.sem1, max_score=max_score, weight=weight
        )
        a.refresh_from_db()
        return a

    def final(self, student, score, subject=None, term=None, section=None):
        return TermGrade.objects.create(
            student=student, subject=subject or self.math, term=term or self.sem1, section=section or self.a5,
            final_score=score, letter_grade='X'
        )


class SetupAndAccountTests(SchoolCase):
    def test_createsuperuser_is_a_portal_admin(self):
        self.assertEqual(User.objects.create_superuser('root', 'r@example.com', PASSWORD).role, 'ADMIN')

    def test_activating_a_term_deactivates_the_other(self):
        self.call(self.admin, 'patch', f'terms/{self.sem2.id}/', {'is_active': True})
        self.assertEqual(list(Term.objects.filter(is_active=True)), [self.sem2])

    def test_term_dates_must_make_sense(self):
        self.call(self.admin, 'post', 'terms/', {'name': 'x', 'start_date': '2028-06-01', 'end_date': '2028-01-01'}, 400)
        self.call(self.admin, 'post', 'terms/', {'name': 'x', 'start_date': '2025-12-01', 'end_date': '2026-03-01'}, 400)
        self.call(self.admin, 'patch', f'terms/{self.sem1.id}/', {'end_date': '2025-08-01'}, 400)

    def test_terms_join_the_academic_year_of_their_start_date(self):
        self.assertEqual(self.sem1.academic_year.name, '2025/2026')
        self.assertEqual(self.sem1.academic_year, self.sem2.academic_year)
        self.assertEqual(self.next.academic_year.name, '2026/2027')

    def upload(self, text, encoding='utf-8'):
        self.client.force_authenticate(self.admin)
        f = io.BytesIO(text.encode(encoding))
        f.name = 'users.csv'
        return self.client.post('/api/users/bulk_upload/', {'file': f}, format='multipart')

    def test_csv_from_excel_with_bom_is_accepted(self):
        resp = self.upload('username,email,role\nnewkid,k@example.com,student\n', 'utf-8-sig')
        self.assertEqual([c['username'] for c in resp.data['created']], ['newkid'])
        self.assertTrue(StudentProfile.objects.filter(user__username='newkid').exists())

    def test_csv_bad_rows_are_reported_and_good_rows_kept(self):
        resp = self.upload('username,email,first_name,role\ngood,g@example.com,G,TEACHER\nbad,b@example.com,B,TEACHR\nshort,s@example.com\nadmin,a@example.com,A,ADMIN\n')
        self.assertEqual(resp.status_code, 207)
        self.assertEqual([c['username'] for c in resp.data['created']], ['good', 'short'])
        self.assertEqual(len(resp.data['errors']), 2)

    def test_csv_in_another_encoding_or_without_headers_is_a_clear_error(self):
        self.assertEqual(self.upload('username,email\nk,é@x.com\n', 'latin-1').status_code, 400)
        self.assertEqual(self.upload('kid,k@example.com\n').status_code, 400)

    def test_weak_or_duplicate_registration_is_refused(self):
        def register(username, password, expect):
            return self.call(self.admin, 'post', 'users/', {
                'username': username, 'password': password, 'first_name': 'A', 'last_name': 'B', 'role': 'TEACHER'
            }, expect)
        register('fresh', '1', 400)
        self.assertIn('already exists', register('abel', PASSWORD, 400)['username'][0])
        register('fresh', PASSWORD, 201)

    def test_role_change_creates_the_matching_profile(self):
        self.call(self.admin, 'patch', f'users/{self.outsider.id}/', {'role': 'PARENT'})
        self.assertTrue(GuardianProfile.objects.filter(user=self.outsider).exists())

    def test_admin_cannot_lock_themselves_out(self):
        self.call(self.admin, 'delete', f'users/{self.admin.id}/', expect=400)
        self.call(self.admin, 'post', f'users/{self.admin.id}/deactivate/', expect=400)
        self.call(self.admin, 'patch', f'users/{self.admin.id}/', {'role': 'TEACHER'}, 400)

    def test_deactivation_stops_login_and_existing_tokens(self):
        creds = {'username': 'outsider', 'password': PASSWORD}
        token = self.client.post('/api/token/', creds).data['access']
        self.call(self.admin, 'post', f'users/{self.outsider.id}/deactivate/')
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/terms/', HTTP_AUTHORIZATION=f'Bearer {token}').status_code, 401)
        self.assertEqual(self.client.post('/api/token/', creds).status_code, 401)
        self.call(self.admin, 'post', f'users/{self.outsider.id}/activate/')
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post('/api/token/', creds).status_code, 200)


class EnrollmentAndTimetableTests(SchoolCase):
    def test_one_active_class_per_term(self):
        data = {'student': self.abel.id, 'section': self.a6.id, 'term': self.sem1.id, 'status': 'ACTIVE'}
        self.call(self.admin, 'post', 'student-enrollments/', data, 400)
        self.call(self.admin, 'post', 'student-enrollments/', {**data, 'term': self.sem2.id}, 201)

    def test_enrollment_can_be_moved_but_not_deleted_once_used(self):
        e = self.abel.enrollments.get()
        self.call(self.admin, 'patch', f'student-enrollments/{e.id}/', {'section': self.a6.id})
        AttendanceRecord.objects.create(student=self.abel, section=self.a6, term=self.sem1, date='2025-10-01')
        self.call(self.admin, 'delete', f'student-enrollments/{e.id}/', expect=400)
        self.call(self.admin, 'delete', f'student-enrollments/{self.sara.enrollments.get().id}/', expect=204)

    def test_roll_over_keeps_classes_and_old_rosters(self):
        body = self.call(self.admin, 'post', 'student-enrollments/roll_over/', {'from_term_id': self.sem1.id, 'to_term_id': self.sem2.id})
        self.assertEqual(body['count'], 3)
        for term in (self.sem1, self.sem2):
            roster = self.call(self.homeroom, 'get', f'student-enrollments/?section={self.a5.id}&term={term.id}&roster=true')
            self.assertEqual(roster['count'], 3)
        self.call(self.admin, 'post', 'student-enrollments/roll_over/', {'from_term_id': self.sem2.id, 'to_term_id': self.next.id}, 400)

    def test_withdraw_keeps_history_and_readmit_restores_access(self):
        self.final(self.abel, 80)
        self.call(self.admin, 'post', f'students/{self.abel.id}/withdraw/', {'reason': 'Moved city', 'left_on': '2025-12-01'})
        self.abel.refresh_from_db()
        self.assertEqual((self.abel.status, self.abel.leaving_reason, self.abel.left_on), ('WITHDRAWN', 'Moved city', date(2025, 12, 1)))
        self.assertFalse(User.objects.get(username='abel').is_active)
        self.assertTrue(TermGrade.objects.filter(student=self.abel).exists())
        enroll = {'student': self.abel.id, 'section': self.a6.id, 'term': self.sem2.id}
        self.call(self.admin, 'post', 'student-enrollments/', enroll, 400)
        self.call(self.admin, 'post', f'students/{self.abel.id}/readmit/')
        self.assertTrue(User.objects.get(username='abel').is_active)
        self.call(self.admin, 'post', 'student-enrollments/', enroll, 201)

    def test_periods_and_breaks(self):
        period = lambda name, start, end, expect, **kw: self.call(
            self.admin, 'post', 'periods/', {'name': name, 'start_time': start, 'end_time': end, **kw}, expect)
        period('Backwards', '10:00', '09:00', 400)
        lunch = period('Lunch', '12:00', '13:00', 201, is_break=True)
        period('Clash', '12:30', '13:30', 400)
        p1 = period('P1', '08:00', '09:00', 201)
        slot = {'section': self.a5.id, 'subject': self.math.id, 'teacher': self.teacher.id, 'day_of_week': 'MON'}
        self.call(self.admin, 'post', 'class-schedules/', {**slot, 'period': lunch['id']}, 400)
        self.call(self.admin, 'post', 'class-schedules/', {**slot, 'period': p1['id']}, 201)
        self.call(self.admin, 'delete', f"periods/{p1['id']}/", expect=400)
        self.call(self.admin, 'delete', f"periods/{lunch['id']}/", expect=204)
        self.assertEqual(Period.objects.count(), 1)


class AttendanceTests(SchoolCase):
    def mark(self, user=None, expect=200, day='2025-10-06', status='PRESENT', term=None, student=None):
        return self.call(user or self.homeroom, 'post', 'attendance/bulk_update/', {
            'section_id': self.a5.id, 'term_id': (term or self.sem1).id, 'date': day,
            'records': [{'student_id': (student or self.abel).id, 'status': status}]
        }, expect)

    def test_only_valid_marks_are_saved(self):
        self.mark(status='BANANA', expect=400)
        self.mark(day='2026-03-01', expect=400)
        self.mark(term=self.sem2, expect=400)
        self.mark(student=self.student('elsewhere', section=self.a6), expect=400)
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_future_dates_are_refused(self):
        today = timezone.localdate()
        term = Term.objects.create(name='Now', start_date=today - timedelta(days=1), end_date=today + timedelta(days=9))
        StudentEnrollment.objects.create(student=self.abel, section=self.a5, term=term)
        self.mark(term=term, day=str(today))
        self.mark(term=term, day=str(today + timedelta(days=1)), expect=400)

    def test_marking_twice_updates_the_same_record(self):
        self.mark()
        self.mark(status='LATE')
        self.assertEqual(AttendanceRecord.objects.get().status, 'LATE')

    def test_teacher_cannot_touch_another_class_through_any_route(self):
        self.mark()
        record = AttendanceRecord.objects.get()
        row = {'student': self.sara.id, 'section': self.a5.id, 'term': self.sem1.id, 'date': '2025-10-06', 'status': 'ABSENT'}
        self.mark(user=self.outsider, expect=403)
        self.call(self.outsider, 'post', 'attendance/', row, 400)
        self.call(self.outsider, 'patch', f'attendance/{record.id}/', {'status': 'ABSENT'}, 404)
        self.call(self.outsider, 'delete', f'attendance/{record.id}/', expect=404)
        self.assertEqual(AttendanceRecord.objects.get().status, 'PRESENT')

    def test_summary_counts_everything_and_parents_see_only_their_child(self):
        days = [date(2025, 9, 1) + timedelta(days=i) for i in range(120)]
        AttendanceRecord.objects.bulk_create(
            [AttendanceRecord(student=self.abel, section=self.a5, term=self.sem1, date=d, status='PRESENT') for d in days]
            + [AttendanceRecord(student=self.sara, section=self.a5, term=self.sem1, date=days[0], status='ABSENT')]
        )
        self.assertEqual(self.call(self.admin, 'get', f'attendance/summary/?section={self.a5.id}')['total'], 121)
        parent = self.parent_of(self.abel)
        self.assertEqual(self.call(parent, 'get', 'attendance/summary/'), {'total': 120, 'present': 120, 'absent': 0, 'late': 0, 'excused': 0})
        self.assertEqual(self.call(parent, 'get', f'attendance/?student={self.sara.id}')['count'], 0)


class GradingTests(SchoolCase):
    def save(self, assignment, user=None, expect=200, **entry):
        return self.call(user or self.teacher, 'post', 'grades/bulk_update/', {
            'assignment_id': assignment.id, 'grades': [{'student_id': self.abel.id, **entry}]
        }, expect)

    def compute(self, subject=None):
        return self.call(self.teacher, 'post', 'term-grades/compute/', {
            'section_id': self.a5.id, 'subject_id': (subject or self.math).id, 'term_id': self.sem1.id
        })

    def result(self, student):
        return TermGrade.objects.get(student=student, subject=self.math)

    def test_scores_must_be_in_range_and_for_the_class(self):
        a = self.assignment(max_score=50)
        for bad in (500, -20, 'abc'):
            self.save(a, score=bad, expect=400)
        self.save(a, score=10, student_id=self.student('elsewhere', section=self.a6).id, expect=400)
        self.save(a, score=10, student_id=99999, expect=400)
        self.assertEqual(Grade.objects.count(), 0)
        self.save(a, score=50)

    def test_assignment_limits(self):
        data = {'name': 'Quiz', 'subject': self.math.id, 'section': self.a5.id, 'term': self.sem1.id}
        self.call(self.teacher, 'post', 'assignments/', {**data, 'max_score': 0}, 400)
        self.call(self.teacher, 'post', 'assignments/', {**data, 'weight': 0}, 400)
        a = self.call(self.teacher, 'post', 'assignments/', {**data, 'max_score': 50}, 201)
        self.save(Assignment.objects.get(id=a['id']), score=40)
        self.call(self.teacher, 'patch', f"assignments/{a['id']}/", {'max_score': 30}, 400)
        self.call(self.teacher, 'delete', f"assignments/{a['id']}/", expect=400)

    def test_teacher_cannot_touch_another_class_through_any_route(self):
        a = self.assignment()
        g = Grade.objects.create(student=self.abel, assignment=a, score=70)
        tg = self.final(self.abel, 70)
        row = {'student': self.sara.id, 'assignment': a.id, 'score': 1}
        self.call(self.outsider, 'post', 'grades/', row, 403)
        self.call(self.outsider, 'patch', f'grades/{g.id}/', {'score': 1}, 404)
        self.call(self.outsider, 'delete', f'grades/{g.id}/', expect=404)
        self.call(self.outsider, 'delete', f'assignments/{a.id}/', expect=403)
        self.call(self.outsider, 'patch', f'assignments/{a.id}/', {'weight': 1}, 403)
        self.call(self.outsider, 'patch', f'term-grades/{tg.id}/', {'teacher_comment': 'x'}, 404)
        self.call(self.outsider, 'post', 'term-grades/', {'final_score': 999}, 405)
        self.call(self.teacher, 'patch', f'term-grades/{tg.id}/', {'final_score': 999, 'teacher_comment': 'Good work'})
        tg.refresh_from_db()
        self.assertEqual((tg.final_score, tg.teacher_comment), (70, 'Good work'))

    def test_missing_an_exam_never_beats_sitting_it(self):
        mid, final = self.assignment('Mid', max_score=50), self.assignment('Final')
        Grade.objects.create(student=self.abel, assignment=mid, score=45)
        Grade.objects.create(student=self.sara, assignment=mid, score=45)
        Grade.objects.create(student=self.sara, assignment=final, score=80)

        self.assertEqual(self.compute()['incomplete'], 2)
        self.assertEqual((self.result(self.abel).final_score, self.result(self.abel).letter_grade), (None, 'INC'))
        self.assertEqual(self.result(self.sara).final_score, 85)
        self.assertIsNone(self.result(self.dawit).final_score)

        SchoolConfig.objects.create(missing_score_policy='ZERO')
        self.compute()
        self.assertEqual(self.result(self.abel).final_score, 45)

    def test_term_grade_follows_score_changes_and_excuses(self):
        mid, final = self.assignment('Mid'), self.assignment('Final')
        self.save(mid, score=90)
        self.save(final, score=70)
        self.compute()
        self.assertEqual(self.result(self.abel).final_score, 80)
        self.save(final, score=50)
        self.assertEqual(self.result(self.abel).final_score, 70)
        self.save(final, is_excused=True)
        self.assertEqual(self.result(self.abel).final_score, 90)
        self.save(final)  # cleared
        self.assertIsNone(self.result(self.abel).final_score)

    def test_a_student_who_changed_class_keeps_the_new_class_result(self):
        a = self.assignment()
        Grade.objects.create(student=self.abel, assignment=a, score=50)
        self.abel.enrollments.update(section=self.a6)
        self.final(self.abel, 88, section=self.a6)
        self.compute()
        self.assertEqual(self.result(self.abel).final_score, 88)

    def rank(self, student):
        return self.call(self.admin, 'get', f'term-grades/summary/?student_id={student.id}&term_id={self.sem1.id}')['rank']

    def test_ties_share_a_rank_and_partial_results_are_not_ranked(self):
        extra = self.student('extra')
        for s, m, e in ((self.abel, 90, 90), (self.sara, 90, 90), (self.dawit, 60, 60)):
            self.final(s, m)
            self.final(s, e, subject=self.english)
        self.final(extra, 100)
        self.assertEqual([self.rank(s) for s in (self.abel, self.sara, self.dawit, extra)], [1, 1, 3, None])

    def test_grading_scale_setting_changes_what_is_shown(self):
        self.final(self.abel, 85)
        shown = lambda: self.call(self.admin, 'get', f'term-grades/?student={self.abel.id}')['results'][0]['display_score']
        config = SchoolConfig.objects.create()
        seen = []
        for scale in ('PERCENTAGE', 'GPA', 'LETTER'):
            config.grading_scale = scale
            config.save()
            seen.append(shown())
        self.assertEqual(seen, ['85.00%', '4.00', 'A'])

    def state(self, action, expect=200, user=None, **kw):
        return self.call(user or self.admin, 'post', 'term-grades/set_state/', {
            'section_id': self.a5.id, 'term_id': self.sem1.id, 'action': action, **kw
        }, expect)

    def test_lock_and_publish(self):
        a = self.assignment()
        parent = self.parent_of(self.abel)
        mine = f'term-grades/?student={self.abel.id}'
        summary = f'term-grades/summary/?student_id={self.abel.id}&term_id={self.sem1.id}'
        for s, score in ((self.abel, 90), (self.sara, 80)):
            Grade.objects.create(student=s, assignment=a, score=score)
        self.compute()

        self.assertEqual(self.call(parent, 'get', mine)['count'], 0)
        self.assertEqual(self.call(parent, 'get', summary)['published'], False)
        self.call(parent, 'get', f'term-grades/generate_report_card/?student_id={self.abel.id}&term_id={self.sem1.id}', expect=403)
        self.state('publish', user=self.teacher, expect=403)
        self.assertEqual(self.state('publish', expect=409)['problems'], ['Dawit: result is incomplete.'])

        self.save(a, student_id=self.dawit.id, score=70)
        self.state('publish')
        self.assertEqual(self.call(parent, 'get', mine)['count'], 1)
        self.assertEqual(self.call(parent, 'get', summary)['rank'], 1)
        self.assertEqual(Notification.objects.filter(recipient=parent).count(), 1)

        self.save(a, score=10, expect=400)
        self.call(self.teacher, 'post', 'assignments/', {'name': 'Q', 'subject': self.math.id, 'section': self.a5.id, 'term': self.sem1.id}, 400)
        self.state('unlock', expect=400)
        self.state('unpublish')
        self.state('unlock')
        self.save(a, score=95)

    def test_conduct_is_for_the_homeroom_teacher(self):
        data = {'section_id': self.a5.id, 'term_id': self.sem1.id,
                'records': [{'student_id': self.abel.id, 'conduct': 'A', 'remark': 'Helpful'}]}
        self.call(self.teacher, 'post', 'term-grades/save_conduct/', data, 403)
        self.call(self.homeroom, 'post', 'term-grades/save_conduct/', data)
        rows = self.call(self.homeroom, 'get', f'term-grades/class_results/?section_id={self.a5.id}&term_id={self.sem1.id}')['students']
        self.assertEqual([r['conduct'] for r in rows if r['student_id'] == self.abel.id], ['A'])
        self.call(self.outsider, 'get', f'term-grades/class_results/?section_id={self.a5.id}&term_id={self.sem1.id}', expect=403)


class YearEndTests(SchoolCase):
    def setUp(self):
        super().setUp()
        StudentEnrollment.objects.update(status='COMPLETED')
        for s, first, second in ((self.abel, 80, 60), (self.sara, 40, 50), (self.dawit, 90, None)):
            StudentEnrollment.objects.create(student=s, section=self.a5, term=self.sem2)
            self.final(s, first)
            self.final(s, second, term=self.sem2)

    def promote(self, expect=200, **kw):
        return self.call(self.admin, 'post', 'student-enrollments/promote/', {
            'from_section_id': self.a5.id, 'to_section_id': self.a6.id, 'to_term_id': self.next.id, **kw
        }, expect)

    def where(self, student):
        return StudentEnrollment.objects.filter(student=student, term=self.next).values_list('section__name', flat=True).first()

    def test_pass_repeat_and_undecided(self):
        preview = self.call(self.admin, 'get', f'student-enrollments/promotion_preview/?section_id={self.a5.id}')
        self.assertEqual({r['student_name']: (r['average'], r['suggested']) for r in preview['students']}, {
            'Abel': (Decimal('70.00'), 'PROMOTED'), 'Sara': (Decimal('45.00'), 'REPEATED'), 'Dawit': (Decimal('90.00'), None)
        })
        body = self.promote()
        self.assertEqual(body['skipped_student_ids'], [self.dawit.id])
        self.assertEqual([self.where(s) for s in (self.abel, self.sara, self.dawit)], ['6A', '5A', None])
        self.assertEqual(AcademicDecision.objects.get(student=self.sara).decision, 'REPEATED')

        self.promote(decisions={str(self.dawit.id): 'PROMOTED'})
        self.assertEqual(self.where(self.dawit), '6A')

    def test_max_failed_subjects(self):
        SchoolConfig.objects.create(max_failed_subjects=0)
        for term in (self.sem1, self.sem2):
            for s in (self.abel, self.sara, self.dawit):
                self.final(s, 45, subject=self.english, term=term)
        self.promote()
        self.assertEqual(AcademicDecision.objects.get(student=self.abel).decision, 'REPEATED')

    def test_graduation_and_bad_targets(self):
        self.promote(to_term_id=self.sem2.id, expect=400)
        self.promote(to_section_id=None, expect=400)
        self.promote(decisions={str(self.abel.id): 'MAYBE'}, expect=400)
        self.promote(to_section_id=None, decisions={str(s.id): 'GRADUATED' for s in (self.abel, self.sara, self.dawit)})
        self.abel.refresh_from_db()
        self.assertEqual((self.abel.status, self.where(self.abel)), ('GRADUATED', None))

    def test_yearly_average_waits_for_publication(self):
        url = f'term-grades/yearly/?student_id={self.abel.id}&academic_year_id={self.sem1.academic_year_id}'
        self.assertEqual(self.call(self.admin, 'get', url)['average'], 70.0)
        parent = self.parent_of(self.abel)
        self.assertIsNone(self.call(parent, 'get', url)['average'])
        for term in (self.sem1, self.sem2):
            self.call(self.admin, 'post', 'term-grades/set_state/', {
                'section_id': self.a5.id, 'term_id': term.id, 'action': 'publish', 'force': True
            })
        self.assertEqual(self.call(parent, 'get', url)['average'], 70.0)
        self.call(self.parent_of(self.sara), 'get', url, expect=403)


class FeeTests(SchoolCase):
    def setUp(self):
        super().setUp()
        self.tuition = FeeCategory.objects.create(name='Tuition', default_amount=1000)
        self.transport = FeeCategory.objects.create(name='Transport', default_amount=300, is_optional=True)

    def generate(self, **kw):
        return self.call(self.admin, 'post', 'invoices/generate_term_invoices/', {
            'term_id': self.sem1.id, 'due_date': str(timezone.localdate()), **kw
        })['message']

    def total(self, student):
        return Invoice.objects.get(student=student).total_amount

    def test_rates_optional_fees_and_discounts(self):
        FeeRate.objects.create(fee_category=self.tuition, grade_level=self.grade6, amount=1500)
        older = self.student('older', section=self.a6)
        StudentOptionalFee.objects.create(student=self.abel, fee_category=self.transport)
        StudentDiscount.objects.create(student=self.sara, value=25)
        StudentDiscount.objects.create(student=self.dawit, kind='PERCENT', value=100, reason='Scholarship')
        self.generate()
        self.assertEqual([self.total(s) for s in (self.abel, self.sara, self.dawit, older)], [1300, 750, 0, 1500])
        self.assertEqual(Invoice.objects.get(student=self.dawit).status, 'PAID')

    def test_new_fees_are_added_only_when_asked(self):
        self.generate()
        FeeCategory.objects.create(name='Uniform', default_amount=50)
        self.generate()
        self.assertEqual(self.total(self.abel), 1000)
        self.generate(add_missing_fees=True)
        self.assertEqual(self.total(self.abel), 1050)
        self.generate(add_missing_fees=True)
        self.assertEqual(self.total(self.abel), 1050)

    def test_payment_rules_and_void(self):
        self.generate()
        inv = Invoice.objects.get(student=self.abel)
        pay = lambda amount, expect: self.call(self.admin, 'post', 'payments/', {'invoice': inv.id, 'amount': amount}, expect)
        pay(-500, 400)
        pay(1001, 400)
        payment = pay(1000, 201)
        pay(1, 400)
        inv.refresh_from_db()
        self.assertEqual(inv.status, 'PAID')

        url = f"payments/{payment['id']}/"
        self.call(self.admin, 'delete', url, expect=405)
        self.call(self.admin, 'patch', url, {'amount': 5}, 400)
        self.call(self.admin, 'patch', url, {'reference_number': 'TX-9'})
        self.call(self.admin, 'post', f'{url}void/', {}, 400)
        self.call(self.admin, 'post', f'{url}void/', {'reason': 'Wrong student'})
        self.call(self.admin, 'post', f'{url}void/', {'reason': 'Again'}, 400)
        inv.refresh_from_db()
        self.assertEqual((inv.status, inv.amount_paid, inv.payments.count()), ('UNPAID', 0, 1))

    def test_invoice_status_cannot_be_typed_in(self):
        self.generate()
        inv = Invoice.objects.get(student=self.abel)
        self.call(self.admin, 'patch', f'invoices/{inv.id}/', {'status': 'PAID', 'amount_paid': 1000, 'due_date': '2026-05-05'})
        inv.refresh_from_db()
        self.assertEqual((inv.status, inv.amount_paid, inv.due_date), ('UNPAID', 0, date(2026, 5, 5)))

    def test_deleting_an_invoice_item_updates_the_total(self):
        self.generate()
        InvoiceItem.objects.get(invoice__student=self.abel).delete()
        self.assertEqual(self.total(self.abel), 0)

    @override_settings(EMAIL_HOST='smtp.example.com')
    def test_reminders_reach_guardians_once(self):
        self.generate()
        parent = self.parent_of(self.abel)
        body = self.call(self.admin, 'post', 'invoices/send_reminders/', {})
        self.assertEqual((body['reminded'], body['without_guardian'], body['emails_sent']), (1, 2, 1))
        self.assertIn('1,000.00', mail.outbox[0].body)
        self.assertEqual(self.call(parent, 'get', 'notifications/unread_count/')['unread'], 1)
        self.assertEqual(self.call(self.admin, 'post', 'invoices/send_reminders/', {})['reminded'], 0)
        self.call(parent, 'post', 'notifications/mark_all_read/')
        self.assertEqual(self.call(parent, 'get', 'notifications/unread_count/')['unread'], 0)
        self.call(parent, 'post', 'invoices/send_reminders/', {}, 403)

    def test_daily_reminder_job_is_off_until_enabled(self):
        self.generate()
        self.parent_of(self.abel)
        call_command('send_fee_reminders', stdout=StringIO())
        self.assertEqual(Notification.objects.count(), 0)
        SchoolConfig.objects.create(auto_fee_reminders=True)
        call_command('send_fee_reminders', stdout=StringIO())
        self.assertEqual(Notification.objects.count(), 1)

    def test_teachers_and_students_see_no_finance(self):
        self.generate()
        for user in (self.teacher, self.abel.user):
            self.assertEqual(self.call(user, 'get', 'invoices/')['count'], 0)
            self.call(user, 'get', 'student-discounts/', expect=403)


class DeletingTests(SchoolCase):
    def test_history_survives_every_delete(self):
        self.final(self.abel, 80)
        AttendanceRecord.objects.create(student=self.abel, section=self.a5, term=self.sem1, date='2025-10-01')
        inv = Invoice.objects.create(student=self.abel, term=self.sem1, due_date='2025-10-01')
        InvoiceItem.objects.create(invoice=inv, fee_category=FeeCategory.objects.create(name='T', default_amount=9), amount=9)
        Payment.objects.create(invoice=inv, amount=9)
        for url in (f'terms/{self.sem1.id}/', f'academic-years/{self.sem1.academic_year_id}/', f'sections/{self.a5.id}/',
                    f'subjects/{self.math.id}/', f'grade-levels/{self.grade5.id}/', f'students/{self.abel.id}/',
                    f'users/{self.abel.user_id}/', f'invoices/{inv.id}/'):
            self.assertIn("Can't delete", self.call(self.admin, 'delete', url, expect=400)['error'])
        self.assertEqual((TermGrade.objects.count(), AttendanceRecord.objects.count(), Payment.objects.count()), (1, 1, 1))

    def test_unused_records_can_still_be_deleted(self):
        self.call(self.admin, 'delete', f'terms/{self.next.id}/', expect=204)
        self.call(self.admin, 'delete', f'subjects/{self.english.id}/', expect=204)
        self.call(self.admin, 'delete', f'users/{self.sara.user_id}/', expect=204)

    def test_wipe_demo_data_clears_a_full_database(self):
        self.test_history_survives_every_delete()
        User.objects.create_superuser('root', 'r@example.com', PASSWORD)
        call_command('wipe_demo_data', '--yes', stdout=StringIO())
        self.assertEqual(list(User.objects.values_list('username', flat=True)), ['root'])
        self.assertEqual((Term.objects.count(), AcademicYear.objects.count(), Payment.objects.count()), (0, 0, 0))


class BrandingTests(SchoolCase):
    def test_public_branding_hides_everything_else(self):
        self.client.force_authenticate(None)
        self.assertIsNone(self.client.get('/api/branding/').data['primary_color'])
        self.assertEqual(self.client.get('/api/schools/').status_code, 401)
        SchoolConfig.objects.create(name='Adwa Academy', primary_color='#112233')
        self.assertEqual(self.client.get('/api/branding/').data, {
            'name': 'Adwa Academy', 'logo': None, 'primary_color': '#112233', 'secondary_color': '#FFFFFF'
        })

    def test_only_one_school_and_only_real_colours(self):
        config = SchoolConfig.objects.create()
        self.call(self.admin, 'post', 'schools/', {'name': 'Second'}, 400)
        self.call(self.admin, 'patch', f'schools/{config.id}/', {'primary_color': 'red;}'}, 400)


class QueryCountTests(SchoolCase):
    """The class-sized pages must not run a query per student."""

    def test_lists_and_grading_do_not_grow_with_the_class(self):
        a, b = self.assignment('A'), self.assignment('B')
        for i in range(20):
            s = self.student(f's{i}')
            self.parent_of(s)
            Grade.objects.create(student=s, assignment=a, score=50)
            Grade.objects.create(student=s, assignment=b, score=60)
        self.client.force_authenticate(self.admin)
        with self.assertNumQueries(11):
            self.assertEqual(self.client.get('/api/students/').data['count'], 23)
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as queries:
            self.compute_all()
        self.assertLess(len(queries), 15)

    def compute_all(self):
        self.call(self.admin, 'post', 'term-grades/compute/', {
            'section_id': self.a5.id, 'subject_id': self.math.id, 'term_id': self.sem1.id
        })
