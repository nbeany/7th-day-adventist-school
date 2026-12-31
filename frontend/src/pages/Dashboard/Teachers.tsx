import React, { useCallback, useEffect, useState } from 'react';
import api from '../../api/axios';
import ManageTeacher from '../../components/ManageTeacher';
import NewAccounts, { type Account } from '../../components/NewAccounts';
import RegisterTeacher from '../../components/RegisterTeacher';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import Modal from '../../components/ui/Modal';
import Table from '../../components/ui/Table';
import { errorMessage, fullName } from '../../utils/api';
import { KeyRound, UserCheck, UserPlus, UserX } from 'lucide-react';

const Teachers: React.FC = () => {
  const [teachers, setTeachers] = useState<any[]>([]);
  const [subjects, setSubjects] = useState<any[]>([]);
  const [sections, setSections] = useState<any[]>([]);
  const [search, setSearch] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isRegistering, setIsRegistering] = useState(false);
  const [managingId, setManagingId] = useState<number | null>(null);
  const [resetAccount, setResetAccount] = useState<Account | null>(null);
  const [message, setMessage] = useState<Message | null>(null);

  const load = useCallback(async () => {
    try {
      const [teacherRes, subjectRes, sectionRes] = await Promise.all([
        api.get('/teachers/?page_size=1000'), api.get('/subjects/?page_size=1000'), api.get('/sections/?page_size=1000'),
      ]);
      setTeachers(teacherRes.data);
      setSubjects(subjectRes.data);
      setSections(sectionRes.data);
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to load teachers.') });
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (work: () => Promise<Message | null>) => {
    setMessage(null);
    try {
      setMessage(await work());
      await load();
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to update the teacher.') });
    }
  };

  const setActive = (teacher: any) => {
    const hasClasses = teacher.courses.length > 0 || teacher.homeroom;
    if (teacher.is_active && !window.confirm(
      `Deactivate ${fullName(teacher)}? They can't sign in until activated again.${hasClasses ? ' Remember to hand over their classes.' : ''}`
    )) return;
    run(async () => {
      await api.post(`/users/${teacher.id}/${teacher.is_active ? 'deactivate' : 'activate'}/`);
      if (teacher.is_active && hasClasses) setManagingId(teacher.id);
      return { kind: 'success', text: `${fullName(teacher)} is ${teacher.is_active ? 'deactivated' : 'active again'}.` };
    });
  };

  const resetPassword = (teacher: any) => {
    if (!window.confirm(`Create a new temporary password for ${fullName(teacher)}?`)) return;
    run(async () => {
      const { temporary_password } = (await api.post(`/users/${teacher.id}/reset_password/`)).data;
      setResetAccount({ name: fullName(teacher), role: 'Teacher', username: teacher.username, temporary_password });
      return null;
    });
  };

  // The whole staff list is loaded, so searching can cover their classes too.
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = teachers.filter((t) => {
    const text = [
      fullName(t), t.username, t.phone_number, t.homeroom?.name, ...t.courses.map((c: any) => `${c.subject_name} ${c.section_name}`),
    ].join(' ').toLowerCase();
    return words.every((w) => text.includes(w));
  });
  const managing = teachers.find((t) => t.id === managingId);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Teachers</h1>
          <p className="text-sm text-muted-foreground">Who teaches what, and which class each homeroom teacher looks after.</p>
        </div>
        <Button onClick={() => setIsRegistering(true)}><UserPlus size={16} /> Register Teacher</Button>
      </div>
      <Input placeholder="Search by name, phone, subject or class..." value={search} onChange={(e) => setSearch(e.target.value)} />
      <Alert message={message} />

      <Table columns={['Name', 'Phone', 'Homeroom', 'Courses', '']}>
        {shown.map((t) => (
          <tr key={t.id} className="hover:bg-muted/50">
            <td className="p-4 font-medium">
              {fullName(t) || t.username}
              <span className="block text-xs font-normal text-muted-foreground">{t.username}{!t.is_active && ' · Deactivated'}</span>
            </td>
            <td className="p-4 whitespace-nowrap">{t.phone_number || '—'}</td>
            <td className="p-4">{t.homeroom?.name ?? '—'}</td>
            <td className="p-4">
              <div className="flex flex-wrap gap-1 min-w-[180px]">
                {t.courses.map((c: any) => <span key={c.id} className="px-2 py-0.5 text-xs rounded-full bg-muted">{c.subject_name} · {c.section_name}</span>)}
                {t.courses.length === 0 && <span className="text-xs italic text-muted-foreground">No courses</span>}
              </div>
            </td>
            <td className="p-4">
              <div className="flex justify-end gap-1">
                <Button variant="outline" size="sm" onClick={() => setManagingId(t.id)}>Classes</Button>
                <Button variant="ghost" className="px-2" title="Reset password" onClick={() => resetPassword(t)}><KeyRound size={14} /></Button>
                <Button variant="ghost" className="px-2" title={t.is_active ? 'Deactivate' : 'Activate'} onClick={() => setActive(t)}>
                  {t.is_active ? <UserX size={14} /> : <UserCheck size={14} />}
                </Button>
              </div>
            </td>
          </tr>
        ))}
        {shown.length === 0 && (
          <tr><td colSpan={5} className="p-8 text-center text-muted-foreground">{isLoading ? 'Loading teachers...' : 'No teachers found.'}</td></tr>
        )}
      </Table>

      {isRegistering && <RegisterTeacher subjects={subjects} sections={sections} onClose={() => setIsRegistering(false)} onRegistered={load} />}
      {managing && (
        <ManageTeacher key={managing.id} teacher={managing} teachers={teachers} subjects={subjects} sections={sections} onClose={() => setManagingId(null)} onChanged={load} />
      )}
      <Modal isOpen={!!resetAccount} onClose={() => setResetAccount(null)} title="Password Reset">
        {resetAccount && <NewAccounts message={`New temporary password for ${resetAccount.name}.`} accounts={[resetAccount]} onDone={() => setResetAccount(null)} />}
      </Modal>
    </div>
  );
};

export default Teachers;
