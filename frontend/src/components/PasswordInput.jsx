import { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';

// Pole hasła z przyciskiem podglądu (oko). Przycisk pojawia się dopiero po wpisaniu znaków;
// po wyczyszczeniu pola hasło znów jest ukrywane.
export default function PasswordInput({ value, className = '', ...props }) {
  const [visible, setVisible] = useState(false);
  const hasValue = Boolean(value);
  const shown = visible && hasValue;
  const label = shown ? 'Ukryj hasło' : 'Pokaż hasło';

  return (
    <div className={`password-input ${className}`}>
      <input {...props} type={shown ? 'text' : 'password'} value={value} />
      {hasValue && (
        <button
          type="button"
          className="password-toggle"
          onClick={() => setVisible((v) => !v)}
          title={label}
          aria-label={label}
          aria-pressed={shown}
        >
          {shown ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      )}
    </div>
  );
}
