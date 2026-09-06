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

from notifications.models import Notification
from notifications.services import NotificationService


class NotificationListView(LoginRequiredMixin, ListView):
    '''
    Lists all notifications for the authenticated user within the current tenant.
    '''

    model = Notification
    template_name = 'notifications/notification_list.html'
    context_object_name = 'notifications'
    paginate_by = 25

    def get_queryset(self):
        tenant = getattr(self.request, 'tenant', None)
        if not tenant:
            return Notification.objects.none()
        return NotificationService.get_user_notifications(tenant, self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = getattr(self.request, 'tenant', None)
        if tenant:
            context['unread_count'] = Notification.objects.filter(
                tenant=tenant,
                user=self.request.user,
                read_at__isnull=True
            ).count()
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
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'ok', 'read': True})
        else:
            # Mark all as read
            count = NotificationService.mark_all_as_read(tenant, request.user)
            messages.success(request, _(f'{count} notificações marcadas como lidas.'))
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'ok', 'count': count})

        return redirect(next_url)
