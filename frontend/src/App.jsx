import { Routes, Route, Navigate } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
import InvoicesPage from './pages/InvoicesPage';
import ContractorsPage from './pages/ContractorsPage';

function PrivateRoute({ children }) {
  const token = localStorage.getItem('access');
  return token ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/invoices"
        element={
          <PrivateRoute>
            <InvoicesPage />
          </PrivateRoute>
        }
      />
      <Route
        path="/contractors"
        element={
          <PrivateRoute>
            <ContractorsPage />
          </PrivateRoute>
        }
      />
      <Route path="*" element={<Navigate to="/invoices" replace />} />
    </Routes>
  );
}
