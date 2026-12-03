from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .constants import COURSE_NOTIFICATION_COOLDOWN
from .models import Course, Subscription


@shared_task
def send_course_update_notification(course_id):
    """Ставит по одной задаче на каждого активного подписчика курса.

    Сама задача письма не отправляет: ошибка SMTP у одного адресата не влияет на остальных,
    а повтор касается только того письма, которое не ушло.
    Возвращает количество поставленных в очередь писем.
    """
    course = Course.objects.filter(pk=course_id).first()
    if course is None:
        return 0

    emails = list(
        Subscription.objects
        .filter(course=course, user__is_active=True)
        .exclude(user__email="")
        .values_list("user__email", flat=True)
    )
    for email in emails:
        send_course_update_email.delay(course_id, email)
    return len(emails)


@shared_task(autoretry_for=(OSError, SMTPException), retry_backoff=True, max_retries=3)
def send_course_update_email(course_id, email):
    """Отправляет одно письмо одному получателю.

    Адрес проверяется ещё раз в момент отправки: если подписка отменена
    или пользователь заблокирован после постановки задачи, письмо не уходит.
    Возвращает 1, если письмо отправлено, иначе 0.
    """
    course = Course.objects.filter(pk=course_id).first()
    if course is None:
        return 0

    still_subscribed = Subscription.objects.filter(
        course=course,
        user__email=email,
        user__is_active=True,
    ).exists()
    if not still_subscribed:
        return 0

    subject = f'Обновление курса «{course.title}»'
    body = (
        f'Курс «{course.title}» обновлён. Загляните в академию, чтобы увидеть новые материалы.\n\n'
        'Вы получили это письмо, потому что подписаны на обновления курса.'
    )
    return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [email], fail_silently=False)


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
