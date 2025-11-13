from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from odoo.exceptions import AccessError, MissingError
from odoo.tools import groupby
import json


class OnboardingPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)

        if 'onboarding_count' in counters:
            employee = request.env['hr.employee'].search([
                ('user_id', '=', request.env.user.id)
            ], limit=1)

            if employee:
                values['onboarding_count'] = request.env['onboarding.process'].search_count([
                    ('employee_id', '=', employee.id),
                    ('state', 'in', ['in_progress', 'blocked'])
                ])

        return values

    def _onboarding_get_page_view_values(self, process, access_token, **kwargs):
        """Get values for process page"""
        values = {
            'page_name': 'onboarding',
            'process': process,
        }
        return self._get_page_view_values(
            process, access_token, values,
            'my_onboarding_history', False, **kwargs
        )

    @http.route(['/my/onboarding', '/my/onboarding/page/<int:page>'],
                type='http', auth="user", website=True)
    def portal_my_onboarding(self, page=1, date_begin=None, date_end=None,
                             sortby=None, filterby=None, **kw):
        """List all onboarding processes for current user"""

        employee = request.env['hr.employee'].search([
            ('user_id', '=', request.env.user.id)
        ], limit=1)

        if not employee:
            return request.render('employee_onboarding.no_employee_found')

        values = self._prepare_portal_layout_values()
        OnboardingProcess = request.env['onboarding.process']

        domain = [('employee_id', '=', employee.id)]

        # Filtering
        searchbar_filters = {
            'all': {'label': _('All'), 'domain': []},
            'in_progress': {'label': _('In Progress'), 'domain': [('state', '=', 'in_progress')]},
            'done': {'label': _('Completed'), 'domain': [('state', '=', 'done')]},
        }

        if not filterby:
            filterby = 'all'
        domain += searchbar_filters[filterby]['domain']

        # Sorting
        searchbar_sortings = {
            'date': {'label': _('Newest'), 'order': 'create_date desc'},
            'progress': {'label': _('Progress'), 'order': 'progress desc'},
            'name': {'label': _('Name'), 'order': 'name'},
        }

        if not sortby:
            sortby = 'date'
        order = searchbar_sortings[sortby]['order']

        # Count
        process_count = OnboardingProcess.search_count(domain)

        # Pager
        pager = portal_pager(
            url="/my/onboarding",
            url_args={'date_begin': date_begin, 'date_end': date_end,
                      'sortby': sortby, 'filterby': filterby},
            total=process_count,
            page=page,
            step=self._items_per_page
        )

        # Content
        processes = OnboardingProcess.search(
            domain, order=order, limit=self._items_per_page,
            offset=pager['offset']
        )

        values.update({
            'date': date_begin,
            'processes': processes,
            'page_name': 'onboarding',
            'default_url': '/my/onboarding',
            'pager': pager,
            'searchbar_sortings': searchbar_sortings,
            'sortby': sortby,
            'searchbar_filters': searchbar_filters,
            'filterby': filterby,
        })

        return request.render("employee_onboarding.portal_my_onboarding", values)

    @http.route(['/my/onboarding/<int:process_id>'],
                type='http', auth="user", website=True)
    def portal_onboarding_page(self, process_id, access_token=None, **kw):
        """Display onboarding process details"""

        try:
            process_sudo = self._document_check_access(
                'onboarding.process', process_id, access_token
            )
        except (AccessError, MissingError):
            return request.redirect('/my')

        # Check if user is the process employee
        if process_sudo.employee_id.user_id != request.env.user:
            return request.redirect('/my')

        values = self._onboarding_get_page_view_values(
            process_sudo, access_token, **kw
        )

        # Group signings by state
        signings_by_state = {}
        for state, signings in groupby(process_sudo.signing_ids,
                                       key=lambda s: s.state):
            signings_by_state[state] = list(signings)

        values.update({
            'signings_by_state': signings_by_state,
        })

        return request.render("employee_onboarding.portal_onboarding_page", values)

    @http.route(['/my/onboarding/sign/<int:signing_id>'],
                type='http', auth="user", website=True)
    def portal_onboarding_sign(self, signing_id, access_token=None, **kw):
        """Display document signing page"""

        try:
            signing_sudo = self._document_check_access(
                'onboarding.signing', signing_id, access_token
            )
        except (AccessError, MissingError):
            return request.redirect('/my')

        # Check access
        if signing_sudo.employee_id.user_id != request.env.user:
            return request.redirect('/my')

        if signing_sudo.state not in ['available', 'in_progress']:
            return request.redirect(f'/my/onboarding/{signing_sudo.process_id.id}')

        # For Odoo Sign documents, redirect to sign interface
        if signing_sudo.signature_type == 'sign' and signing_sudo.sign_request_item_id:
            return request.redirect(signing_sudo.sign_request_item_id.get_portal_url())

        # For id.gov.ua documents
        values = {
            'signing': signing_sudo,
            'process': signing_sudo.process_id,
            'page_name': 'onboarding_sign',
        }

        if signing_sudo.signature_type == 'idgovua':
            # Prepare document for signing
            signing_data = signing_sudo._prepare_idgovua_signing()
            values.update({
                'transaction_id': signing_data['transaction_id'],
                'document_hash': signing_data['document_hash'],
            })

        return request.render("employee_onboarding.portal_signing_page", values)

    @http.route(['/my/onboarding/sign/<int:signing_id>/submit'],
                type='json', auth="user", website=True)
    def portal_onboarding_sign_submit(self, signing_id, signature_data, **kw):
        """Submit signature for id.gov.ua document"""

        signing = request.env['onboarding.signing'].browse(signing_id)

        # Check access
        if signing.employee_id.user_id != request.env.user:
            return {'error': _('Access denied')}

        if signing.state != 'in_progress':
            return {'error': _('Document is not ready for signing')}

        try:
            # Get IP address
            ip_address = request.httprequest.environ.get('HTTP_X_FORWARDED_FOR',
                                                         request.httprequest.remote_addr)
            signing.ip_address = ip_address

            # Process signature
            signing.action_sign_with_idgovua(signature_data)

            return {
                'success': True,
                'message': _('Document signed successfully'),
                'redirect': f'/my/onboarding/{signing.process_id.id}'
            }
        except Exception as e:
            return {
                'error': str(e)
            }

    @http.route(['/my/onboarding/sign/<int:signing_id>/reject'],
                type='json', auth="user", website=True)
    def portal_onboarding_sign_reject(self, signing_id, reason, **kw):
        """Reject document signing"""

        signing = request.env['onboarding.signing'].browse(signing_id)

        # Check access
        if signing.employee_id.user_id != request.env.user:
            return {'error': _('Access denied')}

        try:
            signing.action_reject(reason)
            return {
                'success': True,
                'message': _('Document rejected'),
                'redirect': f'/my/onboarding/{signing.process_id.id}'
            }
        except Exception as e:
            return {'error': str(e)}

    @http.route(['/my/onboarding/document/<int:signing_id>/download'],
                type='http', auth="user", website=True)
    def portal_download_document(self, signing_id, access_token=None, **kw):
        """Download document for signing or signed document"""

        try:
            signing_sudo = self._document_check_access(
                'onboarding.signing', signing_id, access_token
            )
        except (AccessError, MissingError):
            return request.redirect('/my')

        # Check access
        if signing_sudo.employee_id.user_id != request.env.user:
            return request.redirect('/my')

        # Return signed document if available, otherwise original
        if signing_sudo.signed_document_id:
            attachment = signing_sudo.signed_document_id
        else:
            attachment = signing_sudo.document_id.attachment_id

        if not attachment:
            return request.not_found()

        return request.make_response(
            attachment.raw,
            headers=[
                ('Content-Type', attachment.mimetype or 'application/pdf'),
                ('Content-Disposition', f'attachment; filename="{attachment.name}"')
            ]
        )