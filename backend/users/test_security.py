from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

User = get_user_model()
PASSWORD = 'Sunny-Desk-42'


class SignInSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('aster', password=PASSWORD, role='TEACHER')
        self.admin = User.objects.create_user('office', password=PASSWORD, role='ADMIN')

    def sign_in(self, username='aster', password=PASSWORD):
        return self.client.post('/api/token/', {'username': username, 'password': password})

    def get(self, access, url='/api/terms/'):
        return self.client.get(url, HTTP_AUTHORIZATION=f'Bearer {access}').status_code

    def refresh(self, token):
        return self.client.post('/api/token/refresh/', {'refresh': token})

    def change(self, access, old, new):
        return self.client.post('/api/users/change_password/', {'old_password': old, 'new_password': new},
                                HTTP_AUTHORIZATION=f'Bearer {access}')

    def test_changing_the_password_signs_out_every_other_device(self):
        lost_phone, laptop = self.sign_in().data, self.sign_in().data
        new = self.change(laptop['access'], PASSWORD, 'Rainy-Chalk-77').data
        self.assertEqual(self.get(lost_phone['access']), 401)
        self.assertEqual(self.refresh(lost_phone['refresh']).status_code, 401)
        self.assertEqual(self.get(new['access']), 200)
        self.assertEqual(self.refresh(new['refresh']).status_code, 200)

    def test_reset_and_deactivation_end_sessions_at_once(self):
        for action in ('reset_password', 'deactivate'):
            tokens = self.sign_in().data
            self.client.force_authenticate(self.admin)
            self.assertEqual(self.client.post(f'/api/users/{self.user.id}/{action}/').status_code, 200)
            self.client.force_authenticate(None)
            self.assertEqual(self.get(tokens['access']), 401, action)
            self.assertEqual(self.refresh(tokens['refresh']).status_code, 401, action)
            self.user.set_password(PASSWORD)
            self.user.must_change_password = False
            self.user.is_active = True
            self.user.save()

    def test_a_refresh_token_works_once_and_picks_up_changes(self):
        from rest_framework_simplejwt.tokens import AccessToken
        tokens = self.sign_in().data
        User.objects.filter(id=self.user.id).update(role='ADMIN')
        fresh = self.refresh(tokens['refresh'])
        self.assertEqual(AccessToken(fresh.data['access'])['role'], 'ADMIN')
        self.assertEqual(self.refresh(tokens['refresh']).status_code, 401)
        self.assertEqual(self.refresh('nonsense').status_code, 401)

    def test_a_temporary_password_only_opens_the_change_password_page(self):
        User.objects.filter(id=self.user.id).update(must_change_password=True)
        access = self.sign_in().data['access']
        self.assertEqual(self.get(access), 403)
        self.assertEqual(self.get(access, '/api/students/'), 403)
        self.assertEqual(self.change(access, PASSWORD, PASSWORD).status_code, 400)
        new = self.change(access, PASSWORD, 'Rainy-Chalk-77')
        self.assertEqual(self.get(new.data['access']), 200)

    def test_a_whole_school_can_sign_in_from_one_address(self):
        for i in range(40):
            User.objects.create_user(f'person{i}', password=PASSWORD)
        self.assertEqual({self.sign_in(f'person{i}').status_code for i in range(40)}, {200})

    def test_guessing_one_password_is_stopped_without_blocking_others(self):
        codes = [self.sign_in(password=f'guess{i}').status_code for i in range(12)]
        self.assertEqual(codes, [401] * 10 + [429] * 2)
        self.assertEqual(self.sign_in(username='ASTER ').status_code, 429)
        self.assertEqual(self.sign_in('office').status_code, 200)
