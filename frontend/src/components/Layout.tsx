import { NavLink, Outlet } from "react-router-dom";
import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import Footer from "./Footer";
import JobNotificationWatcher from "./JobNotificationWatcher";

const NAV_ITEMS = [
  { to: "/", label: "Übersicht", end: true },
  { to: "/scans", label: "Scans" },
  { to: "/dateien", label: "Dateien" },
  { to: "/treffer", label: "Treffer" },
  { to: "/berichte", label: "Berichte" },
  { to: "/einstellungen", label: "Einstellungen" },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const [theme, setTheme] = useState<string>(() => localStorage.getItem("mdi_theme") ?? "dark");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("mdi_theme", theme);
  }, [theme]);

  return (
    <div className="app-shell">
      <JobNotificationWatcher />
      <div className="app-body">
        <aside className="sidebar">
          <div className="brand">
            Media Duplicate Inspector
            <small>Phase B · lokale Analyse</small>
          </div>
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            >
              {item.label}
            </NavLink>
          ))}
          <div className="sidebar-footer">
            <div style={{ marginBottom: 8 }}>
              Angemeldet als <strong>{user?.username}</strong> ({user?.role === "admin" ? "Admin" : "Viewer"})
            </div>
            <button
              className="theme-toggle"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              style={{ marginRight: 6 }}
            >
              {theme === "dark" ? "☀ Hell" : "☾ Dunkel"}
            </button>
            <button className="theme-toggle" onClick={() => void logout()}>
              Abmelden
            </button>
          </div>
        </aside>
        <main className="main">
          <Outlet />
        </main>
      </div>
      <Footer />
    </div>
  );
}
