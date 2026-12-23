from django.db import transaction
from django.utils import timezone

from .constants import COURSE_NOTIFICATION_COOLDOWN
from .models import Course
from .tasks import send_course_update_notification


def notify_course_update(course):
    """Решает, отправить письмо сейчас или отложить. Вызывать под блокировкой строки курса.

    - Прошло 4 часа с последней рассылки (или рассылок не было): письмо уходит после коммита,
      время рассылки сохраняется.
    - Не прошло: курс помечается как ожидающий, письмо отправит periodic-задача.
    Возвращает True, если рассылка поставлена в очередь сейчас.
    """
    now = timezone.now()
    last = course.last_notified_at

    if last and now - last < COURSE_NOTIFICATION_COOLDOWN:
        Course.objects.filter(pk=course.pk).update(has_pending_notification=True)
        return False

    Course.objects.filter(pk=course.pk).update(last_notified_at=now, has_pending_notification=False)
    course_id = course.pk
    # Письмо уходит только после коммита: при откате транзакции рассылки не будет
    transaction.on_commit(lambda: send_course_update_notification.delay(course_id))
    return True
