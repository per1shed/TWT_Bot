import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';
import { API_URL, fetchJson } from '../utils/api';
import { useTelegramId } from '../context/TelegramContext';

interface SettingsPageProps {
  onBack: () => void;
}

const SettingsPage: React.FC<SettingsPageProps> = ({ onBack }) => {
  const telegramId = useTelegramId();
  const [user, setUser] = useState<any>(null);
  const [stats, setStats] = useState({ subjects: 0, tasks: 0, teams: 0 });
  const [loading, setLoading] = useState(true);
  const [notification, setNotification] = useState<{ show: boolean; message: string; type: string }>({ show: false, message: '', type: '' });

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [userData, subjectsData, tasksData, teamsData] = await Promise.all([
        fetchJson(`${API_URL}/users/${telegramId}`),
        fetchJson<{ subjects?: unknown[] }>(`${API_URL}/users/${telegramId}/subjects`),
        fetchJson<{ tasks?: unknown[] }>(`${API_URL}/users/${telegramId}/tasks`),
        fetchJson<{ teams?: unknown[] }>(`${API_URL}/users/${telegramId}/teams`)
      ]);
      
      setUser(userData);
      setStats({
        subjects: subjectsData.subjects?.length || 0,
        tasks: tasksData.tasks?.length || 0,
        teams: teamsData.teams?.length || 0
      });
    } catch (error) {
      console.error('Error loading settings:', error);
      showNotification(error instanceof Error ? error.message : 'Ошибка загрузки данных', 'error');
    } finally {
      setLoading(false);
    }
  };

  const showNotification = (message: string, type: 'success' | 'error') => {
    setNotification({ show: true, message, type });
    setTimeout(() => setNotification({ show: false, message: '', type: '' }), 3000);
  };

  if (loading) return <div className="loading">Загрузка настроек...</div>;

  return (
    <>
      <main>
        <div className="card">
          <h2>Настройки</h2>
          
          {notification.show && (
            <div className={`notification ${notification.type}`}>
              {notification.type === 'success' ? '✓' : '✗'} {notification.message}
            </div>
          )}
          
          <div className="settings-section">
            <h3>Статистика</h3>
            <div className="stats-grid">
              <div className="stat-item">
                <span className="stat-value">{stats.subjects}</span>
                <span className="stat-label">Предметов</span>
              </div>
              <div className="stat-item">
                <span className="stat-value">{stats.tasks}</span>
                <span className="stat-label">Работ</span>
              </div>
              <div className="stat-item">
                <span className="stat-value">{stats.teams}</span>
                <span className="stat-label">Бригад</span>
              </div>
            </div>
          </div>
          
          <div className="settings-section">
            <h3>Профиль</h3>
            <div className="settings-item">
              <span className="settings-label">Имя</span>
              <span className="settings-value">@{user?.username || 'Не указан'}</span>
            </div>
            <div className="settings-item">
              <span className="settings-label">ID</span>
              <span className="settings-value">{user?.telegram_id}</span>
            </div>
          </div>
          
          <div className="settings-section">
            <h3>О приложении</h3>
            <div className="settings-item">
              <span className="settings-label">Версия</span>
              <span className="settings-value">2.3.7</span>
            </div>
            <div className="settings-item">
              <span className="settings-label">Бот</span>
              <span className="settings-value">TWT Bot</span>
            </div>
            <div className="settings-item">
              <span className="settings-label">Разработчик</span>
              <span className="settings-value">@codernonetype</span>
            </div>
          </div>
        </div>
      </main>
      
      <BottomNav onBack={onBack} />
    </>
  );
};

export default SettingsPage;
