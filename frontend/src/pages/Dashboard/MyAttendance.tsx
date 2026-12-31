import React, { useState, useEffect } from 'react';
import api from '../../api/axios';
import AttendanceReport from '../../components/AttendanceReport';
import Select from '../../components/ui/Select';
import { useFamilyStudents } from '../../hooks/useFamilyStudents';
import { defaultTermId, fullName } from '../../utils/api';

const MyAttendance: React.FC = () => {
  const { students, selected, setSelected } = useFamilyStudents();
  const [terms, setTerms] = useState<any[]>([]);
  const [selectedTerm, setSelectedTerm] = useState('');

  useEffect(() => {
    api.get('/terms/')
      .then((res) => {
        setTerms(res.data);
        setSelectedTerm(defaultTermId(res.data));
      })
      .catch((error) => console.error(error));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Attendance</h1>
        <p className="text-sm text-muted-foreground">Daily attendance as marked by the homeroom teacher.</p>
      </div>
      <div className="grid gap-4 p-4 border rounded-lg sm:grid-cols-2 bg-card">
        {students.length > 1 && (
          <Select label="Student" value={selected} onChange={(e) => setSelected(e.target.value)}>
            {students.map((s) => <option key={s.id} value={s.id}>{fullName(s.user)}</option>)}
          </Select>
        )}
        <Select label="Term" value={selectedTerm} onChange={(e) => setSelectedTerm(e.target.value)}>
          {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
      </div>
      <AttendanceReport query={selected && selectedTerm ? `student=${selected}&term=${selectedTerm}` : null} showStudent={false} />
    </div>
  );
};

export default MyAttendance;
