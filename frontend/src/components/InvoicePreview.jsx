import { formatAmount, formatCurrency, formatDate } from '../utils/format';

const PAYMENT_LABELS = {
  transfer: 'Przelew bankowy',
  cash: 'Gotówka',
  card: 'Karta płatnicza',
};

// Zaokrąglenie do grosza jak w InvoiceItem.save() (ROUND_HALF_UP na wartościach dodatnich)
const roundGr = (value) => Math.round((value + Number.EPSILON) * 100) / 100;

// Wylicza wartości pozycji tak samo jak backend: netto zaokrąglone, VAT od zaokrąglonego netto
export function computeItem(item) {
  const net = roundGr(Number(item.quantity || 0) * Number(item.unit_net_price || 0));
  const vat = roundGr(net * (Number(item.vat_rate || 0) / 100));
  return { net, vat, gross: roundGr(net + vat) };
}

function formatAddress(c) {
  if (!c) return '';
  const apt = c.apartment_number ? `/${c.apartment_number}` : '';
  const street = `${c.street || ''} ${c.building_number || ''}${apt}`.trim();
  return [street, `${c.postal_code || ''} ${c.city || ''}`.trim()].filter(Boolean).join(', ');
}

/**
 * Podgląd dokumentu faktury.
 * - przed zapisem: dane z formularza (kwoty orientacyjne liczone w przeglądarce),
 * - po zapisie: dane z odpowiedzi API (numer, migawka nabywcy, kwoty z serwera).
 */
export default function InvoicePreview({
  invoiceNumber,
  status,
  issueDate,
  saleDate,
  dueDate,
  paymentMethod,
  seller,
  buyer,
  items,
  totals,
  notes,
}) {
  const rows = items.map((it) => ({
    ...it,
    ...(it.net_value !== undefined
      ? { net: Number(it.net_value), vat: Number(it.vat_value), gross: Number(it.gross_value) }
      : computeItem(it)),
  }));

  const sums =
    totals ||
    rows.reduce(
      (acc, r) => ({ net: acc.net + r.net, vat: acc.vat + r.vat, gross: acc.gross + r.gross }),
      { net: 0, vat: 0, gross: 0 }
    );

  // Zestawienie według stawek VAT (wymagane na fakturze)
  const byRate = {};
  rows.forEach((r) => {
    const key = Number(r.vat_rate);
    byRate[key] = byRate[key] || { net: 0, vat: 0, gross: 0 };
    byRate[key].net += r.net;
    byRate[key].vat += r.vat;
    byRate[key].gross += r.gross;
  });

  return (
    <article className="invoice-paper">
      {status === 'draft' && <div className="invoice-watermark">SZKIC</div>}

      <header className="invoice-paper-header">
        <div>
          <h2>Faktura VAT</h2>
          <p className="invoice-paper-number">
            Nr {invoiceNumber || <em>nadawany przy wystawieniu</em>}
          </p>
        </div>
        <dl className="invoice-paper-dates">
          <dt>Data wystawienia</dt>
          <dd>{formatDate(issueDate)}</dd>
          <dt>Data sprzedaży</dt>
          <dd>{formatDate(saleDate || issueDate)}</dd>
          <dt>Termin płatności</dt>
          <dd>{formatDate(dueDate)}</dd>
        </dl>
      </header>

      <section className="invoice-paper-parties">
        <div>
          <h3>Sprzedawca</h3>
          {seller ? (
            <>
              <p><strong>{seller.name}</strong></p>
              <p>{seller.address}</p>
              <p>NIP: {seller.nip}</p>
            </>
          ) : (
            <p className="invoice-placeholder">Uzupełnij dane firmy w sekcji „O mnie”</p>
          )}
        </div>
        <div>
          <h3>Nabywca</h3>
          {buyer?.name ? (
            <>
              <p><strong>{buyer.name}</strong></p>
              <p>{buyer.address}</p>
              {buyer.nip && <p>NIP: {buyer.nip}</p>}
            </>
          ) : (
            <p className="invoice-placeholder">Wybierz kontrahenta</p>
          )}
        </div>
      </section>

      <div className="invoice-table-scroll">
        <table className="invoice-paper-table">
          <thead>
            <tr>
              <th>Lp.</th>
              <th>Nazwa towaru / usługi</th>
              <th className="num">Ilość</th>
              <th>J.m.</th>
              <th className="num">Cena netto</th>
              <th className="num">Wartość netto</th>
              <th className="num">VAT</th>
              <th className="num">Kwota VAT</th>
              <th className="num">Wartość brutto</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, idx) => (
              <tr key={r.id ?? idx}>
                <td>{idx + 1}</td>
                <td>{r.name || <span className="invoice-placeholder">—</span>}</td>
                <td className="num">{r.quantity}</td>
                <td>{r.unit || 'szt.'}</td>
                <td className="num">{formatAmount(r.unit_net_price)}</td>
                <td className="num">{formatAmount(r.net)}</td>
                <td className="num">{r.vat_rate}%</td>
                <td className="num">{formatAmount(r.vat)}</td>
                <td className="num">{formatAmount(r.gross)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="invoice-paper-summary">
        <table className="invoice-paper-table invoice-vat-table">
          <thead>
            <tr>
              <th>Stawka</th>
              <th className="num">Netto</th>
              <th className="num">VAT</th>
              <th className="num">Brutto</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(byRate).map(([rate, s]) => (
              <tr key={rate}>
                <td>{rate}%</td>
                <td className="num">{formatCurrency(s.net)}</td>
                <td className="num">{formatCurrency(s.vat)}</td>
                <td className="num">{formatCurrency(s.gross)}</td>
              </tr>
            ))}
            <tr className="invoice-total-row">
              <td>Razem</td>
              <td className="num">{formatCurrency(sums.net)}</td>
              <td className="num">{formatCurrency(sums.vat)}</td>
              <td className="num">{formatCurrency(sums.gross)}</td>
            </tr>
          </tbody>
        </table>

        <div className="invoice-to-pay">
          <span>Do zapłaty</span>
          <strong>{formatCurrency(sums.gross)}</strong>
          <small>Sposób płatności: {PAYMENT_LABELS[paymentMethod] || paymentMethod}</small>
        </div>
      </div>

      {notes && <p className="invoice-paper-notes">Uwagi: {notes}</p>}
    </article>
  );
}

export { formatAddress };
