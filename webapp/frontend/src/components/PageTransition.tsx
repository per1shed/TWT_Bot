import React, { useEffect, useState } from 'react';

interface PageTransitionProps {
  children: React.ReactNode;
  isVisible: boolean;
}

const PageTransition: React.FC<PageTransitionProps> = ({ children, isVisible }) => {
  const [shouldRender, setShouldRender] = useState(isVisible);
  const [animation, setAnimation] = useState('');

  useEffect(() => {
    if (isVisible) {
      setShouldRender(true);
      setTimeout(() => setAnimation('page-transition-enter-active'), 10);
    } else {
      setAnimation('page-transition-exit-active');
      setTimeout(() => {
        setShouldRender(false);
        setAnimation('');
      }, 300);
    }
  }, [isVisible]);

  if (!shouldRender) return null;

  return (
    <div className={`page-transition-enter ${animation}`}>
      {children}
    </div>
  );
};

export default PageTransition;
