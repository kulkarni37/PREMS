import { useState, useEffect, useCallback } from 'react';
import { PiMegaphone, PiPaperPlaneRight, PiArrowsClockwise } from 'react-icons/pi';
import { fetchAdminAnnouncements, createAdminAnnouncement } from '../../services/api';

function formatAnnouncementDate(a) {
  if (a.created_at) {
    try {
      return new Date(a.created_at).toLocaleString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch (e) {}
  }
  return a.date || '—';
}

export default function Announcements() {
  const [announcements, setAnnouncements] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const [title, setTitle] = useState('');
  const [message, setMessage] = useState('');
  const [audience, setAudience] = useState('All Students & Faculty');
  const [publishing, setPublishing] = useState(false);
  const [feedback, setFeedback] = useState(null); // { type: 'success' | 'error', text: string }

  const loadAnnouncements = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const res = await fetchAdminAnnouncements();
      if (res && res.success) {
        setAnnouncements(Array.isArray(res.announcements) ? res.announcements : []);
      } else {
        setLoadError(res?.message || 'Unable to load announcements from database.');
      }
    } catch (err) {
      setLoadError(err?.message || 'Unable to load announcements from database.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnnouncements();
  }, [loadAnnouncements]);

  const handlePublish = async (e) => {
    e.preventDefault();
    if (!title.trim() || !message.trim()) return;

    setFeedback(null);
    try {
      setPublishing(true);
      const savedUser = JSON.parse(localStorage.getItem('prmes_user') || '{}');
      const res = await createAdminAnnouncement({
        title: title.trim(),
        message: message.trim(),
        audience,
        priority: 'Normal',
        email: savedUser.email || '',
      });
      if (res && res.success && res.announcement) {
        setAnnouncements((prev) => [res.announcement, ...prev]);
        setTitle('');
        setMessage('');
        setFeedback({
          type: 'success',
          text: res.message || 'Announcement published and saved to database.',
        });
      } else {
        setFeedback({
          type: 'error',
          text: res?.message || 'Failed to publish announcement.',
        });
      }
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err?.message || 'Failed to save announcement in database.',
      });
    } finally {
      setPublishing(false);
    }
  };

  return (
    <div className="ad-card" id="announcements">
      <div className="ad-card__head">
        <h2 className="ad-card__title">
          <PiMegaphone className="ad-card__title-icon" /> System Announcements Broadcaster
        </h2>
        <span className="sd-welcome-card__status-pill">
          {announcements.length} Published
        </span>
      </div>

      {feedback && (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: feedback.type === 'error' ? 'rgba(255, 98, 89, 0.1)' : 'var(--accent-cyan-soft)',
            border: `1px solid ${feedback.type === 'error' ? '#ff6259' : 'var(--accent-cyan)'}`,
            color: feedback.type === 'error' ? '#ff6259' : 'var(--accent-cyan)',
            fontSize: '13px',
            marginBottom: '16px',
          }}
        >
          {feedback.type === 'error' ? '⚠️ ' : '✓ '}{feedback.text}
        </div>
      )}

      {/* Broadcast Form */}
      <form onSubmit={handlePublish} style={{ padding: '18px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', marginBottom: '22px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '12px', marginBottom: '12px' }}>
          <input
            type="text"
            placeholder="Announcement Title *"
            style={{ padding: '10px 12px', borderRadius: '4px', border: '1px solid var(--border-hairline-strong)', background: 'var(--bg-canvas)', color: 'var(--text-primary)', fontSize: '13.5px' }}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <select
            style={{ padding: '10px 12px', borderRadius: '4px', border: '1px solid var(--border-hairline-strong)', background: 'var(--bg-canvas)', color: 'var(--text-primary)', fontSize: '13.5px' }}
            value={audience}
            onChange={(e) => setAudience(e.target.value)}
          >
            <option value="All Students & Faculty">All Students &amp; Faculty</option>
            <option value="All Students">All Students</option>
            <option value="All Faculty / Guides">All Faculty / Guides</option>
            <option value="Coordinators Only">Coordinators Only</option>
          </select>
        </div>

        <textarea
          rows={3}
          placeholder="Announcement message content..."
          style={{ width: '100%', padding: '10px 12px', borderRadius: '4px', border: '1px solid var(--border-hairline-strong)', background: 'var(--bg-canvas)', color: 'var(--text-primary)', fontSize: '13.5px', marginBottom: '12px', outline: 'none' }}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          required
        />

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
          <button type="submit" className="gd-btn gd-btn-primary" disabled={publishing}>
            <PiPaperPlaneRight /> {publishing ? 'Publishing...' : 'Publish Announcement'}
          </button>
        </div>
      </form>

      {/* Broadcast History */}
      {loading ? (
        <div style={{ padding: '24px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
          Loading published announcements from database...
        </div>
      ) : loadError ? (
        <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.1)', border: '1px solid #ff6259', color: '#ff6259', fontSize: '13px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <span>⚠️ {loadError}</span>
          <button type="button" className="gd-btn gd-btn-outline" style={{ padding: '4px 10px', fontSize: '12px' }} onClick={loadAnnouncements}>
            <PiArrowsClockwise /> Retry
          </button>
        </div>
      ) : announcements.length === 0 ? (
        <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
          No announcements published yet.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {announcements.map((a) => (
            <div key={a.id} className="gd-doc-row" style={{ alignItems: 'flex-start', gap: '12px' }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 700, fontSize: '14.5px', color: 'var(--text-primary)' }}>
                  {a.title}
                </div>
                {a.message && (
                  <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginTop: '4px', lineHeight: 1.45 }}>
                    {a.message}
                  </div>
                )}
                <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '6px' }}>
                  Audience: <strong>{a.audience}</strong> • Published: {formatAnnouncementDate(a)} • By: {a.created_by || 'System Administrator'}
                </div>
              </div>
              <span className="sd-doc-status-pill sd-doc-status-pill--approved" style={{ flexShrink: 0 }}>
                {a.status || 'Published'} ✓
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
