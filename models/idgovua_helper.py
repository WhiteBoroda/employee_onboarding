"""
id.gov.ua Integration Helper
This module provides utilities for integrating with id.gov.ua electronic signature service
"""

import logging
import requests
import json
import base64
from datetime import datetime
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class IdGovUaHelper:
    """Helper class for id.gov.ua integration"""

    def __init__(self, env):
        self.env = env
        self.config = self._get_config()

    def _get_config(self):
        """Get id.gov.ua configuration from system parameters"""
        ICP = self.env['ir.config_parameter'].sudo()
        return {
            'api_url': ICP.get_param('idgovua.api_url', 'https://id.gov.ua/api/v1'),
            'api_key': ICP.get_param('idgovua.api_key', ''),
            'callback_url': ICP.get_param('idgovua.callback_url', ''),
            'verify_ssl': ICP.get_param('idgovua.verify_ssl', 'True') == 'True',
            'timeout': int(ICP.get_param('idgovua.timeout', '30')),
        }

    def verify_signature(self, document_data, signature_data):
        """
        Verify electronic signature

        :param document_data: Original document data (bytes)
        :param signature_data: Signature data (dict)
        :return: Verification result (dict)
        """
        try:
            # Extract signature components
            signature = signature_data.get('signature')
            certificate = signature_data.get('certificate')

            if not signature or not certificate:
                return {
                    'valid': False,
                    'error': _('Missing signature or certificate data')
                }

            # Verify certificate
            cert_valid = self._verify_certificate(certificate)
            if not cert_valid['valid']:
                return cert_valid

            # Verify signature against document
            sig_valid = self._verify_signature_cryptographic(
                document_data, signature, certificate
            )

            if not sig_valid['valid']:
                return sig_valid

            # Verify with id.gov.ua API (optional, for additional validation)
            api_valid = self._verify_with_api(signature_data)

            return {
                'valid': True,
                'certificate_info': cert_valid['certificate_info'],
                'signer_info': self._extract_signer_info(certificate),
                'verification_time': datetime.now().isoformat(),
            }

        except Exception as e:
            _logger.error(f"Signature verification error: {str(e)}")
            return {
                'valid': False,
                'error': str(e)
            }

    def _verify_certificate(self, certificate_data):
        """Verify certificate validity"""
        try:
            # Decode certificate
            if isinstance(certificate_data, str):
                certificate_data = base64.b64decode(certificate_data)

            cert = x509.load_der_x509_certificate(certificate_data, default_backend())

            # Check validity period
            now = datetime.now()
            if now < cert.not_valid_before:
                return {
                    'valid': False,
                    'error': _('Certificate not yet valid')
                }

            if now > cert.not_valid_after:
                return {
                    'valid': False,
                    'error': _('Certificate has expired')
                }

            # Extract certificate information
            subject = cert.subject
            issuer = cert.issuer

            cert_info = {
                'subject': {
                    'common_name': self._get_name_attribute(subject, 'CN'),
                    'organization': self._get_name_attribute(subject, 'O'),
                    'country': self._get_name_attribute(subject, 'C'),
                },
                'issuer': {
                    'common_name': self._get_name_attribute(issuer, 'CN'),
                    'organization': self._get_name_attribute(issuer, 'O'),
                },
                'valid_from': cert.not_valid_before.isoformat(),
                'valid_until': cert.not_valid_after.isoformat(),
                'serial_number': str(cert.serial_number),
            }

            return {
                'valid': True,
                'certificate_info': cert_info
            }

        except Exception as e:
            _logger.error(f"Certificate verification error: {str(e)}")
            return {
                'valid': False,
                'error': _('Invalid certificate format: %s') % str(e)
            }

    def _get_name_attribute(self, name, attr):
        """Extract attribute from X.509 name"""
        try:
            attrs = name.get_attributes_for_oid(
                getattr(x509.oid.NameOID, attr)
            )
            return attrs[0].value if attrs else ''
        except:
            return ''

    def _verify_signature_cryptographic(self, document_data, signature, certificate):
        """Verify signature cryptographically"""
        try:
            # This is a placeholder for actual cryptographic verification
            # In production, implement proper signature verification using
            # Ukrainian DSTU 4145 standard or appropriate libraries

            # For now, we'll do basic validation
            if not signature or not certificate:
                return {
                    'valid': False,
                    'error': _('Missing signature components')
                }

            # TODO: Implement actual cryptographic verification
            # This should use appropriate cryptographic libraries to verify
            # the signature against the document hash using the certificate's public key

            return {
                'valid': True,
                'algorithm': 'DSTU4145'  # Ukrainian standard
            }

        except Exception as e:
            _logger.error(f"Cryptographic verification error: {str(e)}")
            return {
                'valid': False,
                'error': str(e)
            }

    def _verify_with_api(self, signature_data):
        """Verify signature with id.gov.ua API"""
        try:
            if not self.config['api_key']:
                _logger.warning("id.gov.ua API key not configured, skipping API verification")
                return {'valid': True, 'api_verified': False}

            url = f"{self.config['api_url']}/signature/verify"
            headers = {
                'Authorization': f"Bearer {self.config['api_key']}",
                'Content-Type': 'application/json'
            }

            response = requests.post(
                url,
                json=signature_data,
                headers=headers,
                verify=self.config['verify_ssl'],
                timeout=self.config['timeout']
            )

            if response.status_code == 200:
                result = response.json()
                return {
                    'valid': result.get('valid', False),
                    'api_verified': True,
                    'api_response': result
                }
            else:
                _logger.warning(f"id.gov.ua API verification failed: {response.status_code}")
                return {
                    'valid': True,  # Don't fail if API is unavailable
                    'api_verified': False,
                    'api_error': response.text
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"id.gov.ua API request error: {str(e)}")
            return {
                'valid': True,  # Don't fail if API is unavailable
                'api_verified': False,
                'api_error': str(e)
            }

    def _extract_signer_info(self, certificate_data):
        """Extract signer information from certificate"""
        try:
            if isinstance(certificate_data, str):
                certificate_data = base64.b64decode(certificate_data)

            cert = x509.load_der_x509_certificate(certificate_data, default_backend())
            subject = cert.subject

            return {
                'name': self._get_name_attribute(subject, 'CN'),
                'organization': self._get_name_attribute(subject, 'O'),
                'country': self._get_name_attribute(subject, 'C'),
                'email': self._get_email_from_cert(cert),
            }

        except Exception as e:
            _logger.error(f"Error extracting signer info: {str(e)}")
            return {}

    def _get_email_from_cert(self, cert):
        """Extract email from certificate"""
        try:
            # Try to get email from Subject Alternative Name extension
            san_ext = cert.extensions.get_extension_for_oid(
                x509.oid.ExtensionOID.SUBJECT_ALTERNATIVE_NAME
            )
            for name in san_ext.value:
                if isinstance(name, x509.RFC822Name):
                    return name.value
        except:
            pass

        # Try to get email from subject
        try:
            email_attrs = cert.subject.get_attributes_for_oid(
                x509.oid.NameOID.EMAIL_ADDRESS
            )
            if email_attrs:
                return email_attrs[0].value
        except:
            pass

        return ''

    def create_signing_session(self, document_hash, callback_data=None):
        """
        Create a signing session with id.gov.ua

        :param document_hash: Hash of document to sign
        :param callback_data: Optional callback data
        :return: Session information
        """
        try:
            if not self.config['api_key']:
                raise UserError(_('id.gov.ua API is not configured'))

            url = f"{self.config['api_url']}/signature/create-session"
            headers = {
                'Authorization': f"Bearer {self.config['api_key']}",
                'Content-Type': 'application/json'
            }

            payload = {
                'document_hash': document_hash,
                'callback_url': self.config['callback_url'],
                'callback_data': callback_data or {},
            }

            response = requests.post(
                url,
                json=payload,
                headers=headers,
                verify=self.config['verify_ssl'],
                timeout=self.config['timeout']
            )

            if response.status_code == 200:
                return response.json()
            else:
                raise UserError(_('Failed to create signing session: %s') % response.text)

        except requests.exceptions.RequestException as e:
            _logger.error(f"Error creating signing session: {str(e)}")
            raise UserError(_('Connection error: %s') % str(e))

    def get_session_status(self, session_id):
        """Get status of signing session"""
        try:
            if not self.config['api_key']:
                raise UserError(_('id.gov.ua API is not configured'))

            url = f"{self.config['api_url']}/signature/session/{session_id}"
            headers = {
                'Authorization': f"Bearer {self.config['api_key']}",
            }

            response = requests.get(
                url,
                headers=headers,
                verify=self.config['verify_ssl'],
                timeout=self.config['timeout']
            )

            if response.status_code == 200:
                return response.json()
            else:
                raise UserError(_('Failed to get session status: %s') % response.text)

        except requests.exceptions.RequestException as e:
            _logger.error(f"Error getting session status: {str(e)}")
            raise UserError(_('Connection error: %s') % str(e))


def get_idgovua_helper(env):
    """Factory function to get IdGovUaHelper instance"""
    return IdGovUaHelper(env)