'''
Comprehensive unit and integration tests for the files and protected media subsystem.
Covers PRD Sprint 8 requirements:
- Attachment model creation and metadata
- Size limit validation (<= 10MB)
- Extension allowlist and blocked extensions (.exe, .sh, .py, etc.)
- Header magic bytes validation
- Secure UUID storage naming
- Path traversal protection (ADR-007, PRD 38.4)
- Authorized streaming downloads and cross-tenant isolation
- Role-based permissions matrix (OWNER/MANAGER/ADMIN vs AGENT/PRODUCER)
- Physical file cleanup upon deletion
'''

import os
import shutil
import tempfile
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, SuspiciousOperation, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from clients.models import Client, PersonType
from files.forms import AttachmentUploadForm
from files.models import Attachment
from files.services import FileService
from files.validators import (
    compute_sha256,
    extract_and_validate_extension,
    generate_secure_storage_name,
    sanitize_filename,
    validate_file_magic_bytes,
    validate_file_size,
    validate_path_traversal,
)
from insurance.models import InsuranceBranch, Policy, Proposal, ProposalStatus
from insurers.models import Insurer
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

User = get_user_model()


class FileSubsystemTestCase(TestCase):
    '''
    Test suite for files and media security, validation, and storage.
    '''

    @classmethod
    def setUpTestData(cls):
        cls.temp_media_dir = tempfile.mkdtemp()

        # Tenant 1 (Alpha Seguros)
        cls.tenant1 = Tenant.objects.create(
            name='Alpha Seguros',
            legal_name='Alpha Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-seguros',
            plan=TenantPlan.ENTERPRISE,
            is_active=True
        )

        # Tenant 2 (Beta Seguros)
        cls.tenant2 = Tenant.objects.create(
            name='Beta Seguros',
            legal_name='Beta Seguros Ltda',
            tax_id='22222222000102',
            slug='beta-seguros',
            plan=TenantPlan.PRO,
            is_active=True
        )

        # Users for Tenant 1
        cls.owner1 = User.objects.create_user(
            email='owner1@alpha.com.br',
            password='Password123!',
            first_name='Owner',
            last_name='Alpha'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.owner1,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        cls.agent1 = User.objects.create_user(
            email='agent1@alpha.com.br',
            password='Password123!',
            first_name='Agent',
            last_name='Alpha'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.agent1,
            role=TenantMembershipRole.AGENT,
            is_active=True
        )

        cls.other_agent1 = User.objects.create_user(
            email='otheragent1@alpha.com.br',
            password='Password123!',
            first_name='Other',
            last_name='Agent'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.other_agent1,
            role=TenantMembershipRole.AGENT,
            is_active=True
        )

        cls.operational1 = User.objects.create_user(
            email='op1@alpha.com.br',
            password='Password123!',
            first_name='Operacional',
            last_name='Alpha'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.operational1,
            role=TenantMembershipRole.OPERATIONAL,
            is_active=True
        )

        # User for Tenant 2
        cls.owner2 = User.objects.create_user(
            email='owner2@beta.com.br',
            password='Password123!',
            first_name='Owner',
            last_name='Beta'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant2,
            user=cls.owner2,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        # Domain objects in Tenant 1
        cls.client_alpha = Client.objects.create(
            tenant=cls.tenant1,
            name='Carlos Cliente',
            person_type=PersonType.INDIVIDUAL,
            tax_id='12345678909',
            is_active=True
        )

        cls.insurer = Insurer.objects.create(
            tenant=cls.tenant1,
            name='Porto Seguro',
            code='05886'
        )

        cls.branch = InsuranceBranch.objects.create(
            tenant=cls.tenant1,
            name='Automóvel',
            code='0531'
        )

        cls.proposal_alpha = Proposal.objects.create(
            tenant=cls.tenant1,
            client=cls.client_alpha,
            insurer=cls.insurer,
            branch=cls.branch,
            number='PROP-ALPHA-001',
            status=ProposalStatus.DRAFT,
            premium_amount=Decimal('2500.00'),
            insured_amount=Decimal('90000.00')
        )

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(cls.temp_media_dir, ignore_errors=True)

    def setUp(self):
        # Valid PDF payload
        self.valid_pdf_content = b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\nxref\n0 2\ntrailer<</Root 1 0 R>>\n%%EOF'
        # Valid PNG payload
        self.valid_png_content = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'

    def test_validators_sanitize_filename(self):
        '''Tests that filenames are stripped of path characters and control bytes.'''
        self.assertEqual(sanitize_filename('../../passwords.txt'), 'passwords.txt')
        self.assertEqual(sanitize_filename('nested/dir/my file (1).pdf'), 'my file (1).pdf')
        self.assertEqual(sanitize_filename('name\x00with\x07controls.png'), 'namewithcontrols.png')
        self.assertEqual(sanitize_filename(''), 'documento_anexo')

    def test_validators_extension_allowlist(self):
        '''Tests that allowed extensions pass and disallowed ones fail.'''
        self.assertEqual(extract_and_validate_extension('document.pdf'), 'pdf')
        self.assertEqual(extract_and_validate_extension('photo.JPG'), 'jpg')
        self.assertEqual(extract_and_validate_extension('data.CSV'), 'csv')

        with self.assertRaises(ValidationError):
            extract_and_validate_extension('program.exe')

        with self.assertRaises(ValidationError):
            extract_and_validate_extension('script.sh')

        with self.assertRaises(ValidationError):
            extract_and_validate_extension('backdoor.py')

        with self.assertRaises(ValidationError):
            extract_and_validate_extension('page.html')

        with self.assertRaises(ValidationError):
            extract_and_validate_extension('image.svg')

        with self.assertRaises(ValidationError):
            extract_and_validate_extension('archive.unknown')

    def test_validators_path_traversal_detection(self):
        '''Tests detection and rejection of path traversal attacks.'''
        with tempfile.TemporaryDirectory() as base_dir:
            safe_file = os.path.join(base_dir, 'safe.pdf')
            with open(safe_file, 'w') as f:
                f.write('content')

            # Legitimate path inside base_dir
            resolved = validate_path_traversal(safe_file, base_dir)
            self.assertEqual(resolved, os.path.realpath(safe_file))

            # Directory traversal attempt
            evil_path = os.path.join(base_dir, '../../../../etc/passwd')
            with self.assertRaises(SuspiciousOperation):
                validate_path_traversal(evil_path, base_dir)

    def test_validators_file_size_limit(self):
        '''Tests that files > 10MB are rejected.'''
        # Small file: OK
        small_file = SimpleUploadedFile('small.pdf', self.valid_pdf_content, content_type='application/pdf')
        validate_file_size(small_file)

        # Huge file (> 10MB): Rejected
        oversized_content = b'0' * (11 * 1024 * 1024)
        large_file = SimpleUploadedFile('large.pdf', oversized_content, content_type='application/pdf')
        with self.assertRaises(ValidationError) as cm:
            validate_file_size(large_file)
        self.assertIn('limite máximo', str(cm.exception))

    def test_validators_magic_bytes_detection(self):
        '''Tests that fake extensions (e.g., text/binary pretending to be PDF) are rejected.'''
        # Proper PDF
        pdf_file = SimpleUploadedFile('real.pdf', self.valid_pdf_content)
        validate_file_magic_bytes(pdf_file, 'pdf')

        # Fake PDF (text masquerading as pdf)
        fake_pdf = SimpleUploadedFile('fake.pdf', b'This is plain text pretending to be PDF')
        with self.assertRaises(ValidationError) as cm:
            validate_file_magic_bytes(fake_pdf, 'pdf')
        self.assertIn('cabeçalho', str(cm.exception))

    def test_secure_storage_name_generation(self):
        '''Tests that storage name is a random UUID with extension.'''
        s_name = generate_secure_storage_name('pdf')
        self.assertTrue(s_name.endswith('.pdf'))
        self.assertEqual(len(s_name), 32 + 4)  # 32 hex chars + .pdf

    def test_checksum_computation(self):
        '''Tests SHA-256 calculation.'''
        f = SimpleUploadedFile('test.pdf', self.valid_pdf_content)
        digest = compute_sha256(f)
        self.assertEqual(len(digest), 64)

    def test_file_service_upload_and_properties(self):
        '''Tests uploading a file through FileService.'''
        uploaded_file = SimpleUploadedFile(
            'Proposta Assinada #01.pdf',
            self.valid_pdf_content,
            content_type='application/pdf'
        )

        attachment = FileService.upload_attachment(
            tenant=self.tenant1,
            user=self.owner1,
            target_object=self.client_alpha,
            uploaded_file=uploaded_file,
            description='Contrato de seguro assinado'
        )

        self.assertIsNotNone(attachment.pk)
        self.assertEqual(attachment.tenant, self.tenant1)
        self.assertEqual(attachment.original_name, 'Proposta Assinada #01.pdf')
        self.assertNotEqual(attachment.storage_name, 'Proposta Assinada #01.pdf')
        self.assertTrue(attachment.storage_name.endswith('.pdf'))
        self.assertEqual(attachment.mime_type, 'application/pdf')
        self.assertTrue(attachment.is_previewable)
        self.assertEqual(attachment.icon_name, 'solar:file-text-linear')
        self.assertEqual(attachment.description, 'Contrato de seguro assinado')
        self.assertEqual(attachment.uploaded_by, self.owner1)

        # Verify physical file exists and follows ADR-014 directory structure
        self.assertTrue(os.path.exists(attachment.file.path))
        self.assertIn(f'tenants/{self.tenant1.pk}/clients/', attachment.file.name)

        # Clean up
        file_path = attachment.file.path
        attachment.delete()
        self.assertFalse(os.path.exists(file_path))

    def test_permissions_matrix_agent_access(self):
        '''
        Tests permissions matrix (Section 3.6):
        - AGENT can upload/download files to assigned records.
        - AGENT cannot upload/download files to unassigned records.
        - AGENT cannot delete attachments (Negado).
        '''
        from crm.models import Negotiation, Pipeline, PipelineStage
        pipeline = Pipeline.objects.create(tenant=self.tenant1, name='Pipeline Teste')
        stage = PipelineStage.objects.create(pipeline=pipeline, name='Prospecção', order=1)
        Negotiation.objects.create(
            tenant=self.tenant1,
            pipeline=pipeline,
            stage=stage,
            client=self.client_alpha,
            title='Proposta Auto',
            producer=self.agent1
        )

        uploaded_file = SimpleUploadedFile(
            'doc_agente.pdf',
            self.valid_pdf_content,
            content_type='application/pdf'
        )

        # Assigned agent can upload to client_alpha
        attachment = FileService.upload_attachment(
            tenant=self.tenant1,
            user=self.agent1,
            target_object=self.client_alpha,
            uploaded_file=uploaded_file,
            description='Documento do segurado'
        )

        # Assigned agent can download
        self.assertTrue(FileService.can_download_attachment(self.agent1, attachment))

        # Other agent cannot download or upload to this client
        self.assertFalse(FileService.can_download_attachment(self.other_agent1, attachment))
        with self.assertRaises(PermissionDenied):
            other_file = SimpleUploadedFile('doc.pdf', self.valid_pdf_content)
            FileService.upload_attachment(
                tenant=self.tenant1,
                user=self.other_agent1,
                target_object=self.client_alpha,
                uploaded_file=other_file
            )

        # Agent cannot delete attachment (Matrix 3.6: Negado)
        self.assertFalse(FileService.can_delete_attachment(self.agent1, attachment))
        with self.assertRaises(PermissionDenied):
            FileService.delete_attachment(self.agent1, attachment)

        # Owner can delete attachment
        self.assertTrue(FileService.can_delete_attachment(self.owner1, attachment))
        FileService.delete_attachment(self.owner1, attachment)
        self.assertFalse(Attachment.objects.filter(pk=attachment.pk).exists())

    def test_download_view_authorized_streaming(self):
        '''Tests GET /files/<uuid>/download/ returns safe streaming response.'''
        uploaded_file = SimpleUploadedFile(
            'apolice_privada.pdf',
            self.valid_pdf_content,
            content_type='application/pdf'
        )
        attachment = FileService.upload_attachment(
            tenant=self.tenant1,
            user=self.owner1,
            target_object=self.proposal_alpha,
            uploaded_file=uploaded_file,
            description='Apólice confidencial'
        )

        # 1. Unauthenticated request: redirects to login
        download_url = reverse('files:attachment_download', kwargs={'pk': attachment.pk})
        response = self.client.get(download_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

        # 2. Authenticated user in Tenant 1 (Owner): successful download
        self.client.force_login(self.owner1)
        response = self.client.get(download_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertIn('apolice_privada.pdf', response['Content-Disposition'])

        # 3. Inline preview request (?inline=1)
        response_inline = self.client.get(f'{download_url}?inline=1')
        self.assertEqual(response_inline.status_code, 200)
        self.assertIn('inline;', response_inline['Content-Disposition'])

        # 4. Cross-tenant isolation: Owner of Tenant 2 cannot access Tenant 1 file
        self.client.force_login(self.owner2)
        response_cross = self.client.get(download_url)
        # Returns 404 (does not leak existence of attachment across tenants)
        self.assertEqual(response_cross.status_code, 404)

        # Clean up
        attachment.delete()

    def test_delete_view_permission_checks(self):
        '''Tests POST /files/<uuid>/delete/ enforcing OWNER/MANAGER/ADMIN.'''
        uploaded_file = SimpleUploadedFile(
            'anexo_teste.png',
            self.valid_png_content,
            content_type='image/png'
        )
        attachment = FileService.upload_attachment(
            tenant=self.tenant1,
            user=self.owner1,
            target_object=self.client_alpha,
            uploaded_file=uploaded_file
        )

        delete_url = reverse('files:attachment_delete', kwargs={'pk': attachment.pk})

        # Agent cannot delete: receives error message and attachment remains
        self.client.force_login(self.agent1)
        resp = self.client.post(delete_url, {'next': '/clients/'})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Attachment.objects.filter(pk=attachment.pk).exists())

        # Operational cannot delete
        self.client.force_login(self.operational1)
        resp = self.client.post(delete_url, {'next': '/clients/'})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Attachment.objects.filter(pk=attachment.pk).exists())

        # Owner can delete
        self.client.force_login(self.owner1)
        resp = self.client.post(delete_url, {'next': '/clients/'})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Attachment.objects.filter(pk=attachment.pk).exists())

    def test_attachment_list_view(self):
        '''Tests listing attachments with search and entity filters.'''
        uploaded_pdf = SimpleUploadedFile(
            'contrato_seguro.pdf',
            self.valid_pdf_content,
            content_type='application/pdf'
        )
        uploaded_png = SimpleUploadedFile(
            'foto_vistoria.png',
            self.valid_png_content,
            content_type='image/png'
        )

        att1 = FileService.upload_attachment(
            tenant=self.tenant1,
            user=self.owner1,
            target_object=self.client_alpha,
            uploaded_file=uploaded_pdf,
            description='Contrato de adesão'
        )
        att2 = FileService.upload_attachment(
            tenant=self.tenant1,
            user=self.owner1,
            target_object=self.proposal_alpha,
            uploaded_file=uploaded_png,
            description='Foto do veículo'
        )

        self.client.force_login(self.owner1)
        list_url = reverse('files:attachment_list')

        # 1. Full list
        resp = self.client.get(list_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'contrato_seguro.pdf')
        self.assertContains(resp, 'foto_vistoria.png')

        # 2. Search query filter
        resp_search = self.client.get(f'{list_url}?q=veículo')
        self.assertContains(resp_search, 'foto_vistoria.png')
        self.assertNotContains(resp_search, 'contrato_seguro.pdf')

        # 3. Entity filter
        resp_entity = self.client.get(f'{list_url}?entity=client')
        self.assertContains(resp_entity, 'contrato_seguro.pdf')
        self.assertNotContains(resp_entity, 'foto_vistoria.png')

        # Clean up
        att1.delete()
        att2.delete()
