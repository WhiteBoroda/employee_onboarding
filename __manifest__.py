{
    'name': 'Employee Onboarding Portal',
    'version': '17.0.1.0.1',
    'category': 'Human Resources',
    'summary': 'Sequential document signing with id.gov.ua integration and Sign module',
    'description': """
        Employee Onboarding Portal Module
        ==================================
        * Sequential document signing workflow
        * Integration with id.gov.ua for qualified electronic signatures
        * Integration with Odoo Sign module for regular documents
        * Configurable document sequences
        * Role-based document access
        * Training program assignments
        * Progress tracking and reporting
    """,
    'author': 'HD Digital Solutions',
    'website': 'https://iodoo.info',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'portal',
        'hr',
        'sign',
        'website',
        'mail',
    ],
    'data': [
        'security/onboarding_security.xml',
        'security/ir.model.access.csv',
        'data/onboarding_data.xml',
        'views/onboarding_template_views.xml',
        'views/onboarding_document_views.xml',
        'views/onboarding_process_views.xml',
        'views/onboarding_signing_views.xml',
        'views/portal_templates.xml',
        'views/onboarding_menus.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'employee_onboarding/static/src/js/portal_onboarding.js',
            'employee_onboarding/static/src/css/portal_onboarding.css',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}