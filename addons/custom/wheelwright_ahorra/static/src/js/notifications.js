/** @odoo-module **/
function startNoticeCounter() {
    const badges = [...document.querySelectorAll('[data-wah-notification-count]')];
    if (!badges.length) return;
    async function refresh() {
        if (document.visibilityState !== 'hidden') {
            try {
                const response = await fetch('/mis-avisos/contador', {credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}});
                if (response.ok && response.headers.get('Content-Type')?.includes('application/json')) {
                    const data = await response.json();
                    for (const badge of badges) {
                        badge.textContent = data.unread > 99 ? '99+' : String(data.unread);
                        badge.hidden = !data.unread;
                        badge.closest('a').setAttribute('aria-label', `Mis avisos: ${data.unread} sin leer`);
                    }
                }
            } catch { /* Keep the navigation usable if the connection is temporarily unavailable. */ }
        }
        window.setTimeout(refresh, 30000);
    }
    refresh();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startNoticeCounter, {once:true});
else startNoticeCounter();
