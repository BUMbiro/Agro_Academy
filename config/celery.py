import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('config')
# Все настройки с префиксом CELERY_ берутся из settings.py
app.config_from_object('django.conf:settings', namespace='CELERY')
# Ищем tasks.py во всех INSTALLED_APPS
app.autodiscover_tasks()
