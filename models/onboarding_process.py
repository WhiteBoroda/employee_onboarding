from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta


class OnboardingProcess(models.Model):
    _name = 'onboarding.process'
    _description = 'Employee Onboarding Process'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'portal.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='Process Name', compute='_compute_name', store=True)

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        tracking=True
    )

    template_id = fields.Many2one(
        'onboarding.template',
        string='Template',
        required=True,
        tracking=True
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('blocked', 'Blocked'),
        ('done', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True, required=True)

    start_date = fields.Date(string='Start Date', tracking=True)
    expected_end_date = fields.Date(string='Expected End Date')
    actual_end_date = fields.Date(string='Actual End Date', readonly=True)

    signing_ids = fields.One2many(
        'onboarding.signing',
        'process_id',
        string='Document Signings'
    )

    progress = fields.Float(
        string='Progress (%)',
        compute='_compute_progress',
        store=True
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    responsible_id = fields.Many2one(
        'res.users',
        string='Responsible HR',
        default=lambda self: self.env.user,
        tracking=True
    )

    notes = fields.Text(string='Notes')

    @api.depends('employee_id', 'template_id')
    def _compute_name(self):
        for process in self:
            if process.employee_id and process.template_id:
                process.name = f"{process.employee_id.name} - {process.template_id.name}"
            else:
                process.name = _('New Onboarding Process')

    @api.depends('signing_ids.state')
    def _compute_progress(self):
        for process in self:
            total = len(process.signing_ids)
            if total == 0:
                process.progress = 0.0
            else:
                signed = len(process.signing_ids.filtered(lambda s: s.state == 'signed'))
                process.progress = (signed / total) * 100

    @api.model_create_multi
    def create(self, vals_list):
        processes = super().create(vals_list)
        for process in processes:
            process._create_signing_records()
        return processes

    def _create_signing_records(self):
        """Create signing records based on template documents"""
        self.ensure_one()

        employee = self.employee_id
        template = self.template_id

        # Filter documents based on employee's job position and department
        documents = template.document_ids.filtered(
            lambda d: self._is_document_applicable(d, employee)
        )

        for document in documents:
            self.env['onboarding.signing'].create({
                'process_id': self.id,
                'document_id': document.id,
                'employee_id': employee.id,
                'state': 'pending',
            })

    def _is_document_applicable(self, document, employee):
        """Check if document is applicable to employee"""
        # Check job position
        if document.job_position_ids:
            if employee.job_id not in document.job_position_ids:
                return False
        elif document.template_id.job_position_ids:
            if employee.job_id not in document.template_id.job_position_ids:
                return False

        # Check department
        if document.department_ids:
            if employee.department_id not in document.department_ids:
                return False
        elif document.template_id.department_ids:
            if employee.department_id not in document.template_id.department_ids:
                return False

        return True

    def action_start(self):
        """Start the onboarding process"""
        for process in self:
            if not process.start_date:
                process.start_date = fields.Date.today()

            process.state = 'in_progress'
            process._update_available_documents()

            # Send notification to employee
            process._send_start_notification()

    def action_complete(self):
        """Complete the onboarding process"""
        for process in self:
            required_signings = process.signing_ids.filtered(lambda s: s.document_id.required)
            unsigned = required_signings.filtered(lambda s: s.state != 'signed')

            if unsigned:
                raise UserError(_('Cannot complete. The following required documents are not signed: %s') %
                                ', '.join(unsigned.mapped('document_id.name')))

            process.state = 'done'
            process.actual_end_date = fields.Date.today()

    def action_cancel(self):
        """Cancel the onboarding process"""
        self.write({'state': 'cancelled'})

    def _update_available_documents(self):
        """Update which documents are available for signing"""
        self.ensure_one()

        for signing in self.signing_ids:
            if signing.state == 'pending':
                # Check if all required documents are signed
                if signing._check_requirements_met():
                    signing.state = 'available'

    def _send_start_notification(self):
        """Send notification to employee when process starts"""
        self.ensure_one()

        template = self.env.ref('employee_onboarding.mail_template_onboarding_start', raise_if_not_found=False)
        if template:
            template.send_mail(self.id, force_send=True)

    def _get_portal_return_action(self):
        """Return action for portal view"""
        return {
            'type': 'ir.actions.act_url',
            'url': f'/my/onboarding/{self.id}',
            'target': 'self',
        }

    @api.model
    def _cron_check_overdue_processes(self):
        """Check for overdue processes and send notifications"""
        today = fields.Date.today()
        overdue = self.search([
            ('state', '=', 'in_progress'),
            ('expected_end_date', '<', today)
        ])

        for process in overdue:
            process.message_post(
                body=_('This onboarding process is overdue. Expected completion: %s') %
                     process.expected_end_date,
                subject=_('Overdue Onboarding Process'),
                message_type='notification',
                subtype_id=self.env.ref('mail.mt_note').id
            )