'''
URL configuration for the CRM app.
'''

from django.urls import path
from crm.views import (
    CRMGridView,
    CRMKanbanView,
    NegotiationCreateView,
    NegotiationDeleteView,
    NegotiationDetailView,
    NegotiationMoveView,
    NegotiationUpdateView,
    PipelineCreateView,
    PipelineListView,
    PipelineStageCreateView,
    PipelineStageUpdateView,
    PipelineUpdateView,
    StageReorderView,
)

app_name = 'crm'

urlpatterns = [
    # Visual CRM Views
    path('', CRMKanbanView.as_view(), name='kanban'),
    path('grid/', CRMGridView.as_view(), name='grid'),

    # Negotiations
    path('negotiations/new/', NegotiationCreateView.as_view(), name='negotiation_create'),
    path('negotiations/<int:pk>/', NegotiationDetailView.as_view(), name='negotiation_detail'),
    path('negotiations/<int:pk>/edit/', NegotiationUpdateView.as_view(), name='negotiation_update'),
    path('negotiations/<int:pk>/delete/', NegotiationDeleteView.as_view(), name='negotiation_delete'),
    path('negotiations/<int:pk>/move/', NegotiationMoveView.as_view(), name='negotiation_move'),

    # Pipelines & Stage Configuration
    path('pipelines/', PipelineListView.as_view(), name='pipeline_list'),
    path('pipelines/new/', PipelineCreateView.as_view(), name='pipeline_create'),
    path('pipelines/<int:pk>/', PipelineUpdateView.as_view(), name='pipeline_update'),
    path('pipelines/<int:pipeline_pk>/stages/new/', PipelineStageCreateView.as_view(), name='stage_create'),
    path('stages/<int:pk>/edit/', PipelineStageUpdateView.as_view(), name='stage_update'),
    path('stages/<int:pk>/reorder/', StageReorderView.as_view(), name='stage_reorder'),
]
