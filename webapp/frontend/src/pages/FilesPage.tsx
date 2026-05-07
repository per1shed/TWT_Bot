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
  subject_id: number;
  subject_name: string;
}

interface TeamTask {
  id: number;
  name: string;
  category: string;
  status: string;
  team_id: number;
  team_name: string;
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
  const [legendExpanded, setLegendExpanded] = useState(false);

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
        for (const subj of subjectsArray) {
          const filesRes = await fetch(`${API_URL}/subjects/${subj.id}/files`);
          const filesData = await filesRes.json();
          subj.files = filesData.files || [];
        }
        setSubjects(subjectsArray);

        const teamsRes = await fetch(`${API_URL}/users/${TELEGRAM_ID}/teams`);
        const teamsData = await teamsRes.json();
        const userTeams = teamsData.teams || [];
        
        const teamsWithData = [];
        for (const team of userTeams) {
          const tasksTeamRes = await fetch(`${API_URL}/teams/${team.id}/tasks`);
          const tasksTeamData = await tasksTeamRes.json();
          const teamTasks = tasksTeamData.tasks || [];
          
          const filesTeamRes = await fetch(`${API_URL}/teams/${team.id}/files`);
          const filesTeamData = await filesTeamRes.json();
          const teamFiles = filesTeamData.files || [];
          
          teamsWithData.push({
            id: team.id,
            name: team.name,
            tasks: teamTasks.map((t: any) => ({ ...t, team_name: team.name })),
            files: teamFiles.map((f: any) => ({ ...f, team_name: team.name }))
          });
        }
        setTeams(teamsWithData);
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

  const handleLegendToggle = (expanded: boolean) => {
    setLegendExpanded(expanded);
  };

  if (loading) return <div className="loading">Загрузка...</div>;

  return (
    <>
      <main>
        <div className={`card files-page-card ${legendExpanded ? 'legend-expanded' : ''}`}>
          <div className="files-header">
            <div style={{ position: 'relative', textAlign: 'center' }}>
              <h2 style={{ margin: 0, paddingTop: '10px' }}>Файлы и работы</h2>
              <div style={{ position: 'absolute', right: 0, top: 0 }}>
                <LegendStatus position="top-right" onToggle={handleLegendToggle} />
              </div>
            </div>
          </div>
          
          {/* ПРЕДМЕТЫ */}
          <div className="files-section">
            <h3>Предметы</h3>
            {subjects.map(subject => (
              <div key={subject.id} className="subject-block">
                <h4> {subject.name}</h4>
                {subject.works.length > 0 && (
                  <div>
                    <div className="subcategory-title">Работы:</div>
                    {subject.works.map(work => (
                      <div key={work.id} className="task-file-item">
                        <span className="task-status" style={{ marginRight: '8px' }}>{getStatusEmoji(work.status)}</span>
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
                {subject.works.length === 0 && subject.files.length === 0 && (
                  <p className="empty-message-small">Нет работ и файлов</p>
                )}
              </div>
            ))}
          </div>
          
          {/* БРИГАДЫ */}
          <div className="files-section">
            <h3>Бригады</h3>
            {teams.length === 0 ? (
              <p className="empty-message">Нет бригад</p>
            ) : (
              teams.map(team => (
                <div key={team.id} className="team-block">
                  <h4> {team.name}</h4>
                  
                  {team.tasks.length > 0 && (
                    <div>
                      <div className="subcategory-title">Работы:</div>
                      {team.tasks.map(task => (
                        <div key={task.id} className="task-file-item">
                          <span className="task-status" style={{ marginRight: '8px' }}>{getStatusEmoji(task.status)}</span>
                          <span className="task-name">{task.name}</span>
                          <span className="task-category"> | {task.category}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  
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
                  
                  {team.tasks.length === 0 && team.files.length === 0 && (
                    <p className="empty-message-small">Нет работ и файлов</p>
                  )}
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
