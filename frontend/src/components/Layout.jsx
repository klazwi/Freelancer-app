import { useEffect, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  FileText,
  Receipt,
  Users,
  LogOut,
  Wallet,
  Building2,
  Mail,
  Phone,
} from 'lucide-react';
import { getSellerProfile, logout } from '../api/client';

// Sekcja "O mnie": dane firmy z /api/profile/ (model SellerProfile)
function AboutMe() {
  const [profile, setProfile] = useState(undefined);

  useEffect(() => {
    getSellerProfile()
      .then(setProfile)
      .catch(() => setProfile(null));
    const onUpdate = (e) => setProfile(e.detail);
    window.addEventListener('seller-profile-updated', onUpdate);
    return () => window.removeEventListener('seller-profile-updated', onUpdate);
  }, []);

  if (profile === undefined) return null;

  return (
    <Link to="/profile" className="sidebar-about" title="Edytuj dane firmy">
      <span className="sidebar-about-title">O mnie</span>
      {profile ? (
        <>
          <strong className="sidebar-about-name">
            <Building2 size={14} /> {profile.name}
          </strong>
          <span className="font-mono">NIP: {profile.nip}</span>
          {profile.email && (
            <span><Mail size={12} /> {profile.email}</span>
          )}
          {profile.phone && (
            <span><Phone size={12} /> {profile.phone}</span>
          )}
        </>
      ) : (
        <span className="sidebar-about-empty">Uzupełnij dane firmy, aby drukować faktury PDF →</span>
      )}
    </Link>
  );
}

// Główny układ aplikacji z bocznym paskiem nawigacji
export default function Layout({ children }) {
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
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

        <AboutMe />

        <button onClick={handleLogout} className="sidebar-logout">
          <LogOut size={18} />
          <span>Wyloguj</span>
        </button>
      </aside>

      <main className="main-content">{children}</main>
    </div>
  );
}
