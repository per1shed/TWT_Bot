import React from 'react';

interface BottomNavProps {
  onBack: () => void;
  showBack?: boolean;
}

const BottomNav: React.FC<BottomNavProps> = ({ onBack, showBack = true }) => {
  return (
    <div className="bottom-nav">
      {showBack && (
        <button className="nav-btn back-btn" onClick={onBack}>
          <span className="nav-icon">◀️</span> Назад
        </button>
      )}
    </div>
  );
};

export default BottomNav;
