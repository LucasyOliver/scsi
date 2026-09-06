'''
Security validators and sanitization utilities for files and media subsystem.
Enforces size limits, extension allowlists, magic byte verification, and path traversal protection.
'''

import hashlib
import os
import re
import uuid
from django.conf import settings
from django.core.exceptions import SuspiciousOperation, ValidationError
from django.utils.translation import gettext_lazy as _

# Maximum upload size: 10 MB default
DEFAULT_MAX_FILE_SIZE = 10 * 1024 * 1024

# Allowed file extensions
DEFAULT_ALLOWED_EXTENSIONS = {
    'pdf',
    'jpg',
    'jpeg',
    'png',
    'webp',
    'docx',
    'doc',
    'xlsx',
    'xls',
    'csv',
    'txt',
}

# Explicitly blocked extensions (executables, scripts, HTML/XML with active content vectors)
BLOCKED_EXTENSIONS = {
    'exe', 'bat', 'cmd', 'sh', 'bin', 'py', 'js', 'html', 'htm',
    'php', 'phtml', 'pl', 'cgi', 'jar', 'war', 'msi', 'dll', 'scr',
    'vbs', 'wsf', 'ps1', 'svg', 'com', 'vbe', 'jse', 'app', 'dmg',
}

# Standard MIME type mappings
MIME_TYPE_MAPPING = {
    'pdf': 'application/pdf',
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'png': 'image/png',
    'webp': 'image/webp',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'doc': 'application/msword',
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'xls': 'application/vnd.ms-excel',
    'csv': 'text/csv',
    'txt': 'text/plain',
}

# Magic byte signatures
MAGIC_BYTES = {
    'pdf': [b'%PDF-'],
    'jpg': [b'\xff\xd8\xff'],
    'jpeg': [b'\xff\xd8\xff'],
    'png': [b'\x89PNG\r\n\x1a\n'],
    'webp': [b'RIFF'],  # and 'WEBP' at index 8
    'docx': [b'PK\x03\x04'],
    'xlsx': [b'PK\x03\x04'],
    'doc': [b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1', b'PK\x03\x04'],
    'xls': [b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1', b'PK\x03\x04'],
}


def get_max_upload_size() -> int:
    '''Returns the configured maximum upload file size in bytes.'''
    return getattr(settings, 'FILE_MAX_SIZE_BYTES', DEFAULT_MAX_FILE_SIZE)


def get_allowed_extensions() -> set[str]:
    '''Returns the set of permitted lowercase file extensions.'''
    configured = getattr(settings, 'FILE_ALLOWED_EXTENSIONS', None)
    if configured:
        return {ext.lower().lstrip('.') for ext in configured}
    return DEFAULT_ALLOWED_EXTENSIONS


def validate_file_size(uploaded_file) -> None:
    '''
    Validates that the uploaded file size does not exceed the allowed limit.
    '''
    max_size = get_max_upload_size()
    max_size_mb = max_size / (1024 * 1024)
    if uploaded_file.size > max_size:
        raise ValidationError(
            _(f'O arquivo excede o limite máximo permitido de {max_size_mb:.1f} MB.')
        )


def sanitize_filename(filename: str) -> str:
    '''
    Sanitizes user-provided filename by removing path separators, control characters,
    and dangerous sequences, while keeping a clean descriptive filename.
    '''
    if not filename:
        return 'documento_anexo'

    # Remove any directory path indicators
    base_name = os.path.basename(filename)
    
    # Strip null bytes and control characters
    base_name = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', base_name)
    
    # Remove potentially dangerous characters and traversal sequences
    base_name = re.sub(r'[\\/:*?"<>|]', '', base_name).strip('. ')
    
    # Limit maximum length
    if len(base_name) > 200:
        name_part, ext_part = os.path.splitext(base_name)
        base_name = f'{name_part[:190]}{ext_part}'

    return base_name or 'documento_anexo'


def extract_and_validate_extension(filename: str) -> str:
    '''
    Extracts the lowercase extension without dot, rejects blocked and disallowed extensions,
    and prevents double extension attacks or traversal in filename.
    '''
    if not filename or '.' not in filename:
        raise ValidationError(_('O arquivo deve possuir uma extensão válida (ex: .pdf, .docx, .png).'))

    # Check for path traversal attempts
    if '..' in filename or '/' in filename or '\\' in filename:
        raise SuspiciousOperation(_('Nome de arquivo inválido contendo caracteres de navegação.'))

    ext = filename.rsplit('.', 1)[-1].lower().strip()

    if ext in BLOCKED_EXTENSIONS:
        raise ValidationError(
            _(f'A extensão .{ext} é estritamente proibida por diretrizes de segurança.')
        )

    allowed = get_allowed_extensions()
    if ext not in allowed:
        allowed_list = ', '.join(f'.{e}' for e in sorted(allowed))
        raise ValidationError(
            _(f'Extensão .{ext} não é suportada. Formatos aceitos: {allowed_list}.')
        )

    return ext


def validate_file_magic_bytes(uploaded_file, extension: str) -> None:
    '''
    Verifies that the content of the file matches expected magic bytes for its extension.
    Prevents extension spoofing (e.g. executable renamed to .png or .pdf).
    '''
    extension = extension.lower().lstrip('.')
    
    # Read initial chunk
    pos = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
    header = uploaded_file.read(1024)
    uploaded_file.seek(pos)

    if not header:
        raise ValidationError(_('O arquivo enviado está vazio.'))

    # Binary magic bytes check
    if extension in MAGIC_BYTES:
        signatures = MAGIC_BYTES[extension]
        matched = False
        for sig in signatures:
            if header.startswith(sig):
                if extension == 'webp':
                    # WebP requires 'WEBP' at offset 8
                    if len(header) >= 12 and header[8:12] == b'WEBP':
                        matched = True
                        break
                else:
                    matched = True
                    break

        if not matched:
            raise ValidationError(
                _(f'O cabeçalho do arquivo não corresponde a um arquivo .{extension} válido.')
            )

    # Text / CSV files validation
    elif extension in {'csv', 'txt'}:
        # Must not contain null bytes
        if b'\x00' in header:
            raise ValidationError(
                _('Arquivos de texto ou CSV não podem conter caracteres binários nulos.')
            )


def compute_sha256(file_obj) -> str:
    '''
    Computes SHA-256 hex digest of a file object, resetting the stream pointer afterwards.
    '''
    hasher = hashlib.sha256()
    pos = file_obj.tell() if hasattr(file_obj, 'tell') else 0
    file_obj.seek(0)

    for chunk in file_obj.chunks() if hasattr(file_obj, 'chunks') else iter(lambda: file_obj.read(65536), b''):
        hasher.update(chunk)

    file_obj.seek(pos)
    return hasher.hexdigest()


def generate_secure_storage_name(extension: str) -> str:
    '''
    Generates a cryptographically random UUIDv4 storage filename with normalized extension.
    Ensures that uploaded user-controlled filenames are never used on disk.
    '''
    norm_ext = f'.{extension.lower().lstrip(".")}' if extension else ''
    return f'{uuid.uuid4().hex}{norm_ext}'


def validate_path_traversal(target_path: str, base_directory: str | None = None) -> str:
    '''
    Ensures that target_path strictly resolves inside base_directory (defaults to MEDIA_ROOT).
    Prevents Directory Traversal attacks (PRD 38.4).
    '''
    if base_directory is None:
        base_directory = str(settings.MEDIA_ROOT)

    resolved_base = os.path.realpath(os.path.abspath(base_directory))
    resolved_target = os.path.realpath(os.path.abspath(target_path))

    # Common path must be the base directory
    common = os.path.commonpath([resolved_base, resolved_target])
    if common != resolved_base:
        raise SuspiciousOperation(
            f'Violação de segurança: tentativa de path traversal detectada ({target_path}).'
        )

    return resolved_target
