import React, { useState } from 'react';
import './App.css';
import MainMenu from './pages/MainMenu';
import SubjectsPage from './pages/SubjectsPage';
import FilesPage from './pages/FilesPage';
import WorksPage from './pages/WorksPage';
import TeamsPage from './pages/TeamsPage';
import TeamDetailPage from './pages/TeamDetailPage';
import SettingsPage from './pages/SettingsPage';

type Page = 'main' | 'subjects' | 'subject-detail' | 'files' | 'teams' | 'team-detail' | 'settings';

interface AppState {
  page: Page;
  subjectId?: number;
  subjectName?: string;
  teamId?: number;
  teamName?: string;
  workId?: number;
}

function App() {
  const [state, setState] = useState<AppState>({ page: 'main' });

  const navigate = (page: string, id?: number, name?: string) => {
    if (page === 'main') {
      setState({ page: 'main' });
    } else if (page === 'subjects') {
      setState({ page: 'subjects' });
    } else if (page === 'subject-detail' && id && name) {
      setState({ page: 'subject-detail', subjectId: id, subjectName: name });
    } else if (page === 'files') {
      setState({ page: 'files' });
    } else if (page === 'teams') {
      setState({ page: 'teams' });
    } else if (page === 'team-detail' && id && name) {
      setState({ page: 'team-detail', teamId: id, teamName: name });
    } else if (page === 'settings') {
      setState({ page: 'settings' });
    }
  };

  const goBack = () => {
    if (state.page === 'subjects') {
      setState({ page: 'main' });
    } else if (state.page === 'subject-detail') {
      setState({ page: 'subjects' });
    } else if (state.page === 'teams') {
      setState({ page: 'main' });
    } else if (state.page === 'team-detail') {
      setState({ page: 'teams' });
    } else if (state.page === 'files') {
      setState({ page: 'main' });
    } else if (state.page === 'settings') {
      setState({ page: 'main' });
    } else {
      setState({ page: 'main' });
    }
  };

  const renderPage = () => {
    switch (state.page) {
      case 'main':
        return <MainMenu onNavigate={navigate} />;
      case 'subjects':
        return <SubjectsPage onNavigate={navigate} onBack={goBack} />;
      case 'subject-detail':
        return <WorksPage subjectId={state.subjectId || 0} subjectName={state.subjectName || ''} onBack={goBack} />;
      case 'files':
        return <FilesPage onBack={goBack} />;
      case 'teams':
        return <TeamsPage onNavigate={navigate} onBack={goBack} />;
      case 'team-detail':
        return <TeamDetailPage teamId={state.teamId || 0} teamName={state.teamName || ''} onBack={goBack} />;
      case 'settings':
        return <SettingsPage onBack={goBack} />;
      default:
        return <MainMenu onNavigate={navigate} />;
    }
  };

  return (
    <div className="App">
      <header className="App-header">
        <div className="header-content">
          <div className="logo">
            <span className="logo-icon">🤖</span>
            <span className="logo-text">TWT Bot</span>
          </div>
          <div className="header-right">
            <span className="version-badge">Web Version</span>
            <button className="settings-btn" onClick={() => navigate('settings')}>
              ⚙️
            </button>
          </div>
        </div>
      </header>
      {renderPage()}
    </div>
  );
}

export default App;
