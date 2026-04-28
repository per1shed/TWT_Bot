import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';

const API_URL = 'http://localhost:8001/api';
const TELEGRAM_ID = 5007535736;

interface Team {
  id: number;
  name: string;
  code: string;
  member_count: number;
  created_at: string;
}

interface TeamsPageProps {
  onNavigate: (page: string, teamId?: number, teamName?: string) => void;
  onBack: () => void;
}

const TeamsPage: React.FC<TeamsPageProps> = ({ onNavigate, onBack }) => {
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [showJoinForm, setShowJoinForm] = useState(false);
  const [newTeamName, setNewTeamName] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [inviteCode, setInviteCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copySuccess, setCopySuccess] = useState(false);

  useEffect(() => {
    loadTeams();
  }, []);

  const loadTeams = async () => {
    try {
      const response = await fetch(`${API_URL}/users/${TELEGRAM_ID}/teams`);
      const data = await response.json();
      
      if (data.error) {
        setError(typeof data.error === 'string' ? data.error : 'Ошибка загрузки бригад');
        setTeams([]);
      } else {
        setTeams(data.teams || []);
        setError(null);
      }
    } catch (err) {
      console.error('Error loading teams:', err);
      setError('Ошибка соединения с сервером');
      setTeams([]);
    } finally {
      setLoading(false);
    }
  };

  const handleCreateTeam = async () => {
    if (!newTeamName.trim()) {
      setError('Введите название бригады');
      return;
    }
    
    setError(null);
    
    try {
      const response = await fetch(`${API_URL}/teams?name=${encodeURIComponent(newTeamName)}&telegram_id=${TELEGRAM_ID}`, {
        method: 'POST',
      });
      
      const data = await response.json();
      
      if (response.ok) {
        setInviteCode(data.code);
        setNewTeamName('');
        setShowCreateForm(false);
        loadTeams();
      } else {
        setError(data.detail || 'Ошибка при создании бригады');
      }
    } catch (err) {
      console.error('Error creating team:', err);
      setError('Ошибка соединения с сервером');
    }
  };

  const handleJoinTeam = async () => {
    if (!joinCode.trim()) {
      setError('Введите код приглашения');
      return;
    }
    
    setError(null);
    
    try {
      const response = await fetch(`${API_URL}/teams/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: joinCode.toUpperCase(),
          telegram_id: TELEGRAM_ID
        }),
      });
      
      const data = await response.json();
      
      if (response.ok) {
        setJoinCode('');
        setShowJoinForm(false);
        loadTeams();
        setError(`Успешно вступление в бригаду "${data.team_name}"`);
        setTimeout(() => setError(null), 3000);
      } else {
        setError(data.detail || 'Неверный код приглашения');
      }
    } catch (err) {
      console.error('Error joining team:', err);
      setError('Ошибка соединения с сервером');
    }
  };

  const copyToClipboard = async () => {
    if (inviteCode) {
      try {
        await navigator.clipboard.writeText(inviteCode);
        setCopySuccess(true);
        setTimeout(() => setCopySuccess(false), 2000);
      } catch (err) {
        console.error('Failed to copy:', err);
      }
    }
  };

  const formatDate = (dateString: string) => {
    if (!dateString) return 'недавно';
    try {
      const date = new Date(dateString);
      return date.toLocaleDateString('ru-RU');
    } catch {
      return 'недавно';
    }
  };

  if (loading) return <div className="loading">Загрузка бригад...</div>;

  return (
    <>
      <main>
        <div className="card">
          <h2>Мои бригады</h2>
          
          {error && (
            <div className={`error-message ${error.includes('Успешно') ? 'success-message' : ''}`}>
              {error}
            </div>
          )}
          
          {inviteCode && (
            <div className="invite-code-card">
              <h3>Бригада создана!</h3>
              <p>Код для приглашения участников:</p>
              <div className="invite-code-container">
                <div className="invite-code">{inviteCode}</div>
                <button className="copy-btn" onClick={copyToClipboard}>
                  {copySuccess ? 'Скопировано' : 'Копировать'}
                </button>
              </div>
              <button className="close-invite-btn" onClick={() => setInviteCode(null)}>
                Закрыть
              </button>
            </div>
          )}
          
          {teams.length === 0 && !inviteCode ? (
            <p>У вас пока нет бригад. Создайте или вступите в бригаду!</p>
          ) : (
            <div className="teams-list">
              {teams.map(team => (
                <button
                  key={team.id}
                  className="team-card-btn"
                  onClick={() => onNavigate('team-detail', team.id, team.name)}
                >
                  <div className="team-card-content">
                    <div className="team-header">
                      <h3>{team.name}</h3>
                      <span className="member-count">{team.member_count} участников</span>
                    </div>
                    <div className="team-footer">
                      <span className="team-code">Код: {team.code}</span>
                      <span className="team-date">Создана: {formatDate(team.created_at)}</span>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
          
          <div className="teams-actions">
            {!showCreateForm && !showJoinForm && (
              <>
                <button className="create-team-btn" onClick={() => setShowCreateForm(true)}>
                  Создать бригаду
                </button>
                <button className="join-team-btn" onClick={() => setShowJoinForm(true)}>
                  Вступить по коду
                </button>
              </>
            )}
            
            {showCreateForm && (
              <div className="team-form">
                <input
                  type="text"
                  placeholder="Название бригады"
                  value={newTeamName}
                  onChange={(e) => setNewTeamName(e.target.value)}
                />
                <div className="form-buttons">
                  <button className="save-btn" onClick={handleCreateTeam}>Создать</button>
                  <button className="cancel-btn" onClick={() => setShowCreateForm(false)}>Отмена</button>
                </div>
              </div>
            )}
            
            {showJoinForm && (
              <div className="team-form">
                <input
                  type="text"
                  placeholder="Введите код приглашения"
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                />
                <div className="form-buttons">
                  <button className="save-btn" onClick={handleJoinTeam}>Вступить</button>
                  <button className="cancel-btn" onClick={() => setShowJoinForm(false)}>Отмена</button>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
      <BottomNav onBack={onBack} />
    </>
  );
};

export default TeamsPage;
