'''
Service layer for insurance business operations.
Implements the atomic, idempotent Proposal -> Policy conversion (RF-10, UC-02).
Adheres to ADR-002, ADR-010, and docs/conventions.md.
'''

from datetime import timedelta
from decimal import Decimal
import logging
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from insurance.models import (
    Coverage,
    CoveredItem,
    Policy,
    PolicyStatus,
    Proposal,
    ProposalConversionLog,
    ProposalStatus,
)

logger = logging.getLogger(__name__)


class ProposalConversionService:
    '''
    Handles the atomic and idempotent conversion of a Proposal into a Policy.
    Guarantees that concurrent requests cannot create duplicate policies.
    '''

    @classmethod
    def convert_proposal_to_policy(
        cls,
        proposal_id,
        tenant,
        user=None,
        policy_number=None,
        start_date=None,
        end_date=None,
        commission_amount=None,
        idempotency_key=None,
    ):
        '''
        Converts a commercial Proposal into an active Policy within the given tenant.
        Uses row-level locking (select_for_update) to prevent race conditions.
        Handles transient locks with automated retry.

        Returns a tuple: (policy, created_bool)
        '''
        import time
        from django.db import OperationalError

        max_attempts = 4
        for attempt in range(max_attempts):
            try:
                with transaction.atomic():
                    # 1. Acquire exclusive lock on the Proposal row to prevent concurrent race conditions
                    try:
                        proposal = (
                            Proposal.objects.select_for_update()
                            .select_related('client', 'insurer', 'branch', 'converted_policy')
                            .get(pk=proposal_id, tenant=tenant)
                        )
                    except Proposal.DoesNotExist:
                        raise ValidationError('Proposta não encontrada no escopo desta corretora.')

                    # 2. Idempotency Check A: If already converted, return existing policy
                    if proposal.status == ProposalStatus.CONVERTED or proposal.converted_policy_id is not None:
                        logger.info(
                            'Idempotência ativa: Proposta #%s já convertida na apólice #%s.',
                            proposal.number,
                            proposal.converted_policy.policy_number if proposal.converted_policy else 'N/A',
                        )
                        return proposal.converted_policy, False

                    # 3. Idempotency Check B: If idempotency_key was used, check previous log
                    if idempotency_key:
                        existing_log = ProposalConversionLog.objects.filter(
                            tenant=tenant,
                            idempotency_key=idempotency_key
                        ).select_related('policy').first()
                        if existing_log and existing_log.policy:
                            logger.info(
                                'Idempotência ativa via chave %s: Apólice #%s já existente.',
                                idempotency_key,
                                existing_log.policy.policy_number,
                            )
                            return existing_log.policy, False

                    # 4. Status validation: Proposal must be in an accepted or quotable state
                    if proposal.status in [ProposalStatus.CANCELLED, ProposalStatus.REJECTED]:
                        raise ValidationError(
                            f'Proposta não pode ser convertida pois seu status atual é "{proposal.get_status_display()}".'
                        )

                    # 5. Default policy number and dates calculation
                    today = timezone.now().date()
                    if not start_date:
                        start_date = today
                    if not end_date:
                        end_date = start_date + timedelta(days=365)  # 1 year standard Brazilian validity

                    if not policy_number:
                        base_number = f'APO-{proposal.number}'
                        candidate = base_number
                        idx = 1
                        while Policy.objects.filter(tenant=tenant, policy_number=candidate).exists():
                            candidate = f'{base_number}-{idx}'
                            idx += 1
                        policy_number = candidate

                    if commission_amount is None:
                        commission_amount = (proposal.premium_amount * Decimal('0.15')).quantize(Decimal('0.01'))

                    status_before = proposal.status

                    # 6. Create Policy
                    policy = Policy.objects.create(
                        tenant=tenant,
                        client=proposal.client,
                        insurer=proposal.insurer,
                        branch=proposal.branch,
                        source_proposal=proposal,
                        policy_number=policy_number,
                        status=PolicyStatus.ACTIVE,
                        start_date=start_date,
                        end_date=end_date,
                        premium_amount=proposal.premium_amount,
                        commission_amount=commission_amount,
                        notes=f'Gerada a partir da proposta #{proposal.number}. {proposal.notes}'.strip(),
                    )

                    # 7. Clone Covered Items and Coverages from Proposal to Policy
                    proposal_items = proposal.covered_items.prefetch_related('coverages').all()
                    for p_item in proposal_items:
                        policy_item = CoveredItem.objects.create(
                            tenant=tenant,
                            policy=policy,
                            proposal=None,
                            item_type=p_item.item_type,
                            description=p_item.description,
                            external_reference=p_item.external_reference,
                            metadata=p_item.metadata,
                        )
                        for cov in p_item.coverages.all():
                            Coverage.objects.create(
                                tenant=tenant,
                                covered_item=policy_item,
                                name=cov.name,
                                description=cov.description,
                                limit_amount=cov.limit_amount,
                                deductible_amount=cov.deductible_amount,
                                premium_amount=cov.premium_amount,
                                is_active=cov.is_active,
                            )

                    # 8. Update Proposal status and link to policy
                    proposal.status = ProposalStatus.CONVERTED
                    proposal.converted_policy = policy
                    proposal.save(update_fields=['status', 'converted_policy', 'updated_at'])

                    # 9. Register Conversion History Log (Audit)
                    ProposalConversionLog.objects.create(
                        tenant=tenant,
                        proposal=proposal,
                        policy=policy,
                        performed_by=user if user and user.is_authenticated else None,
                        status_before=status_before,
                        status_after=ProposalStatus.CONVERTED,
                        idempotency_key=idempotency_key or '',
                        details={
                            'policy_id': policy.id,
                            'policy_number': policy.policy_number,
                            'start_date': str(policy.start_date),
                            'end_date': str(policy.end_date),
                            'premium_amount': str(policy.premium_amount),
                            'commission_amount': str(policy.commission_amount),
                            'items_cloned_count': proposal_items.count(),
                        }
                    )

                    logger.info(
                        'Proposta #%s convertida com sucesso na apólice #%s (Tenant: %s).',
                        proposal.number,
                        policy.policy_number,
                        tenant.name,
                    )
                    return policy, True

            except OperationalError as err:
                if 'locked' in str(err).lower() and attempt < max_attempts - 1:
                    time.sleep(0.1 * (attempt + 1))
                    continue
                raise
