import { PiDatabase, PiEnvelopeSimple, PiLock, PiHardDrive, PiCpu } from 'react-icons/pi';

export default function SystemHealth({ health, loading = false, error = '' }) {
  const getIcon = (name) => {
    if (name.includes('Database')) return <PiDatabase />;
    if (name.includes('SMTP')) return <PiEnvelopeSimple />;
    if (name.includes('Auth')) return <PiLock />;
    if (name.includes('Storage')) return <PiHardDrive />;
    return <PiCpu />;
  };

  const list = Array.isArray(health)
    ? health.map((h) => ({ ...h, icon: getIcon(h.name || '') }))
    : [];

  const operationalCount = list.filter((s) => s.ok !== false).length;
  const allOk = list.length > 0 && operationalCount === list.length;

  return (
    <div className="ad-card" id="health">
      <div className="ad-card__head">
        <h2 className="ad-card__title">
          <PiCpu className="ad-card__title-icon" /> System Architecture Health Monitoring
        </h2>
        {!loading && !error && list.length > 0 && (
          <span className="ad-health-badge">
            <span className="ad-health-dot" style={{ background: allOk ? '#2dd478' : 'var(--accent-amber)' }} />
            {operationalCount} / {list.length} Operational
          </span>
        )}
      </div>

      {loading ? (
        <div style={{ padding: '20px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px', fontFamily: 'var(--font-mono)' }}>
          Probing backend architecture and database health...
        </div>
      ) : error ? (
        <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.1)', border: '1px solid #ff6259', color: '#ff6259', fontSize: '13px' }}>
          ⚠️ {error}
        </div>
      ) : list.length === 0 ? (
        <div style={{ padding: '20px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px', fontFamily: 'var(--font-mono)' }}>
          No system health telemetry available.
        </div>
      ) : (
        <div className="ad-health-grid">
          {list.map((s) => (
            <div key={s.name} className="ad-health-card">
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: 20, color: 'var(--accent-cyan)' }}>{s.icon}</span>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '13px' }}>{s.name}</div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10.5px', color: 'var(--text-muted)' }}>
                    Check: {s.ping || '—'}
                  </div>
                </div>
              </div>
              <span style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: s.ok !== false ? '#2dd478' : '#ff6259', fontWeight: 600 }}>
                ● {s.status}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
