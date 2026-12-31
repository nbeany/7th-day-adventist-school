from .models import Notification


def notify(users, title, message='', link=''):
    """Creates one notification per distinct user. Returns how many."""
    unique_users = {user.id: user for user in users}.values()
    Notification.objects.bulk_create([
        Notification(recipient=user, title=title, message=message, link=link) for user in unique_users
    ])
    return len(unique_users)
