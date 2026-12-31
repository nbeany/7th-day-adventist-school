import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/axios';
import { useAuth } from '../context/AuthContext';
import { errorMessage } from '../utils/api';
import NoticeBoard from './NoticeBoard';
import Alert from './ui/Alert';
import { CalendarCheck, CheckCircle2, Clock } from 'lucide-react';

const linkButton = 'inline-flex items-center justify-center px-4 py-2 text-sm font-medium rounded-md bg-primary text-primary-foreground hover:bg-primary/90';

/** What a teacher has to do today, each one click away. */
const TeacherHome: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/dashboard/teacher/')
      .then((res) => setData(res.data))
      .catch((err) => setError(errorMessage(err, 'Failed to load your classes.')));
  }, []);

  const homeroom = data?.homeroom;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Welcome, {user?.first_name || user?.username}</h1>
        <p className="text-muted-foreground">{data?.term ?? 'Your classes'}</p>
      </div>
      <Alert message={error ? { kind: 'error', text: error } : null} />

      {data && (
        <div className="grid gap-4 lg:grid-cols-2">
          {homeroom && (
            <section className="p-4 space-y-3 border rounded-lg sm:p-6 bg-card">
              <h2 className="flex items-center gap-2 font-semibold"><CalendarCheck size={18} /> Attendance · {homeroom.section_name}</h2>
              {homeroom.marked_today ? (
                <p className="flex items-center gap-2 text-sm"><CheckCircle2 size={16} className="text-green-700" /> Marked for today.</p>
              ) : (
                <p className="text-sm text-muted-foreground">
                  {homeroom.is_school_day ? `Not marked yet today (${homeroom.students} students).` : 'No school today.'}
                </p>
              )}
              <Link to={`/attendance?section=${homeroom.section_id}`} className={homeroom.is_school_day && !homeroom.marked_today ? linkButton : 'text-sm underline'}>
                {homeroom.marked_today || !homeroom.is_school_day ? 'Open attendance' : 'Mark attendance'}
              </Link>
            </section>
          )}
          <section className="p-4 space-y-3 border rounded-lg sm:p-6 bg-card">
            <h2 className="flex items-center gap-2 font-semibold"><Clock size={18} /> Today's lessons</h2>
            {data.today.length === 0 && <p className="text-sm text-muted-foreground">No lessons today.</p>}
            {data.today.map((s: any) => (
              <div key={s.id} className="flex justify-between gap-3 py-1 text-sm border-b last:border-b-0">
                <span><strong>{s.subject}</strong> · {s.section}</span>
                <span className="text-muted-foreground whitespace-nowrap">{s.start_time} - {s.end_time}{s.room && ` · ${s.room}`}</span>
              </div>
            ))}
            <Link to="/timetable" className="text-sm underline">Full timetable</Link>
          </section>
        </div>
      )}

      {data && (
        <section className="p-4 border rounded-lg sm:p-6 bg-card">
          <h2 className="mb-2 font-semibold">My courses</h2>
          {data.courses.length === 0 && <p className="text-sm text-muted-foreground">No courses yet. The school office gives them to you.</p>}
          {data.courses.map((c: any) => (
            <Link key={c.id} to={`/gradebook?section=${c.section_id}&subject=${c.subject_id}`} className="flex flex-wrap items-center justify-between gap-2 px-2 py-3 text-sm border-b rounded-md last:border-b-0 hover:bg-muted">
              <span><strong>{c.subject_name}</strong> · {c.section_name}<span className="text-muted-foreground"> · {c.students} students</span></span>
              <span className={!c.is_locked && c.missing_scores > 0 ? 'font-semibold' : 'text-muted-foreground'}>
                {c.is_locked ? 'Results locked' : c.assignments === 0 ? 'No assignments yet' : c.missing_scores > 0 ? `${c.missing_scores} score(s) missing` : 'All scores entered'}
              </span>
            </Link>
          ))}
        </section>
      )}
      <NoticeBoard />
    </div>
  );
};

export default TeacherHome;
