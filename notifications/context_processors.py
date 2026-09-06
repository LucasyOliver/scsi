'''
Context processors providing unread notifications count and recent notifications.
'''

from notifications.models import Notification


def notifications_context(request):
    '''
    Injects unread count and recent notifications into template context.
    '''
    tenant = getattr(request, 'tenant', None)
    user = getattr(request, 'user', None)

    if tenant and user and user.is_authenticated:
        unread_count = Notification.objects.filter(
            tenant=tenant,
            user=user,
            read_at__isnull=True
        ).count()
        recent_notifications = Notification.objects.filter(
            tenant=tenant,
            user=user
        ).order_by('-created_at')[:5]
        return {
            'unread_notifications_count': unread_count,
            'recent_notifications': recent_notifications,
        }

    return {
        'unread_notifications_count': 0,
        'recent_notifications': [],
    }
