import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';
import { API_URL, fetchJson } from '../utils/api';
import { useTelegramId } from '../context/TelegramContext';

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

const CopyGlyph: React.FC<{ className?: string }> = ({ className }) => (
  <svg
    className={className}
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden
  >
    <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
    <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
  </svg>
);

const CheckGlyph: React.FC<{ className?: string }> = ({ className }) => (
  <svg
    className={className}
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2.5"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden
  >
    <polyline points="20 6 9 17 4 12" />
  </svg>
);

const TeamsPage: React.FC<TeamsPageProps> = ({ onNavigate, onBack }) => {
  const telegramId = useTelegramId();
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [showJoinForm, setShowJoinForm] = useState(false);
  const [newTeamName, setNewTeamName] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [inviteCode, setInviteCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copySuccess, setCopySuccess] = useState(false);
  const [copiedTeamId, setCopiedTeamId] = useState<number | null>(null);

  useEffect(() => {
    loadTeams();
  }, []);

  const loadTeams = async () => {
    try {
      const data = await fetchJson<{ error?: string; teams?: Team[] }>(`${API_URL}/users/${telegramId}/teams`);
      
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
      const data = await fetchJson<{ code?: string }>(`${API_URL}/teams?name=${encodeURIComponent(newTeamName)}&telegram_id=${telegramId}`, {
        method: 'POST',
      });

      setInviteCode(data.code || null);
      setCopySuccess(false);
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
          telegram_id: telegramId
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

  const copyTeamCode = async (e: React.MouseEvent, teamId: number, code: string) => {
    e.preventDefault();
    e.stopPropagation();
    try {
      if (!navigator.clipboard) {
        throw new Error('Clipboard API недоступен в этом браузере');
      }
      await navigator.clipboard.writeText(code);
      setCopiedTeamId(teamId);
      setTimeout(() => setCopiedTeamId((id) => (id === teamId ? null : id)), 2000);
    } catch (err) {
      console.error('Failed to copy team code:', err);
      setError(err instanceof Error ? err.message : 'Не удалось скопировать код бригады');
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
          <h2>Бригады</h2>
          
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
                <div className="invite-code-with-copy">
                  <div className="invite-code">{inviteCode}</div>
                  <button
                    type="button"
                    className="copy-icon-btn"
                    title={copySuccess ? 'Скопировано' : 'Скопировать код'}
                    aria-label="Скопировать код приглашения"
                    onClick={() => void copyToClipboard()}
                  >
                    {copySuccess ? (
                      <CheckGlyph className="copy-icon-btn__svg copy-icon-btn__svg--ok" />
                    ) : (
                      <CopyGlyph className="copy-icon-btn__svg" />
                    )}
                  </button>
                </div>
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
              {teams.map(team => {
                const openTeam = () => onNavigate('team-detail', team.id, team.name);
                return (
                  <div
                    key={team.id}
                    className="team-card-btn"
                    role="button"
                    tabIndex={0}
                    onClick={openTeam}
                    onKeyDown={(ev) => {
                      if (ev.key === 'Enter' || ev.key === ' ') {
                        ev.preventDefault();
                        openTeam();
                      }
                    }}
                  >
                    <div className="team-card-content">
                      <div className="team-header">
                        <h3>{team.name}</h3>
                        <div className="team-header-chips">
                          <span className="member-count">{team.member_count} участников</span>
                          <span className="member-count">Создана: {formatDate(team.created_at)}</span>
                        </div>
                      </div>
                      <div className="team-footer">
                        <div className="team-code-field team-code-field--minimal">
                          <span className="team-code">Код: {team.code}</span>
                          <button
                            type="button"
                            className="copy-icon-btn"
                            title={copiedTeamId === team.id ? 'Скопировано' : 'Скопировать код'}
                            aria-label="Скопировать код бригады"
                            onClick={(ev) => void copyTeamCode(ev, team.id, team.code)}
                          >
                            {copiedTeamId === team.id ? (
                              <CheckGlyph className="copy-icon-btn__svg copy-icon-btn__svg--ok" />
                            ) : (
                              <CopyGlyph className="copy-icon-btn__svg" />
                            )}
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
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
