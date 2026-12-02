import logging

from celery import shared_task
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .models import User

logger = logging.getLogger(__name__)


def get_inactivity_threshold():
    """Момент, раньше которого последний вход считается слишком давним.

    Календарные месяцы: от текущего момента в локальной таймзоне отнимается N месяцев.
    Например, 31 марта минус 1 месяц — это 28 (29) февраля.
    """
    now_local = timezone.localtime(timezone.now())
    return now_local - relativedelta(months=settings.INACTIVE_USER_MONTHS)


@shared_task
def deactivate_inactive_users():
    """Блокирует пользователей, которые не заходили дольше INACTIVE_USER_MONTHS месяцев.

    - Выборка: активные пользователи, у которых last_login раньше порога.
      Если входа не было никогда, используется дата регистрации (date_joined).
    - Администраторы (is_staff и is_superuser) не блокируются.
    - Обновление одним запросом UPDATE, а не по одному пользователю.
    Возвращает количество заблокированных пользователей.
    """
    threshold = get_inactivity_threshold()

    inactive = User.objects.filter(
        is_active=True,
        is_staff=False,
        is_superuser=False,
    ).filter(
        Q(last_login__lt=threshold)
        | Q(last_login__isnull=True, date_joined__lt=threshold)
    )
    deactivated = inactive.update(is_active=False)

    logger.info('Заблокировано неактивных пользователей: %s', deactivated)
    return deactivated
