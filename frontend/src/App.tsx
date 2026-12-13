import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./lib/auth";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import Login from "./pages/Login";
import Invite from "./pages/Invite";
import Dashboard from "./pages/Dashboard";
import Compose from "./pages/Compose";
import Posts from "./pages/Posts";
import InboxPage from "./pages/Inbox";
import Automation from "./pages/Automation";
import Analytics from "./pages/Analytics";
import Sales from "./pages/Sales";
import Studio from "./pages/Studio";
import Channels from "./pages/Channels";
import SettingsPage from "./pages/Settings";
import Admin from "./pages/Admin";

export default function App() {
  const { session, loading } = useAuth();
  if (loading) return <div className="flex h-full items-center justify-center"><Spinner className="h-6 w-6" /></div>;
  return (
    <Routes>
      <Route path="/login" element={session ? <Navigate to="/" /> : <Login />} />
      <Route path="/signup" element={session ? <Navigate to="/" /> : <Login signup />} />
      <Route path="/invite/:token" element={<Invite />} />
      <Route element={session ? <Layout /> : <Navigate to="/login" />}>
        <Route index element={<Dashboard />} />
        <Route path="compose" element={<Compose />} />
        <Route path="compose/:id" element={<Compose />} />
        <Route path="posts" element={<Posts />} />
        <Route path="inbox" element={<InboxPage />} />
        <Route path="automation" element={<Automation />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="sales" element={<Sales />} />
        <Route path="studio" element={<Studio />} />
        <Route path="channels" element={<Channels />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="admin" element={session?.user.is_superadmin ? <Admin /> : <Navigate to="/" />} />
      </Route>
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  );
}
