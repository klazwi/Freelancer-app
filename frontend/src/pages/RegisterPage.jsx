import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Wallet, AlertCircle } from 'lucide-react';
import { login, register } from '../api/client';
import { formatPostalCode, getFieldError } from '../utils/format';
import PasswordInput from '../components/PasswordInput';

// Dane logowania (User)
const ACCOUNT_FIELDS = [
  { key: 'username', label: 'Nazwa użytkownika', required: true, autoComplete: 'username' },
  { key: 'password', label: 'Hasło', type: 'password', required: true, autoComplete: 'new-password' },
  { key: 'password2', label: 'Powtórz hasło', type: 'password', required: true, autoComplete: 'new-password' },
];

// Dane firmy (SellerProfile) – te same pola co na stronie "O mnie"
const COMPANY_FIELDS = [
  { key: 'name', label: 'Nazwa firmy', required: true, wide: true },
  { key: 'nip', label: 'NIP', required: true, placeholder: '10 cyfr' },
  { key: 'email', label: 'E-mail', type: 'email' },
  { key: 'street', label: 'Ulica', wide: true },
  { key: 'building_number', label: 'Nr budynku' },
  { key: 'apartment_number', label: 'Nr lokalu' },
  { key: 'postal_code', label: 'Kod pocztowy', required: true, placeholder: '00-000', format: formatPostalCode, maxLength: 6, inputMode: 'numeric' },
  { key: 'city', label: 'Miasto', required: true },
  { key: 'phone', label: 'Telefon', type: 'tel' },
  { key: 'bank_account', label: 'Numer konta (NRB)', placeholder: '26 cyfr', wide: true },
];

const emptyOf = (fields) => Object.fromEntries(fields.map((f) => [f.key, '']));

export default function RegisterPage() {
  const navigate = useNavigate();
  const [account, setAccount] = useState(emptyOf(ACCOUNT_FIELDS));
  const [company, setCompany] = useState(emptyOf(COMPANY_FIELDS));
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setErrors({});
    if (account.password !== account.password2) {
      setErrors({ password2: ['Hasła nie są identyczne.'] });
      return;
    }

    setLoading(true);
    try {
      await register({ username: account.username, password: account.password, company });
      // Po rejestracji od razu logujemy użytkownika
      await login(account.username, account.password);
      navigate('/panel-finansowy');
    } catch (err) {
      if (err.status === 400) {
        setErrors(err.fields);
        setError('Formularz zawiera błędy – sprawdź zaznaczone pola.');
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  };

  const renderField = (f, values, setValues, fieldErrors) => {
    const inputProps = {
      id: `reg-${f.key}`,
      placeholder: f.placeholder,
      autoComplete: f.autoComplete,
      required: f.required,
      maxLength: f.maxLength,
      inputMode: f.inputMode,
      value: values[f.key],
      onChange: (e) => setValues({ ...values, [f.key]: f.format ? f.format(e.target.value, values[f.key]) : e.target.value }),
    };

    return (
      <div className={`form-field ${f.wide ? 'field-wide' : ''}`} key={f.key}>
        <label htmlFor={`reg-${f.key}`}>
          {f.label}
          {f.required && <span className="required-mark"> *</span>}
        </label>
        {/* Pola hasła z przyciskiem podglądu */}
        {f.type === 'password' ? (
          <PasswordInput {...inputProps} />
        ) : (
          <input {...inputProps} type={f.type || 'text'} />
        )}
        {getFieldError(fieldErrors, f.key) && (
          <small className="field-error">{getFieldError(fieldErrors, f.key)}</small>
        )}
      </div>
    );
  };

  return (
    <div className="login-page">
      <form className="login-card register-card" onSubmit={handleSubmit}>
        <div className="login-header">
          <div className="login-logo">
            <Wallet size={26} />
          </div>
          <h1>Załóż konto</h1>
          <p>Dane logowania i dane Twojej firmy (pojawią się na fakturach)</p>
        </div>

        {error && (
          <div className="alert-error">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <h2 className="register-section">Dane logowania</h2>
        <div className="register-grid">
          {ACCOUNT_FIELDS.map((f) => renderField(f, account, setAccount, errors))}
        </div>

        <h2 className="register-section">Dane firmy</h2>
        <div className="register-grid">
          {COMPANY_FIELDS.map((f) => renderField(f, company, setCompany, errors.company))}
        </div>

        <button type="submit" className="btn-primary" disabled={loading}>
          {loading ? 'Zakładanie konta...' : 'Zarejestruj się'}
        </button>

        <p className="login-switch">
          Masz już konto? <Link to="/logowanie">Zaloguj się</Link>
        </p>
      </form>
    </div>
  );
}
