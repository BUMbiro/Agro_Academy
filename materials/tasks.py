from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mass_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .constants import COURSE_NOTIFICATION_COOLDOWN
from .models import Course, Subscription


@shared_task(autoretry_for=(OSError, SMTPException), retry_backoff=True, max_retries=3)
def send_course_update_notification(course_id):
    """Отправляет письма активным подписчикам курса об обновлении."""
    course = Course.objects.filter(pk=course_id).first()
    if course is None:
        return 0

    emails = list(
        Subscription.objects.filter(course=course, user__is_active=True)
        .values_list('user__email', flat=True)
    )
    if not emails:
        return 0

    subject = f'Обновление курса «{course.title}»'
    body = (
        f'Курс «{course.title}» обновлён. Загляните в академию, чтобы увидеть новые материалы.\n\n'
        'Вы получили это письмо, потому что подписаны на обновления курса.'
    )
    # Отдельное сообщение на каждого получателя: адреса не видны друг другу.
    # send_mass_mail открывает одно соединение с SMTP на всю рассылку.
    messages = [(subject, body, settings.DEFAULT_FROM_EMAIL, [email]) for email in emails]
    return send_mass_mail(messages, fail_silently=False)


@shared_task
def send_pending_course_notifications():
    """Отправляет отложенные рассылки, по которым прошло 4 часа с последней отправки.

    Выборка и сброс флагов выполняются батчем под блокировкой строк, письма ставятся в очередь
    после выхода из транзакции. Возвращает количество курсов, для которых поставлена рассылка.
    """
    now = timezone.now()
    with transaction.atomic():
        course_ids = list(
            Course.objects.select_for_update()
            .filter(has_pending_notification=True)
            .filter(
                Q(last_notified_at__isnull=True)
                | Q(last_notified_at__lte=now - COURSE_NOTIFICATION_COOLDOWN)
            )
            .values_list('pk', flat=True)
        )
        if course_ids:
            Course.objects.filter(pk__in=course_ids).update(
                last_notified_at=now,
                has_pending_notification=False,
            )

    for course_id in course_ids:
        send_course_update_notification.delay(course_id)
    return len(course_ids)
