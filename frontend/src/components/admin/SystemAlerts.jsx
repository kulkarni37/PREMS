import { useState, useEffect, useCallback } from 'react';
import { PiWarningCircle, PiCheckCircle, PiArrowsClockwise } from 'react-icons/pi';
import { fetchAdminAlerts } from '../../services/api';

export default function SystemAlerts({ alerts: propAlerts = null, loading: parentLoading = false, error: parentError = '' }) {
  const [localAlerts, setLocalAlerts] = useState([]);
  const [localLoading, setLocalLoading] = useState(false);
  const [localError, setLocalError] = useState('');

  const usesParentData = propAlerts !== null;

  const loadAlerts = useCallback(async () => {
    if (usesParentData) return;
    setLocalLoading(true);
    setLocalError('');
    try {
      const res = await fetchAdminAlerts();
      if (res && res.success) {
        setLocalAlerts(Array.isArray(res.alerts) ? res.alerts : []);
      } else {
        setLocalError(res?.message || 'Unable to load system alerts from the server.');
      }
    } catch (err) {
      setLocalError(err?.message || 'Unable to load system alerts from the server.');
    } finally {
      setLocalLoading(false);
    }
  }, [usesParentData]);

  useEffect(() => {
    if (!usesParentData) {
      loadAlerts();
    }
  }, [usesParentData, loadAlerts]);

  const list = usesParentData ? (Array.isArray(propAlerts) ? propAlerts : []) : localAlerts;
  const isLoading = usesParentData ? parentLoading : localLoading;
  const errorMessage = usesParentData ? parentError : localError;

  return (
    <div className="ad-card">
      <div className="ad-card__head">
        <h2 className="ad-card__title">
          <PiWarningCircle
            className="ad-card__title-icon"
            style={{ color: errorMessage ? '#ff6259' : list.length > 0 ? 'var(--accent-amber)' : '#2dd478' }}
          />{' '}
          System Alerts &amp; Security Escalations
        </h2>
        {!isLoading && !errorMessage && list.length > 0 && (
          <span className="sd-urgency-pill sd-urgency-pill--approaching">
            {list.length} System Flag{list.length === 1 ? '' : 's'}
          </span>
        )}
      </div>

      {isLoading ? (
        <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
          Checking live database alerts...
        </div>
      ) : errorMessage ? (
        <div style={{ padding: '16px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.1)', border: '1px solid #ff6259', color: '#ff6259', fontSize: '13px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <span>⚠️ {errorMessage}</span>
          {!usesParentData && (
            <button type="button" className="gd-btn gd-btn-outline" style={{ padding: '4px 10px', fontSize: '12px' }} onClick={loadAlerts}>
              <PiArrowsClockwise /> Retry
            </button>
          )}
        </div>
      ) : list.length === 0 ? (
        <div className="gd-empty-state">
          <div className="gd-empty-state__icon" style={{ color: '#2dd478', background: 'rgba(45, 212, 120, 0.12)' }}>
            <PiCheckCircle />
          </div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '17px', fontWeight: 600, margin: 0 }}>
            No active system alerts.
          </h3>
          <p style={{ fontSize: '13.5px', color: 'var(--text-secondary)', margin: 0 }}>
            All verified guide allocations, faculty accounts, review deadlines, and document submissions are in good standing.
          </p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {list.map((a) => (
            <div key={a.id} className="gd-doc-row">
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <PiWarningCircle style={{ fontSize: 20, flexShrink: 0, color: a.priority === 'Critical' ? '#ff6259' : 'var(--accent-amber)' }} />
                <span style={{ fontSize: '13.5px', fontWeight: 600, color: 'var(--text-primary)' }}>
                  {a.text}
                </span>
              </div>

              <span className={`sd-urgency-pill ${a.priority === 'Critical' ? 'sd-urgency-pill--overdue' : a.priority === 'Normal' ? 'sd-urgency-pill--normal' : 'sd-urgency-pill--approaching'}`}>
                {a.priority}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
