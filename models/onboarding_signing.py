from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import json
import requests
import base64
import hashlib
from datetime import datetime


class OnboardingSigning(models.Model):
    _name = 'onboarding.signing'
    _description = 'Document Signing Record'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, id'

    name = fields.Char(string='Name', compute='_compute_name', store=True)
    sequence = fields.Integer(related='document_id.sequence', store=True)

    process_id = fields.Many2one(
        'onboarding.process',
        string='Onboarding Process',
        required=True,
        ondelete='cascade'
    )

    document_id = fields.Many2one(
        'onboarding.document',
        string='Document',
        required=True,
        ondelete='restrict'
    )

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True
    )

    state = fields.Selection([
        ('pending', 'Pending'),
        ('available', 'Available'),
        ('in_progress', 'Signing in Progress'),
        ('signed', 'Signed'),
        ('rejected', 'Rejected'),
        ('expired', 'Expired')
    ], string='Status', default='pending', required=True, tracking=True)

    signature_type = fields.Selection(
        related='document_id.signature_type',
        string='Signature Type',
        store=True
    )

    # Odoo Sign integration
    sign_request_id = fields.Many2one(
        'sign.request',
        string='Sign Request',
        readonly=True
    )

    sign_request_item_id = fields.Many2one(
        'sign.request.item',
        string='Sign Request Item',
        readonly=True
    )

    # id.gov.ua integration
    idgovua_transaction_id = fields.Char(
        string='id.gov.ua Transaction ID',
        readonly=True
    )

    idgovua_signature_data = fields.Text(
        string='Signature Data',
        readonly=True
    )

    signed_document_id = fields.Many2one(
        'ir.attachment',
        string='Signed Document',
        readonly=True
    )

    # Metadata
    signing_date = fields.Datetime(string='Signing Date', readonly=True)
    signature_hash = fields.Char(string='Signature Hash', readonly=True)
    ip_address = fields.Char(string='IP Address', readonly=True)

    available_date = fields.Datetime(string='Available Since')
    expiry_date = fields.Datetime(string='Expiry Date')

    rejection_reason = fields.Text(string='Rejection Reason')

    company_id = fields.Many2one(
        'res.company',
        related='process_id.company_id',
        store=True
    )

    @api.depends('employee_id', 'document_id')
    def _compute_name(self):
        for signing in self:
            if signing.employee_id and signing.document_id:
                signing.name = f"{signing.employee_id.name} - {signing.document_id.name}"
            else:
                signing.name = _('New Signing')

    def _check_requirements_met(self):
        """Check if all required documents are signed"""
        self.ensure_one()

        required_docs = self.document_id.requires_document_ids
        if not required_docs:
            return True

        # Get all signings for this process
        process_signings = self.process_id.signing_ids

        for required_doc in required_docs:
            signing = process_signings.filtered(lambda s: s.document_id == required_doc)
            if not signing or signing.state != 'signed':
                return False

        return True

    def action_make_available(self):
        """Make document available for signing"""
        for signing in self:
            if not signing._check_requirements_met():
                raise UserError(_('Required documents must be signed first.'))

            signing.state = 'available'
            signing.available_date = fields.Datetime.now()

            # Create signing request based on signature type
            if signing.signature_type == 'sign':
                signing._create_sign_request()
            elif signing.signature_type == 'idgovua':
                signing._prepare_idgovua_signing()

    def _create_sign_request(self):
        """Create Odoo Sign request"""
        self.ensure_one()

        if not self.document_id.sign_template_id:
            raise UserError(_('Sign template is not configured for this document.'))

        # Create sign request
        sign_request = self.env['sign.request'].create({
            'template_id': self.document_id.sign_template_id.id,
            'reference': f"{self.process_id.name} - {self.document_id.name}",
        })

        # Create sign request item for employee
        partner = self.employee_id.user_id.partner_id
        if not partner:
            raise UserError(_('Employee must have a related user with partner.'))

        sign_item = self.env['sign.request.item'].create({
            'sign_request_id': sign_request.id,
            'partner_id': partner.id,
            'role_id': self.document_id.sign_template_id.sign_item_ids[
                0].responsible_id.id if self.document_id.sign_template_id.sign_item_ids else False,
        })

        self.sign_request_id = sign_request.id
        self.sign_request_item_id = sign_item.id
        self.state = 'in_progress'

        # Send signing request
        sign_request.action_sent()

    def _prepare_idgovua_signing(self):
        """Prepare document for id.gov.ua signing"""
        self.ensure_one()

        if not self.document_id.attachment_id:
            raise UserError(_('Document attachment is not configured.'))

        # Generate transaction ID
        transaction_id = self._generate_transaction_id()
        self.idgovua_transaction_id = transaction_id
        self.state = 'in_progress'

        return {
            'transaction_id': transaction_id,
            'document_hash': self._calculate_document_hash(),
            'document_data': base64.b64encode(self.document_id.attachment_id.raw).decode('utf-8')
        }

    def action_sign_with_idgovua(self, signature_data):
        """Process signature from id.gov.ua"""
        self.ensure_one()

        if self.state != 'in_progress':
            raise UserError(_('Document is not ready for signing.'))

        # Verify signature
        if not self._verify_idgovua_signature(signature_data):
            raise ValidationError(_('Signature verification failed.'))

        # Save signature data
        self.idgovua_signature_data = json.dumps(signature_data)
        self.signing_date = fields.Datetime.now()
        self.signature_hash = hashlib.sha256(
            json.dumps(signature_data).encode()
        ).hexdigest()

        # Create signed document attachment
        self._create_signed_document(signature_data)

        # Update state
        self.state = 'signed'

        # Unlock next documents
        self.process_id._update_available_documents()

        # Check if process is complete
        self._check_process_completion()

    def _verify_idgovua_signature(self, signature_data):
        """Verify signature with id.gov.ua"""
        # Implement actual verification logic here
        # This should call id.gov.ua API to verify the signature

        # Placeholder implementation
        if not signature_data:
            return False

        # In production, implement proper verification:
        # 1. Extract certificate from signature
        # 2. Verify certificate chain
        # 3. Check certificate validity period
        # 4. Verify signature against document hash
        # 5. Call id.gov.ua API for additional verification

        return True

    def _create_signed_document(self, signature_data):
        """Create attachment with signed document"""
        self.ensure_one()

        # In production, this should create a proper signed PDF
        # with embedded signature according to standards (PAdES, XAdES, etc.)

        attachment = self.env['ir.attachment'].create({
            'name': f"{self.document_id.name}_signed_{self.employee_id.name}.pdf",
            'type': 'binary',
            'datas': self.document_id.attachment_id.datas,
            'res_model': self._name,
            'res_id': self.id,
            'description': f"Signed on {self.signing_date} via id.gov.ua"
        })

        self.signed_document_id = attachment.id

    def _calculate_document_hash(self):
        """Calculate SHA-256 hash of document"""
        self.ensure_one()

        if not self.document_id.attachment_id:
            return False

        return hashlib.sha256(self.document_id.attachment_id.raw).hexdigest()

    def _generate_transaction_id(self):
        """Generate unique transaction ID for id.gov.ua"""
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        random_part = hashlib.md5(f"{self.id}{timestamp}".encode()).hexdigest()[:8]
        return f"ONBOARD-{timestamp}-{random_part}"

    def action_reject(self, reason):
        """Reject document signing"""
        self.ensure_one()
        self.state = 'rejected'
        self.rejection_reason = reason

    def _check_process_completion(self):
        """Check if all required documents are signed and complete process"""
        self.ensure_one()

        process = self.process_id
        required_signings = process.signing_ids.filtered(lambda s: s.document_id.required)

        if all(s.state == 'signed' for s in required_signings):
            # Auto-complete if all required documents are signed
            optional_unsigned = process.signing_ids.filtered(
                lambda s: not s.document_id.required and s.state != 'signed'
            )

            if not optional_unsigned:
                process.action_complete()

    @api.model
    def _cron_check_sign_status(self):
        """Check status of Odoo Sign requests"""
        in_progress = self.search([
            ('state', '=', 'in_progress'),
            ('signature_type', '=', 'sign'),
            ('sign_request_item_id', '!=', False)
        ])

        for signing in in_progress:
            if signing.sign_request_item_id.state == 'completed':
                signing.state = 'signed'
                signing.signing_date = signing.sign_request_item_id.signing_date
                signing.process_id._update_available_documents()
                signing._check_process_completion()

    def get_portal_url(self):
        """Get portal URL for signing"""
        self.ensure_one()

        if self.signature_type == 'sign' and self.sign_request_item_id:
            return self.sign_request_item_id.get_portal_url()
        else:
            return f"/my/onboarding/sign/{self.id}"