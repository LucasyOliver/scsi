'''
Streaming and secure markdown rendering utilities for SCSI AI responses.
Follows PRD Sections 21.1, 21.2, 23.3, and Sprint 14 roadmap.
'''

import html
import re
from typing import AsyncGenerator, Generator, Optional


# Disallow dangerous script and style blocks completely
DANGEROUS_BLOCK_PATTERN = re.compile(
    r'<\s*(script|style)[\s\S]*?<\s*/\s*\1\s*>',
    re.IGNORECASE
)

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


import bleach
import markdown

ALLOWED_TAGS = [
    'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'strong', 'em', 'b', 'i', 'u',
    'ul', 'ol', 'li', 'code', 'pre', 'blockquote', 'hr', 'br',
    'table', 'thead', 'tbody', 'tr', 'th', 'td', 'a', 'span',
]

ALLOWED_ATTRIBUTES = {
    'a': ['href', 'title', 'target', 'rel'],
    'code': ['class'],
    'span': ['class'],
    'th': ['align'],
    'td': ['align'],
}

ALLOWED_PROTOCOLS = ['http', 'https', 'mailto']


def sanitize_markdown_output(raw_text: Optional[str]) -> str:
    '''
    Sanitizes raw AI output text ensuring safe Markdown presentation.
    Blocks dangerous scripts, iframe tags, inline style tags, and dangerous URL protocols.
    Fulfills PRD Section 23.3.
    '''
    if not raw_text:
        return ''

    # Strip dangerous script and style blocks completely
    clean_text = DANGEROUS_BLOCK_PATTERN.sub('', raw_text)

    # Strip remaining dangerous HTML tags
    clean_text = DANGEROUS_HTML_PATTERN.sub('', clean_text)

    # Neutralize dangerous URI schemes
    clean_text = DANGEROUS_URI_PATTERN.sub('#blocked-protocol', clean_text)

    return clean_text


def render_safe_markdown(raw_markdown: Optional[str]) -> str:
    '''
    Converts markdown text to safe, sanitized HTML using markdown and bleach.
    Enforces strict tag whitelisting, attribute restrictions, and protocol safety (PRD 11.1, 23.3).
    '''
    if not raw_markdown:
        return ''

    # First pass: strip dangerous HTML and protocols from raw markdown
    clean_md = sanitize_markdown_output(raw_markdown)

    # Convert to HTML via Python Markdown with extra features (tables, code blocks)
    html_output = markdown.markdown(
        clean_md,
        extensions=['extra', 'nl2br', 'sane_lists']
    )

    # Clean HTML with bleach whitelist
    cleaned_html = bleach.clean(
        html_output,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
    )

    # Linkify plaintext URLs ensuring safe target and rel attributes
    cleaned_html = bleach.linkify(
        cleaned_html,
        callbacks=[
            bleach.callbacks.nofollow,
            bleach.callbacks.target_blank,
        ],
        parse_email=True,
    )

    return cleaned_html


def stream_sse_event(event_type: str, data: str) -> str:
    '''
    Formats a Server-Sent Events (SSE) data frame for safe HTTP streaming.
    '''
    sanitized_data = sanitize_markdown_output(data).replace('\r', '')
    lines = sanitized_data.split('\n')
    formatted_lines = [f'data: {line}' for line in lines]
    return f'event: {event_type}\n' + '\n'.join(formatted_lines) + '\n\n'
