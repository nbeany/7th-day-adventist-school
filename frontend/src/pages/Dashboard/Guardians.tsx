import React, { useState } from 'react';
import api from '../../api/axios';
import Table from '../../components/ui/Table';
import Button from '../../components/ui/Button';
import Modal from '../../components/ui/Modal';
import Input from '../../components/ui/Input';
import { Link } from 'react-router-dom';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { usePagedList } from '../../hooks/usePagedList';
import LoadMore from '../../components/ui/LoadMore';
import { errorMessage } from '../../utils/api';
import { Pencil, Trash2, KeyRound } from 'lucide-react';

const Guardians: React.FC = () => {
  const [searchQuery, setSearchQuery] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState('');
  const [editingGuardian, setEditingGuardian] = useState<any>(null);
  const [resetPasswordResult, setResetPasswordResult] = useState<{ username: string; password: string } | null>(null);

  const [editData, setEditData] = useState({
    first_name: '', last_name: '', email: '', phone_number: '',
    emergency_contact_number: '', occupation: ''
  });

  const debouncedSearch = useDebouncedValue(searchQuery, 300);
  const { items: guardians, count, isLoading, reload: fetchGuardians, loadMore } = usePagedList(
    `/guardians/${debouncedSearch ? `?search=${encodeURIComponent(debouncedSearch)}` : ''}`
  );

  const openEditModal = (guardian: any) => {
    setEditingGuardian(guardian);
    setFormError('');
    setEditData({
      first_name: guardian.user.first_name || '',
      last_name: guardian.user.last_name || '',
      email: guardian.user.email || '',
      phone_number: guardian.user.phone_number || '',
      emergency_contact_number: guardian.emergency_contact_number || '',
      occupation: guardian.occupation || ''
    });
  };

  const handleSaveEdit = async () => {
    if (!editingGuardian) return;
    setIsSaving(true);
    setFormError('');
    try {
      await api.patch(`/users/${editingGuardian.user.id}/`, {
        first_name: editData.first_name,
        last_name: editData.last_name,
        email: editData.email,
        phone_number: editData.phone_number
      });
      await api.patch(`/guardians/${editingGuardian.id}/`, {
        emergency_contact_number: editData.emergency_contact_number,
        occupation: editData.occupation
      });
      setEditingGuardian(null);
      fetchGuardians();
    } catch (error: any) {
      setFormError(errorMessage(error, 'Failed to save changes.'));
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteGuardian = async (guardian: any) => {
    if (!window.confirm(`Delete ${guardian.user.first_name} ${guardian.user.last_name}? This also removes their links to any students, and cannot be undone.`)) return;
    try {
      await api.delete(`/users/${guardian.user.id}/`);
      fetchGuardians();
    } catch (error) {
      alert('Failed to delete guardian.');
    }
  };

  const handleResetPassword = async (guardian: any) => {
    if (!window.confirm(`Reset the password for ${guardian.user.username}? They'll be required to set a new one on next login.`)) return;
    try {
      const res = await api.post(`/users/${guardian.user.id}/reset_password/`);
      setResetPasswordResult({ username: guardian.user.username, password: res.data.temporary_password });
    } catch (error) {
      alert('Failed to reset password.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Parent & Guardian Contacts</h1>
          <p className="text-sm text-muted-foreground">Parents are registered together with the student. To add another parent later, open the student's profile.</p>
        </div>
      </div>

      <div className="mb-4">
        <Input 
          placeholder="Search by name, phone number or email..." 
          value={searchQuery} 
          onChange={(e) => setSearchQuery(e.target.value)}
        />
      </div>

      {isLoading && guardians.length === 0 ? (
        <div className="p-8 text-center text-muted-foreground">Loading guardians...</div>
      ) : (
        <div className="animate-fade-in">
          <Table columns={['Name', 'Phone', 'Email', 'Emergency Contact', 'Occupation', 'Linked Students', '']}>
            {guardians.map((guardian) => (
              <tr key={guardian.id} className="transition-colors hover:bg-muted/50">
                <td className="p-4 font-medium">{guardian.user.first_name} {guardian.user.last_name}</td>
                <td className="p-4 whitespace-nowrap">{guardian.user.phone_number || '—'}</td>
                <td className="p-4 text-muted-foreground">{guardian.user.email}</td>
                <td className="p-4">{guardian.emergency_contact_number || '—'}</td>
                <td className="p-4">{guardian.occupation || '—'}</td>
                <td className="p-4">
                  {guardian.student_relations?.length > 0 ? (
                    <div className="flex flex-col gap-1">
                      {guardian.student_relations.map((rel: any) => (
                        <span key={rel.id} className="text-xs">
                          <Link to={`/students/${rel.id}`} className="underline">{rel.first_name} {rel.last_name}</Link>{rel.relationship && ` (${rel.relationship})`}
                          {rel.is_primary && <span className="ml-1 text-[10px] bg-primary/10 text-primary px-1 rounded uppercase">Primary</span>}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs italic text-muted-foreground">No students linked</span>
                  )}
                </td>
                <td className="p-4 text-right">
                  <div className="flex justify-end gap-1">
                    <Button variant="ghost" className="px-2" title="Edit" onClick={() => openEditModal(guardian)}>
                      <Pencil size={14} />
                    </Button>
                    <Button variant="ghost" className="px-2" title="Reset Password" onClick={() => handleResetPassword(guardian)}>
                      <KeyRound size={14} />
                    </Button>
                    <Button variant="ghost" className="px-2 text-destructive hover:bg-destructive/10" title="Delete" onClick={() => handleDeleteGuardian(guardian)}>
                      <Trash2 size={14} />
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
            {guardians.length === 0 && (
              <tr>
                <td colSpan={7} className="p-8 text-center text-muted-foreground">
                  No guardians found.
                </td>
              </tr>
            )}
          </Table>
          <LoadMore shown={guardians.length} count={count} isLoading={isLoading} onLoadMore={loadMore} />
        </div>
      )}

      {/* Edit Guardian Modal */}
      <Modal isOpen={!!editingGuardian} onClose={() => setEditingGuardian(null)} title="Edit Guardian">
        {formError && (
          <div className="p-3 mb-4 text-sm border rounded-md bg-destructive/10 text-destructive border-destructive/20">{formError}</div>
        )}
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Input label="First Name" value={editData.first_name} onChange={(e) => setEditData({...editData, first_name: e.target.value})} />
            <Input label="Last Name" value={editData.last_name} onChange={(e) => setEditData({...editData, last_name: e.target.value})} />
          </div>
          <Input label="Phone Number" type="tel" value={editData.phone_number} onChange={(e) => setEditData({...editData, phone_number: e.target.value})} placeholder="0911 22 33 44" />
          <Input label="Email" type="email" value={editData.email} onChange={(e) => setEditData({...editData, email: e.target.value})} />
          <hr className="my-2 border-border" />
          <div className="grid grid-cols-2 gap-4">
            <Input label="Emergency Contact Number" value={editData.emergency_contact_number} onChange={(e) => setEditData({...editData, emergency_contact_number: e.target.value})} placeholder="+251..." />
          </div>
          <Input label="Occupation" value={editData.occupation} onChange={(e) => setEditData({...editData, occupation: e.target.value})} />
        </div>
        <div className="flex justify-end gap-3 pt-6">
          <Button variant="ghost" onClick={() => setEditingGuardian(null)}>Cancel</Button>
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

export default Guardians;
