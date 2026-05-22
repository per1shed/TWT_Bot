import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { getTelegramId, initTelegramWebApp } from '../utils/telegram';

const TelegramIdContext = createContext<number | null>(null);

const GateScreen: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="telegram-gate">{children}</div>
);

export const TelegramProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [telegramId, setTelegramId] = useState<number | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    initTelegramWebApp();
    setTelegramId(getTelegramId());
    setReady(true);
  }, []);

  const value = useMemo(() => telegramId, [telegramId]);

  if (!ready) {
    return (
      <GateScreen>
        <p>Загрузка…</p>
      </GateScreen>
    );
  }

  if (!telegramId) {
    return (
      <GateScreen>
        <h2>TWT</h2>
        <p>Откройте приложение через Telegram-бота (кнопка меню или Web App).</p>
        {process.env.REACT_APP_WEBAPP_DOMAIN ? (
          <p className="telegram-gate-hint">
            Сайт <strong>{process.env.REACT_APP_WEBAPP_DOMAIN}</strong> работает как мини-приложение
            внутри Telegram.
          </p>
        ) : (
          <p className="telegram-gate-hint">Откройте мини-приложение из меню бота в Telegram.</p>
        )}
      </GateScreen>
    );
  }

  return (
    <TelegramIdContext.Provider value={value}>{children}</TelegramIdContext.Provider>
  );
};

export function useTelegramId(): number {
  const id = useContext(TelegramIdContext);
  if (id === null) {
    throw new Error('useTelegramId must be used within TelegramProvider with a valid user');
  }
  return id;
}
