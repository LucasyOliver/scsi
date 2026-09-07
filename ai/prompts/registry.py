'''
Registry and factory for versioned AI prompts in SCSI.
Follows PRD Sections 21.2 and RF-24.
'''

from typing import Dict
from ai.models import SummaryType
from ai.prompts.summaries_v1 import (
    CLIENT_SUMMARY_PROMPT_V1,
    POLICY_SUMMARY_PROMPT_V1,
    CLAIM_SUMMARY_PROMPT_V1,
    PROPOSAL_SUMMARY_PROMPT_V1,
    NEGOTIATION_SUMMARY_PROMPT_V1,
    GENERAL_SUMMARY_PROMPT_V1,
)

PROMPT_REGISTRY: Dict[tuple[str, str], str] = {
    (SummaryType.CLIENT, 'v1'): CLIENT_SUMMARY_PROMPT_V1,
    (SummaryType.POLICY, 'v1'): POLICY_SUMMARY_PROMPT_V1,
    (SummaryType.CLAIM, 'v1'): CLAIM_SUMMARY_PROMPT_V1,
    (SummaryType.PROPOSAL, 'v1'): PROPOSAL_SUMMARY_PROMPT_V1,
    (SummaryType.NEGOTIATION, 'v1'): NEGOTIATION_SUMMARY_PROMPT_V1,
    (SummaryType.GENERAL, 'v1'): GENERAL_SUMMARY_PROMPT_V1,
}


def get_summary_prompt_template(summary_type: str, version: str = 'v1') -> str:
    '''
    Retrieves the prompt template string for the given summary type and version.
    Defaults to General v1 if not found.
    '''
    template = PROMPT_REGISTRY.get((summary_type, version))
    if not template:
        template = PROMPT_REGISTRY.get((SummaryType.GENERAL, 'v1'), GENERAL_SUMMARY_PROMPT_V1)
    return template


def build_summary_prompt(
    summary_type: str,
    tenant_name: str,
    entity_context: str,
    version: str = 'v1'
) -> str:
    '''
    Builds the fully populated prompt ready to be sent to the LLM.
    '''
    template = get_summary_prompt_template(summary_type, version)
    return template.format(
        tenant_name=tenant_name or 'Corretora',
        entity_context=entity_context
    )
