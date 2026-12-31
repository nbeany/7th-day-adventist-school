import React, { useEffect, useState } from 'react';
import api from '../api/axios';
import { errorMessage } from '../utils/api';
import Alert, { type Message } from './ui/Alert';
import Button from './ui/Button';
import Modal from './ui/Modal';
import Select from './ui/Select';

interface Props {
  section: any;
  sections: any[];
  terms: any[];
  onClose: () => void;
}

const DECISIONS = [['PROMOTED', 'Promote'], ['REPEATED', 'Repeat the year'], ['GRADUATED', 'Graduate']];

/** Year-end: the pass rules suggest an outcome per student, a person confirms. */
const PromoteClass: React.FC<Props> = ({ section, sections, terms, onClose }) => {
  const [preview, setPreview] = useState<any>(null);
  const [decisions, setDecisions] = useState<Record<number, string>>({});
  const [target, setTarget] = useState({ to_term_id: '', to_section_id: '', repeat_section_id: section.id.toString() });
  const [isBusy, setIsBusy] = useState(false);
  const [isDone, setIsDone] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  useEffect(() => {
    api.get(`/student-enrollments/promotion_preview/?section_id=${section.id}`)
      .then((res) => {
        setPreview(res.data);
        setDecisions(Object.fromEntries(res.data.students.map((s: any) => [s.student_id, s.suggested ?? ''])));
      })
      .catch((error) => setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load the class.') }));
  }, [section.id]);

  const undecided = Object.values(decisions).filter((d) => !d).length;
  const laterTerms = terms.filter((t) => t.academic_year_name > (preview?.academic_year ?? ''));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!window.confirm(`Close ${preview.academic_year} for ${section.name}?${undecided ? ` ${undecided} undecided student(s) will be left where they are.` : ''}`)) return;
    setIsBusy(true);
    setMessage(null);
    try {
      const res = await api.post('/student-enrollments/promote/', {
        from_section_id: section.id,
        to_term_id: Number(target.to_term_id),
        to_section_id: target.to_section_id ? Number(target.to_section_id) : null,
        repeat_section_id: Number(target.repeat_section_id),
        decisions: Object.fromEntries(Object.entries(decisions).filter(([, d]) => d)),
      });
      setMessage({ kind: 'success', text: res.data.message });
      setIsDone(true);
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to promote the class.') });
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Modal isOpen onClose={onClose} title={`Year-end · ${section.name}`} size="lg">
      <form onSubmit={submit} className="space-y-4">
        <Alert message={message} />
        {preview && preview.students.length === 0 && <p className="text-sm text-muted-foreground">This class has no active students.</p>}
        {preview && preview.students.length > 0 && !isDone && (
          <>
            <p className="text-sm text-muted-foreground">
              Results for {preview.academic_year}. Suggestions follow the pass mark in Settings; students with a missing result need your decision.
              Attendance and grades stay with the old class.
            </p>
            <div className="overflow-x-auto border rounded-lg max-h-72">
              <table className="w-full text-sm text-left">
                <thead className="sticky top-0 border-b bg-muted text-muted-foreground">
                  <tr><th className="px-3 py-2">Student</th><th className="px-3 py-2">Yearly average</th><th className="px-3 py-2">Failed subjects</th><th className="px-3 py-2">Decision</th></tr>
                </thead>
                <tbody>
                  {preview.students.map((s: any) => (
                    <tr key={s.student_id} className="border-b last:border-b-0">
                      <td className="px-3 py-2 font-medium">{s.student_name}</td>
                      <td className="px-3 py-2">{s.complete ? `${s.average}%` : 'Incomplete'}</td>
                      <td className="px-3 py-2 text-muted-foreground">{s.failed_subjects.join(', ') || '—'}</td>
                      <td className="px-3 py-2">
                        <Select aria-label={`Decision for ${s.student_name}`} value={decisions[s.student_id]} onChange={(e) => setDecisions({ ...decisions, [s.student_id]: e.target.value })}>
                          <option value="">Undecided</option>
                          {DECISIONS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                        </Select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <Select label="New term" required value={target.to_term_id} onChange={(e) => setTarget({ ...target, to_term_id: e.target.value })}>
                <option value="">Select term...</option>
                {laterTerms.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.academic_year_name})</option>)}
              </Select>
              <Select label="Promoted students go to" required={Object.values(decisions).includes('PROMOTED')} value={target.to_section_id} onChange={(e) => setTarget({ ...target, to_section_id: e.target.value })}>
                <option value="">Select class...</option>
                {sections.filter((s) => s.id !== section.id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </Select>
              <Select label="Repeating students go to" value={target.repeat_section_id} onChange={(e) => setTarget({ ...target, repeat_section_id: e.target.value })}>
                {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </Select>
            </div>
            {laterTerms.length === 0 && <p className="text-sm text-muted-foreground">Create next year's first term before closing this year.</p>}
          </>
        )}
        <div className="flex justify-end gap-3">
          <Button type="button" variant="ghost" onClick={onClose}>Close</Button>
          {!isDone && <Button type="submit" isLoading={isBusy} disabled={!preview?.students.length || undecided === preview.students.length}>Confirm</Button>}
        </div>
      </form>
    </Modal>
  );
};

export default PromoteClass;
