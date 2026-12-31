from django.db.models import Q
from core.permissions import is_admin, user_role


def taught_student_ids(user):
    """Everyone in the classes this teacher has a course or homeroom in."""
    from academics.models import Section
    from sis.models import StudentEnrollment
    sections = Section.objects.filter(Q(homeroom_teacher=user) | Q(subjectteacher__teacher=user))
    return StudentEnrollment.objects.filter(
        section__in=sections.values('id'), status__in=('ACTIVE', 'COMPLETED')
    ).values('student_id')


def scope_to_user(queryset, user, student_field='student'):
    """
    The one place that decides whose records a user may read: the office
    sees everyone, a teacher the students in their own classes, a student
    only themselves, a guardian only their children.
    `student_field` is the path from the model to StudentProfile ('' when
    the model is StudentProfile itself).
    """
    if not (user and user.is_authenticated):
        return queryset.none()
    prefix = f'{student_field}__' if student_field else ''
    if is_admin(user):
        return queryset
    if user_role(user) == 'TEACHER':
        return queryset.filter(**{f'{student_field}_id__in' if student_field else 'id__in': taught_student_ids(user)})
    if user_role(user) == 'STUDENT':
        return queryset.filter(**{f'{prefix}user': user})
    if user_role(user) == 'PARENT':
        return queryset.filter(**{f'{prefix}guardian_relations__guardian__user': user})
    return queryset.none()


def is_family(user):
    """Students and guardians only see results once they are published."""
    return not is_admin(user) and user_role(user) in ('STUDENT', 'PARENT')
