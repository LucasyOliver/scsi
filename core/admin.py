'''
Django Admin customization and branding configuration for SCSI.
Fulfills PRD Section 26 (RF-26) and Sprint 17.
'''

from django.contrib import admin

admin.site.site_header = 'SCSI Digital — Administração'
admin.site.site_title = 'SCSI Admin'
admin.site.index_title = 'Painel de Controle e Gestão Multi-Tenant'
admin.site.empty_value_display = '—'

