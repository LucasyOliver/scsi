'''
Forms for filtering and triggering report generation.
Styled according to ConcreteOS design tokens.
'''

from django import forms
from django.utils.translation import gettext_lazy as _
from insurance.models import InsuranceBranch
from insurers.models import Insurer
from reports.models import ReportFormat, ReportType


class ReportFilterForm(forms.Form):
    '''
    Form allowing users to configure filters and formats for reporting.
    '''

    report_type = forms.ChoiceField(
        choices=ReportType.choices,
        label=_('Tipo de Relatório'),
        widget=forms.Select(
            attrs={
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
                'id': 'id_report_type',
            }
        )
    )

    export_format = forms.ChoiceField(
        choices=ReportFormat.choices,
        label=_('Formato de Exportação'),
        initial=ReportFormat.PDF,
        widget=forms.Select(
            attrs={
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    date_from = forms.DateField(
        required=False,
        label=_('Data Inicial'),
        widget=forms.DateInput(
            attrs={
                'type': 'date',
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    date_to = forms.DateField(
        required=False,
        label=_('Data Final'),
        widget=forms.DateInput(
            attrs={
                'type': 'date',
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    insurer = forms.ModelChoiceField(
        queryset=Insurer.objects.none(),
        required=False,
        label=_('Seguradora'),
        empty_label=_('Todas as Seguradoras'),
        widget=forms.Select(
            attrs={
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    branch = forms.ModelChoiceField(
        queryset=InsuranceBranch.objects.none(),
        required=False,
        label=_('Ramo de Seguro'),
        empty_label=_('Todos os Ramos'),
        widget=forms.Select(
            attrs={
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    status = forms.CharField(
        required=False,
        label=_('Status'),
        widget=forms.TextInput(
            attrs={
                'placeholder': 'Ex: ACTIVE, DRAFT, OPEN...',
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    run_async = forms.BooleanField(
        required=False,
        initial=True,
        label=_('Executar em segundo plano via Celery'),
        help_text=_('Recomendado para grandes volumes de dados. Você receberá uma notificação quando o arquivo estiver pronto.'),
        widget=forms.CheckboxInput(
            attrs={
                'class': 'w-4 h-4 text-[#166534] rounded border-black/10 focus:ring-[#166534]',
            }
        )
    )

    def __init__(self, *args, tenant=None, **kwargs):
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['insurer'].queryset = Insurer.objects.filter(tenant=tenant).order_by('name')
            self.fields['branch'].queryset = InsuranceBranch.objects.filter(tenant=tenant).order_by('name')
