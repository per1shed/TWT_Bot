import React, { useEffect, useState } from 'react';

function App() {
  const [apiStatus, setApiStatus] = useState<string>('Проверка...');
  const [telegramId, setTelegramId] = useState<number | null>(null);

  useEffect(() => {
    // Проверка API
    fetch('http://localhost:8001/api/health')
      .then(res => res.json())
      .then(data => setApiStatus(`✅ API работает: ${data.status}`))
      .catch(err => setApiStatus(`❌ Ошибка API: ${err.message}`));

    // Получение данных из Telegram WebApp
    const tg = (window as any).Telegram?.WebApp;
    if (tg) {
      tg.ready();
      const user = tg.initDataUnsafe?.user;
      if (user) {
        setTelegramId(user.id);
      }
    }
  }, []);

  return (
    <div style={{ padding: '20px', fontFamily: 'sans-serif' }}>
      <h1>🌙 TWT Bot WebApp</h1>
      <p>Статус API: {apiStatus}</p>
      <p>Telegram ID: {telegramId || 'не определён (откройте через Telegram)'}</p>
      
      <div style={{ marginTop: '20px' }}>
        <h3>📚 Предметы</h3>
        <p>Здесь будет список предметов</p>
      </div>
    </div>
  );
}

export default App;
