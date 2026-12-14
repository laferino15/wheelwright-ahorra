/** @odoo-module **/
function startDispatchUpdates() {
    const panels = [...document.querySelectorAll('[data-wah-merchant-pickup], [data-wah-route-pickup]')];
    const available = document.querySelector('[data-wah-available]');
    let submitting = false;
    document.addEventListener('submit', () => { submitting = true; });
    async function refresh() {
        if (document.visibilityState !== 'hidden' && !submitting) {
            for (const panel of panels) {
                try {
                    const response = await fetch(panel.dataset.url, {credentials:'same-origin', cache:'no-store'});
                    if (!response.ok || !response.headers.get('Content-Type')?.includes('application/json')) continue;
                    const data = await response.json();
                    const name = panel.querySelector('[data-wah-courier-name]');
                    const phone = panel.querySelector('[data-wah-courier-phone]');
                    if (name) name.textContent = data.courier || 'Pendiente de asignación';
                    if (phone) phone.textContent = data.phone ? ` · ${data.phone}` : '';
                    const message = panel.querySelector('[data-wah-ready-message]');
                    if (message) message.textContent = data.can_pickup
                        ? 'Todos los comercios están listos. Retiro habilitado.'
                        : `Retiro bloqueado: ${data.ready} de ${data.total} comercios listos. Esperá la preparación completa y la asignación de un repartidor, sin incidencias pendientes.`;
                    for (const button of panel.querySelectorAll('[data-wah-pickup-button]')) button.disabled = !data.can_pickup;
                    for (const pickup of data.pickups || []) {
                        const stop = panel.querySelector(`[data-pickup-id="${pickup.id}"]`);
                        if (!stop) continue;
                        const badge = stop.querySelector('[data-wah-pickup-state]');
                        if (badge) badge.textContent = pickup.label;
                        if (['collected','delivered','cancelled'].includes(pickup.state)) {
                            for (const button of stop.querySelectorAll('[data-wah-pickup-button]')) button.disabled = true;
                        }
                    }
                } catch { /* Las acciones del servidor vuelven a validar el estado. */ }
            }
            if (available) {
                try {
                    const ids = available.dataset.ids || '';
                    const response = await fetch(`/mi-reparto/disponibles/estado?ids=${encodeURIComponent(ids)}`, {credentials:'same-origin', cache:'no-store'});
                    if (response.ok && response.headers.get('Content-Type')?.includes('application/json')) {
                        const data = await response.json();
                        const before = ids.split(',').filter(Boolean).map(Number).sort((a,b)=>a-b).join(',');
                        if (!submitting && (data.count !== Number(available.dataset.count || 0) || data.ids.join(',') !== before)) location.reload();
                    }
                } catch { /* Se conserva el botón de actualización manual. */ }
            }
        }
        window.setTimeout(refresh, 10000);
    }
    if (panels.length || available) window.setTimeout(refresh, 10000);
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startDispatchUpdates, {once:true});
else startDispatchUpdates();
