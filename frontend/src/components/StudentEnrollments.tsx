import React, { useState } from 'react';
import api from '../api/axios';
import { errorMessage } from '../utils/api';
import Alert, { type Message } from './ui/Alert';
import Button from './ui/Button';
import Modal from './ui/Modal';
import Select from './ui/Select';
import { Trash2 } from 'lucide-react';

interface Props {
  student: any;
  sections: any[];
  terms: any[];
  onClose: () => void;
  onChanged: () => Promise<void>;
}

const STATUSES = [['ACTIVE', 'Active'], ['COMPLETED', 'Completed'], ['DROPPED', 'Withdrawn']];

/** Every class a student has been in, with transfer, status and removal. */
const StudentEnrollments: React.FC<Props> = ({ student, sections, terms, onClose, onChanged }) => {
  const [form, setForm] = useState({ section: '', term: terms.find((t) => t.is_active)?.id.toString() ?? '' });
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const run = async (work: () => Promise<unknown>, success: string) => {
    setIsBusy(true);
    setMessage(null);
    try {
      await work();
      await onChanged();
      setMessage({ kind: 'success', text: success });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to update the enrollment.') });
    } finally {
      setIsBusy(false);
    }
  };

  const update = (id: number, change: object) => run(() => api.patch(`/student-enrollments/${id}/`, change), 'Enrollment updated.');

  return (
    <Modal isOpen onClose={onClose} title={`Classes · ${student.user.first_name} ${student.user.last_name}`} size="lg">
      <div className="space-y-4">
        <Alert message={message} />
        {student.enrollments.length === 0 && <p className="text-sm text-muted-foreground">Not enrolled in any class yet.</p>}
        {student.enrollments.map((e: any) => (
          <div key={e.id} className="grid items-end gap-2 pb-3 border-b sm:grid-cols-[1fr_1fr_1fr_auto]">
            <p className="py-2 text-sm font-medium">{e.term_name}</p>
            <Select aria-label="Class" disabled={isBusy} value={e.section} onChange={(ev) => update(e.id, { section: Number(ev.target.value) })}>
              {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
            <Select aria-label="Status" disabled={isBusy} value={e.status} onChange={(ev) => update(e.id, { status: ev.target.value })}>
              {STATUSES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </Select>
            <Button variant="ghost" className="px-2" title="Remove enrollment" disabled={isBusy} onClick={() => {
              if (window.confirm('Remove this enrollment?')) run(() => api.delete(`/student-enrollments/${e.id}/`), 'Enrollment removed.');
            }}><Trash2 size={14} /></Button>
          </div>
        ))}
        {student.status === 'ACTIVE' && (
          <form
            className="grid items-end gap-3 sm:grid-cols-[1fr_1fr_auto]"
            onSubmit={(ev) => {
              ev.preventDefault();
              run(() => api.post('/student-enrollments/', {
                student: student.id, section: Number(form.section), term: Number(form.term), status: 'ACTIVE',
              }), 'Student enrolled.');
            }}
          >
            <Select label="Term" required value={form.term} onChange={(e) => setForm({ ...form, term: e.target.value })}>
              <option value="">Choose a term...</option>
              {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
            <Select label="Class" required value={form.section} onChange={(e) => setForm({ ...form, section: e.target.value })}>
              <option value="">Choose a class...</option>
              {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
            <Button type="submit" isLoading={isBusy}>Enroll</Button>
          </form>
        )}
      </div>
    </Modal>
  );
};

export default StudentEnrollments;
