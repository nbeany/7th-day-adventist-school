from rest_framework.permissions import BasePermission, SAFE_METHODS


def user_role(user):
    return getattr(user, 'role', None)


def is_admin(user):
    return bool(user and user.is_authenticated and (user.is_staff or user_role(user) == 'ADMIN'))


class IsAdmin(BasePermission):
    """Only admins (staff or role=ADMIN) may access this view at all."""

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsAdminOrReadOnly(BasePermission):
    """Any authenticated user may read; only admins may write."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_admin(user)


class IsAdminOrTeacherReadOnly(BasePermission):
    """Any authenticated user may read; only admins/teachers may write."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_admin(user) or user_role(user) == 'TEACHER'


def teacher_has_section_access(user, section_id, subject_id=None):
    """
    Whether a teacher belongs to a class: as its homeroom teacher, or
    through a course there. With `subject_id`, whether they teach that very
    subject - the homeroom teacher can see every result of their class, but
    scores belong to the subject's own teacher. Admins always pass.
    """
    if is_admin(user):
        return True
    if user_role(user) != 'TEACHER':
        return False

    from academics.models import SubjectTeacher

    courses = SubjectTeacher.objects.filter(teacher=user, section_id=section_id)
    if subject_id:
        return courses.filter(subject_id=subject_id).exists()
    return courses.exists() or is_homeroom_teacher(user, section_id)


def is_homeroom_teacher(user, section_id):
    from academics.models import Section
    return user_role(user) == 'TEACHER' and Section.objects.filter(id=section_id, homeroom_teacher=user).exists()


def can_mark_attendance(user, section_id):
    """Daily attendance is the homeroom teacher's (or the office's) job."""
    return is_admin(user) or is_homeroom_teacher(user, section_id)
