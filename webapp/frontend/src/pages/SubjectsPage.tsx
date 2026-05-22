import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';
import { API_URL, fetchJson } from '../utils/api';
import { useTelegramId } from '../context/TelegramContext';

interface Subject {
  id: number;
  name: string;
  tasks_count?: number;
  task_count?: number;
}

interface UserTask {
  id: number;
  subject_name: string;
}

interface SubjectsPageProps {
  onNavigate: (page: string, id?: number, name?: string) => void;
  onBack: () => void;
}

const SubjectsPage: React.FC<SubjectsPageProps> = ({ onNavigate, onBack }) => {
  const telegramId = useTelegramId();
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [newSubjectName, setNewSubjectName] = useState('');
  const [notification, setNotification] = useState<{ show: boolean; message: string; type: string }>({ show: false, message: '', type: '' });
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const showNotification = (message: string, type: 'success' | 'error') => {
    setNotification({ show: true, message, type });
    setTimeout(() => setNotification({ show: false, message: '', type: '' }), 3000);
  };

  useEffect(() => {
    loadSubjects();
  }, []);

  const loadSubjects = async () => {
    try {
      const [subjectsData, tasksData] = await Promise.all([
        fetchJson<{ subjects?: Subject[] }>(`${API_URL}/users/${telegramId}/subjects`),
        fetchJson<{ tasks?: UserTask[] }>(`${API_URL}/users/${telegramId}/tasks`)
      ]);

      const tasksBySubjectName = (tasksData.tasks || []).reduce((acc: Record<string, number>, task: UserTask) => {
        const key = (task.subject_name || '').trim().toLowerCase();
        acc[key] = (acc[key] || 0) + 1;
        return acc;
      }, {});

      const subjectsWithCounters = (subjectsData.subjects || []).map((subject: Subject) => {
        const apiCount = subject.tasks_count ?? subject.task_count;
        if (typeof apiCount === 'number') {
          return { ...subject, tasks_count: apiCount };
        }

        const fallbackKey = (subject.name || '').trim().toLowerCase();
        return {
          ...subject,
          tasks_count: tasksBySubjectName[fallbackKey] || 0
        };
      });

      console.log('Загружены предметы:', subjectsWithCounters);
      setSubjects(subjectsWithCounters);
    } catch (error) {
      console.error('Error loading subjects:', error);
      showNotification('Ошибка загрузки предметов', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleAddSubject = async () => {
    if (!newSubjectName.trim()) {
      showNotification('Введите название предмета', 'error');
      return;
    }
    
    try {
      await fetchJson(`${API_URL}/users/${telegramId}/subjects?name=${encodeURIComponent(newSubjectName)}`, {
        method: 'POST',
      });

      setNewSubjectName('');
      setShowForm(false);
      await loadSubjects();
      showNotification('Предмет успешно добавлен', 'success');
    } catch (error) {
      console.error('Error adding subject:', error);
      showNotification(error instanceof Error ? error.message : 'Ошибка соединения с сервером', 'error');
    }
  };

  const handleDeleteSubject = async (subjectId: number, subjectName: string) => {
    if (window.confirm(`Удалить предмет "${subjectName}"? Все работы и файлы предмета также будут удалены.`)) {
      setDeletingId(subjectId);
      try {
        await fetchJson(`${API_URL}/subjects/${subjectId}?telegram_id=${telegramId}`, {
          method: 'DELETE',
        });

        await loadSubjects();
        showNotification('Предмет удалён', 'success');
      } catch (error) {
        console.error('Error deleting subject:', error);
        showNotification(error instanceof Error ? error.message : 'Ошибка соединения с сервером', 'error');
      } finally {
        setDeletingId(null);
      }
    }
  };

  const getTasksWord = (count: number) => {
    if (count === 0) return 'работ';
    if (count === 1) return 'работа';
    if (count >= 2 && count <= 4) return 'работы';
    return 'работ';
  };

  if (loading) return <div className="loading">Загрузка предметов...</div>;

  return (
    <>
      <main>
        <div className="card">
          <h2>Предметы</h2>
          
          {notification.show && (
            <div className={`notification ${notification.type}`}>
              {notification.type === 'success' ? '✓' : '✗'} {notification.message}
            </div>
          )}
          
          {subjects.length === 0 ? (
            <p>Нет предметов. Добавьте первый предмет!</p>
          ) : (
            <div className="subject-list">
              {subjects.map(subject => {
                const taskCount = subject.tasks_count ?? subject.task_count ?? 0;
                return (
                  <div key={subject.id} className="subject-item">
                    <div className="subject-info" onClick={() => onNavigate('subject-detail', subject.id, subject.name)}>
                      <h3>{subject.name}</h3>
                    </div>
                    <div className="subject-actions">
                      <span className="tasks-count-badge">
                        {taskCount} {getTasksWord(taskCount)}
                      </span>
                      <button 
                        className="delete-subject-btn" 
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteSubject(subject.id, subject.name);
                        }}
                        disabled={deletingId === subject.id}
                      >
                        {deletingId === subject.id ? '...' : 'Удалить'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          
          {!showForm ? (
            <button className="add-subject-btn" onClick={() => setShowForm(true)}>Добавить новый предмет</button>
          ) : (
            <div className="add-subject-form">
              <input
                type="text"
                placeholder="Название предмета"
                value={newSubjectName}
                onChange={(e) => setNewSubjectName(e.target.value)}
                autoFocus
              />
              <div className="form-buttons">
                <button className="save-btn" onClick={handleAddSubject}>Сохранить</button>
                <button className="cancel-btn" onClick={() => setShowForm(false)}>Отмена</button>
              </div>
            </div>
          )}
        </div>
      </main>
      <BottomNav onBack={onBack} />
    </>
  );
};

export default SubjectsPage;
