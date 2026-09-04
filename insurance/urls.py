'''
URL configuration for insurance app.
'''

from django.urls import path
from insurance import views

app_name = 'insurance'

urlpatterns = [
    # Branches (Ramos)
    path('branches/', views.InsuranceBranchListView.as_view(), name='branch_list'),
    path('branches/new/', views.InsuranceBranchCreateView.as_view(), name='branch_create'),
    path('branches/<int:pk>/', views.InsuranceBranchDetailView.as_view(), name='branch_detail'),
    path('branches/<int:pk>/edit/', views.InsuranceBranchUpdateView.as_view(), name='branch_update'),
    path('branches/<int:pk>/delete/', views.InsuranceBranchDeleteView.as_view(), name='branch_delete'),

    # Proposals (Propostas)
    path('proposals/', views.ProposalListView.as_view(), name='proposal_list'),
    path('proposals/new/', views.ProposalCreateView.as_view(), name='proposal_create'),
    path('proposals/<int:pk>/', views.ProposalDetailView.as_view(), name='proposal_detail'),
    path('proposals/<int:pk>/edit/', views.ProposalUpdateView.as_view(), name='proposal_update'),
    path('proposals/<int:pk>/delete/', views.ProposalDeleteView.as_view(), name='proposal_delete'),
    path('proposals/<int:pk>/convert/', views.ProposalConvertView.as_view(), name='proposal_convert'),
    path('proposals/<int:proposal_pk>/items/new/', views.ProposalItemCreateView.as_view(), name='proposal_item_create'),

    # Policies (Apólices)
    path('policies/', views.PolicyListView.as_view(), name='policy_list'),
    path('policies/new/', views.PolicyCreateView.as_view(), name='policy_create'),
    path('policies/<int:pk>/', views.PolicyDetailView.as_view(), name='policy_detail'),
    path('policies/<int:pk>/edit/', views.PolicyUpdateView.as_view(), name='policy_update'),
    path('policies/<int:pk>/delete/', views.PolicyDeleteView.as_view(), name='policy_delete'),
    path('policies/<int:policy_pk>/items/new/', views.PolicyItemCreateView.as_view(), name='policy_item_create'),

    # Items & Coverages
    path('items/<int:item_pk>/coverages/new/', views.ItemCoverageCreateView.as_view(), name='item_coverage_create'),
    path('items/<int:pk>/delete/', views.CoveredItemDeleteView.as_view(), name='item_delete'),
]
