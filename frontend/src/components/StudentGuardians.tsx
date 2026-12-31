import React, { useState } from 'react';
import api from '../api/axios';
import { errorMessage, fullName } from '../utils/api';
import { register } from '../utils/register';
import GuardianFields, { EMPTY_GUARDIAN, guardianPayload, RelationshipOptions, type GuardianInput } from './GuardianFields';
import NewAccounts, { type Account } from './NewAccounts';
import Alert, { type Message } from './ui/Alert';
import Button from './ui/Button';
import Modal from './ui/Modal';
import Select from './ui/Select';
import { Plus, Trash2 } from 'lucide-react';

/** Who to call for a student: see, change, add or remove guardians. */
const StudentGuardians: React.FC<{ student: any; onChanged: () => Promise<void> }> = ({ student, onChanged }) => {
  const relations: any[] = student.guardian_relations;
  const [adding, setAdding] = useState<GuardianInput | null>(null);
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const name = fullName(student.user);

  const run = async (work: () => Promise<string | void>) => {
    setIsBusy(true);
    setMessage(null);
    try {
      const text = await work();
      await onChanged();
      if (text) setMessage({ kind: 'success', text });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to update the guardians.') });
    } finally {
      setIsBusy(false);
    }
  };

  const update = (id: number, change: object) => run(async () => {
    await api.patch(`/student-guardian-relations/${id}/`, change);
    return 'Saved.';
  });

  return (
    <section className="p-4 space-y-4 border rounded-lg sm:p-6 bg-card">
      <h2 className="text-lg font-semibold">Parents & Guardians</h2>
      <Modal isOpen={!!accounts} onClose={() => setAccounts(null)} title="Guardian Added">
        {accounts && <NewAccounts message={`The guardian is registered and linked to ${name}.`} accounts={accounts} onDone={() => setAccounts(null)} />}
      </Modal>
      <div className="space-y-4">
        {relations.length === 0 && !adding && <p className="text-sm text-muted-foreground">No guardian yet.</p>}
        <Alert message={message} />
        {relations.map((r) => {
          const person = fullName(r.guardian_detail.user);
          return (
            <div key={r.id} className="p-3 space-y-2 border rounded-lg">
              <div className="flex items-start justify-between gap-2 text-sm">
                <span><strong>{person}</strong><span className="block text-muted-foreground">{r.guardian_detail.user.phone_number || r.guardian_detail.emergency_contact_number || 'No phone number'}</span></span>
                <Button variant="ghost" className="px-2" title={`Unlink ${person}`} disabled={isBusy} onClick={() => {
                  if (window.confirm(`Unlink ${person} from ${name}? Their account is kept.`)) {
                    run(async () => { await api.delete(`/student-guardian-relations/${r.id}/`); return `${person} unlinked.`; });
                  }
                }}><Trash2 size={14} /></Button>
              </div>
              <div className="grid items-center gap-3 sm:grid-cols-2">
                <Select aria-label={`Relationship of ${person}`} disabled={isBusy} value={r.relationship} onChange={(e) => update(r.id, { relationship: e.target.value })}>
                  <RelationshipOptions current={r.relationship} />
                </Select>
                <label className="flex items-center gap-2 text-sm">
                  <input type="radio" name="primary-contact" disabled={isBusy} checked={r.is_primary_contact} onChange={() => update(r.id, { is_primary_contact: true })} /> Call this person first
                </label>
              </div>
            </div>
          );
        })}

        {adding ? (
          <form className="p-3 space-y-4 border rounded-lg" onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const result = await register(`/students/${student.id}/add_guardian/`, guardianPayload(adding));
              if (!result) return;
              setAdding(null);
              if (result.accounts.length > 0) setAccounts(result.accounts);
              else return 'Guardian linked.';
            });
          }}>
            <h3 className="text-sm font-semibold">Add a guardian</h3>
            <GuardianFields value={adding} onChange={setAdding} excludeIds={relations.map((r) => r.guardian)} />
            <div className="flex justify-end gap-3">
              <Button type="button" variant="ghost" onClick={() => setAdding(null)}>Cancel</Button>
              <Button type="submit" isLoading={isBusy}>Add</Button>
            </div>
          </form>
        ) : (
          <Button variant="outline" size="sm" onClick={() => { setMessage(null); setAdding(EMPTY_GUARDIAN); }}><Plus size={14} /> Add a guardian</Button>
        )}
      </div>
    </section>
  );
};

export default StudentGuardians;
