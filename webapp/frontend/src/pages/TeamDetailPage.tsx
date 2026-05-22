import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';
import LegendStatus from '../components/LegendStatus';
import { API_URL, fetchJson } from '../utils/api';
import { useTelegramId } from '../context/TelegramContext';

interface TeamMember {
  id: number;
  telegram_id: number;
  username: string;
}

interface TeamFile {
  id: number;
  file_name: string;
  file_size: number;
  uploaded_at: string;
  uploaded_by: string;
}

interface TeamTask {
  id: number;
  name: string;
  category: string;
  status: string;
}

interface TeamDetailPageProps {
  teamId: number;
  teamName: string;
  onBack: () => void;
}

const TeamDetailPage: React.FC<TeamDetailPageProps> = ({ teamId, teamName, onBack }) => {
  const telegramId = useTelegramId();
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [files, setFiles] = useState<TeamFile[]>([]);
  const [tasks, setTasks] = useState<TeamTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'members' | 'tasks' | 'files'>('members');
  const [showAddTaskForm, setShowAddTaskForm] = useState(false);
  const [newTaskName, setNewTaskName] = useState('');
  const [newTaskCategory, setNewTaskCategory] = useState('Лабораторная работа');
  const [notification, setNotification] = useState<{ show: boolean; message: string; type: string }>({ show: false, message: '', type: '' });
  const [uploading, setUploading] = useState(false);
  const [legendExpanded, setLegendExpanded] = useState(false);

  const getStatusInfo = (status: string) => {
    switch (status) {
      case 'not_done': return { label: 'Не выполнена', color: '#ef5350', emoji: '🔴' };
      case 'not_submitted': return { label: 'Не сдана', color: '#ff9800', emoji: '🟡' };
      case 'submitted': return { label: 'Сдана', color: '#66bb6a', emoji: '🟢' };
      default: return { label: 'Не выполнена', color: '#ef5350', emoji: '🔴' };
    }
  };

  const showNotification = (message: string, type: 'success' | 'error') => {
    setNotification({ show: true, message, type });
    setTimeout(() => setNotification({ show: false, message: '', type: '' }), 3000);
  };

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [membersData, filesData, tasksData] = await Promise.all([
        fetchJson<{ members?: TeamMember[] }>(`${API_URL}/teams/${teamId}/members`),
        fetchJson<{ files?: TeamFile[] }>(`${API_URL}/teams/${teamId}/files`),
        fetchJson<{ tasks?: TeamTask[] }>(`${API_URL}/teams/${teamId}/tasks`)
      ]);
      setMembers(membersData.members || []);
      setFiles(filesData.files || []);
      setTasks(tasksData.tasks || []);
    } catch (error) {
      showNotification(error instanceof Error ? error.message : 'Ошибка загрузки', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleAddTask = async () => {
    if (!newTaskName.trim()) {
      showNotification('Введите название работы', 'error');
      return;
    }
    const taskData = {
      name: newTaskName,
      category: newTaskCategory,
      telegram_id: telegramId,
      status: 'not_done'
    };
    try {
      await fetchJson(`${API_URL}/teams/${teamId}/tasks`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(taskData),
      });
      setNewTaskName('');
      setShowAddTaskForm(false);
      await loadData();
      showNotification('Работа добавлена', 'success');
    } catch (error) {
      showNotification(error instanceof Error ? error.message : 'Ошибка соединения', 'error');
    }
  };

  const handleStatusChange = async (taskId: number, newStatus: string) => {
    try {
      await fetchJson(`${API_URL}/team-tasks/${taskId}/status?status=${newStatus}`, { method: 'POST' });
      await loadData();
      showNotification(`Статус изменён на ${getStatusInfo(newStatus).label}`, 'success');
    } catch (error) {
      showNotification(error instanceof Error ? error.message : 'Ошибка соединения', 'error');
    }
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('telegram_id', String(telegramId));
    try {
      await fetchJson(`${API_URL}/teams/${teamId}/upload`, { method: 'POST', body: formData });
      await loadData();
      showNotification('Файл загружен', 'success');
    } catch (error) {
      showNotification(error instanceof Error ? error.message : 'Ошибка соединения', 'error');
    } finally {
      setUploading(false);
      event.target.value = '';
    }
  };

  const handleDownloadFile = (fileId: number, fileName: string) => {
    try {
      const win = window.open(`${API_URL}/files/${fileId}/download?telegram_id=${telegramId}`, '_blank');
      if (!win) {
        showNotification('Браузер заблокировал открытие файла', 'error');
      }
    } catch (error) {
      console.error(`Download failed for ${fileName}:`, error);
      showNotification('Ошибка скачивания файла', 'error');
    }
  };

  const handleDeleteFile = async (fileId: number, fileName: string) => {
    if (window.confirm(`Удалить файл "${fileName}"?`)) {
      try {
        await fetchJson(`${API_URL}/files/${fileId}?telegram_id=${telegramId}`, { method: 'DELETE' });
        await loadData();
        showNotification('Файл удалён', 'success');
      } catch (error) {
        showNotification(error instanceof Error ? error.message : 'Ошибка соединения', 'error');
      }
    }
  };

  const handleLeaveTeam = async () => {
    if (window.confirm(`Покинуть бригаду "${teamName}"?`)) {
      try {
        await fetchJson(`${API_URL}/teams/${teamId}/leave`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ telegram_id: telegramId })
        });
        showNotification('Вы покинули бригаду', 'success');
        setTimeout(() => onBack(), 1000);
      } catch (error) {
        showNotification(error instanceof Error ? error.message : 'Ошибка соединения', 'error');
      }
    }
  };

  const formatFileSize = (bytes: number) => {
    if (!bytes) return '0 B';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const formatDate = (dateString: string) => {
    if (!dateString) return '';
    try {
      const date = new Date(dateString);
      return date.toLocaleString('ru-RU');
    } catch {
      return '';
    }
  };

  const getStatusButtons = (task: TeamTask) => {
    return (
      <div className="task-status-buttons">
        <button className={`status-btn not-done-btn ${task.status === 'not_done' ? 'active' : ''}`} onClick={() => handleStatusChange(task.id, 'not_done')}>🔴</button>
        <button className={`status-btn not-submitted-btn ${task.status === 'not_submitted' ? 'active' : ''}`} onClick={() => handleStatusChange(task.id, 'not_submitted')}>🟡</button>
        <button className={`status-btn submitted-btn ${task.status === 'submitted' ? 'active' : ''}`} onClick={() => handleStatusChange(task.id, 'submitted')}>🟢</button>
      </div>
    );
  };

  const handleLegendToggle = (expanded: boolean) => {
    setLegendExpanded(expanded);
  };

  if (loading) return <div className="loading">Загрузка...</div>;

  return (
    <>
      <main>
        <div className={`card team-page-card ${legendExpanded ? 'legend-expanded' : ''}`}>
          <div style={{ position: 'relative', textAlign: 'center', marginBottom: '20px' }}>
            <h2 style={{ margin: 0, display: 'inline-block' }}>{teamName}</h2>
            <div style={{ position: 'absolute', right: 0, top: 0 }}>
              <LegendStatus position="top-right" onToggle={handleLegendToggle} />
            </div>
          </div>
          
          {notification.show && <div className={`notification ${notification.type}`}>{notification.type === 'success' ? '✓' : '✗'} {notification.message}</div>}
          
          <div className="team-tabs">
            <button className={`tab-btn ${activeTab === 'members' ? 'active' : ''}`} onClick={() => setActiveTab('members')}>Участники ({members.length})</button>
            <button className={`tab-btn ${activeTab === 'tasks' ? 'active' : ''}`} onClick={() => setActiveTab('tasks')}>Работы ({tasks.length})</button>
            <button className={`tab-btn ${activeTab === 'files' ? 'active' : ''}`} onClick={() => setActiveTab('files')}>Файлы ({files.length})</button>
          </div>
          
          {activeTab === 'members' && (
            <div className="members-list">
              {members.map(m => <div key={m.id} className="member-item">@{m.username || m.telegram_id}</div>)}
            </div>
          )}
          
          {activeTab === 'tasks' && (
            <div className="team-tasks-list">
              {!showAddTaskForm && <button className="add-task-btn" onClick={() => setShowAddTaskForm(true)}>Добавить работу</button>}
              {showAddTaskForm && (
                <div className="add-task-form">
                  <input type="text" placeholder="Название" value={newTaskName} onChange={e => setNewTaskName(e.target.value)} autoFocus />
                  <select value={newTaskCategory} onChange={e => setNewTaskCategory(e.target.value)}>
                    <option>Лабораторная работа</option>
                    <option>Упражнение</option>
                  </select>
                  <div className="form-buttons">
                    <button className="save-btn" onClick={handleAddTask}>Сохранить</button>
                    <button className="cancel-btn" onClick={() => setShowAddTaskForm(false)}>Отмена</button>
                  </div>
                </div>
              )}
              {tasks.map(task => {
                const info = getStatusInfo(task.status);
                return (
                  <div key={task.id} className="task-card">
                    <div className="task-header"><h3>{task.name}</h3><span className="task-status-badge" style={{ backgroundColor: `${info.color}20`, color: info.color }}>{info.emoji} {info.label}</span></div>
                    <div className="task-category-badge">{task.category}</div>
                    {getStatusButtons(task)}
                  </div>
                );
              })}
            </div>
          )}
          
          {activeTab === 'files' && (
            <div className="team-files-list">
              <div className="upload-section"><label className={`upload-btn ${uploading ? 'uploading' : ''}`}>{uploading ? 'Загрузка...' : 'Загрузить файл'}<input type="file" onChange={handleFileUpload} disabled={uploading} style={{ display: 'none' }} /></label></div>
              {files.map(file => (
                <div key={file.id} className="team-file-item">
                  <div className="file-info"><span className="file-name">{file.file_name}</span><span className="file-size">({formatFileSize(file.file_size)})</span><span className="file-uploader">от {file.uploaded_by}</span><span className="file-date">{formatDate(file.uploaded_at)}</span></div>
                  <div className="file-actions"><button className="download-file-btn" onClick={() => handleDownloadFile(file.id, file.file_name)}>Скачать</button><button className="delete-file-btn" onClick={() => handleDeleteFile(file.id, file.file_name)}>Удалить</button></div>
                </div>
              ))}
            </div>
          )}
          
          <div className="team-danger-zone"><button className="leave-btn" onClick={handleLeaveTeam}>Покинуть бригаду</button></div>
        </div>
      </main>
      <BottomNav onBack={onBack} />
    </>
  );
};

export default TeamDetailPage;
