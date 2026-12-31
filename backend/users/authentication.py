from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication


class PortalJWTAuthentication(JWTAuthentication):
    """
    Holds people with a temporary password to choosing their own before they
    can use anything else - on the server, not just on screen.

    Tokens also stop working as soon as the password changes or the account
    is deactivated (see CHECK_REVOKE_TOKEN in settings).
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result and result[0].must_change_password and not request.path.endswith('/users/change_password/'):
            raise PermissionDenied({'error': 'Choose your own password first.', 'code': 'must_change_password'})
        return result
