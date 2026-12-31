import React, { useState, useEffect } from 'react';
import api from '../../api/axios';
import Table from '../../components/ui/Table';
import Button from '../../components/ui/Button';
import Modal from '../../components/ui/Modal';
import Input from '../../components/ui/Input';
import { Link, useNavigate } from 'react-router-dom';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { usePagedList } from '../../hooks/usePagedList';
import LoadMore from '../../components/ui/LoadMore';
import Select from '../../components/ui/Select';
import StudentEnrollments from '../../components/StudentEnrollments';
import StudentFees from '../../components/StudentFees';
import RegisterStudent from '../../components/RegisterStudent';
import { errorMessage } from '../../utils/api';
import { UserPlus, Pencil, Trash2, KeyRound, UserMinus, UserCheck } from 'lucide-react';

const Students: React.FC = () => {
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState('');

  const [sections, setSections] = useState<any[]>([]);
  const [terms, setTerms] = useState<any[]>([]);
  const [status, setStatus] = useState('ACTIVE');
  const [enrollingId, setEnrollingId] = useState<number | null>(null);
  const [feesStudent, setFeesStudent] = useState<any>(null);
  const [leaving, setLeaving] = useState<any>(null);
  const [editingStudent, setEditingStudent] = useState<any>(null);
  const [resetPasswordResult, setResetPasswordResult] = useState<{ username: string; password: string } | null>(null);

  const [editData, setEditData] = useState({
    first_name: '', last_name: '', email: '', phone_number: '',
    date_of_birth: '', gender: '', address: '', medical_notes: ''
  });

  const fetchDropdowns = async () => {
    try {
      const [secRes, termRes] = await Promise.all([
        api.get('/sections/?page_size=1000'),
        api.get('/terms/')
      ]);
      setSections(secRes.data);
      setTerms(termRes.data);
    } catch (error) {
      console.error(error);
    }
  };

  const debouncedSearch = useDebouncedValue(searchQuery, 300);
  const query = new URLSearchParams({ ...(status && { status }), ...(debouncedSearch && { search: debouncedSearch }) }).toString();
  const { items: students, count, isLoading, reload: fetchStudents, loadMore } = usePagedList(`/students/${query && `?${query}`}`);
  const enrolling = students.find((s) => s.id === enrollingId);

  useEffect(() => {
    fetchDropdowns();
  }, []);

  const openEditModal = (student: any) => {
    setEditingStudent(student);
    setFormError('');
    setEditData({
      first_name: student.user.first_name || '',
      last_name: student.user.last_name || '',
      email: student.user.email || '',
      phone_number: student.user.phone_number || '',
      date_of_birth: student.date_of_birth || '',
      gender: student.gender || '',
      address: student.address || '',
      medical_notes: student.medical_notes || ''
    });
  };

  const handleSaveEdit = async () => {
    if (!editingStudent) return;
    setIsSaving(true);
    setFormError('');
    try {
      await api.patch(`/users/${editingStudent.user.id}/`, {
        first_name: editData.first_name,
        last_name: editData.last_name,
        email: editData.email,
        phone_number: editData.phone_number
      });
      await api.patch(`/students/${editingStudent.id}/`, {
        date_of_birth: editData.date_of_birth || null,
        gender: editData.gender || null,
        address: editData.address,
        medical_notes: editData.medical_notes
      });
      setEditingStudent(null);
      fetchStudents();
    } catch (error: any) {
      setFormError(errorMessage(error, 'Failed to save changes.'));
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteStudent = async (student: any) => {
    if (!window.confirm(`Delete ${student.user.first_name} ${student.user.last_name}? This can't be undone. A student with grades, attendance or invoices can't be deleted; withdraw them instead.`)) return;
    try {
      await api.delete(`/users/${student.user.id}/`);
      fetchStudents();
    } catch (error) {
      alert(errorMessage(error, 'Failed to delete student.'));
    }
  };

  const handleResetPassword = async (student: any) => {
    if (!window.confirm(`Reset the password for ${student.user.username}? They'll be required to set a new one on next login.`)) return;
    try {
      const res = await api.post(`/users/${student.user.id}/reset_password/`);
      setResetPasswordResult({ username: student.user.username, password: res.data.temporary_password });
    } catch (error) {
      alert('Failed to reset password.');
    }
  };

  const handleWithdraw = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setFormError('');
    try {
      await api.post(`/students/${leaving.id}/withdraw/`, {
        reason: leaving.reason, left_on: leaving.left_on || null, deactivate_account: leaving.deactivate
      });
      setLeaving(null);
      fetchStudents();
    } catch (error) {
      setFormError(errorMessage(error, 'Failed to withdraw the student.'));
    } finally {
      setIsSaving(false);
    }
  };

  const handleReadmit = async (student: any) => {
    if (!window.confirm(`Readmit ${student.user.first_name}? Their account is activated again; then enroll them in a class.`)) return;
    try {
      await api.post(`/students/${student.id}/readmit/`);
      fetchStudents();
    } catch (error) {
      alert(errorMessage(error, 'Failed to readmit the student.'));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Student Profiles</h1>
          <p className="text-sm text-muted-foreground">Manage student bios, guardians, and class enrollments.</p>
        </div>
        <Button variant="primary" onClick={() => setIsAddModalOpen(true)}>
          <UserPlus size={16} className="mr-2" /> Register Student
        </Button>
      </div>

      <div className="grid gap-3 sm:grid-cols-[1fr_200px]">
        <Input 
          placeholder="Search students by name or username..." 
          value={searchQuery} 
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="ACTIVE">Current students</option>
          <option value="WITHDRAWN">Withdrawn</option>
          <option value="GRADUATED">Graduated</option>
          <option value="">All students</option>
        </Select>
      </div>

      {isLoading && students.length === 0 ? (
        <div className="p-8 text-center text-muted-foreground">Loading students...</div>
      ) : (
        <div className="space-y-4 animate-fade-in">
          <Table columns={['Name', 'Username', 'Gender', 'DOB', 'Guardians', 'Current Class', 'Actions']}>
            {students.map((student) => {
              const currentEnrollment = student.enrollments?.find((e: any) => e.status === 'ACTIVE');

              return (
                <tr key={student.id} className="transition-colors hover:bg-muted/50">
                  <td className="p-4 font-medium"><Link to={`/students/${student.id}`} className="hover:underline">{student.user.first_name} {student.user.last_name}</Link></td>
                  <td className="p-4 text-muted-foreground">{student.user.username}</td>
                  <td className="p-4">{student.gender || '—'}</td>
                  <td className="p-4">{student.date_of_birth || '—'}</td>
                  <td className="p-4">
                    {student.guardian_relations?.length > 0 ? (
                      <div className="flex flex-col gap-1">
                        {student.guardian_relations.map((rel: any) => (
                          <span key={rel.id} className="text-xs">
                            {rel.guardian_detail?.user.first_name} {rel.guardian_detail?.user.last_name}
                            {rel.relationship && <span className="text-muted-foreground"> ({rel.relationship})</span>}
                            {rel.is_primary_contact && <span className="ml-1 text-[10px] bg-primary/10 text-primary px-1 rounded uppercase">Primary</span>}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="text-muted-foreground italic text-xs">No Guardians</span>
                    )}
                  </td>
                  <td className="p-4">
                    {currentEnrollment ? (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-primary/10 text-primary">
                        {currentEnrollment.section_name}
                      </span>
                    ) : (
                      <span className="text-muted-foreground italic">
                        {student.status === 'ACTIVE' ? 'Not enrolled' : `${student.status === 'WITHDRAWN' ? 'Withdrawn' : 'Graduated'} ${student.left_on ?? ''}`}
                      </span>
                    )}
                  </td>
                  <td className="p-4">
                    <div className="flex flex-wrap gap-2 min-w-[300px]">
                      <Button size="sm" onClick={() => navigate(`/students/${student.id}`)}>
                        Profile
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => setEnrollingId(student.id)}>
                        Classes
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => setFeesStudent(student)}>
                        Fees
                      </Button>
                      <Button variant="ghost" className="px-2" title="Edit" onClick={() => openEditModal(student)}>
                        <Pencil size={14} />
                      </Button>
                      <Button variant="ghost" className="px-2" title="Reset Password" onClick={() => handleResetPassword(student)}>
                        <KeyRound size={14} />
                      </Button>
                      {student.status === 'ACTIVE' ? (
                        <Button variant="ghost" className="px-2" title="Withdraw" onClick={() => { setFormError(''); setLeaving({ id: student.id, name: student.user.first_name, reason: '', left_on: '', deactivate: true }); }}>
                          <UserMinus size={14} />
                        </Button>
                      ) : (
                        <Button variant="ghost" className="px-2" title="Readmit" onClick={() => handleReadmit(student)}>
                          <UserCheck size={14} />
                        </Button>
                      )}
                      <Button variant="ghost" className="px-2 text-destructive hover:bg-destructive/10" title="Delete" onClick={() => handleDeleteStudent(student)}>
                        <Trash2 size={14} />
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {students.length === 0 && (
              <tr>
                <td colSpan={7} className="p-8 text-center text-muted-foreground">
                  No student profiles found. Click "Register Student" to add one.
                </td>
              </tr>
            )}
          </Table>
          <LoadMore shown={students.length} count={count} isLoading={isLoading} onLoadMore={loadMore} />
        </div>
      )}

      {isAddModalOpen && (
        <RegisterStudent sections={sections} terms={terms} onClose={() => setIsAddModalOpen(false)} onRegistered={fetchStudents} />
      )}
      {enrolling && (
        <StudentEnrollments student={enrolling} sections={sections} terms={terms} onClose={() => setEnrollingId(null)} onChanged={fetchStudents} />
      )}
      {feesStudent && <StudentFees student={feesStudent} onClose={() => setFeesStudent(null)} />}

      <Modal isOpen={!!leaving} onClose={() => setLeaving(null)} title={`Withdraw ${leaving?.name ?? ''}`}>
        {leaving && (
          <form onSubmit={handleWithdraw} className="space-y-4">
            {formError && <div className="p-3 text-sm border rounded-md bg-destructive/10 text-destructive border-destructive/20">{formError}</div>}
            <p className="text-sm text-muted-foreground">The student leaves their class. Their grades, attendance and invoices are kept, and they can be readmitted later.</p>
            <Input label="Reason" required value={leaving.reason} onChange={(e) => setLeaving({ ...leaving, reason: e.target.value })} placeholder="e.g. Moved to another city" />
            <Input label="Last day (today if empty)" type="date" value={leaving.left_on} onChange={(e) => setLeaving({ ...leaving, left_on: e.target.value })} />
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={leaving.deactivate} onChange={(e) => setLeaving({ ...leaving, deactivate: e.target.checked })} />
              Also stop the student from signing in
            </label>
            <div className="flex justify-end gap-3">
              <Button type="button" variant="ghost" onClick={() => setLeaving(null)}>Cancel</Button>
              <Button type="submit" isLoading={isSaving}>Withdraw</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Edit Student Modal */}
      <Modal isOpen={!!editingStudent} onClose={() => setEditingStudent(null)} title="Edit Student">
        {formError && (
          <div className="p-3 mb-4 text-sm border rounded-md bg-destructive/10 text-destructive border-destructive/20">{formError}</div>
        )}
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Input label="First Name" value={editData.first_name} onChange={(e) => setEditData({...editData, first_name: e.target.value})} />
            <Input label="Last Name" value={editData.last_name} onChange={(e) => setEditData({...editData, last_name: e.target.value})} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <Input label="Email" type="email" value={editData.email} onChange={(e) => setEditData({...editData, email: e.target.value})} />
            <Input label="Phone Number" value={editData.phone_number} onChange={(e) => setEditData({...editData, phone_number: e.target.value})} placeholder="+251..." />
          </div>
          <hr className="my-2 border-border" />
          <div className="grid grid-cols-2 gap-4">
            <Input label="Date of Birth" type="date" value={editData.date_of_birth} onChange={(e) => setEditData({...editData, date_of_birth: e.target.value})} />
            <div className="flex flex-col w-full">
              <label className="mb-1.5 text-sm font-medium text-foreground">Gender</label>
              <select className="flex w-full px-3 py-2 text-sm transition-colors bg-input border rounded-md border-border text-foreground" value={editData.gender} onChange={(e) => setEditData({...editData, gender: e.target.value})}>
                <option value="">Select...</option>
                <option value="M">Male</option>
                <option value="F">Female</option>
                <option value="O">Other</option>
              </select>
            </div>
          </div>
          <Input label="Address" value={editData.address} onChange={(e) => setEditData({...editData, address: e.target.value})} />
          <Input label="Medical Notes" value={editData.medical_notes} onChange={(e) => setEditData({...editData, medical_notes: e.target.value})} />
        </div>
        <div className="flex justify-end gap-3 pt-6">
          <Button variant="ghost" onClick={() => setEditingStudent(null)}>Cancel</Button>
          <Button variant="primary" onClick={handleSaveEdit} isLoading={isSaving}>Save Changes</Button>
        </div>
      </Modal>

      {/* Reset Password Result */}
      <Modal isOpen={!!resetPasswordResult} onClose={() => setResetPasswordResult(null)} title="Password Reset">
        {resetPasswordResult && (
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">
              Share this temporary password with <strong className="text-foreground">{resetPasswordResult.username}</strong> securely. They'll be required to set a new one the next time they log in.
            </p>
            <div className="p-3 font-mono text-sm text-center border rounded-md bg-muted select-all">
              {resetPasswordResult.password}
            </div>
          </div>
        )}
        <div className="flex justify-end pt-4">
          <Button variant="primary" onClick={() => setResetPasswordResult(null)}>Done</Button>
        </div>
      </Modal>
    </div>
  );
};

export default Students;
