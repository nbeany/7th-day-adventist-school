import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { errorMessage } from '../utils/api';
import { register } from '../utils/register';
import GuardianFields, { EMPTY_GUARDIAN, guardianPayload, type GuardianInput } from './GuardianFields';
import NewAccounts, { type Account } from './NewAccounts';
import Alert from './ui/Alert';
import Button from './ui/Button';
import Input from './ui/Input';
import Modal from './ui/Modal';
import Select from './ui/Select';
import { Plus } from 'lucide-react';

const EMPTY_STUDENT = { first_name: '', last_name: '', gender: '', date_of_birth: '', section_id: '', address: '', medical_notes: '' };

interface Props {
  sections: any[];
  terms: any[];
  onClose: () => void;
  onRegistered: () => void;
}

/** A new student with their class and guardians, saved in one step. */
const RegisterStudent: React.FC<Props> = ({ sections, terms, onClose, onRegistered }) => {
  const navigate = useNavigate();
  const [student, setStudent] = useState(EMPTY_STUDENT);
  const [studentId, setStudentId] = useState<number | null>(null);
  // `key` keeps each block's own search state when another one is removed.
  const [guardians, setGuardians] = useState([{ key: 0, value: EMPTY_GUARDIAN }]);
  const [primary, setPrimary] = useState(0);
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');

  const term = terms.find((t) => t.is_active);
  const set = (change: Partial<typeof EMPTY_STUDENT>) => setStudent((prev) => ({ ...prev, ...change }));
  const setGuardian = (key: number, value: GuardianInput) =>
    setGuardians((prev) => prev.map((g) => (g.key === key ? { ...g, value } : g)));
  const addGuardian = () => setGuardians((prev) => [...prev, { key: Math.max(-1, ...prev.map((g) => g.key)) + 1, value: EMPTY_GUARDIAN }]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setError('');
    try {
      const result = await register('/students/register_family/', {
        ...student,
        gender: student.gender || null,
        date_of_birth: student.date_of_birth || null,
        section_id: student.section_id ? Number(student.section_id) : null,
        guardians: guardians.map((g) => ({ ...guardianPayload(g.value), is_primary_contact: g.key === primary })),
      });
      if (result) {
        setStudentId(result.student_id);
        setAccounts(result.accounts);
        onRegistered();
      }
    } catch (err) {
      setError(errorMessage(err, 'Failed to register the student.'));
    } finally {
      setIsSaving(false);
    }
  };

  const startAnother = () => {
    setStudent({ ...EMPTY_STUDENT, section_id: student.section_id });
    setGuardians([{ key: 0, value: EMPTY_GUARDIAN }]);
    setPrimary(0);
    setAccounts(null);
  };

  if (accounts) {
    return (
      <Modal isOpen onClose={onClose} title="Student Registered">
        <NewAccounts message={`${student.first_name} ${student.last_name} is registered.`} accounts={accounts} onDone={onClose} />
        <div className="flex flex-wrap gap-4 mt-4 text-sm">
          <button className="underline" onClick={startAnother}>Register another student</button>
          <button className="underline" onClick={() => navigate(`/students/${studentId}`)}>Open student profile</button>
        </div>
      </Modal>
    );
  }

  return (
    <Modal isOpen onClose={onClose} title="Register Student" size="lg">
      <form onSubmit={submit} className="space-y-6">
        <section className="space-y-3">
          <h3 className="font-semibold">1. Student</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="First name *" required value={student.first_name} onChange={(e) => set({ first_name: e.target.value })} />
            <Input label="Last name *" required value={student.last_name} onChange={(e) => set({ last_name: e.target.value })} />
            <Select label="Gender" value={student.gender} onChange={(e) => set({ gender: e.target.value })}>
              <option value="">Choose...</option>
              <option value="M">Male</option>
              <option value="F">Female</option>
              <option value="O">Other</option>
            </Select>
            <Input label="Date of birth" type="date" value={student.date_of_birth} onChange={(e) => set({ date_of_birth: e.target.value })} />
            <Select label={term ? `Class (${term.name})` : 'Class'} disabled={!term} value={student.section_id} onChange={(e) => set({ section_id: e.target.value })}>
              <option value="">{term ? 'Decide later' : 'Set the current term first (Academics page)'}</option>
              {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
          </div>
          <details className="text-sm">
            <summary className="cursor-pointer text-muted-foreground">Address and medical notes (optional)</summary>
            <div className="grid gap-3 mt-3 sm:grid-cols-2">
              <Input label="Address" value={student.address} onChange={(e) => set({ address: e.target.value })} />
              <Input label="Medical notes" value={student.medical_notes} onChange={(e) => set({ medical_notes: e.target.value })} placeholder="Allergies, conditions..." />
            </div>
          </details>
        </section>

        <section className="pt-4 space-y-4 border-t">
          <h3 className="font-semibold">2. Parent or guardian</h3>
          {guardians.map((g) => (
            <div key={g.key} className="p-3 space-y-3 border rounded-lg sm:p-4">
              <GuardianFields
                value={g.value}
                onChange={(value) => setGuardian(g.key, value)}
                excludeIds={guardians.filter((o) => o.key !== g.key && o.value.existing).map((o) => o.value.existing.id)}
              />
              <div className="flex items-center justify-between text-sm">
                {guardians.length > 1 ? (
                  <label className="flex items-center gap-2">
                    <input type="radio" name="primary" checked={primary === g.key} onChange={() => setPrimary(g.key)} /> Call this person first
                  </label>
                ) : <span />}
                <button type="button" className="text-xs underline text-muted-foreground" onClick={() => {
                  const rest = guardians.filter((o) => o.key !== g.key);
                  setGuardians(rest);
                  if (primary === g.key && rest.length > 0) setPrimary(rest[0].key);
                }}>Remove</button>
              </div>
            </div>
          ))}
          {guardians.length === 0 && <p className="text-sm text-muted-foreground">No guardian. You can add one later on the student's profile.</p>}
          <Button type="button" variant="outline" size="sm" onClick={addGuardian}><Plus size={14} /> {guardians.length ? 'Add another guardian' : 'Add a guardian'}</Button>
        </section>

        <Alert message={error ? { kind: 'error', text: error } : null} />
        <div className="flex items-center justify-between gap-3 pt-4 border-t">
          <p className="text-xs text-muted-foreground">Usernames and passwords are created for you.</p>
          <div className="flex gap-3">
            <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
            <Button type="submit" isLoading={isSaving}>Register</Button>
          </div>
        </div>
      </form>
    </Modal>
  );
};

export default RegisterStudent;
