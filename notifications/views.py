'''
Views for listing and interacting with internal notifications.
'''

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import ListView

from notifications.models import Notification, NotificationType
from notifications.services import NotificationService


class NotificationListView(LoginRequiredMixin, ListView):
    '''
    Lists all notifications for the authenticated user within the current tenant (PRD RF-23, Sprint 15).
    Supports filtering between all vs unread only and by notification type.
    '''

    model = Notification
    template_name = 'notifications/notification_list.html'
    context_object_name = 'notifications'
    paginate_by = 25

    def get_queryset(self):
        tenant = getattr(self.request, 'tenant', None)
        if not tenant:
            return Notification.objects.none()

        unread_only = (
            self.request.GET.get('unread') in ('1', 'true', 'True') or
            self.request.GET.get('filter') == 'unread'
        )
        notification_type = self.request.GET.get('type') or None
        return NotificationService.get_user_notifications(
            tenant=tenant,
            user=self.request.user,
            unread_only=unread_only,
            notification_type=notification_type,
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = getattr(self.request, 'tenant', None)
        if tenant:
            user_notifications = Notification.objects.filter(tenant=tenant, user=self.request.user)
            context['unread_count'] = user_notifications.filter(read_at__isnull=True).count()
            context['total_count'] = user_notifications.count()
            context['current_filter'] = 'unread' if (
                self.request.GET.get('unread') in ('1', 'true', 'True') or
                self.request.GET.get('filter') == 'unread'
            ) else 'all'
            context['current_type'] = self.request.GET.get('type', '')
            context['notification_types'] = NotificationType.choices
        return context


class NotificationMarkReadView(LoginRequiredMixin, View):
    '''
    Marks a single notification or all notifications as read.
    '''

    def post(self, request, pk=None, *args, **kwargs):
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            raise Http404(_('Tenant não identificado.'))

        next_url = request.POST.get('next', request.META.get('HTTP_REFERER', 'notifications:notification_list'))

        if pk:
            notification = get_object_or_404(Notification, pk=pk, tenant=tenant, user=request.user)
            notification.mark_as_read()
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'ok', 'read': True, 'id': notification.id})
        else:
            # Mark all as read
            count = NotificationService.mark_all_as_read(tenant, request.user)
            messages.success(request, _(f'{count} notificações marcadas como lidas.'))
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'ok', 'count': count})

        return redirect(next_url)


class NotificationMarkUnreadView(LoginRequiredMixin, View):
    '''
    Marks a specific notification as unread.
    '''

    def post(self, request, pk, *args, **kwargs):
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            raise Http404(_('Tenant não identificado.'))

        next_url = request.POST.get('next', request.META.get('HTTP_REFERER', 'notifications:notification_list'))
        notification = get_object_or_404(Notification, pk=pk, tenant=tenant, user=request.user)
        notification.mark_as_unread()

        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
            return JsonResponse({'status': 'ok', 'read': False, 'id': notification.id})

        return redirect(next_url)


class NotificationClickRedirectView(LoginRequiredMixin, View):
    '''
    Marks notification as read upon click and redirects directly to target resource (action_url / download_url).
    '''

    def get(self, request, pk, *args, **kwargs):
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            raise Http404(_('Tenant não identificado.'))

        notification = get_object_or_404(Notification, pk=pk, tenant=tenant, user=request.user)
        notification.mark_as_read()

        action_url = notification.get_action_url()
        if action_url:
            return redirect(action_url)

        return redirect('notifications:notification_list')
