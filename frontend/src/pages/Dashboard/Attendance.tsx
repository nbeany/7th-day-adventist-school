import React, { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import api from '../../api/axios';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Select from '../../components/ui/Select';
import { CalendarDays, Save, ShieldAlert } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { defaultTermId, errorMessage } from '../../utils/api';

const STATUSES = [
  { id: 'PRESENT', label: 'Present', color: 'bg-green-500 text-white shadow-md shadow-green-500/20' },
  { id: 'LATE', label: 'Late', color: 'bg-yellow-500 text-white shadow-md shadow-yellow-500/20' },
  { id: 'EXCUSED', label: 'Excused', color: 'bg-blue-500 text-white shadow-md shadow-blue-500/20' },
  { id: 'ABSENT', label: 'Absent', color: 'bg-red-500 text-white shadow-md shadow-red-500/20' },
];

const localToday = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().split('T')[0];
};

const Attendance: React.FC = () => {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [wantedSection] = useState(params.get('section'));
  const [sections, setSections] = useState<any[]>([]);
  const [terms, setTerms] = useState<any[]>([]);
  const [selectedSection, setSelectedSection] = useState('');
  const [selectedTerm, setSelectedTerm] = useState('');
  const [selectedDate, setSelectedDate] = useState(localToday());

  const [roster, setRoster] = useState<any[]>([]);
  const [marks, setMarks] = useState<Record<number, string>>({});
  const [isAlreadyMarked, setIsAlreadyMarked] = useState(false);

  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const section = sections.find((s) => s.id.toString() === selectedSection);
  const canMark = user?.role === 'ADMIN' || section?.homeroom_teacher === user?.user_id;

  useEffect(() => {
    const fetchDropdowns = async () => {
      try {
        const [secRes, termRes] = await Promise.all([api.get('/sections/?page_size=1000'), api.get('/terms/')]);
        setSections(secRes.data);
        setTerms(termRes.data);
        // A homeroom teacher almost always wants their own class.
        const own = secRes.data.find((s: any) => s.id.toString() === wantedSection)
          ?? secRes.data.find((s: any) => s.homeroom_teacher === user?.user_id) ?? secRes.data[0];
        if (own) setSelectedSection(own.id.toString());
        setSelectedTerm(defaultTermId(termRes.data));
      } catch (error) {
        console.error('Failed to fetch dropdowns', error);
      }
    };
    fetchDropdowns();
  }, [user?.user_id, wantedSection]);

  const loadRoster = useCallback(async () => {
    if (!selectedSection || !selectedTerm || !selectedDate) return;
    setIsLoading(true);
    setMessage(null);
    try {
      const [rosterRes, marksRes] = await Promise.all([
        api.get(`/student-enrollments/?section=${selectedSection}&term=${selectedTerm}&roster=true&page_size=1000`),
        api.get(`/attendance/?section=${selectedSection}&date=${selectedDate}&page_size=1000`),
      ]);
      const saved = Object.fromEntries(marksRes.data.map((r: any) => [r.student, r.status]));
      setRoster(rosterRes.data);
      setIsAlreadyMarked(marksRes.data.length > 0);
      // Everyone on the list gets a value, so a student who joined after the
      // first save is included in the next one.
      setMarks(Object.fromEntries(rosterRes.data.map((e: any) => [e.student, saved[e.student] ?? 'PRESENT'])));
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load the class.') });
    } finally {
      setIsLoading(false);
    }
  }, [selectedSection, selectedTerm, selectedDate]);

  useEffect(() => {
    loadRoster();
  }, [loadRoster]);

  const handleSave = async () => {
    setIsSaving(true);
    setMessage(null);
    try {
      await api.post('/attendance/bulk_update/', {
        section_id: Number(selectedSection),
        term_id: Number(selectedTerm),
        date: selectedDate,
        records: Object.entries(marks).map(([studentId, status]) => ({ student_id: Number(studentId), status })),
      });
      setIsAlreadyMarked(true);
      setMessage({ kind: 'success', text: 'Attendance saved.' });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to save attendance.') });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Daily Attendance</h1>
        <p className="text-sm text-muted-foreground">Fast bulk-entry for daily class attendance.</p>
      </div>

      <div className="grid gap-4 p-4 border rounded-lg sm:grid-cols-3 bg-card">
        <Select label="Section" value={selectedSection} onChange={(e) => setSelectedSection(e.target.value)}>
          {sections.length === 0 && <option value="">No sections assigned</option>}
          {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select label="Term" value={selectedTerm} onChange={(e) => setSelectedTerm(e.target.value)}>
          {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
        <label className="flex flex-col w-full">
          <span className="mb-1.5 text-sm font-medium">Date</span>
          <input
            type="date"
            max={localToday()}
            className="w-full px-3 py-2 text-sm border rounded-md bg-background border-border"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
          />
        </label>
      </div>

      <Alert message={message} />

      {!canMark && roster.length > 0 && (
        <div className="flex items-start gap-2 p-3 text-sm border rounded-md bg-muted">
          <ShieldAlert size={16} className="mt-0.5 shrink-0" />
          <span><strong>Read-only:</strong> only the homeroom teacher marks attendance for this class.</span>
        </div>
      )}

      {isLoading ? (
        <div className="p-8 text-center text-muted-foreground">Loading class...</div>
      ) : roster.length > 0 ? (
        <div className="border rounded-lg bg-card">
          <p className="px-4 py-3 text-sm border-b text-muted-foreground">
            {roster.length} students · {isAlreadyMarked ? 'already marked for this day' : 'not marked yet for this day'}
          </p>
          <ul>
            {roster.map((e) => (
              <li key={e.id} className="flex flex-col gap-2 px-4 py-3 border-b last:border-b-0 sm:flex-row sm:items-center sm:justify-between">
                <span className="font-medium">
                  {e.student_name} <span className="text-xs font-normal text-muted-foreground">({e.student_username})</span>
                </span>
                <div className="grid grid-cols-4 gap-1 sm:flex sm:gap-2">
                  {STATUSES.map((s) => (
                    <button
                      key={s.id}
                      disabled={!canMark}
                      aria-pressed={marks[e.student] === s.id}
                      onClick={() => setMarks((prev) => ({ ...prev, [e.student]: s.id }))}
                      className={`px-2 sm:px-3 py-1.5 text-xs font-medium rounded-full transition-colors ${
                        marks[e.student] === s.id ? s.color : 'bg-muted text-muted-foreground hover:bg-muted/80'
                      }`}
                    >
                      {s.label}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
          {canMark && (
            <div className="flex justify-end p-4 border-t">
              <Button onClick={handleSave} isLoading={isSaving}><Save size={16} /> Save Attendance</Button>
            </div>
          )}
        </div>
      ) : (
        <div className="p-12 text-center border border-dashed rounded-lg text-muted-foreground">
          <CalendarDays size={48} className="mx-auto mb-4 opacity-50" />
          <p>No students are enrolled in this class for this term.</p>
        </div>
      )}
    </div>
  );
};

export default Attendance;
