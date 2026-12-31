import React, { useCallback, useEffect, useState } from 'react';
import api from '../api/axios';
import { errorMessage } from '../utils/api';
import Alert, { type Message } from './ui/Alert';
import Button from './ui/Button';
import Input from './ui/Input';
import Modal from './ui/Modal';
import Select from './ui/Select';
import { Trash2 } from 'lucide-react';

const EMPTY = { kind: 'PERCENT', value: '', fee_category: '', reason: '' };

/** Optional fees a student signed up for, and their discounts. */
const StudentFees: React.FC<{ student: any; onClose: () => void }> = ({ student, onClose }) => {
  const [fees, setFees] = useState<any[]>([]);
  const [signedUp, setSignedUp] = useState<any[]>([]);
  const [discounts, setDiscounts] = useState<any[]>([]);
  const [form, setForm] = useState(EMPTY);
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const load = useCallback(async () => {
    const [feeRes, optionalRes, discountRes] = await Promise.all([
      api.get('/fee-categories/?page_size=1000'),
      api.get(`/student-optional-fees/?student=${student.id}`),
      api.get(`/student-discounts/?student=${student.id}`),
    ]);
    setFees(feeRes.data);
    setSignedUp(optionalRes.data);
    setDiscounts(discountRes.data);
  }, [student.id]);

  const run = async (work: () => Promise<unknown>) => {
    setIsBusy(true);
    setMessage(null);
    try {
      await work();
      await load();
      return true;
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to update fees.') });
      return false;
    } finally {
      setIsBusy(false);
    }
  };

  useEffect(() => {
    load().catch((error) => setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load fees.') }));
  }, [load]);

  const optional = fees.filter((f) => f.is_optional);

  return (
    <Modal isOpen onClose={onClose} title={`Fees · ${student.user.first_name} ${student.user.last_name}`}>
      <div className="space-y-6">
        <Alert message={message} />
        <p className="text-sm text-muted-foreground">Used the next time invoices are generated. Existing invoices don't change.</p>
        <section>
          <h3 className="mb-2 text-sm font-semibold">Optional fees</h3>
          {optional.length === 0 && <p className="text-sm text-muted-foreground">No optional fees are set up.</p>}
          {optional.map((f) => {
            const row = signedUp.find((s) => s.fee_category === f.id);
            return (
              <label key={f.id} className="flex items-center gap-2 py-1 text-sm">
                <input type="checkbox" disabled={isBusy} checked={!!row} onChange={() => run(() => (
                  row ? api.delete(`/student-optional-fees/${row.id}/`)
                    : api.post('/student-optional-fees/', { student: student.id, fee_category: f.id })
                ))} />
                {f.name}
              </label>
            );
          })}
        </section>
        <section>
          <h3 className="mb-2 text-sm font-semibold">Discounts</h3>
          {discounts.map((d) => (
            <div key={d.id} className="flex items-center justify-between py-1 text-sm border-b">
              <span>
                {d.kind === 'PERCENT' ? `${Number(d.value)}%` : `ETB ${d.value}`} off {d.fee_category_name ?? 'every fee'}
                {d.reason && <span className="text-muted-foreground"> · {d.reason}</span>}
              </span>
              <Button variant="ghost" className="px-2" title="Remove discount" disabled={isBusy} onClick={() => run(() => api.delete(`/student-discounts/${d.id}/`))}><Trash2 size={14} /></Button>
            </div>
          ))}
          <form className="grid grid-cols-2 gap-3 mt-3" onSubmit={async (e) => {
            e.preventDefault();
            if (await run(() => api.post('/student-discounts/', { ...form, student: student.id, fee_category: form.fee_category || null }))) setForm(EMPTY);
          }}>
            <Select label="Type" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
              <option value="PERCENT">Percent</option>
              <option value="FIXED">Fixed amount (ETB)</option>
            </Select>
            <Input label="Value" type="number" min="0.01" step="0.01" max={form.kind === 'PERCENT' ? 100 : undefined} required value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
            <Select label="Applies to" required={form.kind === 'FIXED'} value={form.fee_category} onChange={(e) => setForm({ ...form, fee_category: e.target.value })}>
              <option value="">{form.kind === 'FIXED' ? 'Choose a fee...' : 'Every fee'}</option>
              {fees.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </Select>
            <Input label="Reason" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} placeholder="e.g. Sibling" />
            <div className="flex justify-end col-span-2"><Button type="submit" size="sm" isLoading={isBusy}>Add Discount</Button></div>
          </form>
        </section>
      </div>
    </Modal>
  );
};

export default StudentFees;
