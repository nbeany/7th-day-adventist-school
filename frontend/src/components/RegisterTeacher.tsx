import React, { useState } from 'react';
import { errorMessage } from '../utils/api';
import { register } from '../utils/register';
import CourseFields, { EMPTY_COURSE } from './CourseFields';
import NewAccounts, { type Account } from './NewAccounts';
import Alert from './ui/Alert';
import Button from './ui/Button';
import Input from './ui/Input';
import Modal from './ui/Modal';
import Select from './ui/Select';
import { Plus } from 'lucide-react';

const EMPTY = { first_name: '', last_name: '', phone_number: '', email: '', homeroom_id: '' };

interface Props {
  subjects: any[];
  sections: any[];
  onClose: () => void;
  onRegistered: () => void;
}

/** A new teacher with their homeroom class and courses, saved in one step. */
const RegisterTeacher: React.FC<Props> = ({ subjects, sections, onClose, onRegistered }) => {
  const [form, setForm] = useState(EMPTY);
  const [courses, setCourses] = useState([{ key: 0, value: EMPTY_COURSE }]);
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');
  const set = (change: Partial<typeof EMPTY>) => setForm((prev) => ({ ...prev, ...change }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (courses.some((c) => c.value.sections.length === 0)) {
      setError('Tick at least one class for each subject, or remove the subject.');
      return;
    }
    setIsSaving(true);
    setError('');
    try {
      const result = await register('/teachers/', {
        ...form,
        homeroom_id: form.homeroom_id ? Number(form.homeroom_id) : null,
        courses: courses.map((c) => ({ subject_id: Number(c.value.subject), section_ids: c.value.sections })),
      });
      if (result) {
        setAccounts(result.accounts);
        onRegistered();
      }
    } catch (err) {
      setError(errorMessage(err, 'Failed to register the teacher.'));
    } finally {
      setIsSaving(false);
    }
  };

  if (accounts) {
    return (
      <Modal isOpen onClose={onClose} title="Teacher Registered">
        <NewAccounts message={`${form.first_name} ${form.last_name} is registered.`} accounts={accounts} onDone={onClose} />
      </Modal>
    );
  }

  return (
    <Modal isOpen onClose={onClose} title="Register Teacher" size="lg">
      <form onSubmit={submit} className="space-y-6">
        <section className="space-y-3">
          <h3 className="font-semibold">1. Teacher</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="First name *" required value={form.first_name} onChange={(e) => set({ first_name: e.target.value })} />
            <Input label="Last name *" required value={form.last_name} onChange={(e) => set({ last_name: e.target.value })} />
            <Input label="Phone number" type="tel" placeholder="0911 22 33 44" value={form.phone_number} onChange={(e) => set({ phone_number: e.target.value })} />
            <Input label="Email" type="email" value={form.email} onChange={(e) => set({ email: e.target.value })} />
          </div>
        </section>
        <section className="pt-4 space-y-4 border-t">
          <h3 className="font-semibold">2. Classes</h3>
          <Select label="Homeroom class (marks its daily attendance)" value={form.homeroom_id} onChange={(e) => set({ homeroom_id: e.target.value })}>
            <option value="">None</option>
            {sections.map((s) => <option key={s.id} value={s.id}>{s.name}{s.homeroom_teacher_name ? ` (now ${s.homeroom_teacher_name})` : ''}</option>)}
          </Select>
          {courses.map((c) => (
            <div key={c.key} className="p-3 border rounded-lg sm:p-4">
              <CourseFields value={c.value} subjects={subjects} sections={sections} onChange={(value) => setCourses((prev) => prev.map((x) => (x.key === c.key ? { ...x, value } : x)))} />
              <div className="mt-2 text-right">
                <button type="button" className="text-xs underline text-muted-foreground" onClick={() => setCourses(courses.filter((x) => x.key !== c.key))}>Remove subject</button>
              </div>
            </div>
          ))}
          <Button type="button" variant="outline" size="sm" onClick={() => setCourses([...courses, { key: Math.max(-1, ...courses.map((c) => c.key)) + 1, value: EMPTY_COURSE }])}>
            <Plus size={14} /> {courses.length ? 'Add another subject' : 'Add a subject'}
          </Button>
        </section>
        <Alert message={error ? { kind: 'error', text: error } : null} />
        <div className="flex items-center justify-between gap-3 pt-4 border-t">
          <p className="text-xs text-muted-foreground">The username and password are created for you.</p>
          <div className="flex gap-3">
            <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
            <Button type="submit" isLoading={isSaving}>Register</Button>
          </div>
        </div>
      </form>
    </Modal>
  );
};

export default RegisterTeacher;
