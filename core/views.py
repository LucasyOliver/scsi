'''
Core views for SCSI, including the lightweight, database-free healthcheck endpoint.
'''

from django.http import JsonResponse
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView


class HealthCheckView(View):
    '''
    Lightweight healthcheck endpoint complying with Section 30 and AC-06 of PRD.
    Does NOT query database, broker, or cache.
    Returns HTTP 200 as long as the web process is running and able to handle requests.
    '''

    def get(self, request, *args, **kwargs):
        return JsonResponse(
            {
                'status': 'healthy',
                'service': 'scsi-web',
            },
            status=200,
        )


health_check = HealthCheckView.as_view()


class LandingPageView(TemplateView):
    '''
    Public landing page for SCSI at root URL scsi.digital (PRD RF-27, Sprint 16).
    Presents platform presentation, value proposition, plans, and onboarding CTAs.
    Enables only Free plan; other plans show 'Em breve'.
    '''
    template_name = 'landing.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['plans'] = [
            {
                'id': 'free',
                'name': 'Plano Gratuito',
                'tier': 'Free',
                'price': 'R$ 0',
                'period': '/ mês',
                'description': 'Ideal para corretores autônomos e corretoras iniciando suas operações digitais.',
                'is_enabled': True,
                'status_badge': 'Disponível Agora',
                'badge_style': 'bg-[#166534] text-white',
                'cta_text': 'Criar Corretora Grátis',
                'cta_url': reverse_lazy('tenants:onboarding'),
                'highlight': True,
                'features': [
                    '1 Corretora (Tenant 100% isolado)',
                    'Até 3 usuários de equipe (proprietário e agentes)',
                    'Clientes, propostas e apólices ilimitadas',
                    'Pipeline comercial CRM estilo Kanban',
                    'Alertas de renovação automáticos com 30 dias',
                    'Resumos inteligentes de apólices com IA',
                    'Relatórios operacionais em CSV e PDF',
                    'Gestão segura de anexos e documentos',
                ],
            },
            {
                'id': 'pro',
                'name': 'Plano Profissional',
                'tier': 'Pro',
                'price': 'R$ 189',
                'period': '/ mês',
                'description': 'Para corretoras consolidadas que precisam de comissionamento avançado e produtores.',
                'is_enabled': False,
                'status_badge': 'Em breve',
                'badge_style': 'bg-amber-500/10 text-amber-700 border border-amber-200',
                'cta_text': 'Em breve',
                'cta_url': '#plans',
                'highlight': False,
                'features': [
                    'Tudo incluído no plano Free',
                    'Até 10 usuários e produtores parceiros',
                    'Cálculo e liquidação de repasses em lote',
                    'Chat IA interativo com RAG sobre o portfólio',
                    'Upload e armazenamento ampliado de mídias',
                    'Suporte prioritário via WhatsApp e e-mail',
                ],
            },
            {
                'id': 'enterprise',
                'name': 'Plano Empresarial',
                'tier': 'Enterprise',
                'price': 'Sob consulta',
                'period': '',
                'description': 'Para assessorias e grandes corretoras com operações distribuídas.',
                'is_enabled': False,
                'status_badge': 'Em breve',
                'badge_style': 'bg-black/5 text-[#0E0E0E]',
                'cta_text': 'Em breve',
                'cta_url': '#plans',
                'highlight': False,
                'features': [
                    'Tudo incluído no plano Pro',
                    'Usuários e filiais ilimitadas',
                    'Modelos de IA customizados e dedicados',
                    'Relatórios gerenciais e auditoria avançada',
                    'SLA de atendimento 24/7 com gerente de conta',
                    'Treinamento e onboarding assistido',
                ],
            },
        ]
        return context


def permission_denied_view(request, exception=None):
    '''
    Custom 403 error view rendering ConcreteOS-styled access denied template.
    '''
    from django.shortcuts import render
    return render(request, '403.html', status=403)


def page_not_found_view(request, exception=None):
    '''
    Custom 404 error view rendering ConcreteOS-styled not found template.
    '''
    from django.shortcuts import render
    return render(request, '404.html', status=404)


def server_error_view(request):
    '''
    Custom 500 error view rendering ConcreteOS-styled server error template.
    '''
    from django.shortcuts import render
    return render(request, '500.html', status=500)

