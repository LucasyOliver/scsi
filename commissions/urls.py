'''
URL configuration for the Commissions app.
'''

from django.urls import path
from commissions.views import (
    AgentCreateView,
    AgentDetailView,
    AgentListView,
    AgentUpdateView,
    CommercialReportExportCSVView,
    CommercialReportView,
    CommissionCalculateView,
    CommissionDetailView,
    CommissionListView,
    CommissionRuleCreateView,
    CommissionRuleDeleteView,
    CommissionRuleListView,
    CommissionRuleUpdateView,
    CommissionSettlementApproveView,
    CommissionSettlementBatchApproveView,
    CommissionSettlementDetailView,
    CommissionSettlementListView,
    CommissionSettlementPayView,
    ProducerCreateView,
    ProducerDetailView,
    ProducerListView,
    ProducerUpdateView,
)

app_name = 'commissions'

urlpatterns = [
    # Dashboard & Commissions overview
    path('', CommissionListView.as_view(), name='commission_list'),
    path('<int:pk>/', CommissionDetailView.as_view(), name='commission_detail'),
    path('calculate/', CommissionCalculateView.as_view(), name='commission_calculate'),

    # Settlements (Repasses) & Approvals
    path('settlements/', CommissionSettlementListView.as_view(), name='settlement_list'),
    path('settlements/<int:pk>/', CommissionSettlementDetailView.as_view(), name='settlement_detail'),
    path('settlements/<int:pk>/approve/', CommissionSettlementApproveView.as_view(), name='settlement_approve'),
    path('settlements/<int:pk>/pay/', CommissionSettlementPayView.as_view(), name='settlement_pay'),
    path('settlements/batch-approve/', CommissionSettlementBatchApproveView.as_view(), name='settlement_batch_approve'),

    # Commercial Hierarchy: Agents & Producers
    path('agents/', AgentListView.as_view(), name='agent_list'),
    path('agents/new/', AgentCreateView.as_view(), name='agent_create'),
    path('agents/<int:pk>/', AgentDetailView.as_view(), name='agent_detail'),
    path('agents/<int:pk>/edit/', AgentUpdateView.as_view(), name='agent_update'),

    path('producers/', ProducerListView.as_view(), name='producer_list'),
    path('producers/new/', ProducerCreateView.as_view(), name='producer_create'),
    path('producers/<int:pk>/', ProducerDetailView.as_view(), name='producer_detail'),
    path('producers/<int:pk>/edit/', ProducerUpdateView.as_view(), name='producer_update'),

    # Commission Rules
    path('rules/', CommissionRuleListView.as_view(), name='rule_list'),
    path('rules/new/', CommissionRuleCreateView.as_view(), name='rule_create'),
    path('rules/<int:pk>/edit/', CommissionRuleUpdateView.as_view(), name='rule_update'),
    path('rules/<int:pk>/delete/', CommissionRuleDeleteView.as_view(), name='rule_delete'),

    # Commercial Reports & CSV Export
    path('reports/', CommercialReportView.as_view(), name='report'),
    path('reports/export-csv/', CommercialReportExportCSVView.as_view(), name='report_export_csv'),
]
