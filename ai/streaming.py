'''
Streaming and secure markdown rendering utilities for SCSI AI responses.
Follows PRD Sections 21.1, 21.2, 23.3, and Sprint 14 roadmap.
'''

import html
import re
from typing import AsyncGenerator, Generator, Optional


# Disallow dangerous HTML tags that could cause XSS or DOM tampering
DANGEROUS_HTML_PATTERN = re.compile(
    r'<\s*(script|iframe|object|embed|style|meta|link|base|form|input|button)[\s\S]*?>',
    re.IGNORECASE
)

# Neutralize javascript: or data: URIs
DANGEROUS_URI_PATTERN = re.compile(
    r'(javascript:|data:text/html|vbscript:)',
    re.IGNORECASE
)


def sanitize_markdown_output(raw_text: Optional[str]) -> str:
    '''
    Sanitizes raw AI output text ensuring safe Markdown presentation.
    Blocks dangerous scripts, iframe tags, inline style tags, and dangerous URL protocols.
    Fulfills PRD Section 23.3.
    '''
    if not raw_text:
        return ''

    # Strip dangerous HTML tags
    clean_text = DANGEROUS_HTML_PATTERN.sub('', raw_text)

    # Neutralize dangerous URI schemes
    clean_text = DANGEROUS_URI_PATTERN.sub('#blocked-protocol', clean_text)

    return clean_text


def stream_sse_event(event_type: str, data: str) -> str:
    '''
    Formats a Server-Sent Events (SSE) data frame for safe HTTP streaming.
    '''
    sanitized_data = sanitize_markdown_output(data).replace('\r', '')
    lines = sanitized_data.split('\n')
    formatted_lines = [f'data: {line}' for line in lines]
    return f'event: {event_type}\n' + '\n'.join(formatted_lines) + '\n\n'
