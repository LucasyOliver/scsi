'''
Tests for notifications service and views.
'''

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from notifications.models import Notification, NotificationType
from notifications.services import NotificationService
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

User = get_user_model()


class NotificationTestCase(TestCase):
    '''
    Test cases for notifications.
    '''

    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Alpha Corretora',
            legal_name='Alpha Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-corretora',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.user = User.objects.create_user(
            email='user@alpha.com.br',
            password='Password123!',
            first_name='Lucas',
            last_name='Oliveira'
        )
        TenantMembership.objects.create(
            tenant=self.tenant,
            user=self.user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

    def test_notification_creation_and_mark_read(self):
        '''Tests creating and marking notification as read.'''
        n = NotificationService.notify_user(
            tenant=self.tenant,
            user=self.user,
            notification_type=NotificationType.REPORT_READY,
            title='Relatório Pronto',
            message='Seu arquivo CSV foi gerado.',
            payload={'id': 123}
        )

        self.assertFalse(n.is_read)
        self.assertEqual(NotificationService.get_user_notifications(self.tenant, self.user, unread_only=True).count(), 1)

        # Mark as read
        n.mark_as_read()
        self.assertTrue(n.is_read)
        self.assertEqual(NotificationService.get_user_notifications(self.tenant, self.user, unread_only=True).count(), 0)

    def test_mark_all_read_view(self):
        '''Tests POST /notifications/mark-all-read/ endpoint.'''
        NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Aviso 1', 'Msg 1')
        NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Aviso 2', 'Msg 2')

        self.client.force_login(self.user)
        resp = self.client.post(reverse('notifications:notification_mark_all_read'))
        self.assertEqual(resp.status_code, 302)

        unread = Notification.objects.filter(tenant=self.tenant, user=self.user, read_at__isnull=True).count()
        self.assertEqual(unread, 0)
