/** @odoo-module **/
import { PaymentForm } from '@payment/interactions/payment_form';
import { patch } from '@web/core/utils/patch';

patch(PaymentForm.prototype, {
    setup() {
        super.setup(...arguments);
        this.wahPayment = this.el.querySelector('[data-wah-payment]');
        if (!this.wahPayment) return;
        this.wahCashInput = this.wahPayment.querySelector('[name="wah_cash_tendered"]');
        this.wahCashInput.value = '';
        const update = () => this._wahCashFeedback();
        const restore = (ev) => { if (ev.persisted) { this.wahCashInput.value = ''; this._wahSyncCash(); } };
        this.wahCashInput.addEventListener('input', update);
        window.addEventListener('pageshow', restore);
        this.registerCleanup(() => {
            this.wahCashInput.removeEventListener('input', update);
            window.removeEventListener('pageshow', restore);
        });
    },
    async willStart() {
        await super.willStart(...arguments);
        this._wahSyncCash();
    },
    async selectPaymentOption(ev) {
        await super.selectPaymentOption(ev);
        if (this.wahPayment) this.wahCashInput.value = '';
        this._wahSyncCash();
    },
    _wahIsCash() {
        if (!this.wahPayment) return false;
        const radio = this.el.querySelector('[name="o_payment_radio"]:checked');
        return Boolean(radio && this.wahPayment.dataset.cashProviders.split(',').includes(radio.dataset.providerId));
    },
    _wahSyncCash() {
        if (!this.wahPayment) return;
        const cash = this._wahIsCash();
        this.wahPayment.querySelector('[data-wah-cash-fields]').hidden = !cash;
        this.wahCashInput.required = cash;
        this.wahCashInput.disabled = !cash;
        if (!cash) this.wahCashInput.value = '';
        this.wahPayment.querySelector('[data-wah-payment-error]').textContent = '';
        this._wahCashFeedback();
    },
    _wahCashFeedback() {
        if (!this.wahPayment) return true;
        const total = Number(this.wahPayment.dataset.total);
        const rounding = Number(this.wahPayment.dataset.rounding);
        const amount = this.wahCashInput.valueAsNumber;
        const rounded = Math.round(amount / rounding) * rounding;
        let message = '';
        if (this._wahIsCash()) {
            if (!Number.isFinite(amount) || amount <= 0) message = 'Ingresá con cuánto vas a pagar en efectivo para este pedido.';
            else if (rounded + rounding / 100 < total) message = 'El importe debe cubrir el total de esta compra.';
        }
        this.wahCashInput.setCustomValidity(message);
        const feedback = this.wahPayment.querySelector('[data-wah-cash-change]');
        feedback.textContent = message || (this._wahIsCash()
            ? `Tu vuelto: ${new Intl.NumberFormat('es-AR', {style:'currency', currency:this.wahPayment.dataset.currency, minimumFractionDigits:Number(this.wahPayment.dataset.digits)}).format(Math.max(0, rounded-total))}`
            : '');
        return !message;
    },
    async submitForm(ev) {
        if (this.wahPayment) {
            if (!this.el.querySelector('[name="o_payment_radio"]:checked')) {
                ev.preventDefault(); ev.stopPropagation();
                this.wahPayment.querySelector('[data-wah-payment-error]').textContent = 'Elegí un medio de pago para esta compra.';
                return;
            }
            if (!this._wahCashFeedback()) {
                ev.preventDefault(); ev.stopPropagation();
                this.wahCashInput.reportValidity();
                return;
            }
        }
        return super.submitForm(ev);
    },
    _prepareTransactionRouteParams() {
        const params = super._prepareTransactionRouteParams(...arguments);
        if (this.wahPayment) Object.assign(params, {
            wah_checkout_order_id: Number(this.wahPayment.dataset.orderId),
            wah_checkout_total: this.wahPayment.dataset.total,
            wah_cash_tendered: this._wahIsCash() ? this.wahCashInput.value : null,
        });
        return params;
    },
});
