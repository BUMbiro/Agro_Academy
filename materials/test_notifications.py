from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from materials.models import Course, Lesson, Subscription
from materials.tasks import send_pending_course_notifications

User = get_user_model()


class CourseNotificationBaseMixin:
    """Общая подготовка: владелец, подписчик, курс с уроком."""

    def setUp(self):
        self.owner = User.objects.create_user(email='owner_n@agro.ru', password='test12345')
        self.student = User.objects.create_user(email='student_n@agro.ru', password='test12345')
        self.course = Course.objects.create(title='Курс', owner=self.owner)
        self.lesson = Lesson.objects.create(course=self.course, title='Урок', owner=self.owner)
        Subscription.objects.create(user=self.student, course=self.course)
        self.client.force_authenticate(user=self.owner)

    def _set_course_fields(self, **fields):
        # update() не вызывает auto_now и не трогает другие поля, поэтому значения задаются точно
        Course.objects.filter(pk=self.course.pk).update(**fields)

    def _last_notified_hours_ago(self, hours):
        self._set_course_fields(last_notified_at=timezone.now() - timedelta(hours=hours))

    def _patch_course(self, **data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.patch(reverse('course-detail', args=[self.course.id]), data)

    def _patch_lesson(self, **data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.patch(reverse('lesson-update', args=[self.lesson.id]), data)


class CourseUpdateNotificationTests(CourseNotificationBaseMixin, APITestCase):
    """Рассылка при обновлении курса и уроков: не чаще раза в 4 часа."""

    def test_first_update_sends_and_stores_last_notified(self):
        response = self._patch_course(title='Новое название')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.student.email])
        self.course.refresh_from_db()
        self.assertIsNotNone(self.course.last_notified_at)
        self.assertFalse(self.course.has_pending_notification)

    def test_update_after_4_hours_sends(self):
        self._last_notified_hours_ago(5)
        self._patch_course(title='Новое название')
        self.assertEqual(len(mail.outbox), 1)

    def test_update_within_4_hours_is_marked_pending_without_mail(self):
        self._last_notified_hours_ago(1)
        self._patch_course(title='Новое название')
        self.assertEqual(len(mail.outbox), 0)
        self.course.refresh_from_db()
        self.assertTrue(self.course.has_pending_notification)

    def test_failed_update_does_not_notify(self):
        self._last_notified_hours_ago(5)
        response = self._patch_course(video_url='https://vimeo.com/123')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(len(mail.outbox), 0)

    def test_lesson_update_after_4_hours_sends(self):
        self._last_notified_hours_ago(5)
        response = self._patch_lesson(title='Новый урок')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)

    def test_lesson_update_within_4_hours_is_marked_pending(self):
        self._last_notified_hours_ago(2)
        self._patch_lesson(title='Новый урок')
        self.assertEqual(len(mail.outbox), 0)
        self.course.refresh_from_db()
        self.assertTrue(self.course.has_pending_notification)

    def test_lesson_update_touches_course_updated_at(self):
        self._last_notified_hours_ago(2)
        self._patch_lesson(title='Новый урок')
        self.course.refresh_from_db()
        self.assertGreater(self.course.updated_at, timezone.now() - timedelta(minutes=1))

    def test_no_subscribers_no_mail(self):
        Subscription.objects.all().delete()
        self._last_notified_hours_ago(5)
        self._patch_course(title='Новое название')
        self.assertEqual(len(mail.outbox), 0)


class LessonCreateNotificationTests(CourseNotificationBaseMixin, APITestCase):
    """Создание нового урока обновляет курс и рассылает письма по тем же правилам."""

    def _create_lesson(self, **data):
        payload = {'course': self.course.id, 'title': 'Новый урок'}
        payload.update(data)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse('lesson-create'), payload)

    def test_create_lesson_after_4_hours_sends_mail(self):
        self._last_notified_hours_ago(5)
        response = self._create_lesson()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.student.email])

    def test_create_lesson_within_4_hours_is_marked_pending(self):
        self._last_notified_hours_ago(1)
        response = self._create_lesson()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 0)
        self.course.refresh_from_db()
        self.assertTrue(self.course.has_pending_notification)

    def test_create_lesson_touches_course_updated_at(self):
        self._last_notified_hours_ago(2)
        self._set_course_fields(updated_at=timezone.now() - timedelta(days=1))
        self._create_lesson()
        self.course.refresh_from_db()
        self.assertGreater(self.course.updated_at, timezone.now() - timedelta(minutes=1))

    def test_failed_lesson_create_does_not_notify(self):
        self._last_notified_hours_ago(5)
        response = self._create_lesson(title='')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(len(mail.outbox), 0)


class PendingNotificationTests(CourseNotificationBaseMixin, APITestCase):
    """Периодическая задача отправляет отложенные рассылки после истечения 4 часов."""

    def test_pending_sent_after_cooldown(self):
        self._set_course_fields(
            last_notified_at=timezone.now() - timedelta(hours=5),
            has_pending_notification=True,
        )
        sent = send_pending_course_notifications()
        self.assertEqual(sent, 1)
        self.assertEqual(len(mail.outbox), 1)
        self.course.refresh_from_db()
        self.assertFalse(self.course.has_pending_notification)
        self.assertGreater(self.course.last_notified_at, timezone.now() - timedelta(minutes=1))

    def test_pending_not_sent_before_cooldown(self):
        self._set_course_fields(
            last_notified_at=timezone.now() - timedelta(hours=1),
            has_pending_notification=True,
        )
        sent = send_pending_course_notifications()
        self.assertEqual(sent, 0)
        self.assertEqual(len(mail.outbox), 0)
        self.course.refresh_from_db()
        self.assertTrue(self.course.has_pending_notification)

    def test_pending_without_previous_notification_is_sent(self):
        self._set_course_fields(last_notified_at=None, has_pending_notification=True)
        self.assertEqual(send_pending_course_notifications(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_pending_is_sent_only_once(self):
        self._set_course_fields(
            last_notified_at=timezone.now() - timedelta(hours=5),
            has_pending_notification=True,
        )
        send_pending_course_notifications()
        self.assertEqual(send_pending_course_notifications(), 0)
        self.assertEqual(len(mail.outbox), 1)


class RecipientFilterTests(CourseNotificationBaseMixin, APITestCase):
    """Подписчики без email не попадают в рассылку."""

    def test_subscriber_with_empty_email_is_skipped(self):
        no_mail = User.objects.create_user(email='nomail_n@agro.ru', password='test12345')
        Subscription.objects.create(user=no_mail, course=self.course)
        # Пустой email в обход валидации (create_user его не допускает)
        User.objects.filter(pk=no_mail.pk).update(email='')

        self._last_notified_hours_ago(5)
        self._patch_course(title='Новое название')

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.student.email])


class PerRecipientEmailTests(CourseNotificationBaseMixin, APITestCase):
    """Каждый подписчик получает отдельное письмо, отправка идёт отдельной задачей."""

    def test_each_subscriber_gets_own_message(self):
        second = User.objects.create_user(email='second_n@agro.ru', password='test12345')
        Subscription.objects.create(user=second, course=self.course)

        self._last_notified_hours_ago(5)
        self._patch_course(title='Новое название')

        self.assertEqual(len(mail.outbox), 2)
        for message in mail.outbox:
            self.assertEqual(len(message.to), 1)
        recipients = sorted(message.to[0] for message in mail.outbox)
        self.assertEqual(recipients, sorted([self.student.email, second.email]))

    def test_inactive_subscriber_gets_no_message(self):
        User.objects.filter(pk=self.student.pk).update(is_active=False)

        self._last_notified_hours_ago(5)
        self._patch_course(title='Новое название')

        self.assertEqual(len(mail.outbox), 0)

    def test_email_task_skips_address_that_is_not_subscribed(self):
        from materials.tasks import send_course_update_email

        result = send_course_update_email(self.course.pk, 'stranger_n@agro.ru')

        self.assertEqual(result, 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_task_sends_to_subscribed_address(self):
        from materials.tasks import send_course_update_email

        result = send_course_update_email(self.course.pk, self.student.email)

        self.assertEqual(result, 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.student.email])
