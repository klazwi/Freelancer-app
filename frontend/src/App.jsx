import { Routes, Route, Navigate, useParams } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import DashboardPage from './pages/DashboardPage';
import InvoicesPage from './pages/InvoicesPage';
import InvoiceFormPage from './pages/InvoiceFormPage';
import ContractorsPage from './pages/ContractorsPage';
import ExpensesPage from './pages/ExpensesPage';
import ProfilePage from './pages/ProfilePage';

// Komponent chroniący trasy wymagające zalogowania
function PrivateRoute({ children }) {
  const token = localStorage.getItem('access');
  return token ? children : <Navigate to="/logowanie" replace />;
}

// Stary adres edycji faktury (/invoices/:id/edit) -> nowy (/faktury/:id/edycja)
function LegacyInvoiceEditRedirect() {
  const { id } = useParams();
  return <Navigate to={`/faktury/${id}/edycja`} replace />;
}

// Wcześniejsze, angielskie adresy przekierowują na polskie (zakładki i stare linki działają dalej)
const LEGACY_REDIRECTS = [
  ['/login', '/logowanie'],
  ['/register', '/rejestracja'],
  ['/dashboard', '/panel-finansowy'],
  ['/invoices', '/faktury'],
  ['/invoices/new', '/faktury/nowa'],
  ['/expenses', '/wydatki'],
  ['/contractors', '/kontrahenci'],
  ['/profile', '/o-mnie'],
];

const privatePage = (page) => <PrivateRoute>{page}</PrivateRoute>;

export default function App() {
  return (
    <Routes>
      <Route path="/logowanie" element={<LoginPage />} />
      <Route path="/rejestracja" element={<RegisterPage />} />
      <Route path="/panel-finansowy" element={privatePage(<DashboardPage />)} />
      <Route path="/faktury" element={privatePage(<InvoicesPage />)} />
      <Route path="/faktury/nowa" element={privatePage(<InvoiceFormPage />)} />
      <Route path="/faktury/:id/edycja" element={privatePage(<InvoiceFormPage />)} />
      <Route path="/kontrahenci" element={privatePage(<ContractorsPage />)} />
      <Route path="/wydatki" element={privatePage(<ExpensesPage />)} />
      <Route path="/o-mnie" element={privatePage(<ProfilePage />)} />

      {LEGACY_REDIRECTS.map(([from, to]) => (
        <Route key={from} path={from} element={<Navigate to={to} replace />} />
      ))}
      <Route path="/invoices/:id/edit" element={<LegacyInvoiceEditRedirect />} />

      <Route path="*" element={<Navigate to="/panel-finansowy" replace />} />
    </Routes>
  );
}
