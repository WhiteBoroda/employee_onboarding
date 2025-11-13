from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class OnboardingTemplate(models.Model):
    _name = 'onboarding.template'
    _description = 'Onboarding Template'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, name'

    name = fields.Char(string='Template Name', required=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    description = fields.Html(string='Description')

    document_ids = fields.One2many(
        'onboarding.document',
        'template_id',
        string='Documents',
        copy=True
    )

    job_position_ids = fields.Many2many(
        'hr.job',
        string='Job Positions',
        help='Leave empty to apply to all positions'
    )

    department_ids = fields.Many2many(
        'hr.department',
        string='Departments',
        help='Leave empty to apply to all departments'
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    process_count = fields.Integer(
        string='Active Processes',
        compute='_compute_process_count'
    )

    @api.depends('document_ids')
    def _compute_process_count(self):
        for template in self:
            template.process_count = self.env['onboarding.process'].search_count([
                ('template_id', '=', template.id),
                ('state', '!=', 'done')
            ])

    @api.constrains('document_ids')
    def _check_document_sequence(self):
        for template in self:
            sequences = template.document_ids.mapped('sequence')
            if len(sequences) != len(set(sequences)):
                raise ValidationError(_('Document sequences must be unique within a template.'))

    def action_view_processes(self):
        self.ensure_one()
        return {
            'name': _('Onboarding Processes'),
            'type': 'ir.actions.act_window',
            'res_model': 'onboarding.process',
            'view_mode': 'tree,form',
            'domain': [('template_id', '=', self.id)],
            'context': {'default_template_id': self.id}
        }


class OnboardingDocument(models.Model):
    _name = 'onboarding.document'
    _description = 'Onboarding Document'
    _order = 'sequence, name'

    name = fields.Char(string='Document Name', required=True)
    sequence = fields.Integer(string='Sequence', default=10, required=True)
    template_id = fields.Many2one(
        'onboarding.template',
        string='Template',
        required=True,
        ondelete='cascade'
    )

    signature_type = fields.Selection([
        ('idgovua', 'id.gov.ua (Qualified Electronic Signature)'),
        ('sign', 'Odoo Sign (Simple Electronic Signature)'),
        ('none', 'No Signature Required')
    ], string='Signature Type', required=True, default='sign')

    document_type = fields.Selection([
        ('nda', 'NDA'),
        ('contract', 'Employment Contract'),
        ('policy', 'Company Policy'),
        ('regulation', 'Regulation'),
        ('training', 'Training Material'),
        ('other', 'Other')
    ], string='Document Type', required=True, default='other')

    is_blocking = fields.Boolean(
        string='Blocking',
        default=True,
        help='If checked, next documents will not be available until this one is signed'
    )

    required = fields.Boolean(string='Required', default=True)

    # For Sign module integration
    sign_template_id = fields.Many2one(
        'sign.template',
        string='Sign Template',
        help='Template from Odoo Sign module'
    )

    # For id.gov.ua integration
    attachment_id = fields.Many2one(
        'ir.attachment',
        string='Document Attachment',
        help='PDF document for id.gov.ua signing'
    )

    description = fields.Html(string='Description')

    # Access control
    job_position_ids = fields.Many2many(
        'hr.job',
        string='Specific Job Positions',
        help='Leave empty to use template settings or apply to all'
    )

    department_ids = fields.Many2many(
        'hr.department',
        string='Specific Departments',
        help='Leave empty to use template settings or apply to all'
    )

    requires_document_ids = fields.Many2many(
        'onboarding.document',
        'onboarding_document_dependency_rel',
        'document_id',
        'required_document_id',
        string='Requires Documents',
        help='Documents that must be signed before this one'
    )

    @api.constrains('signature_type', 'sign_template_id', 'attachment_id')
    def _check_signature_config(self):
        for doc in self:
            if doc.signature_type == 'sign' and not doc.sign_template_id:
                raise ValidationError(_('Sign Template is required for Odoo Sign signature type.'))
            if doc.signature_type == 'idgovua' and not doc.attachment_id:
                raise ValidationError(_('Document attachment is required for id.gov.ua signature type.'))

    @api.constrains('requires_document_ids')
    def _check_circular_dependency(self):
        for doc in self:
            if doc in doc.requires_document_ids:
                raise ValidationError(_('A document cannot require itself.'))
            # Check for circular dependencies
            visited = set()

            def check_circular(document):
                if document.id in visited:
                    return True
                visited.add(document.id)
                for req_doc in document.requires_document_ids:
                    if check_circular(req_doc):
                        return True
                visited.remove(document.id)
                return False

            if check_circular(doc):
                raise ValidationError(_('Circular dependency detected in document requirements.'))