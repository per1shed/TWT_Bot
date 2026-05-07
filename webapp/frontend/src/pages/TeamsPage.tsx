import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';
import { API_URL, fetchJson } from '../utils/api';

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
      const data = await fetchJson<{ error?: string; teams?: Team[] }>(`${API_URL}/users/${TELEGRAM_ID}/teams`);
      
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
      const data = await fetchJson<{ code?: string }>(`${API_URL}/teams?name=${encodeURIComponent(newTeamName)}&telegram_id=${TELEGRAM_ID}`, {
        method: 'POST',
      });

      setInviteCode(data.code || null);
      setNewTeamName('');
      setShowCreateForm(false);
      loadTeams();
    } catch (err) {
      console.error('Error creating team:', err);
      setError(err instanceof Error ? err.message : 'Ошибка соединения с сервером');
    }
  };

  const handleJoinTeam = async () => {
    if (!joinCode.trim()) {
      setError('Введите код приглашения');
      return;
    }
    
    setError(null);
    
    try {
      const data = await fetchJson<{ team_name?: string }>(`${API_URL}/teams/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: joinCode.toUpperCase(),
          telegram_id: TELEGRAM_ID
        }),
      });

      setJoinCode('');
      setShowJoinForm(false);
      loadTeams();
      setError(`Успешно вступление в бригаду "${data.team_name || ''}"`);
      setTimeout(() => setError(null), 3000);
    } catch (err) {
      console.error('Error joining team:', err);
      setError(err instanceof Error ? err.message : 'Ошибка соединения с сервером');
    }
  };

  const copyToClipboard = async () => {
    if (inviteCode) {
      try {
        if (!navigator.clipboard) {
          throw new Error('Clipboard API недоступен в этом браузере');
        }
        await navigator.clipboard.writeText(inviteCode);
        setCopySuccess(true);
        setTimeout(() => setCopySuccess(false), 2000);
      } catch (err) {
        console.error('Failed to copy:', err);
        setError(err instanceof Error ? err.message : 'Не удалось скопировать код');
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
