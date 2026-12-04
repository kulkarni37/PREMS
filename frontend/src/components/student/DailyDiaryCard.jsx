import { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { PiBookBookmark, PiPlusBold, PiPencilSimple, PiTrash, PiX, PiWarningCircle } from 'react-icons/pi';
import { fetchStudentDiary, createDiaryEntry, updateDiaryEntry, deleteDiaryEntry, getProfilePhotoUrl } from '../../services/api';

export default function DailyDiaryCard({ user, onDiaryUpdated }) {
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editingEntry, setEditingEntry] = useState(null);
  const [entryToDelete, setEntryToDelete] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const modalBodyRef = useRef(null);

  // Form states
  const todayStr = new Date().toISOString().split('T')[0];
  const [entryDate, setEntryDate] = useState(todayStr);
  const [category, setCategory] = useState('Frontend Development');
  const [description, setDescription] = useState('');
  const [hours, setHours] = useState(4);
  const [challenges, setChallenges] = useState('');
  const [tomorrowPlan, setTomorrowPlan] = useState('');
  const [status, setStatus] = useState('Completed');

  const CATEGORIES = [
    'Research',
    'Frontend Development',
    'Backend Development',
    'Database',
    'AI/ML',
    'Documentation',
    'Testing',
    'UI/UX',
    'Project Management',
    'Other'
  ];

  const STATUSES = ['Completed', 'In Progress', 'Blocked'];

  const loadEntries = async () => {
    setLoading(true);
    const res = await fetchStudentDiary(user?.email, user?.id);
    if (res && res.success) {
      setEntries(res.entries || []);
    }
    setLoading(false);
  };

  useEffect(() => {
    loadEntries();
  }, [user]);

  // Prevent background page scrolling while diary modal or delete confirmation is open
  useEffect(() => {
    if ((!showModal && !entryToDelete) || typeof document === 'undefined') return;
    const prevBodyOverflow = document.body.style.overflow;
    const prevHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';

    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && !submitting) {
        setShowModal(false);
        setEntryToDelete(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown);

    return () => {
      document.body.style.overflow = prevBodyOverflow;
      document.documentElement.style.overflow = prevHtmlOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [showModal, entryToDelete, submitting]);

  // Scroll body to top when an error appears so user immediately sees it
  useEffect(() => {
    if (errorMsg && modalBodyRef.current) {
      modalBodyRef.current.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }, [errorMsg]);

  const handleOpenAdd = () => {
    setEditingEntry(null);
    setEntryDate(todayStr);
    setCategory('Frontend Development');
    setDescription('');
    setHours(4);
    setChallenges('');
    setTomorrowPlan('');
    setStatus('Completed');
    setErrorMsg('');
    setShowModal(true);
  };

  const handleOpenEdit = (entry) => {
    setEditingEntry(entry);
    setEntryDate(entry.date || todayStr);
    setCategory(entry.work_category || 'Other');
    setDescription(entry.work_description || '');
    setHours(entry.hours_worked || 1);
    setChallenges(entry.challenges || '');
    setTomorrowPlan(entry.tomorrow_plan || '');
    setStatus(entry.status || 'Completed');
    setErrorMsg('');
    setShowModal(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;

    setErrorMsg('');
    setSuccessMsg('');

    if (!entryDate) {
      setErrorMsg('Please select a valid entry date.');
      return;
    }
    if (!description.trim()) {
      setErrorMsg("Please describe today's work completed.");
      return;
    }
    const parsedHours = Number(hours);
    if (Number.isNaN(parsedHours) || parsedHours < 0.5 || parsedHours > 16) {
      setErrorMsg('Hours worked must be between 0.5 and 16.');
      return;
    }

    const payload = {
      user_email: user?.email,
      date: entryDate,
      work_category: category,
      work_description: description.trim(),
      hours_worked: parsedHours,
      challenges: challenges.trim(),
      tomorrow_plan: tomorrowPlan.trim(),
      status
    };

    try {
      setSubmitting(true);
      if (editingEntry) {
        const res = await updateDiaryEntry(editingEntry.id, payload);
        if (res && res.success) {
          setSuccessMsg(res.message || 'Diary entry updated successfully!');
          setShowModal(false);
          await loadEntries();
          if (onDiaryUpdated) onDiaryUpdated();
        } else {
          setErrorMsg(res?.message || 'Failed to update diary entry.');
        }
      } else {
        const res = await createDiaryEntry(payload);
        if (res && res.success) {
          setSuccessMsg(res.message || "Today's diary entry saved successfully!");
          setShowModal(false);
          await loadEntries();
          if (onDiaryUpdated) onDiaryUpdated();
        } else {
          setErrorMsg(res?.message || 'Failed to save diary entry.');
        }
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Failed to save diary entry with server.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!entryToDelete || submitting) return;
    try {
      setSubmitting(true);
      const res = await deleteDiaryEntry(entryToDelete.id, user?.email);
      if (res && res.success) {
        setSuccessMsg('Diary entry deleted.');
        setEntryToDelete(null);
        await loadEntries();
        if (onDiaryUpdated) onDiaryUpdated();
      } else {
        setErrorMsg(res?.message || 'Failed to delete diary entry.');
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Failed to delete diary entry.');
    } finally {
      setSubmitting(false);
    }
  };

  const diaryFormModal = showModal && typeof document !== 'undefined'
    ? createPortal(
        <AnimatePresence>
          <div className="sd-diary-backdrop" onClick={() => !submitting && setShowModal(false)}>
            <motion.div
              className="sd-modal sd-diary-modal"
              role="dialog"
              aria-modal="true"
              aria-labelledby="diary-modal-title"
              initial={{ opacity: 0, scale: 0.94, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 16 }}
              onClick={(e) => e.stopPropagation()}
            >
              {/* Fixed Modal Header */}
              <div className="sd-diary-modal__header">
                <button
                  type="button"
                  className="sd-modal__close"
                  onClick={() => !submitting && setShowModal(false)}
                  disabled={submitting}
                  aria-label="Close diary modal"
                >
                  <PiX />
                </button>

                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', paddingRight: '32px' }}>
                  <PiBookBookmark style={{ color: 'var(--accent-cyan)', fontSize: '24px', flexShrink: 0 }} />
                  <h3 id="diary-modal-title" style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, margin: 0 }}>
                    {editingEntry ? 'Edit Diary Entry' : 'Add Daily Diary Entry'}
                  </h3>
                </div>
              </div>

              {/* Form wrapping scrollable body + sticky/fixed footer */}
              <form className="sd-diary-modal__form" onSubmit={handleSubmit} noValidate>
                <div ref={modalBodyRef} className="sd-diary-modal__body">
                  {errorMsg && (
                    <div
                      role="alert"
                      style={{
                        padding: '10px 14px',
                        borderRadius: 'var(--radius-sm)',
                        background: 'rgba(255, 98, 89, 0.12)',
                        border: '1px solid rgba(255, 98, 89, 0.3)',
                        color: '#ff6259',
                        fontSize: '13px'
                      }}
                    >
                      ⚠️ {errorMsg}
                    </div>
                  )}

                  <div className="sd-diary-grid-2">
                    <div>
                      <label htmlFor="diary-date" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                        Date *
                      </label>
                      <input
                        id="diary-date"
                        type="date"
                        className="register-input"
                        style={{ width: '100%', padding: '8px 10px' }}
                        value={entryDate}
                        onChange={(e) => setEntryDate(e.target.value)}
                        disabled={submitting}
                        required
                      />
                    </div>

                    <div>
                      <label htmlFor="diary-category" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                        Work Category *
                      </label>
                      <select
                        id="diary-category"
                        className="register-input"
                        style={{ width: '100%', padding: '8px 10px', background: 'var(--bg-surface)' }}
                        value={category}
                        onChange={(e) => setCategory(e.target.value)}
                        disabled={submitting}
                      >
                        {CATEGORIES.map((cat) => (
                          <option key={cat} value={cat}>{cat}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <label htmlFor="diary-description" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                      Today&apos;s Work Completed *
                    </label>
                    <textarea
                      id="diary-description"
                      className="register-input"
                      rows={3}
                      style={{ width: '100%', padding: '10px', resize: 'vertical' }}
                      placeholder="Describe what tasks, code, or modules you worked on today..."
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      disabled={submitting}
                      required
                    />
                  </div>

                  <div className="sd-diary-grid-2">
                    <div>
                      <label htmlFor="diary-hours" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                        Hours Worked *
                      </label>
                      <input
                        id="diary-hours"
                        type="number"
                        min="0.5"
                        max="16"
                        step="0.5"
                        className="register-input"
                        style={{ width: '100%', padding: '8px 10px' }}
                        value={hours}
                        onChange={(e) => setHours(e.target.value)}
                        disabled={submitting}
                        required
                      />
                    </div>

                    <div>
                      <label htmlFor="diary-status" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                        Status *
                      </label>
                      <select
                        id="diary-status"
                        className="register-input"
                        style={{ width: '100%', padding: '8px 10px', background: 'var(--bg-surface)' }}
                        value={status}
                        onChange={(e) => setStatus(e.target.value)}
                        disabled={submitting}
                      >
                        {STATUSES.map((st) => (
                          <option key={st} value={st}>{st}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <label htmlFor="diary-challenges" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                      Challenges / Blockers (Optional)
                    </label>
                    <input
                      id="diary-challenges"
                      type="text"
                      className="register-input"
                      style={{ width: '100%', padding: '8px 10px' }}
                      placeholder="Any issues, bugs, or waiting dependencies..."
                      value={challenges}
                      onChange={(e) => setChallenges(e.target.value)}
                      disabled={submitting}
                    />
                  </div>

                  <div>
                    <label htmlFor="diary-tomorrow" style={{ display: 'block', marginBottom: '4px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                      Tomorrow&apos;s Plan (Optional)
                    </label>
                    <input
                      id="diary-tomorrow"
                      type="text"
                      className="register-input"
                      style={{ width: '100%', padding: '8px 10px' }}
                      placeholder="What do you plan to complete next?"
                      value={tomorrowPlan}
                      onChange={(e) => setTomorrowPlan(e.target.value)}
                      disabled={submitting}
                    />
                  </div>
                </div>

                {/* Fixed Modal Footer (Always Visible) */}
                <div className="sd-diary-modal__footer">
                  <button
                    type="button"
                    className="sd-btn sd-btn-outline"
                    style={{ flex: 1 }}
                    onClick={() => setShowModal(false)}
                    disabled={submitting}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="sd-btn sd-btn-primary"
                    style={{
                      flex: 1,
                      opacity: submitting ? 0.7 : 1,
                      cursor: submitting ? 'not-allowed' : 'pointer'
                    }}
                    disabled={submitting}
                  >
                    {submitting
                      ? editingEntry
                        ? 'Updating...'
                        : 'Submitting...'
                      : editingEntry
                      ? 'Update Entry'
                      : 'Submit Entry'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        </AnimatePresence>,
        document.body
      )
    : null;

  const deleteConfirmModal = entryToDelete && typeof document !== 'undefined'
    ? createPortal(
        <AnimatePresence>
          <div className="sd-diary-backdrop" onClick={() => !submitting && setEntryToDelete(null)}>
            <motion.div
              className="sd-modal"
              style={{ maxWidth: 440, zIndex: 9995 }}
              initial={{ opacity: 0, scale: 0.94, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 16 }}
              onClick={(e) => e.stopPropagation()}
            >
              <button
                type="button"
                className="sd-modal__close"
                onClick={() => !submitting && setEntryToDelete(null)}
                disabled={submitting}
              >
                <PiX />
              </button>

              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '14px' }}>
                <PiWarningCircle style={{ color: '#ff6259', fontSize: '26px' }} />
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, margin: 0 }}>
                  Delete Diary Entry?
                </h3>
              </div>

              <p style={{ fontSize: '14px', color: 'var(--text-secondary)', lineHeight: 1.6, marginBottom: '20px' }}>
                Are you sure you want to delete the diary entry for <strong>{entryToDelete.date}</strong> ({entryToDelete.work_category})?
              </p>

              <div style={{ display: 'flex', gap: '12px' }}>
                <button
                  type="button"
                  className="sd-btn sd-btn-outline"
                  style={{ flex: 1 }}
                  onClick={() => setEntryToDelete(null)}
                  disabled={submitting}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="sd-btn"
                  style={{ flex: 1, background: '#ff6259', color: '#fff', border: 'none' }}
                  onClick={handleDelete}
                  disabled={submitting}
                >
                  {submitting ? 'Deleting...' : 'Delete Entry'}
                </button>
              </div>
            </motion.div>
          </div>
        </AnimatePresence>,
        document.body
      )
    : null;

  return (
    <div className="sd-card" id="diary">
      <div className="sd-card__head">
        <h2 className="sd-card__title">
          <PiBookBookmark className="sd-card__title-icon" /> Daily Project Work Diary
        </h2>
        <motion.button
          className="sd-btn sd-btn-primary"
          onClick={handleOpenAdd}
          whileHover={{ y: -2 }}
          whileTap={{ scale: 0.98 }}
        >
          <PiPlusBold /> Add Today&apos;s Entry
        </motion.button>
      </div>

      {successMsg && (
        <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--accent-cyan-soft)', border: '1px solid var(--accent-cyan)', color: 'var(--accent-cyan)', fontSize: '13px', marginBottom: '16px' }}>
          ✓ {successMsg}
        </div>
      )}

      {loading ? (
        <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
          Loading daily diary entries...
        </div>
      ) : entries.length === 0 ? (
        <div className="sd-empty-state">
          <div className="sd-empty-state__icon">
            <PiBookBookmark />
          </div>
          <h3 className="sd-empty-state__title">No daily diary entries recorded yet.</h3>
          <p className="sd-empty-state__sub">
            Log your individual daily contribution, progress, challenges, and hours spent on the PRMES project.
          </p>
          <button className="sd-btn sd-btn-primary" onClick={handleOpenAdd}>
            <PiPlusBold /> Add First Entry
          </button>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          {entries.map((entry) => {
            const isAuthor = Boolean(
              user && (
                entry.student_id === user.id ||
                (entry.student_email && user.email && entry.student_email.toLowerCase() === user.email.toLowerCase()) ||
                (entry.student_usn && user.usn && entry.student_usn.toUpperCase() === user.usn.toUpperCase())
              )
            );

            const authorRole = entry.student_role || (entry.student_name && entry.student_name.includes('Leader') ? 'TEAM LEADER' : 'TEAM MEMBER');
            const isLeaderRole = authorRole === 'TEAM LEADER';

            return (
              <div
                key={entry.id}
                style={{
                  padding: '16px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-hairline)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '12px'
                }}
              >
                {/* 1. Author Header & Metadata Bar */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    <div className="sd-avatar" style={{ width: 38, height: 38, fontSize: 15, overflow: 'hidden' }}>
                      {entry.profile_photo ? (
                        <img
                          src={getProfilePhotoUrl(entry.profile_photo)}
                          alt={entry.student_name || 'Author'}
                          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                        />
                      ) : (
                        entry.student_name ? entry.student_name.charAt(0).toUpperCase() : 'S'
                      )}
                    </div>

                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <span style={{ fontWeight: 700, fontSize: '14.5px', color: 'var(--text-primary)' }}>
                          {entry.student_name || 'Team Student'}
                        </span>
                        <span className={`sd-role-badge ${isLeaderRole ? 'sd-role-badge--leader' : 'sd-role-badge--member'}`}>
                          {isLeaderRole ? 'TEAM LEADER' : 'TEAM MEMBER'}
                        </span>
                      </div>
                      {entry.student_usn && (
                        <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', marginTop: '2px' }}>
                          USN: {entry.student_usn}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Category & Work Duration Pill */}
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                    <span className="sd-doc-status-pill sd-doc-status-pill--approved" style={{ fontFamily: 'var(--font-mono)', fontSize: '11px' }}>
                      {entry.work_category}
                    </span>
                    <span style={{ fontSize: '12.5px', color: 'var(--text-secondary)', fontWeight: 600 }}>
                      {entry.date} • {entry.hours_worked} {entry.hours_worked === 1 ? 'hour' : 'hours'}
                    </span>
                  </div>
                </div>

                {/* 2. Today's Work Description */}
                <div style={{ fontSize: '13.5px', color: 'var(--text-primary)', lineHeight: 1.6, whiteSpace: 'pre-wrap', background: 'var(--bg-canvas)', padding: '12px 14px', borderRadius: '4px', border: '1px solid var(--border-hairline)' }}>
                  <strong style={{ color: 'var(--accent-cyan)' }}>Today&apos;s Work:</strong> {entry.work_description}
                </div>

                {/* Challenges / Blockers */}
                {entry.challenges && (
                  <div style={{ fontSize: '12.5px', color: '#ff9f43', background: 'rgba(255, 159, 67, 0.08)', padding: '8px 12px', borderRadius: '4px', border: '1px solid rgba(255, 159, 67, 0.2)' }}>
                    ⚠️ <strong>Challenges / Blockers:</strong> {entry.challenges}
                  </div>
                )}

                {/* Tomorrow's Plan */}
                {entry.tomorrow_plan && (
                  <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)', background: 'var(--bg-canvas)', padding: '8px 12px', borderRadius: '4px', border: '1px solid var(--border-hairline)' }}>
                    🎯 <strong>Tomorrow&apos;s Plan:</strong> {entry.tomorrow_plan}
                  </div>
                )}

                {/* 3. Footer: Status Pill + Author-Only Action Controls */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '4px' }}>
                  <span className={`sd-urgency-pill ${entry.status === 'Completed' ? 'sd-doc-status-pill--approved' : entry.status === 'Blocked' ? 'sd-urgency-pill--overdue' : 'sd-urgency-pill--approaching'}`}>
                    {entry.status}
                  </span>

                  {/* Edit / Delete available strictly ONLY for entry author */}
                  {isAuthor && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <button
                        className="sd-btn sd-btn-outline"
                        style={{ padding: '4px 10px', fontSize: '11.5px' }}
                        onClick={() => handleOpenEdit(entry)}
                        title="Edit My Diary Entry"
                      >
                        <PiPencilSimple /> Edit
                      </button>
                      <button
                        className="sd-btn sd-btn-outline"
                        style={{ padding: '4px 10px', fontSize: '11.5px', color: '#ff6259', borderColor: 'rgba(255, 98, 89, 0.4)' }}
                        onClick={() => setEntryToDelete(entry)}
                        title="Delete My Diary Entry"
                      >
                        <PiTrash /> Delete
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {diaryFormModal}
      {deleteConfirmModal}
    </div>
  );
}
