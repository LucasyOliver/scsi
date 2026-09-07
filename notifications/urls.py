'''
URL patterns for notifications app.
'''

from django.urls import path
from notifications import views

app_name = 'notifications'

urlpatterns = [
    path('', views.NotificationListView.as_view(), name='notification_list'),
    path('mark-all-read/', views.NotificationMarkReadView.as_view(), name='notification_mark_all_read'),
    path('<int:pk>/mark-read/', views.NotificationMarkReadView.as_view(), name='notification_mark_read'),
    path('<int:pk>/mark-unread/', views.NotificationMarkUnreadView.as_view(), name='notification_mark_unread'),
    path('<int:pk>/go/', views.NotificationClickRedirectView.as_view(), name='notification_go'),
]
