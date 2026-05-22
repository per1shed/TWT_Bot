export function initTelegramWebApp(): void {
  const webApp = window.Telegram?.WebApp;
  if (!webApp) {
    return;
  }
  webApp.ready();
  webApp.expand();
}

/**
 * ID пользователя из Telegram Web App.
 * На localhost можно задать REACT_APP_DEV_TELEGRAM_ID для отладки.
 */
export function getTelegramId(): number | null {
  const fromTelegram = window.Telegram?.WebApp?.initDataUnsafe?.user?.id;
  if (fromTelegram) {
    return fromTelegram;
  }

  const devId = process.env.REACT_APP_DEV_TELEGRAM_ID;
  if (
    devId &&
    typeof window !== 'undefined' &&
    (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
  ) {
    const parsed = Number(devId);
    return Number.isFinite(parsed) ? parsed : null;
  }

  return null;
}
