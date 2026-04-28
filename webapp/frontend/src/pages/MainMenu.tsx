import React from 'react';
import BottomNav from '../components/BottomNav';

interface MainMenuProps {
  onNavigate: (page: string) => void;
}

const MainMenu: React.FC<MainMenuProps> = ({ onNavigate }) => {
  return (
    <>
      <main>
        <div className="main-menu-buttons">
          <button className="main-menu-btn" onClick={() => onNavigate('subjects')}>
            ПРЕДМЕТЫ
          </button>
          <button className="main-menu-btn" onClick={() => onNavigate('files')}>
            ФАЙЛЫ И РАБОТЫ
          </button>
          <button className="main-menu-btn" onClick={() => onNavigate('teams')}>
            БРИГАДЫ
          </button>
        </div>
      </main>
      <BottomNav onBack={() => {}} showBack={false} />
    </>
  );
};

export default MainMenu;
