import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import { LoadingState } from "./components/Feedback";
import SetupPage from "./pages/SetupPage";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import ScansPage from "./pages/ScansPage";
import FilesPage from "./pages/FilesPage";
import MatchesPage from "./pages/MatchesPage";
import ReportsPage from "./pages/ReportsPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  const { user, loading, setupRequired } = useAuth();

  if (loading) {
    return (
      <div className="login-shell">
        <LoadingState label="Media Duplicate Inspector wird geladen…" />
      </div>
    );
  }

  if (!user) {
    return (
      <Routes>
        <Route path="/setup" element={setupRequired ? <SetupPage /> : <Navigate to="/login" replace />} />
        <Route
          path="/login"
          element={setupRequired ? <Navigate to="/setup" replace /> : <LoginPage />}
        />
        <Route path="*" element={<Navigate to={setupRequired ? "/setup" : "/login"} replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/scans" element={<ScansPage />} />
        <Route path="/dateien" element={<FilesPage />} />
        <Route path="/treffer" element={<MatchesPage />} />
        <Route path="/berichte" element={<ReportsPage />} />
        <Route path="/einstellungen" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
