import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  FileText,
  Receipt,
  Users,
  LogOut,
  Wallet,
} from 'lucide-react';
import { logout } from '../api/client';

// Główny układ aplikacji z bocznym paskiem nawigacji
export default function Layout({ children }) {
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-icon">
            <Wallet size={20} />
          </div>
          <span>Finanse B2B</span>
        </div>

        <nav className="sidebar-nav">
          <NavLink
            to="/dashboard"
            className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
          >
            <LayoutDashboard size={18} />
            <span>Dashboard</span>
          </NavLink>
          <NavLink
            to="/invoices"
            className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
          >
            <FileText size={18} />
            <span>Faktury</span>
          </NavLink>
          <NavLink
            to="/expenses"
            className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
          >
            <Receipt size={18} />
            <span>Wydatki</span>
          </NavLink>
          <NavLink
            to="/contractors"
            className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
          >
            <Users size={18} />
            <span>Kontrahenci</span>
          </NavLink>
        </nav>

        <button onClick={handleLogout} className="sidebar-logout">
          <LogOut size={18} />
          <span>Wyloguj</span>
        </button>
      </aside>

      <main className="main-content">{children}</main>
    </div>
  );
}
