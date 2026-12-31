import React, { useState, useEffect } from 'react';
import api from '../../api/axios';
import { useAuth } from '../../context/AuthContext';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Select from '../../components/ui/Select';
import Table from '../../components/ui/Table';
import { FileText, Archive, Download } from 'lucide-react';
import { defaultTermId, downloadFile, errorMessage, fullName } from '../../utils/api';

const letterColor = (letter: string) => {
  if (letter.startsWith('A')) return 'bg-green-500/10 text-green-700';
  if (letter.startsWith('B')) return 'bg-primary/10 text-primary';
  if (letter.startsWith('C')) return 'bg-yellow-500/10 text-yellow-700';
  return 'bg-red-500/10 text-red-700';
};

const ReportCards: React.FC = () => {
  const { user } = useAuth();
  const isStaff = user?.role === 'ADMIN' || user?.role === 'TEACHER';

  const [students, setStudents] = useState<any[]>([]);
  const [terms, setTerms] = useState<any[]>([]);
  const [sections, setSections] = useState<any[]>([]);
  const [section, setSection] = useState('');
  const [student, setStudent] = useState('');
  const [term, setTerm] = useState('');
  const [result, setResult] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [busy, setBusy] = useState('');
  const [message, setMessage] = useState<Message | null>(null);

  useEffect(() => {
    const requests = [api.get('/terms/'), isStaff ? api.get('/sections/?page_size=1000') : api.get('/students/')];
    Promise.all(requests)
      .then(([termRes, res]) => {
        setTerms(termRes.data);
        setTerm(defaultTermId(termRes.data));
        if (isStaff) {
          setSections(res.data);
          setSection(res.data[0]?.id.toString() ?? '');
        } else {
          setStudents(res.data.map((s: any) => ({ id: s.id, name: fullName(s.user) })));
          setStudent(res.data[0]?.id.toString() ?? '');
        }
      })
      .catch((error) => console.error(error));
  }, [isStaff]);

  // Staff pick a class first, so only that class's students are loaded.
  useEffect(() => {
    if (!isStaff || !section || !term) return;
    let isCurrent = true;
    setStudent('');
    api.get(`/student-enrollments/?section=${section}&term=${term}&roster=true&page_size=1000`)
      .then((res) => isCurrent && setStudents(res.data.map((e: any) => ({ id: e.student, name: e.student_name }))))
      .catch((error) => console.error(error));
    return () => { isCurrent = false; };
  }, [isStaff, section, term]);

  useEffect(() => {
    setResult(null);
    setMessage(null);
    const academicYear = terms.find((t) => t.id.toString() === term)?.academic_year;
    if (!student || !term || !academicYear) return;
    let isCurrent = true;
    setIsLoading(true);
    Promise.all([
      api.get(`/term-grades/?student=${student}&term=${term}`),
      api.get(`/term-grades/summary/?student_id=${student}&term_id=${term}`),
      api.get(`/term-grades/yearly/?student_id=${student}&academic_year_id=${academicYear}`),
    ])
      .then(([grades, summary, yearly]) => {
        if (isCurrent) setResult({ grades: grades.data, summary: summary.data, yearly: yearly.data });
      })
      .catch((error) => isCurrent && setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load results.') }))
      .finally(() => isCurrent && setIsLoading(false));
    return () => { isCurrent = false; };
  }, [student, term, terms]);

  const download = async (name: string, url: string, filename: string) => {
    setBusy(name);
    setMessage(null);
    try {
      await downloadFile(url, filename);
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'The download failed.') });
    } finally {
      setBusy('');
    }
  };

  const hasResults = result?.grades.length > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Report Cards</h1>
          <p className="text-sm text-muted-foreground">Term results per student.</p>
        </div>
        {hasResults && (
          <Button isLoading={busy === 'pdf'} onClick={() => download('pdf', `/term-grades/generate_report_card/?student_id=${student}&term_id=${term}`, 'report_card.pdf')}>
            <FileText size={16} /> Download PDF
          </Button>
        )}
      </div>

      <div className="p-4 space-y-4 border rounded-lg bg-card">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Select label="Term" value={term} onChange={(e) => setTerm(e.target.value)}>
            {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </Select>
          {isStaff && (
            <Select label="Class" value={section} onChange={(e) => setSection(e.target.value)}>
              {sections.length === 0 && <option value="">No sections assigned</option>}
              {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
          )}
          <Select label="Student" value={student} onChange={(e) => setStudent(e.target.value)}>
            <option value="">Select a student...</option>
            {students.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
        </div>
        {isStaff && (
          <div className="flex flex-wrap items-center gap-2 pt-4 border-t">
            <span className="mr-2 text-sm text-muted-foreground">Whole class:</span>
            <Button variant="outline" size="sm" disabled={!section || !term} isLoading={busy === 'zip'}
              onClick={() => download('zip', `/term-grades/generate_section_report_cards/?section_id=${section}&term_id=${term}`, `report_cards_section_${section}.zip`)}>
              <Archive size={14} /> All report cards (.zip)
            </Button>
            <Button variant="outline" size="sm" disabled={!section || !term} isLoading={busy === 'csv'}
              onClick={() => download('csv', `/term-grades/export/?section=${section}&term=${term}`, `term_grades_section_${section}.csv`)}>
              <Download size={14} /> Export CSV
            </Button>
          </div>
        )}
      </div>

      <Alert message={message} />

      {isLoading ? (
        <div className="p-8 text-center text-muted-foreground">Loading results...</div>
      ) : hasResults ? (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="p-4 border rounded-lg bg-card">
              <p className="text-sm text-muted-foreground">Term average</p>
              <p className="text-2xl font-bold">{result.summary.overall_display}</p>
            </div>
            <div className="p-4 border rounded-lg bg-card">
              <p className="text-sm text-muted-foreground">Class rank</p>
              <p className="text-2xl font-bold">{result.summary.rank ? `${result.summary.rank} / ${result.summary.total_students}` : '—'}</p>
            </div>
            <div className="p-4 border rounded-lg bg-card">
              <p className="text-sm text-muted-foreground">Year {result.yearly.academic_year}</p>
              <p className="text-2xl font-bold">{result.yearly.display ?? 'In progress'}</p>
              <p className="text-xs text-muted-foreground">
                {result.yearly.decision ?? result.yearly.terms.map((t: any) => `${t.term_name}: ${t.display ?? '—'}`).join(' · ')}
              </p>
            </div>
          </div>
          <Table columns={['Subject', 'Score', 'Letter Grade', 'Teacher Remark']}>
            {result.grades.map((g: any) => (
              <tr key={g.id}>
                <td className="p-4 font-medium">{g.subject_name}</td>
                <td className="p-4 whitespace-nowrap">{g.display_score}</td>
                <td className="p-4"><span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${letterColor(g.letter_grade)}`}>{g.letter_grade}</span></td>
                <td className="p-4 text-muted-foreground">{g.teacher_comment || '—'}</td>
              </tr>
            ))}
          </Table>
        </>
      ) : !message && (
        <div className="p-12 text-center border border-dashed rounded-lg text-muted-foreground">
          <FileText size={48} className="mx-auto mb-4 opacity-50" />
          <p>
            {!student ? 'Select a student to see their results.'
              : result && !result.summary.published ? 'The school has not published these results yet.'
              : 'No results for this term yet.'}
          </p>
        </div>
      )}
    </div>
  );
};

export default ReportCards;
