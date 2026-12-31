import React, { useState, useEffect } from 'react';
import api from '../../api/axios';
import { useAuth } from '../../context/AuthContext';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import LoadMore from '../../components/ui/LoadMore';
import Modal from '../../components/ui/Modal';
import Select from '../../components/ui/Select';
import Table from '../../components/ui/Table';
import { usePagedList } from '../../hooks/usePagedList';
import { downloadFile, errorMessage, money } from '../../utils/api';
import { Ban, Bell, Download, FileText, Pencil, Receipt, Trash2 } from 'lucide-react';

const STATUS_COLORS: Record<string, string> = {
  PAID: 'bg-green-500/10 text-green-700',
  PARTIAL: 'bg-yellow-500/10 text-yellow-700',
  UNPAID: 'bg-red-500/10 text-red-700',
};
const METHODS = [['CASH', 'Cash'], ['BANK_TRANSFER', 'Bank Transfer'], ['CHEQUE', 'Cheque']];
const EMPTY_PAYMENT = { amount: '', payment_method: 'CASH', reference_number: '', notes: '' };

const invoiceNumber = (id: number) => `INV-${id.toString().padStart(4, '0')}`;
const balanceOf = (invoice: any) => Number(invoice.total_amount) - Number(invoice.amount_paid);

const Invoices: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const [terms, setTerms] = useState<any[]>([]);
  const [term, setTerm] = useState('');
  const [status, setStatus] = useState('');
  const query = new URLSearchParams({ ...(term && { term }), ...(status && { status }) }).toString();
  const { items: invoices, count, isLoading, reload, loadMore } = usePagedList(`/invoices/${query && `?${query}`}`);

  const [message, setMessage] = useState<Message | null>(null);
  const [modalMessage, setModalMessage] = useState<Message | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [generateData, setGenerateData] = useState<any>(null);
  const [openInvoice, setOpenInvoice] = useState<any>(null);
  const [payment, setPayment] = useState(EMPTY_PAYMENT);
  const [editing, setEditing] = useState<any>(null);

  useEffect(() => {
    api.get('/terms/').then((res) => setTerms(res.data)).catch((error) => console.error(error));
  }, []);

  /** Runs one action, reporting inside whichever modal is open. */
  const run = async (work: () => Promise<string | void>, fallback: string, report = setMessage) => {
    setIsBusy(true);
    report(null);
    try {
      const text = await work();
      if (text) report({ kind: 'success', text });
      return true;
    } catch (error) {
      report({ kind: 'error', text: errorMessage(error, fallback) });
      return false;
    } finally {
      setIsBusy(false);
    }
  };

  const open = (invoice: any) => {
    setOpenInvoice(invoice);
    setPayment({ ...EMPTY_PAYMENT, amount: balanceOf(invoice) > 0 ? balanceOf(invoice).toFixed(2) : '' });
    setEditing(null);
    setModalMessage(null);
  };

  const refreshOpen = async () => {
    const invoice = (await api.get(`/invoices/${openInvoice.id}/`)).data;
    open(invoice);
    reload();
  };

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    const done = await run(async () => {
      const res = await api.post('/invoices/generate_term_invoices/', generateData);
      reload();
      setMessage({ kind: 'success', text: res.data.message });
    }, 'Failed to generate invoices.', setModalMessage);
    if (done) setGenerateData(null);
  };

  const recordPayment = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api.post('/payments/', { invoice: openInvoice.id, ...payment });
      await refreshOpen();
      return 'Payment recorded.';
    }, 'Failed to record the payment.', setModalMessage);
  };

  const saveEdit = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api.patch(`/payments/${editing.id}/`, {
        payment_method: editing.payment_method, reference_number: editing.reference_number, notes: editing.notes,
      });
      await refreshOpen();
      return 'Payment updated.';
    }, 'Failed to update the payment.', setModalMessage);
  };

  const voidPayment = (p: any) => {
    const reason = window.prompt(`Void ${money(p.amount)} (${p.receipt_number})? It stays on record but no longer counts.\n\nReason:`);
    if (!reason?.trim()) return;
    run(async () => {
      await api.post(`/payments/${p.id}/void/`, { reason });
      await refreshOpen();
      return 'Payment voided.';
    }, 'Failed to void the payment.', setModalMessage);
  };

  const deleteInvoice = async () => {
    if (!window.confirm(`Delete ${invoiceNumber(openInvoice.id)}?`)) return;
    const done = await run(async () => { await api.delete(`/invoices/${openInvoice.id}/`); }, 'Failed to delete the invoice.', setModalMessage);
    if (done) {
      setOpenInvoice(null);
      reload();
    }
  };

  const remind = (invoiceId?: number) => {
    if (!invoiceId && !window.confirm('Remind the guardians of every invoice that is overdue or due within a week? Anyone reminded in the last 3 days is skipped.')) return;
    run(async () => (await api.post('/invoices/send_reminders/', invoiceId ? { invoice_id: invoiceId } : {})).data.message,
      'Failed to send reminders.', invoiceId ? setModalMessage : setMessage);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Invoices & Payments</h1>
          <p className="text-sm text-muted-foreground">{isAdmin ? 'Bill students, record payments and send reminders.' : "Your children's invoices, payments and receipts."}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={invoices.length === 0} onClick={() => run(() => downloadFile(`/invoices/export/?${query}`, 'invoices.csv'), 'Failed to export invoices.')}>
            <Download size={16} /> Export CSV
          </Button>
          {isAdmin && (
            <>
              <Button variant="outline" isLoading={isBusy} onClick={() => remind()}><Bell size={16} /> Send Reminders</Button>
              <Button onClick={() => { setModalMessage(null); setGenerateData({ term_id: terms.find((t) => t.is_active)?.id ?? '', due_date: '', add_missing_fees: false }); }}>
                <FileText size={16} /> Generate Invoices
              </Button>
            </>
          )}
        </div>
      </div>

      <div className="grid gap-4 p-4 border rounded-lg sm:grid-cols-2 bg-card">
        <Select label="Term" value={term} onChange={(e) => setTerm(e.target.value)}>
          <option value="">All terms</option>
          {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
        <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option>
          <option value="UNPAID">Unpaid</option>
          <option value="PARTIAL">Partly paid</option>
          <option value="PAID">Paid</option>
        </Select>
      </div>

      <Alert message={message} />

      <Table columns={['ID', 'Student', 'Term', 'Due Date', 'Status', 'Total', 'Balance', '']}>
        {invoices.map((inv) => (
          <tr key={inv.id} className="hover:bg-muted/50">
            <td className="p-4 whitespace-nowrap">{invoiceNumber(inv.id)}</td>
            <td className="p-4 font-medium">{inv.student_name}</td>
            <td className="p-4">{inv.term_name}</td>
            <td className="p-4 whitespace-nowrap">{inv.due_date}</td>
            <td className="p-4"><span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${STATUS_COLORS[inv.status]}`}>{inv.status}</span></td>
            <td className="p-4 whitespace-nowrap">{money(inv.total_amount)}</td>
            <td className="p-4 font-semibold whitespace-nowrap">{money(balanceOf(inv))}</td>
            <td className="p-4 text-right"><Button variant="outline" size="sm" onClick={() => open(inv)}>{isAdmin && inv.status !== 'PAID' ? 'Open / Pay' : 'Open'}</Button></td>
          </tr>
        ))}
        {invoices.length === 0 && (
          <tr><td colSpan={8} className="p-8 text-center text-muted-foreground">{isLoading ? 'Loading invoices...' : 'No invoices found.'}</td></tr>
        )}
      </Table>
      <LoadMore shown={invoices.length} count={count} isLoading={isLoading} onLoadMore={loadMore} />

      <Modal isOpen={!!generateData} onClose={() => setGenerateData(null)} title="Generate Term Invoices">
        {generateData && (
          <form onSubmit={generate} className="space-y-4">
            <Alert message={modalMessage} />
            <p className="text-sm text-muted-foreground">Bills every student enrolled in the term, using their grade's rates, the optional fees they signed up for and their discounts.</p>
            <Select label="Term" required value={generateData.term_id} onChange={(e) => setGenerateData({ ...generateData, term_id: e.target.value })}>
              <option value="">Select a term...</option>
              {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
            <Input label="Due Date" type="date" required value={generateData.due_date} onChange={(e) => setGenerateData({ ...generateData, due_date: e.target.value })} />
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={generateData.add_missing_fees} onChange={(e) => setGenerateData({ ...generateData, add_missing_fees: e.target.checked })} />
              Also add fees missing from invoices that already exist (for example a new fee, or a student who just signed up for transport)
            </label>
            <div className="flex justify-end gap-3">
              <Button type="button" variant="ghost" onClick={() => setGenerateData(null)}>Cancel</Button>
              <Button type="submit" isLoading={isBusy}>Generate</Button>
            </div>
          </form>
        )}
      </Modal>

      <Modal isOpen={!!openInvoice} onClose={() => setOpenInvoice(null)} title={openInvoice ? `${invoiceNumber(openInvoice.id)} · ${openInvoice.student_name}` : ''} size="lg">
        {openInvoice && (
          <div className="space-y-6">
            <Alert message={modalMessage} />
            <table className="w-full text-sm">
              <tbody>
                {openInvoice.items.map((item: any) => (
                  <tr key={item.id} className="border-b">
                    <td className="py-2">{item.fee_category_name}{Number(item.discount) > 0 && <span className="ml-2 text-xs text-muted-foreground">discount {money(item.discount)}</span>}</td>
                    <td className="py-2 text-right">{money(Number(item.amount) - Number(item.discount))}</td>
                  </tr>
                ))}
                <tr className="border-b"><td className="py-2 font-medium">Total</td><td className="py-2 font-medium text-right">{money(openInvoice.total_amount)}</td></tr>
                <tr className="border-b"><td className="py-2">Paid</td><td className="py-2 text-right">{money(openInvoice.amount_paid)}</td></tr>
                <tr><td className="py-2 font-bold">Balance</td><td className="py-2 font-bold text-right">{money(balanceOf(openInvoice))}</td></tr>
              </tbody>
            </table>

            <div>
              <h3 className="mb-2 text-sm font-semibold">Payments</h3>
              {openInvoice.payments.length === 0 && <p className="text-sm text-muted-foreground">No payments yet.</p>}
              {openInvoice.payments.map((p: any) => (
                <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm border-b">
                  <div>
                    <span className={p.voided_at ? 'line-through text-muted-foreground' : 'font-medium'}>{money(p.amount)}</span>
                    <span className="ml-2 text-xs text-muted-foreground">
                      {p.receipt_number} · {p.payment_date} · {METHODS.find(([id]) => id === p.payment_method)?.[1]}{p.reference_number && ` · ${p.reference_number}`}
                    </span>
                    {p.voided_at && <span className="block text-xs text-destructive">Voided: {p.void_reason}</span>}
                  </div>
                  <div className="flex gap-1">
                    <Button variant="ghost" size="sm" onClick={() => run(() => downloadFile(`/payments/${p.id}/receipt/`, `${p.receipt_number}.pdf`), 'Failed to download the receipt.', setModalMessage)}><Receipt size={14} /> Receipt</Button>
                    {isAdmin && !p.voided_at && (
                      <>
                        <Button variant="ghost" size="sm" title="Edit details" onClick={() => setEditing({ ...p })}><Pencil size={14} /></Button>
                        <Button variant="ghost" size="sm" onClick={() => voidPayment(p)}><Ban size={14} /> Void</Button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {isAdmin && editing ? (
              <form onSubmit={saveEdit} className="p-4 space-y-4 border rounded-lg">
                <h3 className="text-sm font-semibold">Edit {editing.receipt_number}</h3>
                <p className="text-xs text-muted-foreground">To correct an amount, void the payment and record it again.</p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Select label="Method" value={editing.payment_method} onChange={(e) => setEditing({ ...editing, payment_method: e.target.value })}>
                    {METHODS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </Select>
                  <Input label="Reference" value={editing.reference_number} onChange={(e) => setEditing({ ...editing, reference_number: e.target.value })} />
                </div>
                <Input label="Notes" value={editing.notes} onChange={(e) => setEditing({ ...editing, notes: e.target.value })} />
                <div className="flex justify-end gap-3">
                  <Button type="button" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                  <Button type="submit" isLoading={isBusy}>Save</Button>
                </div>
              </form>
            ) : isAdmin && balanceOf(openInvoice) > 0 && (
              <form onSubmit={recordPayment} className="p-4 space-y-4 border rounded-lg">
                <h3 className="text-sm font-semibold">Record a payment</h3>
                <div className="grid gap-4 sm:grid-cols-3">
                  <Input label="Amount (ETB)" type="number" min="0.01" step="0.01" max={balanceOf(openInvoice).toFixed(2)} required value={payment.amount} onChange={(e) => setPayment({ ...payment, amount: e.target.value })} />
                  <Select label="Method" value={payment.payment_method} onChange={(e) => setPayment({ ...payment, payment_method: e.target.value })}>
                    {METHODS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </Select>
                  <Input label="Reference" value={payment.reference_number} onChange={(e) => setPayment({ ...payment, reference_number: e.target.value })} placeholder="Transaction or cheque no." />
                </div>
                <Input label="Notes" value={payment.notes} onChange={(e) => setPayment({ ...payment, notes: e.target.value })} />
                <div className="flex justify-end"><Button type="submit" isLoading={isBusy}>Record Payment</Button></div>
              </form>
            )}

            {isAdmin && (
              <div className="flex flex-wrap justify-between gap-2">
                <Button variant="ghost" size="sm" onClick={deleteInvoice} disabled={openInvoice.payments.length > 0} title={openInvoice.payments.length > 0 ? 'An invoice with payments on record has to stay' : undefined}><Trash2 size={14} /> Delete invoice</Button>
                {balanceOf(openInvoice) > 0 && <Button variant="outline" size="sm" isLoading={isBusy} onClick={() => remind(openInvoice.id)}><Bell size={14} /> Remind guardians</Button>}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
};

export default Invoices;
