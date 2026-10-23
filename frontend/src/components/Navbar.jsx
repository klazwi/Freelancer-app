import { Link, useNavigate } from 'react-router-dom';
import { logout } from '../api/client';

export default function Navbar() {
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <nav className="navbar">
      <div className="nav-links">
        <Link to="/invoices">Faktury</Link>
        <Link to="/contractors">Kontrahenci</Link>
      </div>
      <button onClick={handleLogout} className="btn-logout">
        Wyloguj
      </button>
    </nav>
  );
}
