import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, type User } from "./api";
import { Chat } from "./Chat";
import "./index.css";
import { Login } from "./Login";

function App() {
  const [user, setUser] = useState<User | null>();

  useEffect(() => {
    api.me().then(setUser, () => setUser(null));
  }, []);

  if (user === undefined) return null; // checking the saved login
  return user ? <Chat user={user} onLogout={() => setUser(null)} /> : <Login onLogin={setUser} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
