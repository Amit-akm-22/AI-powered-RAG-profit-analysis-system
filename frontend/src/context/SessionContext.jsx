import React, { createContext, useContext, useState } from 'react';

const SessionContext = createContext({
  sessionId: 'default',
  startNewSession: () => {},
});

function createSessionId() {
  return `session-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

export function SessionProvider({ children }) {
  const [sessionId, setSessionId] = useState(() => {
    try {
      const existing = localStorage.getItem('profitlens_session_id');
      if (existing) return existing;
      const fresh = createSessionId();
      localStorage.setItem('profitlens_session_id', fresh);
      return fresh;
    } catch {
      return 'default';
    }
  });

  const startNewSession = () => {
    const fresh = createSessionId();
    setSessionId(fresh);
    try {
      localStorage.setItem('profitlens_session_id', fresh);
    } catch {
      // Ignore storage error
    }
    return fresh;
  };

  return (
    <SessionContext.Provider value={{ sessionId, startNewSession }}>
      {children}
    </SessionContext.Provider>
  );
}

export function useSession() {
  return useContext(SessionContext);
}
