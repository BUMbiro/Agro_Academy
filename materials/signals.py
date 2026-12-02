from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Course, Lesson


@receiver(post_save, sender=Course)
def mark_course_updated(sender, instance, created, **kwargs):
    """При обновлении курса ставим флаг для рассылки."""
    if not created and not kwargs.get('update_fields'):
        # Если сохраняем курс, и это не создание, и не обновление отдельных полей
        instance.has_pending_notification = True
        instance.save(update_fields=['has_pending_notification'])


@receiver(post_save, sender=Lesson)
def update_course_on_lesson_save(sender, instance, created, **kwargs):
    """При создании/обновлении урока обновляем время и флаг у курса."""
    if not created:  # Реагируем только на изменения урока
        course = instance.course
        course.has_pending_notification = True
        # Пересохраняем курс, чтобы обновился updated_at (auto_now=True)
        course.save(update_fields=['has_pending_notification', 'updated_at'])
