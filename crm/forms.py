'''
Forms for CRM domain entities (Pipelines, Stages, Negotiations).
Styled with ConcreteOS design system tokens.
'''

from django import forms
from accounts.models import CustomUser
from clients.models import Client
from crm.models import Negotiation, NegotiationStatus, Pipeline, PipelineStage

INPUT_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] placeholder:text-[#6B7280] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)

SELECT_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)

TEXTAREA_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] placeholder:text-[#6B7280] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)


class NegotiationForm(forms.ModelForm):
    '''
    Form to create or update a Negotiation (Oportunidade Comercial).
    '''

    class Meta:
        model = Negotiation
        fields = [
            'title',
            'client',
            'pipeline',
            'stage',
            'producer',
            'value_amount',
            'expected_close_date',
            'status',
            'notes',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Seguro Frota 10 caminhões - Transportadora Silva'}),
            'client': forms.Select(attrs={'class': SELECT_CSS}),
            'pipeline': forms.Select(attrs={'class': SELECT_CSS}),
            'stage': forms.Select(attrs={'class': SELECT_CSS}),
            'producer': forms.Select(attrs={'class': SELECT_CSS}),
            'value_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'expected_close_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'status': forms.Select(attrs={'class': SELECT_CSS}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Necessidades do cliente, concorrência, prazo de decisão...'}),
        }

    def __init__(self, tenant=None, pipeline_id=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

        if tenant:
            self.fields['client'].queryset = Client.objects.filter(tenant=tenant)
            self.fields['pipeline'].queryset = Pipeline.objects.filter(tenant=tenant, is_active=True)
            self.fields['producer'].queryset = CustomUser.objects.filter(
                tenant_memberships__tenant=tenant,
                tenant_memberships__is_active=True
            ).distinct()

            # Contextual filtering for stages
            selected_pipeline_id = pipeline_id
            if not selected_pipeline_id and self.instance.pk:
                selected_pipeline_id = self.instance.pipeline_id
            if not selected_pipeline_id:
                default_pipe = Pipeline.objects.filter(tenant=tenant, is_default=True).first()
                if default_pipe:
                    selected_pipeline_id = default_pipe.id
                    self.fields['pipeline'].initial = default_pipe.id

            if selected_pipeline_id:
                self.fields['stage'].queryset = PipelineStage.objects.filter(
                    pipeline_id=selected_pipeline_id,
                    is_active=True
                ).order_by('order')
            else:
                self.fields['stage'].queryset = PipelineStage.objects.filter(
                    pipeline__tenant=tenant,
                    is_active=True
                ).order_by('pipeline', 'order')

    def clean(self):
        cleaned_data = super().clean()
        pipeline = cleaned_data.get('pipeline')
        stage = cleaned_data.get('stage')
        client = cleaned_data.get('client')

        if pipeline and stage:
            if stage.pipeline_id != pipeline.id:
                self.add_error('stage', 'A etapa selecionada não pertence ao pipeline informado.')

        if self.tenant:
            if pipeline and pipeline.tenant_id != self.tenant.id:
                self.add_error('pipeline', 'O pipeline informado pertence a outro tenant.')
            if client and client.tenant_id != self.tenant.id:
                self.add_error('client', 'O cliente informado pertence a outro tenant.')

        return cleaned_data


class PipelineForm(forms.ModelForm):
    '''
    Form to create or update a sales Pipeline.
    '''

    class Meta:
        model = Pipeline
        fields = ['name', 'is_default', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Vendas Novos Seguros, Benefícios Corporativos'}),
            'is_default': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
        }


class PipelineStageForm(forms.ModelForm):
    '''
    Form to create or update a PipelineStage.
    '''

    class Meta:
        model = PipelineStage
        fields = ['name', 'order', 'color', 'is_closed', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Prospecção, Cotação, Fechamento'}),
            'order': forms.NumberInput(attrs={'class': INPUT_CSS, 'min': 0}),
            'color': forms.TextInput(attrs={'class': INPUT_CSS, 'type': 'color', 'style': 'height: 42px; padding: 4px;'}),
            'is_closed': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
        }
