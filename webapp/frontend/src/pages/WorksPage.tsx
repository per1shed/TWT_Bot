import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';
import LegendStatus from '../components/LegendStatus';

const API_URL = 'http://localhost:8001/api';
const TELEGRAM_ID = 5007535736;

interface Work {
  id: number;
  name: string;
  category: string;
  status: string;
  subject_name: string;
}

interface SubjectFile {
  id: number;
  file_name: string;
  file_size: number;
  uploaded_at: string;
  uploaded_by: string;
}

interface WorksPageProps {
  subjectId: number;
  subjectName: string;
  onBack: () => void;
}

const WorksPage: React.FC<WorksPageProps> = ({ subjectId, subjectName, onBack }) => {
  const [works, setWorks] = useState<Work[]>([]);
  const [files, setFiles] = useState<SubjectFile[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'tasks' | 'files'>('tasks');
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
    setLoading(true);
    try {
      const [tasksRes, filesRes] = await Promise.all([
        fetch(`${API_URL}/users/${TELEGRAM_ID}/tasks`),
        fetch(`${API_URL}/subjects/${subjectId}/files`)
      ]);
      const tasksData = await tasksRes.json();
      const filteredWorks = (tasksData.tasks || []).filter((work: Work) => work.subject_name === subjectName);
      setWorks(filteredWorks);
      const filesData = await filesRes.json();
      setFiles(filesData.files || []);
    } catch (error) {
      console.error(error);
      showNotification('Ошибка загрузки', 'error');
    } finally {
      setLoading(false);
    }
  };

  const loadFilesOnly = async () => {
    try {
      const response = await fetch(`${API_URL}/subjects/${subjectId}/files`);
      const data = await response.json();
      setFiles(data.files || []);
    } catch (error) {
      console.error(error);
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
      subject_id: subjectId,
      status: 'not_done'
    };
    try {
      const response = await fetch(`${API_URL}/users/${TELEGRAM_ID}/tasks`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(taskData),
      });
      if (response.ok) {
        setNewTaskName('');
        setShowAddTaskForm(false);
        await loadData();
        showNotification('Работа добавлена', 'success');
      } else {
        showNotification('Ошибка при добавлении', 'error');
      }
    } catch (error) {
      showNotification('Ошибка соединения', 'error');
    }
  };

  const handleStatusChange = async (workId: number, newStatus: string) => {
    try {
      const response = await fetch(`${API_URL}/tasks/${workId}/status?status=${newStatus}`, { method: 'POST' });
      if (response.ok) {
        await loadData();
        showNotification(`Статус изменён на ${getStatusInfo(newStatus).label}`, 'success');
      } else {
        const data = await response.json();
        showNotification(data.detail || 'Ошибка', 'error');
      }
    } catch (error) {
      showNotification('Ошибка соединения', 'error');
    }
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('telegram_id', String(TELEGRAM_ID));
    try {
      const response = await fetch(`${API_URL}/subjects/${subjectId}/upload`, { method: 'POST', body: formData });
      if (response.ok) {
        await loadFilesOnly();
        showNotification('Файл загружен', 'success');
      } else {
        showNotification('Ошибка загрузки', 'error');
      }
    } catch (error) {
      showNotification('Ошибка соединения', 'error');
    } finally {
      setUploading(false);
      event.target.value = '';
    }
  };

  const handleDownloadFile = (fileId: number, fileName: string) => {
    window.open(`${API_URL}/files/${fileId}/download?telegram_id=${TELEGRAM_ID}`, '_blank');
  };

  const handleDeleteFile = async (fileId: number, fileName: string) => {
    if (window.confirm(`Удалить файл "${fileName}"?`)) {
      try {
        const response = await fetch(`${API_URL}/files/${fileId}?telegram_id=${TELEGRAM_ID}`, { method: 'DELETE' });
        if (response.ok) {
          await loadFilesOnly();
          showNotification('Файл удалён', 'success');
        } else {
          showNotification('Ошибка удаления', 'error');
        }
      } catch (error) {
        showNotification('Ошибка соединения', 'error');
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

  const getStatusButtons = (work: Work) => {
    return (
      <div className="task-status-buttons" style={{ justifyContent: 'flex-start' }}>
        <button className={`status-btn not-done-btn ${work.status === 'not_done' ? 'active' : ''}`} onClick={() => handleStatusChange(work.id, 'not_done')}>🔴</button>
        <button className={`status-btn not-submitted-btn ${work.status === 'not_submitted' ? 'active' : ''}`} onClick={() => handleStatusChange(work.id, 'not_submitted')}>🟡</button>
        <button className={`status-btn submitted-btn ${work.status === 'submitted' ? 'active' : ''}`} onClick={() => handleStatusChange(work.id, 'submitted')}>🟢</button>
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
        <div className={`card works-page-card ${legendExpanded ? 'legend-expanded' : ''}`}>
          <div style={{ position: 'relative', textAlign: 'center', marginBottom: '20px' }}>
            <h2 style={{ margin: 0, textAlign: 'center' }}>{subjectName}</h2>
            <div style={{ position: 'absolute', right: 0, top: 0 }}>
              <LegendStatus position="top-right" onToggle={handleLegendToggle} />
            </div>
          </div>
          
          {notification.show && <div className={`notification ${notification.type}`}>{notification.type === 'success' ? '✓' : '✗'} {notification.message}</div>}
          
          <div className="subject-tabs">
            <button className={`tab-btn ${activeTab === 'tasks' ? 'active' : ''}`} onClick={() => setActiveTab('tasks')}>Работы ({works.length})</button>
            <button className={`tab-btn ${activeTab === 'files' ? 'active' : ''}`} onClick={() => { setActiveTab('files'); loadFilesOnly(); }}>Файлы ({files.length})</button>
          </div>
          
          {activeTab === 'tasks' && (
            <div className="tasks-section">
              {!showAddTaskForm ? (
                <button className="add-task-btn" onClick={() => setShowAddTaskForm(true)}>Добавить работу</button>
              ) : (
                <div className="add-task-form">
                  <input type="text" placeholder="Название работы" value={newTaskName} onChange={(e) => setNewTaskName(e.target.value)} autoFocus />
                  <select value={newTaskCategory} onChange={(e) => setNewTaskCategory(e.target.value)}>
                    <option value="Лабораторная работа">Лабораторная работа</option>
                    <option value="Упражнение">Упражнение</option>
                  </select>
                  <div className="form-buttons">
                    <button className="save-btn" onClick={handleAddTask}>Сохранить</button>
                    <button className="cancel-btn" onClick={() => setShowAddTaskForm(false)}>Отмена</button>
                  </div>
                </div>
              )}
              {works.length === 0 && !showAddTaskForm ? <p>Нет работ.</p> : (
                <div className="tasks-list">
                  {works.map(work => {
                    const info = getStatusInfo(work.status);
                    return (
                      <div key={work.id} className="task-card">
                        <div className="task-header" style={{ justifyContent: 'center', position: 'relative' }}>
                          <h3 style={{ textAlign: 'center', margin: 0 }}>{work.name}</h3>
                          <span className="task-status-badge" style={{ 
                            position: 'absolute', 
                            right: 0, 
                            top: 0,
                            backgroundColor: `${info.color}20`, 
                            color: info.color 
                          }}>{info.emoji} {info.label}</span>
                        </div>
                        <div className="task-category-badge" style={{ textAlign: 'center', display: 'block' }}>{work.category}</div>
                        {getStatusButtons(work)}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
          
          {activeTab === 'files' && (
            <div className="subject-files-list">
              <div className="upload-section">
                <label className={`upload-btn ${uploading ? 'uploading' : ''}`}>{uploading ? 'Загрузка...' : 'Загрузить файл'}<input type="file" onChange={handleFileUpload} disabled={uploading} style={{ display: 'none' }} /></label>
              </div>
              {files.length === 0 ? <p>Нет файлов</p> : files.map(file => (
                <div key={file.id} className="subject-file-item">
                  <div className="file-info">
                    <span className="file-name">{file.file_name}</span>
                    <span className="file-size">({formatFileSize(file.file_size)})</span>
                    <span className="file-uploader">от {file.uploaded_by}</span>
                    <span className="file-date">{formatDate(file.uploaded_at)}</span>
                  </div>
                  <div className="file-actions">
                    <button className="download-file-btn" onClick={() => handleDownloadFile(file.id, file.file_name)}>Скачать</button>
                    <button className="delete-file-btn" onClick={() => handleDeleteFile(file.id, file.file_name)}>Удалить</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </main>
      <BottomNav onBack={onBack} />
    </>
  );
};

export default WorksPage;
