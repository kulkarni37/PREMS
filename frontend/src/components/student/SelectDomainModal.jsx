import { useState } from 'react';
import { motion } from 'framer-motion';
import { PiX, PiGridFour, PiCheckCircle } from 'react-icons/pi';
import { selectStudentDomain } from '../../services/api';
import { FIXED_PROJECT_DOMAINS } from '../../constants/domains';

export default function SelectDomainModal({ isOpen, onClose, currentDomain, onDomainSelected, user, team }) {
  const [selected, setSelected] = useState(currentDomain || FIXED_PROJECT_DOMAINS[0]);
  const [submitting, setSubmitting] = useState(false);

  if (!isOpen) return null;

  const DOMAINS = FIXED_PROJECT_DOMAINS.map(d => ({
    title: d,
    desc: `Specialized project domain for final year evaluation: ${d}`
  }));

  const handleSubmit = async () => {
    try {
      setSubmitting(true);
      const res = await selectStudentDomain({
        domain: selected,
        teamId: team?.team_id,
        leaderEmail: user?.email || user?.student_id || user?.usn,
        user_id: user?.id
      });
      if (res && res.message) {
        alert(res.message);
      }
    } catch (err) {
      alert(err?.message || 'Failed to select domain.');
    } finally {
      setSubmitting(false);
      onDomainSelected(selected);
      onClose();
    }
  };

  return (
    <div className="sd-modal-backdrop" onClick={onClose}>
      <motion.div
        className="sd-modal"
        style={{ maxWidth: 640 }}
        initial={{ opacity: 0, scale: 0.92, y: 20 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.92, y: 20 }}
        onClick={(e) => e.stopPropagation()}
      >
        <button className="sd-modal__close" onClick={onClose}>
          <PiX />
        </button>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px' }}>
          <PiGridFour style={{ color: 'var(--accent-cyan)', fontSize: '26px' }} />
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, margin: 0 }}>
            Select Project Domain
          </h3>
        </div>
        <p style={{ fontSize: '13.5px', color: 'var(--text-secondary)', marginBottom: '20px' }}>
          Select the domain that best describes your project. The system will match your project with a specialized faculty guide.
        </p>

        <div className="sd-domain-grid" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: '24px' }}>
          {DOMAINS.map((d) => {
            const isSelected = selected === d.title;
            return (
              <div
                key={d.title}
                className={`sd-domain-card-option ${isSelected ? 'sd-domain-card-option--selected' : ''}`}
                onClick={() => setSelected(d.title)}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <span className="sd-domain-title">{d.title}</span>
                  {isSelected && <PiCheckCircle style={{ color: 'var(--accent-cyan)', fontSize: '18px' }} />}
                </div>
                <p style={{ fontSize: '12px', color: 'var(--text-secondary)', margin: 0, lineHeight: 1.4 }}>
                  {d.desc}
                </p>
              </div>
            );
          })}
        </div>

        <div style={{ display: 'flex', gap: '12px' }}>
          <button className="sd-btn sd-btn-outline" style={{ flex: 1 }} onClick={onClose}>
            Cancel
          </button>
          <button className="sd-btn sd-btn-primary" style={{ flex: 1 }} onClick={handleSubmit} disabled={submitting}>
            {submitting ? 'Saving...' : 'Confirm Domain Selection'}
          </button>
        </div>
      </motion.div>
    </div>
  );
}
