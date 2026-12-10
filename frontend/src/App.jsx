import { apiFetch } from './api';
import { useState, useEffect } from "react";
import ChatPage from "./components/ChatPage";
import Sidebar from "./components/Sidebar";
import EmotionGraph from "./components/EmotionGraph";
import AuthPage from "./components/AuthPage";

export default function App() {
  const [currentView, setCurrentView] = useState("chat");
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);

  useEffect(() => {
    let active = true;
    const signout = () => { localStorage.removeItem('auth_token'); localStorage.removeItem('user'); setUser(null); setIsAuthenticated(false); };
    window.addEventListener('mirage:signout', signout);
    if (localStorage.getItem('auth_token')) {
      apiFetch('http://localhost:8000/auth/me').then(async response => {
        if (!response.ok) throw new Error('Could not load profile');
        const profile = await response.json();
        if (active) { setUser(profile); setIsAuthenticated(true); }
      }).catch(() => { if (active) signout(); });
    }
    return () => { active = false; window.removeEventListener('mirage:signout', signout); };
  }, []);

  const handleLogin = (userData) => {
    setIsAuthenticated(true);
    setUser(userData);
  };

  const handleLogout = () => {
    localStorage.removeItem("auth_token");
    localStorage.removeItem("user");
    setIsAuthenticated(false);
    setUser(null);
  };

  if (!isAuthenticated) {
    return <AuthPage onLogin={handleLogin} />;
  }

  return (
    <div className="app-shell">
      <Sidebar
        currentView={currentView}
        onViewChange={setCurrentView}
        onLogout={handleLogout}
        user={user}
      />

      <div className="app-content">
        {currentView === "chat" ? (
          <ChatPage key={user?.id} />
        ) : (
          <EmotionGraph />
        )}
      </div>
    </div>
  );
}
