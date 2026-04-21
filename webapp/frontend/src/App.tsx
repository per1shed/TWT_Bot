import React, { useState, useEffect } from 'react';
import './App.css';

const API_URL = 'http://localhost:8001/api';

interface User {
  id: number;
  telegram_id: number;
  username: string;
}

interface Subject {
  id: number;
  name: string;
}

interface Task {
  id: number;
  name: string;
  status: string;
  subject_name: string;
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const TELEGRAM_ID = 5007535736;
    
    Promise.all([
      fetch(`${API_URL}/users/${TELEGRAM_ID}`),
      fetch(`${API_URL}/users/${TELEGRAM_ID}/subjects`),
      fetch(`${API_URL}/users/${TELEGRAM_ID}/tasks`)
    ])
      .then(async ([userRes, subjectsRes, tasksRes]) => {
        const userData = await userRes.json();
        const subjectsData = await subjectsRes.json();
        const tasksData = await tasksRes.json();
        
        if (userData.error) throw new Error(userData.error);
        setUser(userData);
        setSubjects(subjectsData.subjects || []);
        setTasks(tasksData.tasks || []);
      })
      .catch(err => {
        console.error('Error:', err);
        setError('Ошибка загрузки данных');
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">📚 Загрузка...</div>;
  if (error) return <div className="error">❌ {error}</div>;

  return (
    <div className="App">
      <header className="App-header">
        <h1>📚 TWT Учебный помощник</h1>
        <p>Добро пожаловать, {user?.username || 'пользователь'}!</p>
      </header>
      <main>
        <div className="card">
          <h2>📖 Предметы ({subjects.length})</h2>
          {subjects.length === 0 ? (
            <p>Нет предметов. Добавьте первый предмет в Telegram боте!</p>
          ) : (
            <ul>
              {subjects.map(subject => (
                <li key={subject.id}>• {subject.name}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="card">
          <h2>📋 Задачи ({tasks.length})</h2>
          {tasks.length === 0 ? (
            <p>Нет задач. Добавьте первую задачу!</p>
          ) : (
            <div className="task-list">
              {tasks.map(task => (
                <div key={task.id} className="task-item">
                  <div className="task-info">
                    <h3>{task.name}</h3>
                    <p>{task.subject_name}</p>
                  </div>
                  <span className={`status-badge status-${task.status === 'submitted' ? 'done' : 'not-done'}`}>
                    {task.status === 'submitted' ? '✅ Выполнено' : '❌ Не выполнено'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
