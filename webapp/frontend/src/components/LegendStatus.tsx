import React, { useState, useEffect } from 'react';

interface LegendStatusProps {
  position?: 'top-right' | 'bottom-right';
  onToggle?: (expanded: boolean) => void;
}

const LegendStatus: React.FC<LegendStatusProps> = ({ position = 'top-right', onToggle }) => {
  const [expanded, setExpanded] = useState(false);

  const toggleLegend = () => {
    const newState = !expanded;
    setExpanded(newState);
    if (onToggle) {
      onToggle(newState);
    }
  };

  const statuses = [
    { color: '🔴', label: 'Не выполнена' },
    { color: '🟡', label: 'Не сдана' },
    { color: '🟢', label: 'Сдана' }
  ];

  useEffect(() => {
    if (onToggle) {
      onToggle(expanded);
    }
  }, [expanded]);

  return (
    <div className={`legend-status ${position} ${expanded ? 'expanded' : ''}`}>
      <button className="legend-btn" onClick={toggleLegend}>
        {!expanded ? (
          <div className="legend-icons">
            <span className="legend-icon">🔴</span>
            <span className="legend-icon">🟡</span>
            <span className="legend-icon">🟢</span>
          </div>
        ) : (
          <div className="legend-items">
            {statuses.map((status, index) => (
              <div 
                key={status.color} 
                className="legend-item"
                style={{ animationDelay: `${index * 0.05}s` }}
              >
                <span className="legend-color">{status.color}</span>
                <span className="legend-label">{status.label}</span>
              </div>
            ))}
          </div>
        )}
      </button>
    </div>
  );
};

export default LegendStatus;
