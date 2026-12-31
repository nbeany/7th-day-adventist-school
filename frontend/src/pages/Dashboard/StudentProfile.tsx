import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import api from '../../api/axios';
import StudentGuardians from '../../components/StudentGuardians';
import { errorMessage, fullName } from '../../utils/api';
import { ArrowLeft } from 'lucide-react';

const GENDERS: Record<string, string> = { M: 'Male', F: 'Female', O: 'Other' };
const STUDENT_STATUS: Record<string, string> = { ACTIVE: 'Current student', WITHDRAWN: 'Withdrawn', GRADUATED: 'Graduated' };
const ENROLLMENT_STATUS: Record<string, string> = { ACTIVE: 'Active', COMPLETED: 'Completed', DROPPED: 'Withdrawn' };

/** One student: their details, guardians and classes. */
const StudentProfile: React.FC = () => {
  const { id } = useParams();
  const [student, setStudent] = useState<any>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setStudent((await api.get(`/students/${id}/`)).data);
    } catch (err: any) {
      setError(err.response?.status === 404 ? 'This student does not exist.' : errorMessage(err, 'Failed to load the student.'));
    }
  }, [id]);

  useEffect(() => {
    setStudent(null);
    setError('');
    load();
  }, [load]);

  const back = (
    <Link to="/students" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:underline"><ArrowLeft size={14} /> All students</Link>
  );

  if (!student) {
    return <div className="space-y-6">{back}<p className="p-8 text-center text-muted-foreground">{error || 'Loading student...'}</p></div>;
  }

  const currentClass = student.enrollments.find((e: any) => e.status === 'ACTIVE');
  const details = [
    ['Username', student.user.username],
    ['Class', currentClass ? `${currentClass.section_name} (${currentClass.term_name})` : 'Not enrolled'],
    ['Gender', GENDERS[student.gender]],
    ['Date of birth', student.date_of_birth],
    ['Phone', student.user.phone_number],
    ['Address', student.address],
    ['Medical notes', student.medical_notes],
    ['Admitted', student.admission_date],
    ['Left', student.left_on && `${student.left_on}${student.leaving_reason ? ` (${student.leaving_reason})` : ''}`],
  ].filter(([, value]) => value);

  return (
    <div className="max-w-4xl space-y-6">
      {back}
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold tracking-tight">{fullName(student.user)}</h1>
        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-primary/10 text-primary">{STUDENT_STATUS[student.status]}</span>
      </div>

      <section className="p-4 border rounded-lg sm:p-6 bg-card">
        <h2 className="mb-4 text-lg font-semibold">Details</h2>
        <dl className="grid gap-4 text-sm sm:grid-cols-2">
          {details.map(([label, value]) => (
            <div key={label}><dt className="text-muted-foreground">{label}</dt><dd className="font-medium break-words">{value}</dd></div>
          ))}
        </dl>
      </section>

      <StudentGuardians student={student} onChanged={load} />

      <section className="p-4 border rounded-lg sm:p-6 bg-card">
        <h2 className="mb-2 text-lg font-semibold">Class history</h2>
        {student.enrollments.length === 0 && <p className="text-sm text-muted-foreground">Not enrolled in any class yet.</p>}
        {student.enrollments.map((e: any) => (
          <div key={e.id} className="flex justify-between gap-3 py-2 text-sm border-b last:border-b-0">
            <span><strong>{e.section_name}</strong> · {e.term_name}</span>
            <span className="text-muted-foreground">{ENROLLMENT_STATUS[e.status]}</span>
          </div>
        ))}
      </section>
    </div>
  );
};

export default StudentProfile;
