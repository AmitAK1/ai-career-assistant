import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, type User } from "./api";
import { Chat } from "./Chat";
import { AdminDashboard } from "./Dashboard";
import "./index.css";
import { Login } from "./Login";

function App() {
  const [user, setUser] = useState<User | null>();
  const [showDashboard, setShowDashboard] = useState(false);

  useEffect(() => {
    api.me().then(setUser, () => setUser(null));
  }, []);

  if (user === undefined) return null; // checking the saved login
  if (!user) return <Login onLogin={setUser} />;
  const logout = () => {
    setShowDashboard(false);
    setUser(null);
  };
  if (user.is_admin && showDashboard)
    return <AdminDashboard onBack={() => setShowDashboard(false)} onLogout={logout} />;
  return <Chat user={user} onDashboard={() => setShowDashboard(true)} onLogout={logout} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
