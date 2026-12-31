import React, { useState, useEffect, useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import api from '../../api/axios';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import Modal from '../../components/ui/Modal';
import Select from '../../components/ui/Select';
import { Plus, Save, BookOpen, Pencil, Trash2 } from 'lucide-react';
import { defaultTermId, errorMessage } from '../../utils/api';

interface Entry {
  score: string;
  comment: string;
  is_excused: boolean;
}

const EMPTY_ASSIGNMENT = { name: '', max_score: '100', weight: '1.0', date: '' };
const TERM_RESULTS = 'term-results';

const Gradebook: React.FC = () => {
  // Links from the teacher's home page open one course directly.
  const [params] = useSearchParams();
  const [wanted] = useState({ section: params.get('section'), subject: params.get('subject') });
  const [sections, setSections] = useState<any[]>([]);
  const [subjects, setSubjects] = useState<any[]>([]);
  const [terms, setTerms] = useState<any[]>([]);
  const [section, setSection] = useState('');
  const [subject, setSubject] = useState('');
  const [term, setTerm] = useState('');

  const [assignments, setAssignments] = useState<any[]>([]);
  // An assignment id, or TERM_RESULTS for the computed grades and remarks.
  const [view, setView] = useState<number | typeof TERM_RESULTS | null>(null);
  const [roster, setRoster] = useState<any[]>([]);
  const [entries, setEntries] = useState<Record<number, Entry>>({});
  const [termGrades, setTermGrades] = useState<any[]>([]);

  const [isLocked, setIsLocked] = useState(false);
  const [form, setForm] = useState<any>(null);
  const [formError, setFormError] = useState<Message | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const isReady = Boolean(section && subject && term);
  const selected = assignments.find((a) => a.id === view);

  useEffect(() => {
    Promise.all([api.get('/sections/?page_size=1000'), api.get('/terms/')])
      .then(([secRes, termRes]) => {
        setSections(secRes.data);
        setTerms(termRes.data);
        const first = secRes.data.find((s: any) => s.id.toString() === wanted.section) ?? secRes.data[0];
        if (first) setSection(first.id.toString());
        setTerm(defaultTermId(termRes.data));
      })
      .catch((error) => console.error(error));
  }, [wanted]);

  useEffect(() => {
    if (!section) return;
    let isCurrent = true;
    setSubject('');
    api.get(`/subjects/?section=${section}&page_size=1000`)
      .then((res) => {
        if (!isCurrent) return;
        setSubjects(res.data);
        const first = res.data.find((s: any) => section === wanted.section && s.id.toString() === wanted.subject) ?? res.data[0];
        setSubject(first?.id.toString() ?? '');
      })
      .catch((error) => console.error('Failed to fetch subjects', error));
    return () => { isCurrent = false; };
  }, [section, wanted]);

  useEffect(() => {
    setIsLocked(false);
    if (!section || !term) return;
    let isCurrent = true;
    api.get(`/term-grades/state/?section_id=${section}&term_id=${term}`)
      .then((res) => isCurrent && setIsLocked(res.data.is_locked))
      .catch((error) => console.error(error));
    return () => { isCurrent = false; };
  }, [section, term]);

  const fetchAssignments = useCallback(async () => {
    if (!isReady) {
      setAssignments([]);
      return;
    }
    try {
      const res = await api.get(`/assignments/?section=${section}&subject=${subject}&term=${term}&page_size=1000`);
      setAssignments(res.data);
    } catch (error) {
      console.error(error);
    }
  }, [isReady, section, subject, term]);

  useEffect(() => {
    setView(null);
    setMessage(null);
    fetchAssignments();
  }, [fetchAssignments]);

  const openAssignment = async (assignment: any) => {
    setView(assignment.id);
    setMessage(null);
    setRoster([]);
    try {
      const [rosterRes, gradesRes] = await Promise.all([
        api.get(`/student-enrollments/?section=${section}&term=${term}&roster=true&page_size=1000`),
        api.get(`/grades/?assignment=${assignment.id}&page_size=1000`),
      ]);
      const grades = new Map<number, any>(gradesRes.data.map((g: any) => [g.student, g]));
      setRoster(rosterRes.data);
      setEntries(Object.fromEntries(rosterRes.data.map((e: any) => {
        const g = grades.get(e.student);
        return [e.student, { score: g?.score ?? '', comment: g?.comment ?? '', is_excused: g?.is_excused ?? false }];
      })));
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load the class.') });
    }
  };

  const openTermResults = async () => {
    setView(TERM_RESULTS);
    try {
      const res = await api.get(`/term-grades/?section=${section}&subject=${subject}&term=${term}&page_size=1000`);
      setTermGrades(res.data);
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load term results.') });
    }
  };

  const setEntry = (studentId: number, change: Partial<Entry>) =>
    setEntries((prev) => ({ ...prev, [studentId]: { ...prev[studentId], ...change } }));

  const run = async (work: () => Promise<Message | null>, fallback: string) => {
    setIsSaving(true);
    setMessage(null);
    try {
      setMessage(await work());
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, fallback) });
    } finally {
      setIsSaving(false);
    }
  };

  const saveScores = () => run(async () => {
    await api.post('/grades/bulk_update/', {
      assignment_id: view,
      grades: Object.entries(entries).map(([studentId, e]) => ({
        student_id: Number(studentId),
        score: e.is_excused || e.score === '' ? null : e.score,
        is_excused: e.is_excused,
        comment: e.comment,
      })),
    });
    const missing = Object.values(entries).filter((e) => !e.is_excused && e.score === '').length;
    return {
      kind: 'success',
      text: missing ? `Grades saved. ${missing} student(s) still have no score.` : 'Grades saved.',
    };
  }, 'Failed to save grades.');

  const computeTermGrades = () => run(async () => {
    const res = await api.post('/term-grades/compute/', {
      section_id: Number(section), subject_id: Number(subject), term_id: Number(term),
    });
    await openTermResults();
    return { kind: res.data.incomplete ? 'info' : 'success', text: `${res.data.message}.` };
  }, 'Failed to compute term grades.');

  const saveRemarks = () => run(async () => {
    const changed = termGrades.filter((g) => g.isChanged);
    await Promise.all(changed.map((g) => api.patch(`/term-grades/${g.id}/`, { teacher_comment: g.teacher_comment })));
    setTermGrades((prev) => prev.map((g) => ({ ...g, isChanged: false })));
    return { kind: 'success', text: 'Remarks saved.' };
  }, 'Failed to save remarks.');

  const saveAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setFormError(null);
    const payload = { name: form.name, max_score: form.max_score, weight: form.weight, date: form.date || null };
    try {
      if (form.id) {
        await api.patch(`/assignments/${form.id}/`, payload);
      } else {
        await api.post('/assignments/', { ...payload, section: Number(section), subject: Number(subject), term: Number(term) });
      }
      setForm(null);
      fetchAssignments();
    } catch (error) {
      setFormError({ kind: 'error', text: errorMessage(error, 'Failed to save the assignment.') });
    } finally {
      setIsSaving(false);
    }
  };

  const deleteAssignment = (assignment: any) => {
    if (!window.confirm(`Delete "${assignment.name}"?`)) return;
    run(async () => {
      await api.delete(`/assignments/${assignment.id}/`);
      setView(null);
      await fetchAssignments();
      return { kind: 'success', text: 'Assignment deleted.' };
    }, 'Failed to delete the assignment.');
  };

  const cell = 'w-full px-2 py-1.5 text-sm border rounded-md bg-background border-border disabled:opacity-50';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Gradebook</h1>
          <p className="text-sm text-muted-foreground">Enter scores, then compute the term grade.</p>
        </div>
        <Button variant="outline" onClick={computeTermGrades} isLoading={isSaving} disabled={!isReady || isLocked || assignments.length === 0}>
          Compute Term Grades
        </Button>
      </div>

      <div className="grid items-end gap-4 p-4 border rounded-lg sm:grid-cols-2 lg:grid-cols-4 bg-card">
        <Select label="Section" value={section} onChange={(e) => setSection(e.target.value)}>
          {sections.length === 0 && <option value="">No sections assigned</option>}
          {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)}>
          {subjects.length === 0 && <option value="">No subjects assigned</option>}
          {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select label="Term" value={term} onChange={(e) => setTerm(e.target.value)}>
          {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
        <Button onClick={() => { setFormError(null); setForm({ ...EMPTY_ASSIGNMENT }); }} disabled={!isReady || isLocked}>
          <Plus size={16} /> Add Assignment
        </Button>
      </div>

      {section && subjects.length === 0 && (
        <Alert message={{ kind: 'info', text: 'You have no subjects in this class. The school office can give them to you.' }} />
      )}
      {isLocked && <Alert message={{ kind: 'info', text: "This class's results are locked, so scores can't be changed. Ask the school office to unlock them if something is wrong." }} />}
      <Alert message={message} />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="border rounded-lg lg:col-span-1 bg-card h-fit">
          <h3 className="px-4 py-3 text-sm font-semibold border-b">Assignments ({assignments.length})</h3>
          {assignments.map((a) => (
            <div key={a.id} className={`flex items-center border-b ${view === a.id ? 'bg-primary/10 border-l-2 border-l-primary' : ''}`}>
              <button className="flex-1 px-4 py-3 text-sm text-left hover:bg-muted/50" onClick={() => openAssignment(a)}>
                <span className="block font-medium">{a.name}</span>
                <span className="block text-xs text-muted-foreground">
                  Max {Number(a.max_score)} · Weight {Number(a.weight)}{a.date ? ` · ${a.date}` : ''}
                </span>
              </button>
              <Button variant="ghost" className="px-2" title="Edit assignment" disabled={isLocked} onClick={() => {
                setFormError(null);
                setForm({ id: a.id, name: a.name, max_score: a.max_score, weight: a.weight, date: a.date ?? '' });
              }}><Pencil size={14} /></Button>
              <Button variant="ghost" className="px-2" title="Delete assignment" disabled={isLocked} onClick={() => deleteAssignment(a)}><Trash2 size={14} /></Button>
            </div>
          ))}
          {assignments.length === 0 ? (
            <p className="p-8 text-sm text-center text-muted-foreground">No assignments yet.</p>
          ) : (
            <button
              className={`w-full px-4 py-3 text-sm font-medium text-left hover:bg-muted/50 ${view === TERM_RESULTS ? 'bg-primary/10' : ''}`}
              onClick={openTermResults}
            >
              Term results & remarks
            </button>
          )}
        </div>

        <div className="overflow-x-auto border rounded-lg lg:col-span-2 bg-card">
          {selected ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 p-4 border-b">
                <div>
                  <h3 className="font-semibold">{selected.name}</h3>
                  <p className="text-xs text-muted-foreground">Out of {Number(selected.max_score)}. "Excused" leaves this out of the student's average.</p>
                </div>
                <Button onClick={saveScores} isLoading={isSaving} disabled={isLocked || roster.length === 0}><Save size={16} /> Save Grades</Button>
              </div>
              <table className="w-full text-sm text-left">
                <thead className="border-b bg-muted/50 text-muted-foreground">
                  <tr><th className="px-4 py-3">Student</th><th className="px-2 py-3">Score</th><th className="px-2 py-3">Excused</th><th className="px-2 py-3">Comment</th></tr>
                </thead>
                <tbody>
                  {roster.map((e) => {
                    const entry = entries[e.student];
                    return (
                      <tr key={e.id} className="border-b last:border-b-0">
                        <td className="px-4 py-2 font-medium">{e.student_name}</td>
                        <td className="w-24 px-2 py-2">
                          <input
                            type="number" min="0" max={selected.max_score} step="0.01" className={cell}
                            aria-label={`Score for ${e.student_name}`}
                            disabled={isLocked || entry.is_excused}
                            value={entry.is_excused ? '' : entry.score}
                            onChange={(ev) => setEntry(e.student, { score: ev.target.value })}
                          />
                        </td>
                        <td className="px-2 py-2 text-center">
                          <input
                            type="checkbox" aria-label={`${e.student_name} is excused`}
                            disabled={isLocked}
                            checked={entry.is_excused}
                            onChange={(ev) => setEntry(e.student, { is_excused: ev.target.checked })}
                          />
                        </td>
                        <td className="px-2 py-2 min-w-[140px]">
                          <input
                            type="text" className={cell} aria-label={`Comment for ${e.student_name}`}
                            value={entry.comment}
                            onChange={(ev) => setEntry(e.student, { comment: ev.target.value })}
                          />
                        </td>
                      </tr>
                    );
                  })}
                  {roster.length === 0 && <tr><td colSpan={4} className="p-8 text-center text-muted-foreground">No students in this class for this term.</td></tr>}
                </tbody>
              </table>
            </>
          ) : view === TERM_RESULTS ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 p-4 border-b">
                <div>
                  <h3 className="font-semibold">Term results & remarks</h3>
                  <p className="text-xs text-muted-foreground">
                    Remarks are printed on the report card. See the whole class in <Link to="/class-results" className="underline">Class Results</Link>.
                  </p>
                </div>
                <Button onClick={saveRemarks} isLoading={isSaving} disabled={isLocked || !termGrades.some((g) => g.isChanged)}><Save size={16} /> Save Remarks</Button>
              </div>
              <table className="w-full text-sm text-left">
                <thead className="border-b bg-muted/50 text-muted-foreground">
                  <tr><th className="px-4 py-3">Student</th><th className="px-2 py-3">Result</th><th className="px-2 py-3">Grade</th><th className="px-2 py-3">Remark</th></tr>
                </thead>
                <tbody>
                  {termGrades.map((g) => (
                    <tr key={g.id} className="border-b last:border-b-0">
                      <td className="px-4 py-2 font-medium">{g.student_name}</td>
                      <td className="px-2 py-2 whitespace-nowrap">{g.display_score}</td>
                      <td className="px-2 py-2">{g.letter_grade}</td>
                      <td className="px-2 py-2 min-w-[160px]">
                        <input
                          type="text" className={cell} aria-label={`Remark for ${g.student_name}`}
                          value={g.teacher_comment}
                          onChange={(ev) => setTermGrades((prev) => prev.map((x) => (
                            x.id === g.id ? { ...x, teacher_comment: ev.target.value, isChanged: true } : x
                          )))}
                        />
                      </td>
                    </tr>
                  ))}
                  {termGrades.length === 0 && (
                    <tr><td colSpan={4} className="p-8 text-center text-muted-foreground">Nothing computed yet. Use "Compute Term Grades" above.</td></tr>
                  )}
                </tbody>
              </table>
            </>
          ) : (
            <div className="p-12 text-center text-muted-foreground">
              <BookOpen size={48} className="mx-auto mb-4 opacity-50" />
              <p>Select an assignment to enter scores.</p>
            </div>
          )}
        </div>
      </div>

      <Modal isOpen={!!form} onClose={() => setForm(null)} title={form?.id ? 'Edit Assignment' : 'Add Assignment'}>
        {form && (
          <form onSubmit={saveAssignment} className="space-y-4">
            <Alert message={formError} />
            <Input label="Assignment Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Midterm Exam" required />
            <div className="grid grid-cols-2 gap-4">
              <Input label="Max Score" type="number" min="0.01" step="0.01" value={form.max_score} onChange={(e) => setForm({ ...form, max_score: e.target.value })} required />
              <Input label="Weight" type="number" min="0.01" step="0.01" value={form.weight} onChange={(e) => setForm({ ...form, weight: e.target.value })} required />
            </div>
            <p className="text-xs text-muted-foreground">Weights are relative: 0.3 and 0.7, or 30 and 70, mean the same thing.</p>
            <Input label="Date" type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
            <div className="flex justify-end gap-3">
              <Button type="button" variant="ghost" onClick={() => setForm(null)}>Cancel</Button>
              <Button type="submit" isLoading={isSaving}>Save</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};

export default Gradebook;
