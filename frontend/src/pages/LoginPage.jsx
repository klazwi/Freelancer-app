import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { User, Lock, Wallet, AlertCircle } from 'lucide-react';
import { login } from '../api/client';
import PasswordInput from '../components/PasswordInput';

export default function LoginPage() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await login(username, password);
      // Po zalogowaniu – panel główny, tak samo jak po rejestracji
      navigate('/panel-finansowy');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={handleSubmit}>
        <div className="login-header">
          <div className="login-logo">
            <Wallet size={26} />
          </div>
          <h1>Panel Finansowy</h1>
          <p>Zaloguj się do swojego konta</p>
        </div>

        {error && (
          <div className="alert-error">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <div className="form-field">
          <label htmlFor="username">Nazwa użytkownika</label>
          <div className="input-with-icon">
            <User size={18} className="input-icon" />
            <input
              id="username"
              type="text"
              placeholder="Wpisz login..."
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
        </div>

        <div className="form-field">
          <label htmlFor="password">Hasło</label>
          <div className="input-with-icon">
            <Lock size={18} className="input-icon" />
            <PasswordInput
              id="password"
              autoComplete="current-password"
              placeholder="Wpisz hasło..."
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
        </div>

        <button type="submit" className="btn-primary" disabled={loading}>
          {loading ? 'Weryfikacja...' : 'Zaloguj się'}
        </button>

        <div className="login-divider"><span>Nie masz konta?</span></div>

        <Link to="/rejestracja" className="btn-secondary-block">
          Zarejestruj się
        </Link>
      </form>
    </div>
  );
}
