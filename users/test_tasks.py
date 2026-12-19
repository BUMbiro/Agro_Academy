from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from users.tasks import deactivate_inactive_users, get_inactivity_threshold

User = get_user_model()
MSK = ZoneInfo('Europe/Moscow')


def make_user(email, *, last_login=None, joined_days_ago=0, **extra):
    user = User.objects.create_user(email=email, password='test12345', **extra)
    User.objects.filter(pk=user.pk).update(
        last_login=last_login,
        date_joined=timezone.now() - timedelta(days=joined_days_ago),
    )
    return user


@override_settings(INACTIVE_USER_MONTHS=1)
class DeactivateInactiveUsersTests(TestCase):

    def test_user_not_logged_in_for_over_month_is_blocked(self):
        user = make_user('old@agro.ru', last_login=timezone.now() - timedelta(days=90))
        deactivate_inactive_users()
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_recent_login_stays_active(self):
        user = make_user('fresh@agro.ru', last_login=timezone.now() - timedelta(days=10))
        deactivate_inactive_users()
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_login_just_before_threshold_is_blocked(self):
        user = make_user('edge_old@agro.ru', last_login=get_inactivity_threshold() - timedelta(hours=1))
        deactivate_inactive_users()
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_login_just_after_threshold_stays_active(self):
        user = make_user('edge_new@agro.ru', last_login=get_inactivity_threshold() + timedelta(hours=1))
        deactivate_inactive_users()
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_never_logged_in_and_registered_long_ago_is_blocked(self):
        user = make_user('ghost@agro.ru', last_login=None, joined_days_ago=90)
        deactivate_inactive_users()
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_never_logged_in_but_recently_registered_stays_active(self):
        user = make_user('new@agro.ru', last_login=None, joined_days_ago=2)
        deactivate_inactive_users()
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_superuser_is_never_blocked(self):
        admin = make_user(
            'admin@agro.ru', last_login=timezone.now() - timedelta(days=200),
            is_superuser=True, is_staff=True,
        )
        deactivate_inactive_users()
        admin.refresh_from_db()
        self.assertTrue(admin.is_active)

    def test_staff_is_never_blocked(self):
        staff = make_user(
            'staff@agro.ru', last_login=timezone.now() - timedelta(days=200), is_staff=True,
        )
        deactivate_inactive_users()
        staff.refresh_from_db()
        self.assertTrue(staff.is_active)

    def test_returns_number_of_blocked_users(self):
        make_user('a@agro.ru', last_login=timezone.now() - timedelta(days=90))
        make_user('b@agro.ru', last_login=timezone.now() - timedelta(days=120))
        make_user('c@agro.ru', last_login=timezone.now() - timedelta(days=1))
        self.assertEqual(deactivate_inactive_users(), 2)


@override_settings(INACTIVE_USER_MONTHS=1)
class CalendarMonthThresholdTests(TestCase):

    @patch('django.utils.timezone.now', return_value=datetime(2026, 3, 31, 12, 0, tzinfo=MSK))
    def test_threshold_is_calendar_month_back(self, mocked_now):
        # 31 марта минус один календарный месяц — 28 февраля 2026 (не «30 дней назад»)
        self.assertEqual(get_inactivity_threshold(), datetime(2026, 2, 28, 12, 0, tzinfo=MSK))
