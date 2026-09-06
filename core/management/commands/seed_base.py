'''
Management command to seed base domain data (Tenants, Users, Insurers, Branches, Clients).
Idempotent and safe to run multiple times.
Fulfills PRD Section 50 and Sprint 3 checklist.
'''

from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from accounts.models import CustomUser
from clients.models import Client, PersonType
from claims.models import Claim, ClaimStatus
from crm.models import Negotiation, NegotiationMovement, NegotiationStatus, Pipeline, PipelineStage
from commissions.models import (
    Agent,
    Commission,
    CommissionBaseType,
    CommissionRule,
    CommissionSettlement,
    CommissionStatus,
    Producer,
    SettlementStatus,
)
from commissions.services import CommissionService
from insurance.models import (
    Coverage,
    CoveredItem,
    Endorsement,
    EndorsementStatus,
    EndorsementType,
    InsuranceBranch,
    ItemType,
    Policy,
    Proposal,
    ProposalStatus,
    Renewal,
    RenewalStatus,
)
from insurance.services import ProposalConversionService
from insurers.models import Insurer
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan


class Command(BaseCommand):
    help = 'Seeds initial multi-tenant base data: 3 brokerages, users, insurers, branches, and clients'

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE('Iniciando carga de dados base (seed)...'))

        # 1. Superuser
        admin_user, created = CustomUser.objects.get_or_create(
            email='admin@scsi.digital',
            defaults={
                'first_name': 'Administrador',
                'last_name': 'Global',
                'is_staff': True,
                'is_superuser': True,
                'is_active': True,
            }
        )
        if created:
            admin_user.set_password('Password123!')
            admin_user.save()
            self.stdout.write(self.style.SUCCESS(f'Superusuário criado: {admin_user.email} (senha: Password123!)'))

        # Standard branches to seed in all tenants
        standard_branches = [
            {'name': 'Automóvel', 'code': '0531', 'description': 'Seguro de casco, RCF-V e APP para veículos leves e pesados.'},
            {'name': 'Vida Individual', 'code': '0929', 'description': 'Morte, invalidez permanente e doenças graves.'},
            {'name': 'Vida em Grupo', 'code': '0930', 'description': 'Seguro de vida coletivo para colaboradores e sócios.'},
            {'name': 'Saúde PME', 'code': '0980', 'description': 'Planos de saúde e odontológicos corporativos para pequenas e médias empresas.'},
            {'name': 'Residencial', 'code': '0114', 'description': 'Incêndio, danos elétricos, roubo e responsabilidade civil familiar.'},
            {'name': 'Empresarial', 'code': '0118', 'description': 'Proteção patrimonial completa para estabelecimentos comerciais e industriais.'},
            {'name': 'Condomínio', 'code': '0116', 'description': 'Seguro obrigatório para edifícios verticais e condomínios fechados.'},
            {'name': 'Responsabilidade Civil Geral', 'code': '0141', 'description': 'Cobertura para danos materiais e corporais involuntários causados a terceiros.'},
        ]

        # Standard insurers to seed in all tenants
        standard_insurers = [
            {'name': 'Porto Seguro', 'legal_name': 'Porto Seguro Companhia de Seguros Gerais', 'code': '05886', 'phone': '0800 727 0800', 'portal_url': 'https://corretor.portoseguro.com.br'},
            {'name': 'Bradesco Seguros', 'legal_name': 'Bradesco Auto/RE Companhia de Seguros', 'code': '05312', 'phone': '0800 701 2757', 'portal_url': 'https://www.bradescoseguros.com.br/corretor'},
            {'name': 'SulAmérica', 'legal_name': 'Sul América Companhia de Seguro Saúde', 'code': '06246', 'phone': '0800 778 0380', 'portal_url': 'https://portalcorretor.sulamerica.com.br'},
            {'name': 'Tokio Marine', 'legal_name': 'Tokio Marine Seguradora S.A.', 'code': '06190', 'phone': '0800 318 6546', 'portal_url': 'https://www.tokiomarine.com.br/portal-do-corretor/'},
            {'name': 'Allianz', 'legal_name': 'Allianz Seguros S.A.', 'code': '05177', 'phone': '0800 115 215', 'portal_url': 'https://allianzcorretor.com.br'},
            {'name': 'Mapfre', 'legal_name': 'Mapfre Seguros Gerais S.A.', 'code': '06238', 'phone': '0800 775 4545', 'portal_url': 'https://www.mapfre.com.br/corretores/'},
            {'name': 'Zurich', 'legal_name': 'Zurich Minas Brasil Seguros S.A.', 'code': '05495', 'phone': '0800 284 4848', 'portal_url': 'https://www.zurich.com.br/pt-br/corretores'},
        ]

        # 2. Brokerage 1: Seguro Total Corretora (São Paulo)
        tenant1, _ = Tenant.objects.get_or_create(
            slug='seguro-total',
            defaults={
                'name': 'Seguro Total Corretora',
                'legal_name': 'Seguro Total Corretagem de Seguros Ltda',
                'tax_id': '11222333000144',
                'phone': '(11) 3222-1000',
                'plan': TenantPlan.FREE,
                'is_active': True,
            }
        )

        owner1, _ = CustomUser.objects.get_or_create(
            email='titular@segurototal.com.br',
            defaults={'first_name': 'Carlos', 'last_name': 'Menezes', 'phone': '(11) 98888-1111'}
        )
        owner1.set_password('Password123!')
        owner1.save()

        manager1, _ = CustomUser.objects.get_or_create(
            email='gerente@segurototal.com.br',
            defaults={'first_name': 'Mariana', 'last_name': 'Souza', 'phone': '(11) 98888-2222'}
        )
        manager1.set_password('Password123!')
        manager1.save()

        op1, _ = CustomUser.objects.get_or_create(
            email='operador@segurototal.com.br',
            defaults={'first_name': 'Fernando', 'last_name': 'Silva', 'phone': '(11) 98888-3333'}
        )
        op1.set_password('Password123!')
        op1.save()

        TenantMembership.objects.get_or_create(tenant=tenant1, user=owner1, defaults={'role': TenantMembershipRole.OWNER, 'is_active': True})
        TenantMembership.objects.get_or_create(tenant=tenant1, user=manager1, defaults={'role': TenantMembershipRole.MANAGER, 'is_active': True})
        TenantMembership.objects.get_or_create(tenant=tenant1, user=op1, defaults={'role': TenantMembershipRole.OPERATIONAL, 'is_active': True})

        self._seed_branches(tenant1, standard_branches)
        self._seed_insurers(tenant1, standard_insurers)
        self._seed_clients_tenant1(tenant1)

        # 3. Brokerage 2: Aliança & Vida (Rio de Janeiro)
        tenant2, _ = Tenant.objects.get_or_create(
            slug='alianca-vida',
            defaults={
                'name': 'Aliança & Vida Benefícios',
                'legal_name': 'Aliança & Vida Corretora de Seguros e Planos de Saúde Ltda',
                'tax_id': '22333444000155',
                'phone': '(21) 2555-2000',
                'plan': TenantPlan.FREE,
                'is_active': True,
            }
        )

        owner2, _ = CustomUser.objects.get_or_create(
            email='diretoria@aliancavida.com.br',
            defaults={'first_name': 'Beatriz', 'last_name': 'Albuquerque', 'phone': '(21) 99777-1111'}
        )
        owner2.set_password('Password123!')
        owner2.save()

        agent2, _ = CustomUser.objects.get_or_create(
            email='comercial@aliancavida.com.br',
            defaults={'first_name': 'Rodrigo', 'last_name': 'Nogueira', 'phone': '(21) 99777-2222'}
        )
        agent2.set_password('Password123!')
        agent2.save()

        TenantMembership.objects.get_or_create(tenant=tenant2, user=owner2, defaults={'role': TenantMembershipRole.OWNER, 'is_active': True})
        TenantMembership.objects.get_or_create(tenant=tenant2, user=agent2, defaults={'role': TenantMembershipRole.AGENT, 'is_active': True})

        self._seed_branches(tenant2, standard_branches)
        self._seed_insurers(tenant2, standard_insurers)
        self._seed_clients_tenant2(tenant2)

        # 4. Brokerage 3: Horizonte Sul Corretagem (Curitiba)
        tenant3, _ = Tenant.objects.get_or_create(
            slug='horizonte-sul',
            defaults={
                'name': 'Horizonte Sul Corretagem',
                'legal_name': 'Horizonte Sul Gestão de Riscos e Seguros Ltda',
                'tax_id': '33444555000166',
                'phone': '(41) 3010-3000',
                'plan': TenantPlan.FREE,
                'is_active': True,
            }
        )

        owner3, _ = CustomUser.objects.get_or_create(
            email='contato@horizontesul.com.br',
            defaults={'first_name': 'Eduardo', 'last_name': 'Schultz', 'phone': '(41) 99111-4444'}
        )
        owner3.set_password('Password123!')
        owner3.save()

        TenantMembership.objects.get_or_create(tenant=tenant3, user=owner3, defaults={'role': TenantMembershipRole.OWNER, 'is_active': True})

        self._seed_branches(tenant3, standard_branches)
        self._seed_insurers(tenant3, standard_insurers)
        self._seed_clients_tenant3(tenant3)

        # 5. Seed Proposals, Items, Coverages, and Policies (Sprint 4)
        self._seed_proposals_and_policies(tenant1, tenant2, tenant3, owner1, owner2)

        self.stdout.write(self.style.SUCCESS(
            'Carga de dados finalizada com sucesso! '
            '3 Corretoras criadas, usuários provisionados, seguradoras, ramos, clientes, propostas, itens, coberturas e apólices.'
        ))

    def _seed_branches(self, tenant, branches):
        for data in branches:
            InsuranceBranch.objects.get_or_create(
                tenant=tenant,
                name=data['name'],
                defaults={'code': data['code'], 'description': data['description'], 'is_active': True}
            )

    def _seed_insurers(self, tenant, insurers):
        for data in insurers:
            Insurer.objects.get_or_create(
                tenant=tenant,
                name=data['name'],
                defaults={
                    'legal_name': data.get('legal_name', ''),
                    'code': data.get('code', ''),
                    'phone': data.get('phone', ''),
                    'portal_url': data.get('portal_url', ''),
                    'is_active': True,
                }
            )

    def _seed_clients_tenant1(self, tenant):
        clients = [
            {
                'name': 'Roberto Shinyashiki Silveira',
                'person_type': PersonType.INDIVIDUAL,
                'tax_id': '23456789012',
                'email': 'roberto.silveira@uol.com.br',
                'phone': '(11) 98123-4567',
                'address_street': 'Rua Oscar Freire',
                'address_number': '1240',
                'address_city': 'São Paulo',
                'address_state': 'SP',
                'address_zip_code': '01426-001',
            },
            {
                'name': 'Camila Vasconcelos Duarte',
                'person_type': PersonType.INDIVIDUAL,
                'tax_id': '34567890123',
                'email': 'camila.duarte@gmail.com',
                'phone': '(11) 97234-5678',
                'address_street': 'Av. Brigadeiro Faria Lima',
                'address_number': '3477',
                'address_complement': 'Apto 112',
                'address_city': 'São Paulo',
                'address_state': 'SP',
                'address_zip_code': '04538-133',
            },
            {
                'name': 'TechLog Soluções em Logística Ltda',
                'person_type': PersonType.COMPANY,
                'tax_id': '12345678000199',
                'email': 'financeiro@techlog.com.br',
                'phone': '(11) 3044-8800',
                'address_street': 'Av. das Nações Unidas',
                'address_number': '14171',
                'address_city': 'São Paulo',
                'address_state': 'SP',
                'address_zip_code': '04794-000',
            }
        ]
        for c in clients:
            Client.objects.get_or_create(tenant=tenant, name=c['name'], defaults=c)

    def _seed_clients_tenant2(self, tenant):
        clients = [
            {
                'name': 'Dra. Juliana Marcondes',
                'person_type': PersonType.INDIVIDUAL,
                'tax_id': '45678901234',
                'email': 'juliana.marcondes@clinica.med.br',
                'phone': '(21) 98765-4321',
                'address_street': 'Av. Vieira Souto',
                'address_number': '450',
                'address_city': 'Rio de Janeiro',
                'address_state': 'RJ',
                'address_zip_code': '22420-006',
            },
            {
                'name': 'Guanabara Gastronomia e Eventos ME',
                'person_type': PersonType.COMPANY,
                'tax_id': '98765432000188',
                'email': 'contato@guanabaragastro.com.br',
                'phone': '(21) 2233-4455',
                'address_street': 'Rua Dias Ferreira',
                'address_number': '210',
                'address_city': 'Rio de Janeiro',
                'address_state': 'RJ',
                'address_zip_code': '22431-050',
            }
        ]
        for c in clients:
            Client.objects.get_or_create(tenant=tenant, name=c['name'], defaults=c)

    def _seed_clients_tenant3(self, tenant):
        clients = [
            {
                'name': 'Marcio Zimmermann',
                'person_type': PersonType.INDIVIDUAL,
                'tax_id': '56789012345',
                'email': 'marcio.z@terra.com.br',
                'phone': '(41) 99888-7766',
                'address_street': 'Rua XV de Novembro',
                'address_number': '890',
                'address_city': 'Curitiba',
                'address_state': 'PR',
                'address_zip_code': '80020-310',
            }
        ]
        for c in clients:
            Client.objects.get_or_create(tenant=tenant, name=c['name'], defaults=c)

    def _seed_proposals_and_policies(self, tenant1, tenant2, tenant3, owner1, owner2):
        today = timezone.now().date()

        # Tenant 1: Proposta 1 (Automóvel) -> Convertida em Apólice
        client_roberto = Client.objects.filter(tenant=tenant1, name__icontains='Roberto').first()
        insurer_porto = Insurer.objects.filter(tenant=tenant1, name__icontains='Porto').first()
        branch_auto = InsuranceBranch.objects.filter(tenant=tenant1, name='Automóvel').first()

        if client_roberto and insurer_porto and branch_auto:
            prop1, created1 = Proposal.objects.get_or_create(
                tenant=tenant1,
                number='PROP-2026-001',
                defaults={
                    'client': client_roberto,
                    'insurer': insurer_porto,
                    'branch': branch_auto,
                    'status': ProposalStatus.ACCEPTED,
                    'issued_at': today,
                    'valid_until': today + timezone.timedelta(days=15),
                    'premium_amount': Decimal('3850.00'),
                    'insured_amount': Decimal('170000.00'),
                    'notes': 'Seguro Novo Automóvel. Desconto de 10% aplicado.',
                }
            )
            if created1 or not prop1.covered_items.exists():
                item1, _ = CoveredItem.objects.get_or_create(
                    tenant=tenant1,
                    proposal=prop1,
                    description='Honda HR-V Touring 1.5 Turbo 2023',
                    item_type=ItemType.VEHICLE,
                    defaults={'external_reference': 'BRA2E19'}
                )
                Coverage.objects.get_or_create(
                    tenant=tenant1,
                    covered_item=item1,
                    name='Compreensiva (Colisão, Incêndio, Roubo) 100% FIPE',
                    defaults={'limit_amount': Decimal('170000.00'), 'deductible_amount': Decimal('4500.00'), 'premium_amount': Decimal('2800.00')}
                )
                Coverage.objects.get_or_create(
                    tenant=tenant1,
                    covered_item=item1,
                    name='RCF-V Danos Materiais e Corporais a Terceiros',
                    defaults={'limit_amount': Decimal('200000.00'), 'deductible_amount': Decimal('0.00'), 'premium_amount': Decimal('750.00')}
                )
                Coverage.objects.get_or_create(
                    tenant=tenant1,
                    covered_item=item1,
                    name='Assistência 24h Completa com Guincho Ilimitado',
                    defaults={'limit_amount': Decimal('5000.00'), 'deductible_amount': Decimal('0.00'), 'premium_amount': Decimal('300.00')}
                )

            # Convert to Policy via Service (Idempotent!)
            if not prop1.converted_policy:
                ProposalConversionService.convert_proposal_to_policy(
                    proposal_id=prop1.pk,
                    tenant=tenant1,
                    user=owner1,
                    policy_number='APO-2026-001',
                    start_date=today,
                    end_date=today + timezone.timedelta(days=365),
                    idempotency_key='seed-prop1-conversion'
                )

        # Tenant 1: Proposta 2 (Residencial) -> Pronta para teste manual de conversão (ACCEPTED)
        client_camila = Client.objects.filter(tenant=tenant1, name__icontains='Camila').first()
        insurer_allianz = Insurer.objects.filter(tenant=tenant1, name__icontains='Allianz').first()
        branch_res = InsuranceBranch.objects.filter(tenant=tenant1, name='Residencial').first()

        if client_camila and insurer_allianz and branch_res:
            prop2, created2 = Proposal.objects.get_or_create(
                tenant=tenant1,
                number='PROP-2026-002',
                defaults={
                    'client': client_camila,
                    'insurer': insurer_allianz,
                    'branch': branch_res,
                    'status': ProposalStatus.ACCEPTED,
                    'issued_at': today,
                    'valid_until': today + timezone.timedelta(days=30),
                    'premium_amount': Decimal('1420.00'),
                    'insured_amount': Decimal('850000.00'),
                    'notes': 'Apartamento residencial de alto padrão em Pinheiros.',
                }
            )
            if created2 or not prop2.covered_items.exists():
                item2, _ = CoveredItem.objects.get_or_create(
                    tenant=tenant1,
                    proposal=prop2,
                    description='Apartamento Residencial - Av. Faria Lima, 3477',
                    item_type=ItemType.PROPERTY,
                    defaults={'external_reference': 'Matrícula 102.455'}
                )
                Coverage.objects.get_or_create(
                    tenant=tenant1,
                    covered_item=item2,
                    name='Incêndio, Queda de Raio e Explosão',
                    defaults={'limit_amount': Decimal('800000.00'), 'deductible_amount': Decimal('0.00'), 'premium_amount': Decimal('900.00')}
                )
                Coverage.objects.get_or_create(
                    tenant=tenant1,
                    covered_item=item2,
                    name='Danos Elétricos',
                    defaults={'limit_amount': Decimal('50000.00'), 'deductible_amount': Decimal('500.00'), 'premium_amount': Decimal('520.00')}
                )

        # Tenant 2: Proposta 3 (Saúde PME) -> Convertida
        client_pj = Client.objects.filter(tenant=tenant2, name__icontains='Guanabara').first()
        insurer_sulamerica = Insurer.objects.filter(tenant=tenant2, name__icontains='SulAmérica').first()
        branch_saude = InsuranceBranch.objects.filter(tenant=tenant2, name='Saúde PME').first()

        if client_pj and insurer_sulamerica and branch_saude:
            prop3, created3 = Proposal.objects.get_or_create(
                tenant=tenant2,
                number='PROP-RJ-2026-010',
                defaults={
                    'client': client_pj,
                    'insurer': insurer_sulamerica,
                    'branch': branch_saude,
                    'status': ProposalStatus.ACCEPTED,
                    'issued_at': today,
                    'valid_until': today + timezone.timedelta(days=20),
                    'premium_amount': Decimal('8900.00'),
                    'insured_amount': Decimal('500000.00'),
                    'notes': 'Plano de Saúde Coparticipativo 12 vidas.',
                }
            )
            if not prop3.converted_policy:
                ProposalConversionService.convert_proposal_to_policy(
                    proposal_id=prop3.pk,
                    tenant=tenant2,
                    user=owner2,
                    policy_number='APO-RJ-2026-010',
                    idempotency_key='seed-prop3-conversion'
                )

        # Tenant 3: Proposta 4 (Automóvel Rascunho)
        client_marcio = Client.objects.filter(tenant=tenant3, name__icontains='Marcio').first()
        insurer_zurich = Insurer.objects.filter(tenant=tenant3, name__icontains='Zurich').first()
        branch_auto3 = InsuranceBranch.objects.filter(tenant=tenant3, name='Automóvel').first()

        if client_marcio and insurer_zurich and branch_auto3:
            Proposal.objects.get_or_create(
                tenant=tenant3,
                number='PROP-PR-2026-001',
                defaults={
                    'client': client_marcio,
                    'insurer': insurer_zurich,
                    'branch': branch_auto3,
                    'status': ProposalStatus.DRAFT,
                    'issued_at': today,
                    'valid_until': today + timezone.timedelta(days=10),
                    'premium_amount': Decimal('4200.00'),
                    'insured_amount': Decimal('190000.00'),
                    'notes': 'Cotação preliminar para renovação.',
                }
            )

        # ======================================================================
        # 11. Sprint 5 — Sinistros, Endossos e Renovações
        # ======================================================================
        policy_sp = Policy.objects.filter(tenant=tenant1, policy_number='APO-2026-001').first()
        if policy_sp:
            item_corolla = policy_sp.covered_items.first()
            if item_corolla:
                # 11.1 Sinistro (Claim)
                Claim.objects.get_or_create(
                    tenant=tenant1,
                    claim_number='SIN-SP-2026-001',
                    defaults={
                        'policy': policy_sp,
                        'covered_item': item_corolla,
                        'status': ClaimStatus.UNDER_REVIEW,
                        'event_date': today - timezone.timedelta(days=15),
                        'reported_at': timezone.now() - timezone.timedelta(days=14),
                        'amount': Decimal('4850.00'),
                        'deductible_paid': Decimal('2800.00'),
                        'description': 'Colisão traseira no trânsito urbano com avarias no para-choque traseiro e tampa do porta-malas.',
                        'notes': 'Vistoria presencial realizada. Peças originais encomendadas na concessionária autorizada.',
                    }
                )

            # 11.2 Endosso (Endorsement)
            Endorsement.objects.get_or_create(
                tenant=tenant1,
                policy=policy_sp,
                number='END-001/2026',
                defaults={
                    'endorsement_type': EndorsementType.INCLUSION,
                    'status': EndorsementStatus.ISSUED,
                    'effective_date': today - timezone.timedelta(days=30),
                    'premium_delta': Decimal('350.00'),
                    'description': 'Inclusão de condutor adicional com faixa etária de 22 anos e cobertura adicional de vidros completos.',
                }
            )

            # 11.3 Renovação (Renewal)
            Renewal.objects.get_or_create(
                tenant=tenant1,
                policy=policy_sp,
                defaults={
                    'target_date': policy_sp.end_date,
                    'status': RenewalStatus.IN_NEGOTIATION,
                    'owner_user': owner1,
                    'notes': 'Cliente muito satisfeito. Cotação de renovação enviada mantendo a mesma seguradora com bônus classe 4.',
                }
            )

        policy_rj = Policy.objects.filter(tenant=tenant2, policy_number='APO-RJ-2026-010').first()
        if policy_rj:
            # Endosso RJ
            Endorsement.objects.get_or_create(
                tenant=tenant2,
                policy=policy_rj,
                number='END-001/2026',
                defaults={
                    'endorsement_type': EndorsementType.MODIFICATION,
                    'status': EndorsementStatus.ISSUED,
                    'effective_date': today - timezone.timedelta(days=10),
                    'premium_delta': Decimal('720.00'),
                    'description': 'Inclusão de 2 novos beneficiários no plano de saúde PME.',
                }
            )

            # Renovação RJ
            Renewal.objects.get_or_create(
                tenant=tenant2,
                policy=policy_rj,
                defaults={
                    'target_date': policy_rj.end_date,
                    'status': RenewalStatus.PENDING,
                    'owner_user': owner2,
                    'notes': 'Apresentar proposta de reajuste com antecedência de 45 dias para a diretoria financeira.',
                }
            )

        self.stdout.write(self.style.SUCCESS('Carga de sinistros, endossos e renovações concluída com sucesso!'))

        # ======================================================================
        # 12. Sprint 6 — CRM e Pipelines de Vendas
        # ======================================================================
        self._seed_crm(tenant1, tenant2, owner1, owner2)
        self.stdout.write(self.style.SUCCESS('Carga de CRM (pipelines, etapas e oportunidades) concluída com sucesso!'))

        # ======================================================================
        # 13. Sprint 7 — Agentes, Produtores e Comissões
        # ======================================================================
        self._seed_commissions(tenant1, tenant2, owner1, owner2)
        self.stdout.write(self.style.SUCCESS('Carga de comissões (agentes, produtores, regras e repasses) concluída com sucesso!'))

    def _seed_crm(self, tenant1, tenant2, owner1, owner2):
        '''
        Seeds default pipelines, sequential stages, and initial opportunities for CRM.
        '''
        agent1 = CustomUser.objects.filter(email='corretor@alpha.com.br').first() or owner1
        # 1. Pipeline SP
        pipe1, _ = Pipeline.objects.get_or_create(
            tenant=tenant1,
            name='Funil Comercial Geral',
            defaults={'is_default': True, 'is_active': True}
        )
        stages1_data = [
            ('Prospecção / Lead', 1, '#2563EB', False),
            ('Qualificação', 2, '#4F46E5', False),
            ('Cotação / Proposta', 3, '#D97706', False),
            ('Negociação / Fechamento', 4, '#7C3AED', False),
            ('Ganha / Emitida', 5, '#166534', True),
            ('Perdida', 6, '#D64545', True),
        ]
        stages1 = {}
        for name, order, color, is_closed in stages1_data:
            st, _ = PipelineStage.objects.get_or_create(
                pipeline=pipe1,
                name=name,
                defaults={'order': order, 'color': color, 'is_closed': is_closed, 'is_active': True}
            )
            stages1[name] = st

        client_tech = Client.objects.filter(tenant=tenant1, name__icontains='TechLog').first()
        client_roberto = Client.objects.filter(tenant=tenant1, name__icontains='Roberto').first()
        client_camila = Client.objects.filter(tenant=tenant1, name__icontains='Camila').first()

        if client_tech:
            neg1, created1 = Negotiation.objects.get_or_create(
                tenant=tenant1,
                title='Seguro Frota - TechLog (12 Caminhões)',
                defaults={
                    'client': client_tech,
                    'pipeline': pipe1,
                    'stage': stages1['Cotação / Proposta'],
                    'producer': owner1,
                    'value_amount': Decimal('38500.00'),
                    'expected_close_date': timezone.now().date() + timezone.timedelta(days=15),
                    'status': NegotiationStatus.OPEN,
                    'notes': 'Frota em expansão no interior de SP. Apresentar comparativo Porto Seguro e Tokio Marine.',
                }
            )
            if created1:
                NegotiationMovement.objects.create(
                    tenant=tenant1,
                    negotiation=neg1,
                    from_stage=stages1['Qualificação'],
                    to_stage=stages1['Cotação / Proposta'],
                    moved_by=owner1,
                )

        if client_roberto:
            neg2, created2 = Negotiation.objects.get_or_create(
                tenant=tenant1,
                title='Seguro Auto Corolla Cross - Roberto Silveira',
                defaults={
                    'client': client_roberto,
                    'pipeline': pipe1,
                    'stage': stages1['Ganha / Emitida'],
                    'producer': owner1,
                    'value_amount': Decimal('3450.00'),
                    'expected_close_date': timezone.now().date() - timezone.timedelta(days=5),
                    'status': NegotiationStatus.WON,
                    'notes': 'Apólice emitida na Bradesco Seguros com bônus classe 3.',
                }
            )
            if created2:
                NegotiationMovement.objects.create(
                    tenant=tenant1,
                    negotiation=neg2,
                    from_stage=stages1['Negociação / Fechamento'],
                    to_stage=stages1['Ganha / Emitida'],
                    moved_by=owner1,
                )

        if client_camila:
            neg3, created3 = Negotiation.objects.get_or_create(
                tenant=tenant1,
                title='Seguro Residencial Alphaville - Camila Duarte',
                defaults={
                    'client': client_camila,
                    'pipeline': pipe1,
                    'stage': stages1['Qualificação'],
                    'producer': agent1,
                    'value_amount': Decimal('1800.00'),
                    'expected_close_date': timezone.now().date() + timezone.timedelta(days=20),
                    'status': NegotiationStatus.OPEN,
                    'notes': 'Residência de alto padrão. Cotação em andamento com cobertura de obras de arte.',
                }
            )
            if created3:
                NegotiationMovement.objects.create(
                    tenant=tenant1,
                    negotiation=neg3,
                    from_stage=stages1['Prospecção / Lead'],
                    to_stage=stages1['Qualificação'],
                    moved_by=agent1,
                )

        # 2. Pipeline RJ
        pipe2, _ = Pipeline.objects.get_or_create(
            tenant=tenant2,
            name='Vendas Corporativas & PME',
            defaults={'is_default': True, 'is_active': True}
        )
        stages2_data = [
            ('Contato Inicial', 1, '#2563EB', False),
            ('Levantamento de Risco', 2, '#4F46E5', False),
            ('Apresentação da Proposta', 3, '#D97706', False),
            ('Fechamento / Ganho', 4, '#166534', True),
            ('Perdido', 5, '#D64545', True),
        ]
        stages2 = {}
        for name, order, color, is_closed in stages2_data:
            st, _ = PipelineStage.objects.get_or_create(
                pipeline=pipe2,
                name=name,
                defaults={'order': order, 'color': color, 'is_closed': is_closed, 'is_active': True}
            )
            stages2[name] = st

        client_guanabara = Client.objects.filter(tenant=tenant2, name__icontains='Guanabara').first()
        client_juliana = Client.objects.filter(tenant=tenant2, name__icontains='Juliana').first()

        if client_guanabara:
            neg4, created4 = Negotiation.objects.get_or_create(
                tenant=tenant2,
                title='Plano de Saúde PME - Guanabara Gastronomia',
                defaults={
                    'client': client_guanabara,
                    'pipeline': pipe2,
                    'stage': stages2['Levantamento de Risco'],
                    'producer': owner2,
                    'value_amount': Decimal('14200.00'),
                    'expected_close_date': timezone.now().date() + timezone.timedelta(days=12),
                    'status': NegotiationStatus.OPEN,
                    'notes': 'Cotação de saúde coletiva empresarial para 18 colaboradores.',
                }
            )
            if created4:
                NegotiationMovement.objects.create(
                    tenant=tenant2,
                    negotiation=neg4,
                    from_stage=stages2['Contato Inicial'],
                    to_stage=stages2['Levantamento de Risco'],
                    moved_by=owner2,
                )

        if client_juliana:
            neg5, created5 = Negotiation.objects.get_or_create(
                tenant=tenant2,
                title='RC Profissional Médico - Dra. Juliana Marcondes',
                defaults={
                    'client': client_juliana,
                    'pipeline': pipe2,
                    'stage': stages2['Apresentação da Proposta'],
                    'producer': owner2,
                    'value_amount': Decimal('2900.00'),
                    'expected_close_date': timezone.now().date() + timezone.timedelta(days=7),
                    'status': NegotiationStatus.OPEN,
                    'notes': 'Médica dermatologista. Limite de cobertura solicitado R$ 500.000,00.',
                }
            )
            if created5:
                NegotiationMovement.objects.create(
                    tenant=tenant2,
                    negotiation=neg5,
                    from_stage=stages2['Levantamento de Risco'],
                    to_stage=stages2['Apresentação da Proposta'],
                    moved_by=owner2,
                )

    def _seed_commissions(self, tenant1, tenant2, owner1, owner2):
        '''
        Seeds agents, producers, rules, commissions and settlements (Sprint 7).
        '''
        # 1. Tenant 1 - Agent and Producers
        agent_santos, _ = Agent.objects.get_or_create(
            tenant=tenant1,
            tax_id='12345678000100',
            defaults={
                'name': 'Santos Consultoria & Corretagem de Seguros',
                'person_type': 'COMPANY',
                'email': 'contato@santosseguros.com.br',
                'phone': '(11) 3456-7890',
                'is_active': True,
            }
        )

        user_corretor = CustomUser.objects.filter(email='corretor@alpha.com.br').first()

        producer_pedro, _ = Producer.objects.get_or_create(
            tenant=tenant1,
            tax_id='12345678901',
            defaults={
                'name': 'Pedro Henrique Alves',
                'agent': agent_santos,
                'email': 'pedro.alves@alpha.com.br',
                'phone': '(11) 98765-4321',
                'user': user_corretor,
                'is_active': True,
            }
        )

        producer_mariana, _ = Producer.objects.get_or_create(
            tenant=tenant1,
            tax_id='98765432100',
            defaults={
                'name': 'Mariana Costa',
                'agent': None,
                'email': 'mariana.costa@alpha.com.br',
                'phone': '(11) 97654-3210',
                'is_active': True,
            }
        )

        # Tenant 1 - Rules
        CommissionRule.objects.get_or_create(
            tenant=tenant1,
            name='Regra Geral da Corretora',
            defaults={
                'base_type': CommissionBaseType.PREMIUM,
                'percentage': Decimal('15.00'),
                'priority': 10,
                'is_active': True,
            }
        )

        CommissionRule.objects.get_or_create(
            tenant=tenant1,
            name='Repasse Produtor Pedro Alves (50%)',
            producer=producer_pedro,
            defaults={
                'base_type': CommissionBaseType.COMMISSION,
                'percentage': Decimal('50.00'),
                'priority': 20,
                'is_active': True,
            }
        )

        CommissionRule.objects.get_or_create(
            tenant=tenant1,
            name='Supervisão Agente Santos (10%)',
            agent=agent_santos,
            defaults={
                'base_type': CommissionBaseType.COMMISSION,
                'percentage': Decimal('10.00'),
                'priority': 20,
                'is_active': True,
            }
        )

        # Calculate commission for Policy 1 SP
        policy_sp = Policy.objects.filter(tenant=tenant1, policy_number='APO-2026-001').first()
        if policy_sp:
            comm, settlements = CommissionService.calculate_policy_commission(
                policy=policy_sp,
                producer=producer_pedro,
                agent=agent_santos,
                overwrite=True
            )
            comm.status = CommissionStatus.RECEIVED
            comm.save(update_fields=['status'])

            for s in settlements:
                CommissionService.approve_settlement(s, owner1)
                CommissionService.mark_settlement_paid(s, owner1)

        # 2. Tenant 2 - Producer & Commission
        producer_bruno, _ = Producer.objects.get_or_create(
            tenant=tenant2,
            tax_id='55566677788',
            defaults={
                'name': 'Bruno Nogueira',
                'agent': None,
                'email': 'bruno.nogueira@beta.com.br',
                'phone': '(21) 98877-6655',
                'is_active': True,
            }
        )

        CommissionRule.objects.get_or_create(
            tenant=tenant2,
            name='Repasse Bruno Nogueira (60%)',
            producer=producer_bruno,
            defaults={
                'base_type': CommissionBaseType.COMMISSION,
                'percentage': Decimal('60.00'),
                'priority': 10,
                'is_active': True,
            }
        )

        policy_rj = Policy.objects.filter(tenant=tenant2, policy_number='APO-RJ-2026-010').first()
        if policy_rj:
            comm_rj, settlements_rj = CommissionService.calculate_policy_commission(
                policy=policy_rj,
                producer=producer_bruno,
                overwrite=True
            )
            comm_rj.status = CommissionStatus.CONFIRMED
            comm_rj.save(update_fields=['status'])

            for s in settlements_rj:
                CommissionService.approve_settlement(s, owner2)

        # ==============================================================================
        # Sprint 8: Seed Sample Attachments (Files & Media)
        # ==============================================================================
        self.stdout.write(self.style.NOTICE('Semeando documentos e anexos de exemplo...'))
        from files.services import FileService
        from files.models import Attachment
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.contrib.contenttypes.models import ContentType

        sample_pdf_bytes = b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\nxref\n0 2\ntrailer<</Root 1 0 R>>\n%%EOF'

        # Attachment for Policy 1 in Tenant 1
        if policy_sp:
            ct_policy = ContentType.objects.get_for_model(policy_sp)
            if not Attachment.objects.filter(tenant=tenant1, content_type=ct_policy, object_id=str(policy_sp.pk)).exists():
                FileService.upload_attachment(
                    tenant=tenant1,
                    user=owner1,
                    target_object=policy_sp,
                    uploaded_file=SimpleUploadedFile(
                        'apolice_assinada_porto_seguro_001.pdf',
                        sample_pdf_bytes,
                        content_type='application/pdf'
                    ),
                    description='Contrato de Apólice Assinado Digitalmente'
                )

        # Attachment for Claim in Tenant 1
        claim_sp = Claim.objects.filter(tenant=tenant1).first()
        if claim_sp:
            ct_claim = ContentType.objects.get_for_model(claim_sp)
            if not Attachment.objects.filter(tenant=tenant1, content_type=ct_claim, object_id=str(claim_sp.pk)).exists():
                FileService.upload_attachment(
                    tenant=tenant1,
                    user=owner1,
                    target_object=claim_sp,
                    uploaded_file=SimpleUploadedFile(
                        'boletim_ocorrencia_e_laudo_vistoria.pdf',
                        sample_pdf_bytes,
                        content_type='application/pdf'
                    ),
                    description='Boletim de Ocorrência Policial e Vistoria Prévia'
                )

        # Attachment for Client in Tenant 1
        client_sp = Client.objects.filter(tenant=tenant1).first()
        if client_sp:
            ct_client = ContentType.objects.get_for_model(client_sp)
            if not Attachment.objects.filter(tenant=tenant1, content_type=ct_client, object_id=str(client_sp.pk)).exists():
                FileService.upload_attachment(
                    tenant=tenant1,
                    user=owner1,
                    target_object=client_sp,
                    uploaded_file=SimpleUploadedFile(
                        'cnh_documento_segurado.pdf',
                        sample_pdf_bytes,
                        content_type='application/pdf'
                    ),
                    description='CNH do Segurado e Comprovante de Residência'
                )

        self.stdout.write(self.style.SUCCESS('Carga de dados base finalizada com sucesso!'))

