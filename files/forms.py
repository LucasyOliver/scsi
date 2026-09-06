'''
Forms for uploading and managing attachments.
Styled according to ConcreteOS design system.
'''

from django import forms
from django.utils.translation import gettext_lazy as _
from files.validators import (
    extract_and_validate_extension,
    validate_file_magic_bytes,
    validate_file_size,
)


class AttachmentUploadForm(forms.Form):
    '''
    Form for uploading protected documents and media files.
    '''

    file = forms.FileField(
        label=_('Arquivo'),
        help_text=_('Formatos aceitos: PDF, Imagens (JPG, PNG, WEBP), DOCX, XLSX, CSV, TXT. Limite máximo: 10 MB.'),
        widget=forms.FileInput(
            attrs={
                'class': 'block w-full text-xs text-[#6B7280] file:mr-3 file:py-2 file:px-4 file:rounded-[10px] file:border-0 file:text-xs file:font-medium file:bg-[#0E0E0E] file:text-white hover:file:bg-black/80 file:cursor-pointer cursor-pointer border border-black/10 rounded-[10px] p-2 bg-[#FBFBFB]',
                'accept': '.pdf,.jpg,.jpeg,.png,.webp,.docx,.doc,.xlsx,.xls,.csv,.txt',
            }
        )
    )

    description = forms.CharField(
        max_length=255,
        required=False,
        label=_('Descrição / Tipo do Documento'),
        widget=forms.TextInput(
            attrs={
                'placeholder': 'Ex: Apólice assinada, CNH, Comprovante de endereço, Fotos de vistoria...',
                'class': 'w-full px-3 py-2 text-xs border border-black/10 rounded-[10px] focus:outline-none focus:ring-1 focus:ring-[#166534] bg-white',
            }
        )
    )

    def clean_file(self):
        uploaded_file = self.cleaned_data.get('file')
        if not uploaded_file:
            raise forms.ValidationError(_('Selecione um arquivo para envio.'))

        # Size check
        validate_file_size(uploaded_file)

        # Extension check
        extension = extract_and_validate_extension(uploaded_file.name)

        # Magic bytes check
        validate_file_magic_bytes(uploaded_file, extension)

        return uploaded_file
