/** @odoo-module **/

import publicWidget from '@web/legacy/js/public/public_widget';
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";

publicWidget.registry.OnboardingSigning = publicWidget.Widget.extend({
    selector: '#signing-container',
    events: {
        'click #btn-sign-idgovua': '_onSignIdGovUa',
    },

    /**
     * Initialize id.gov.ua signing
     */
    async _onSignIdGovUa(ev) {
        ev.preventDefault();
        const $btn = $(ev.currentTarget);
        const transactionId = $('#transaction_id').val();
        const documentHash = $('#document_hash').val();
        const signingId = parseInt($('#signing_id').val());

        if (!transactionId || !documentHash || !signingId) {
            this._showError(_t('Missing required signing parameters'));
            return;
        }

        $btn.prop('disabled', true);
        $btn.html('<i class="fa fa-spinner fa-spin"></i> ' + _t('Connecting to id.gov.ua...'));

        try {
            // Call id.gov.ua API
            const signatureData = await this._callIdGovUaAPI(transactionId, documentHash);

            if (!signatureData) {
                throw new Error(_t('Signing was cancelled or failed'));
            }

            // Submit signature to Odoo
            const result = await rpc('/my/onboarding/sign/' + signingId + '/submit', {
                signature_data: signatureData,
            });

            if (result.error) {
                this._showError(result.error);
                $btn.prop('disabled', false);
                $btn.html('<i class="fa fa-certificate"></i> ' + _t('Sign with id.gov.ua'));
            } else {
                this._showSuccess(result.message || _t('Document signed successfully!'));
                setTimeout(() => {
                    window.location.href = result.redirect;
                }, 1500);
            }
        } catch (error) {
            this._showError(error.message || _t('An error occurred during signing'));
            $btn.prop('disabled', false);
            $btn.html('<i class="fa fa-certificate"></i> ' + _t('Sign with id.gov.ua'));
        }
    },

    /**
     * Call id.gov.ua API for signing
     * This is a placeholder - actual implementation depends on id.gov.ua SDK
     */
    async _callIdGovUaAPI(transactionId, documentHash) {
        return new Promise((resolve, reject) => {
            // Check if id.gov.ua SDK is loaded
            if (typeof EUSignCP === 'undefined') {
                this._loadIdGovUaSDK().then(() => {
                    this._performSigning(transactionId, documentHash, resolve, reject);
                }).catch(reject);
            } else {
                this._performSigning(transactionId, documentHash, resolve, reject);
            }
        });
    },

    /**
     * Load id.gov.ua SDK
     */
    async _loadIdGovUaSDK() {
        return new Promise((resolve, reject) => {
            // Load id.gov.ua JavaScript SDK
            const script = document.createElement('script');
            script.src = 'https://id.gov.ua/sign-widget/v20200922/sign-widget.js';
            script.onload = resolve;
            script.onerror = () => reject(new Error(_t('Failed to load id.gov.ua SDK')));
            document.head.appendChild(script);
        });
    },

    /**
     * Perform actual signing with id.gov.ua
     */
    _performSigning(transactionId, documentHash, resolve, reject) {
        try {
            // Initialize id.gov.ua widget
            // Note: This is a simplified example. Actual implementation depends on id.gov.ua documentation

            const signParams = {
                transactionId: transactionId,
                dataToSign: documentHash,
                signAlgo: 'DSTU4145WithGOST34311', // Ukrainian standard
            };

            // Open id.gov.ua signing dialog
            if (typeof EUSignCP !== 'undefined' && EUSignCP.SignHash) {
                EUSignCP.SignHash(
                    signParams.dataToSign,
                    (signature) => {
                        // Success callback
                        const signatureData = {
                            transaction_id: transactionId,
                            signature: signature,
                            certificate: signature.GetCertificate ? signature.GetCertificate() : null,
                            timestamp: new Date().toISOString(),
                            sign_algo: signParams.signAlgo,
                        };
                        resolve(signatureData);
                    },
                    (error) => {
                        // Error callback
                        reject(new Error(error.message || _t('Signing failed')));
                    }
                );
            } else {
                // Fallback: Show modal for manual signing
                this._showManualSigningModal(transactionId, documentHash, resolve, reject);
            }
        } catch (error) {
            reject(error);
        }
    },

    /**
     * Show manual signing modal (fallback)
     */
    _showManualSigningModal(transactionId, documentHash, resolve, reject) {
        const modal = `
            <div class="modal fade" id="manualSignModal" tabindex="-1">
                <div class="modal-dialog">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title">${_t('Manual Signing')}</h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                        </div>
                        <div class="modal-body">
                            <p>${_t('Please sign the document using your id.gov.ua credentials.')}</p>
                            <div class="mb-3">
                                <label class="form-label">${_t('Transaction ID')}</label>
                                <input type="text" class="form-control" value="${transactionId}" readonly>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">${_t('Document Hash (SHA-256)')}</label>
                                <textarea class="form-control" rows="3" readonly>${documentHash}</textarea>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">${_t('Paste Signature')}</label>
                                <textarea class="form-control" rows="5" id="manual-signature" 
                                         placeholder="${_t('Paste your signature here...')}"></textarea>
                            </div>
                        </div>
                        <div class="modal-footer">
                            <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">
                                ${_t('Cancel')}
                            </button>
                            <button type="button" class="btn btn-primary" id="submit-manual-signature">
                                ${_t('Submit Signature')}
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        `;

        $('body').append(modal);
        const $modal = $('#manualSignModal');
        const modalInstance = new bootstrap.Modal($modal[0]);
        modalInstance.show();

        // Handle manual signature submission
        $('#submit-manual-signature').on('click', () => {
            const signature = $('#manual-signature').val().trim();
            if (!signature) {
                alert(_t('Please enter a signature'));
                return;
            }

            const signatureData = {
                transaction_id: transactionId,
                signature: signature,
                timestamp: new Date().toISOString(),
                manual: true,
            };

            modalInstance.hide();
            resolve(signatureData);
        });

        // Handle modal close
        $modal.on('hidden.bs.modal', () => {
            $modal.remove();
        });

        // Handle cancel
        $modal.find('[data-bs-dismiss="modal"]').on('click', () => {
            reject(new Error(_t('Signing cancelled')));
        });
    },

    /**
     * Show error message
     */
    _showError(message) {
        const alert = `
            <div class="alert alert-danger alert-dismissible fade show" role="alert">
                <i class="fa fa-exclamation-circle"></i> ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
        `;
        $('#signing-container').prepend(alert);
    },

    /**
     * Show success message
     */
    _showSuccess(message) {
        const alert = `
            <div class="alert alert-success alert-dismissible fade show" role="alert">
                <i class="fa fa-check-circle"></i> ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
        `;
        $('#signing-container').prepend(alert);
    },
});

// Document rejection functionality
publicWidget.registry.DocumentRejection = publicWidget.Widget.extend({
    selector: '.o_portal_onboarding',
    events: {
        'click .btn-reject-document': '_onRejectDocument',
    },

    async _onRejectDocument(ev) {
        ev.preventDefault();
        const signingId = parseInt($(ev.currentTarget).data('signing-id'));

        const reason = prompt(_t('Please provide a reason for rejection:'));
        if (!reason) {
            return;
        }

        try {
            const result = await rpc('/my/onboarding/sign/' + signingId + '/reject', {
                reason: reason,
            });

            if (result.error) {
                alert(result.error);
            } else {
                window.location.href = result.redirect;
            }
        } catch (error) {
            alert(_t('An error occurred: ') + error.message);
        }
    },
});

export default {
    OnboardingSigning: publicWidget.registry.OnboardingSigning,
    DocumentRejection: publicWidget.registry.DocumentRejection,
};