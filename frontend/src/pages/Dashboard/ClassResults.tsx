import React, { useState, useEffect, useCallback } from 'react';
import api from '../../api/axios';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Select from '../../components/ui/Select';
import { useAuth } from '../../context/AuthContext';
import { defaultTermId, errorMessage } from '../../utils/api';
import { Lock, LockOpen, Save, Send, Undo2 } from 'lucide-react';

const CONDUCT = [['A', 'Excellent'], ['B', 'Very good'], ['C', 'Good'], ['D', 'Needs improvement']];

/** One class, one term: every subject, rank and conduct, and the controls
 *  that lock the results and publish them to families. */
const ClassResults: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const [sections, setSections] = useState<any[]>([]);
  const [terms, setTerms] = useState<any[]>([]);
  const [section, setSection] = useState('');
  const [term, setTerm] = useState('');
  const [data, setData] = useState<any>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  useEffect(() => {
    Promise.all([api.get('/sections/?page_size=1000'), api.get('/terms/')])
      .then(([secRes, termRes]) => {
        setSections(secRes.data);
        setTerms(termRes.data);
        const own = secRes.data.find((s: any) => s.homeroom_teacher === user?.user_id) ?? secRes.data[0];
        if (own) setSection(own.id.toString());
        setTerm(defaultTermId(termRes.data));
      })
      .catch((error) => console.error(error));
  }, [user?.user_id]);

  const load = useCallback(async () => {
    if (!section || !term) return;
    try {
      setData((await api.get(`/term-grades/class_results/?section_id=${section}&term_id=${term}`)).data);
    } catch (error) {
      setData(null);
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load results.') });
    }
  }, [section, term]);

  useEffect(() => {
    setMessage(null);
    setData(null);
    load();
  }, [load]);

  const setState = async (action: string, success: string) => {
    let force = false;
    if (action === 'publish') {
      const warning = data.problems.length
        ? `These results aren't finished:\n\n${data.problems.slice(0, 10).join('\n')}${data.problems.length > 10 ? `\n…and ${data.problems.length - 10} more` : ''}\n\nPublish anyway?`
        : 'Publish these results? Students and guardians will be notified and can download report cards.';
      if (!window.confirm(warning)) return;
      force = data.problems.length > 0;
    }
    setIsBusy(true);
    setMessage(null);
    try {
      await api.post('/term-grades/set_state/', { section_id: Number(section), term_id: Number(term), action, force });
      await load();
      setMessage({ kind: 'success', text: success });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to update the results.') });
    } finally {
      setIsBusy(false);
    }
  };

  const editStudent = (studentId: number, change: object) => setData((prev: any) => ({
    ...prev,
    students: prev.students.map((s: any) => (s.student_id === studentId ? { ...s, ...change } : s)),
  }));

  const saveConduct = async () => {
    setIsBusy(true);
    setMessage(null);
    try {
      await api.post('/term-grades/save_conduct/', {
        section_id: Number(section), term_id: Number(term),
        records: data.students.map((s: any) => ({ student_id: s.student_id, conduct: s.conduct, remark: s.remark })),
      });
      setMessage({ kind: 'success', text: 'Conduct and remarks saved.' });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to save conduct.') });
    } finally {
      setIsBusy(false);
    }
  };

  const canEditConduct = data?.can_edit_conduct && !data.is_locked;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Class Results</h1>
        <p className="text-sm text-muted-foreground">Review a class's term results, add conduct, then lock and publish them.</p>
      </div>

      <div className="grid gap-4 p-4 border rounded-lg sm:grid-cols-2 bg-card">
        <Select label="Section" value={section} onChange={(e) => setSection(e.target.value)}>
          {sections.length === 0 && <option value="">No sections assigned</option>}
          {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select label="Term" value={term} onChange={(e) => setTerm(e.target.value)}>
          {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
      </div>

      <Alert message={message} />

      {data && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3 p-4 border rounded-lg bg-card">
            <div className="text-sm">
              <strong>{data.is_published ? 'Published' : data.is_locked ? 'Locked' : 'Open'}</strong>
              <span className="ml-2 text-muted-foreground">
                {data.is_published ? 'Families can see these results. Scores are locked.'
                  : data.is_locked ? "Scores can't change. Families can't see these results yet."
                  : 'Teachers can still change scores.'}
              </span>
            </div>
            {isAdmin && (
              <div className="flex flex-wrap gap-2">
                {data.is_published ? (
                  <Button variant="outline" size="sm" isLoading={isBusy} onClick={() => setState('unpublish', 'Results are hidden from families again.')}><Undo2 size={14} /> Unpublish</Button>
                ) : (
                  <>
                    {data.is_locked
                      ? <Button variant="outline" size="sm" isLoading={isBusy} onClick={() => setState('unlock', 'Results unlocked.')}><LockOpen size={14} /> Unlock</Button>
                      : <Button variant="outline" size="sm" isLoading={isBusy} onClick={() => setState('lock', 'Results locked.')}><Lock size={14} /> Lock</Button>}
                    <Button size="sm" isLoading={isBusy} onClick={() => setState('publish', 'Results published.')}><Send size={14} /> Publish</Button>
                  </>
                )}
              </div>
            )}
          </div>

          {!data.is_published && data.problems.length > 0 && (
            <details className="p-4 text-sm border rounded-lg bg-card">
              <summary className="font-medium cursor-pointer">Not ready to publish: {data.problems.length} item(s) to finish</summary>
              <ul className="mt-2 ml-5 list-disc text-muted-foreground">{data.problems.map((p: string) => <li key={p}>{p}</li>)}</ul>
            </details>
          )}

          <div className="overflow-x-auto border rounded-lg bg-card">
            <table className="w-full text-sm text-left">
              <thead className="border-b bg-muted/50 text-muted-foreground">
                <tr>
                  <th className="px-4 py-3">Student</th>
                  {data.subjects.map((s: any) => <th key={s.id} className="px-3 py-3">{s.name}</th>)}
                  <th className="px-3 py-3">Average</th><th className="px-3 py-3">Rank</th><th className="px-3 py-3">Absent</th>
                  <th className="px-3 py-3">Conduct</th><th className="px-3 py-3">Homeroom remark</th>
                </tr>
              </thead>
              <tbody>
                {data.students.map((s: any) => (
                  <tr key={s.student_id} className="border-b last:border-b-0">
                    <td className="px-4 py-2 font-medium whitespace-nowrap">{s.student_name}</td>
                    {data.subjects.map((sub: any) => <td key={sub.id} className="px-3 py-2 whitespace-nowrap">{s.grades[sub.id]?.display ?? '—'}</td>)}
                    <td className="px-3 py-2 font-semibold whitespace-nowrap">{s.average}</td>
                    <td className="px-3 py-2">{s.rank ?? '—'}</td>
                    <td className="px-3 py-2">{s.absences}</td>
                    <td className="px-3 py-2">
                      <select
                        className="px-2 py-1.5 border rounded-md bg-background disabled:opacity-60" disabled={!canEditConduct}
                        aria-label={`Conduct for ${s.student_name}`} value={s.conduct}
                        onChange={(e) => editStudent(s.student_id, { conduct: e.target.value })}
                      >
                        <option value="">—</option>
                        {CONDUCT.map(([value, label]) => <option key={value} value={value}>{value} ({label})</option>)}
                      </select>
                    </td>
                    <td className="px-3 py-2 min-w-[180px]">
                      <input
                        className="w-full px-2 py-1.5 border rounded-md bg-background disabled:opacity-60" disabled={!canEditConduct}
                        aria-label={`Remark for ${s.student_name}`} value={s.remark}
                        onChange={(e) => editStudent(s.student_id, { remark: e.target.value })}
                      />
                    </td>
                  </tr>
                ))}
                {data.students.length === 0 && (
                  <tr><td colSpan={data.subjects.length + 6} className="p-8 text-center text-muted-foreground">No students in this class for this term.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          {canEditConduct && data.students.length > 0 && (
            <div className="flex justify-end"><Button onClick={saveConduct} isLoading={isBusy}><Save size={16} /> Save Conduct & Remarks</Button></div>
          )}
        </>
      )}
    </div>
  );
};

export default ClassResults;
