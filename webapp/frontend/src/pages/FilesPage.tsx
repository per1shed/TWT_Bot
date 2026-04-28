import React, { useState, useEffect } from 'react';
import BottomNav from '../components/BottomNav';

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
  subject_id: number;
  subject_name: string;
}

interface TeamFile {
  id: number;
  file_name: string;
  file_size: number;
  uploaded_at: string;
  uploaded_by: string;
  team_id: number;
  team_name: string;
}

interface TeamTask {
  id: number;
  name: string;
  category: string;
  status: string;
  team_name: string;
}

interface Team {
  id: number;
  name: string;
  tasks: TeamTask[];
  files: TeamFile[];
}

const FilesPage: React.FC<{ onBack: () => void }> = ({ onBack }) => {
  const [subjects, setSubjects] = useState<{ id: number; name: string; works: Work[]; files: SubjectFile[] }[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);

  const getStatusEmoji = (status: string) => {
    switch (status) {
      case 'not_done': return '🔴';
      case 'not_submitted': return '🟡';
      case 'submitted': return '🟢';
      default: return '❓';
    }
  };

  useEffect(() => {
    const loadData = async () => {
      try {
        // 1. Предметы и их работы (tasks) и файлы
        const tasksRes = await fetch(`${API_URL}/users/${TELEGRAM_ID}/tasks`);
        const tasksData = await tasksRes.json();
        const tasks = tasksData.tasks || [];

        const subjectsRes = await fetch(`${API_URL}/users/${TELEGRAM_ID}/subjects`);
        const subjectsData = await subjectsRes.json();
        const userSubjects = subjectsData.subjects || [];

        const subjectsArray = [];
        for (const subj of userSubjects) {
          subjectsArray.push({
            id: subj.id,
            name: subj.name,
            works: tasks.filter((t: Work) => t.subject_name === subj.name),
            files: []
          });
        }
        // Загружаем файлы для каждого предмета
        for (const subj of subjectsArray) {
          const filesRes = await fetch(`${API_URL}/subjects/${subj.id}/files`);
          const filesData = await filesRes.json();
          subj.files = filesData.files || [];
        }
        setSubjects(subjectsArray);

        // 2. Бригады: их задачи и файлы
        const teamsRes = await fetch(`${API_URL}/users/${TELEGRAM_ID}/teams`);
        const teamsData = await teamsRes.json();
        const userTeams = teamsData.teams || [];
        const teamsArray = [];
        for (const team of userTeams) {
          // Задачи бригады
          let teamTasks: TeamTask[] = [];
          try {
            const tasksResTeam = await fetch(`${API_URL}/teams/${team.id}/tasks`);
            const tasksDataTeam = await tasksResTeam.json();
            teamTasks = (tasksDataTeam.tasks || []).map((t: any) => ({
              ...t,
              team_name: team.name
            }));
          } catch(e) { console.error(e); }
          // Файлы бригады
          let teamFiles: TeamFile[] = [];
          try {
            const filesResTeam = await fetch(`${API_URL}/teams/${team.id}/files`);
            const filesDataTeam = await filesResTeam.json();
            teamFiles = (filesDataTeam.files || []).map((f: any) => ({
              ...f,
              team_name: team.name
            }));
          } catch(e) { console.error(e); }
          teamsArray.push({
            id: team.id,
            name: team.name,
            tasks: teamTasks,
            files: teamFiles
          });
        }
        setTeams(teamsArray);
      } catch (error) {
        console.error(error);
      } finally {
        setLoading(false);
      }
    };
    loadData();
  }, []);

  const handleDownloadFile = (fileId: number, fileName: string) => {
    window.open(`${API_URL}/files/${fileId}/download?telegram_id=${TELEGRAM_ID}`, '_blank');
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

  if (loading) return <div className="loading">Загрузка...</div>;

  return (
    <>
      <main>
        <div className="card">
          <h2>Файлы и работы</h2>

          {/* ПРЕДМЕТЫ */}
          <div className="files-section">
            <h3>Предметы</h3>
            {subjects.map(subject => (
              <div key={subject.id} className="subject-block">
                <h4>📖 {subject.name}</h4>
                {subject.works.length > 0 && (
                  <div>
                    <div className="subcategory-title">Работы:</div>
                    {subject.works.map(work => (
                      <div key={work.id} className="task-file-item">
                        <span className="task-status">{getStatusEmoji(work.status)}</span>
                        <span className="task-name">{work.name}</span>
                        <span className="task-category"> | {work.category}</span>
                      </div>
                    ))}
                  </div>
                )}
                {subject.files.length > 0 && (
                  <div>
                    <div className="subcategory-title">Файлы:</div>
                    {subject.files.map(file => (
                      <div key={file.id} className="subject-file-item">
                        <div className="file-info">
                          <span className="file-name">{file.file_name}</span>
                          <span className="file-size">({formatFileSize(file.file_size)})</span>
                          <span className="file-uploader">от {file.uploaded_by}</span>
                          <span className="file-date">{formatDate(file.uploaded_at)}</span>
                        </div>
                        <button className="download-file-btn" onClick={() => handleDownloadFile(file.id, file.file_name)}>Скачать</button>
                      </div>
                    ))}
                  </div>
                )}
                {subject.works.length === 0 && subject.files.length === 0 && <p className="empty-message-small">Нет работ и файлов</p>}
              </div>
            ))}
          </div>

          {/* БРИГАДЫ: РАБОТЫ И ФАЙЛЫ */}
          <div className="files-section">
            <h3>Бригады</h3>
            {teams.length === 0 ? (
              <p className="empty-message">Нет бригад</p>
            ) : (
              teams.map(team => (
                <div key={team.id} className="team-block">
                  <h4>👥 {team.name}</h4>
                  {/* Работы бригады */}
                  {team.tasks.length > 0 && (
                    <div>
                      <div className="subcategory-title">Работы:</div>
                      {team.tasks.map(task => (
                        <div key={task.id} className="task-file-item">
                          <span className="task-status">{getStatusEmoji(task.status)}</span>
                          <span className="task-name">{task.name}</span>
                          <span className="task-category"> | {task.category}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  {/* Файлы бригады */}
                  {team.files.length > 0 && (
                    <div>
                      <div className="subcategory-title">Файлы:</div>
                      {team.files.map(file => (
                        <div key={file.id} className="team-file-item">
                          <div className="file-info">
                            <span className="file-name">{file.file_name}</span>
                            <span className="file-size">({formatFileSize(file.file_size)})</span>
                            <span className="file-uploader">от {file.uploaded_by}</span>
                            <span className="file-date">{formatDate(file.uploaded_at)}</span>
                          </div>
                          <button className="download-file-btn" onClick={() => handleDownloadFile(file.id, file.file_name)}>Скачать</button>
                        </div>
                      ))}
                    </div>
                  )}
                  {team.tasks.length === 0 && team.files.length === 0 && <p className="empty-message-small">Нет работ и файлов</p>}
                </div>
              ))
            )}
          </div>
        </div>
      </main>
      <BottomNav onBack={onBack} />
    </>
  );
};

export default FilesPage;
