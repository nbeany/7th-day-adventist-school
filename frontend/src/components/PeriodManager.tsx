import React, { useState } from 'react';
import api from '../api/axios';
import { errorMessage } from '../utils/api';
import Alert, { type Message } from './ui/Alert';
import Button from './ui/Button';
import Input from './ui/Input';
import Modal from './ui/Modal';
import { Pencil, Trash2 } from 'lucide-react';

const EMPTY = { id: null as number | null, name: '', start_time: '', end_time: '', is_break: false };

/** The school day's bell schedule: add, edit and delete periods. */
const PeriodManager: React.FC<{ periods: any[]; onClose: () => void; onChanged: () => Promise<void> }> = ({ periods, onClose, onChanged }) => {
  const [form, setForm] = useState(EMPTY);
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const run = async (work: () => Promise<unknown>, success: string) => {
    setIsBusy(true);
    setMessage(null);
    try {
      await work();
      await onChanged();
      setForm(EMPTY);
      setMessage({ kind: 'success', text: success });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to save the period.') });
    } finally {
      setIsBusy(false);
    }
  };

  const { id, ...payload } = form;

  return (
    <Modal isOpen onClose={onClose} title="Periods">
      <div className="space-y-4">
        <Alert message={message} />
        {periods.map((p) => (
          <div key={p.id} className="flex items-center justify-between py-1 text-sm border-b">
            <span>
              <strong>{p.name}</strong> {p.start_time.slice(0, 5)} - {p.end_time.slice(0, 5)}
              {p.is_break && <span className="ml-2 text-muted-foreground">break</span>}
            </span>
            <span className="flex">
              <Button variant="ghost" className="px-2" title={`Edit ${p.name}`} onClick={() => setForm({ id: p.id, name: p.name, start_time: p.start_time.slice(0, 5), end_time: p.end_time.slice(0, 5), is_break: p.is_break })}><Pencil size={14} /></Button>
              <Button variant="ghost" className="px-2" title={`Delete ${p.name}`} disabled={isBusy} onClick={() => {
                if (window.confirm(`Delete ${p.name}?`)) run(() => api.delete(`/periods/${p.id}/`), 'Period deleted.');
              }}><Trash2 size={14} /></Button>
            </span>
          </div>
        ))}
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault();
          run(() => (id ? api.put(`/periods/${id}/`, payload) : api.post('/periods/', payload)), 'Period saved.');
        }}>
          <h3 className="text-sm font-semibold">{id ? 'Edit period' : 'Add a period'}</h3>
          <Input label="Name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Period 1, Lunch" />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Start" type="time" required value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} />
            <Input label="End" type="time" required value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.is_break} onChange={(e) => setForm({ ...form, is_break: e.target.checked })} /> This is a break
          </label>
          <div className="flex justify-end gap-3">
            {id && <Button type="button" variant="ghost" onClick={() => setForm(EMPTY)}>Cancel</Button>}
            <Button type="submit" isLoading={isBusy}>Save</Button>
          </div>
        </form>
      </div>
    </Modal>
  );
};

export default PeriodManager;
