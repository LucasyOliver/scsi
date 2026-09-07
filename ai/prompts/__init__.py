'''
Prompts package for SCSI AI subsystem.
'''

from ai.prompts.registry import build_summary_prompt, get_summary_prompt_template
from ai.prompts.system import build_system_prompt

__all__ = [
    'build_system_prompt',
    'build_summary_prompt',
    'get_summary_prompt_template',
]
