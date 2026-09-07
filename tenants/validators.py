'''
Validation utilities for tenants domain, including official CNPJ check digit algorithm
and Corporate Legal Name (Razão Social) rules (PRD RF-02, RF-27, Sprint 16).
'''

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def is_valid_cnpj(cnpj: str) -> bool:
    '''
    Validates Brazilian CNPJ numbers using official Modulo 11 check digit algorithm.
    Rejects strings with non-14 digits, uniform repeating digits, and invalid check digits.
    '''
    if not cnpj:
        return False

    digits = [int(c) for c in str(cnpj) if c.isdigit()]
    if len(digits) != 14:
        return False

    # Reject known invalid repetitive sequences (00000000000000, 11111111111111, etc.)
    if len(set(digits)) == 1:
        return False

    # 1st check digit
    weights1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    sum1 = sum(d * w for d, w in zip(digits[:12], weights1))
    remainder1 = sum1 % 11
    calc_digit1 = 0 if remainder1 < 2 else 11 - remainder1
    if digits[12] != calc_digit1:
        return False

    # 2nd check digit
    weights2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    sum2 = sum(d * w for d, w in zip(digits[:13], weights2))
    remainder2 = sum2 % 11
    calc_digit2 = 0 if remainder2 < 2 else 11 - remainder2
    if digits[13] != calc_digit2:
        return False

    return True


def format_cnpj(cnpj: str) -> str:
    '''
    Formats a 14-digit CNPJ into standard Brazilian format: XX.XXX.XXX/XXXX-XX.
    '''
    digits = ''.join(c for c in str(cnpj) if c.isdigit())
    if len(digits) != 14:
        return str(cnpj)
    return f'{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}'


def validate_cnpj(value: str) -> None:
    '''
    Django validator for CNPJ fields and forms.
    '''
    if not is_valid_cnpj(value):
        raise ValidationError(
            _('CNPJ inválido. Certifique-se de que o documento possui 14 dígitos numéricos e dígitos verificadores válidos.'),
            code='invalid_cnpj'
        )


def validate_legal_name(value: str) -> None:
    '''
    Django validator for Corporate Legal Name (Razão Social).
    Ensures minimum length and presence of alphabetical business identifiers.
    '''
    cleaned = (value or '').strip()
    if len(cleaned) < 5:
        raise ValidationError(
            _('A Razão Social deve conter no mínimo 5 caracteres.'),
            code='legal_name_too_short'
        )
    if not any(c.isalpha() for c in cleaned):
        raise ValidationError(
            _('A Razão Social deve conter caracteres alfabéticos válidos para a identificação da empresa.'),
            code='legal_name_missing_letters'
        )
