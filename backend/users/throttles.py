import hashlib

from rest_framework.throttling import SimpleRateThrottle


class LoginThrottle(SimpleRateThrottle):
    """
    Stops password guessing per account. A school's computers usually share
    one internet address, so counting by address alone would lock out the
    whole staff room at 8 AM.
    """
    scope = 'login'

    def get_cache_key(self, request, view):
        username = str(request.data.get('username', '')).strip().lower()
        ident = hashlib.sha256(f'{username}|{self.get_ident(request)}'.encode()).hexdigest()
        return self.cache_format % {'scope': self.scope, 'ident': ident}


class LoginAddressThrottle(SimpleRateThrottle):
    """Stops one address from trying many different accounts. Generous
    enough for a whole school signing in at once."""
    scope = 'login_address'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': self.get_ident(request)}
