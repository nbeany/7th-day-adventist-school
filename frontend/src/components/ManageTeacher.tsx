import React, { useState } from 'react';
import api from '../api/axios';
import { errorMessage, fullName } from '../utils/api';
import { register } from '../utils/register';
import CourseFields, { EMPTY_COURSE, type CourseInput } from './CourseFields';
import Alert, { type Message } from './ui/Alert';
import Button from './ui/Button';
import Modal from './ui/Modal';
import Select from './ui/Select';
import { Plus, Trash2 } from 'lucide-react';

interface Props {
  teacher: any;
  teachers: any[];
  subjects: any[];
  sections: any[];
  onClose: () => void;
  onChanged: () => Promise<void>;
}

/** A teacher's homeroom class and courses, and handing them to someone else. */
const ManageTeacher: React.FC<Props> = ({ teacher, teachers, subjects, sections, onClose, onChanged }) => {
  const [adding, setAdding] = useState<CourseInput | null>(null);
  const [successor, setSuccessor] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const hasClasses = teacher.courses.length > 0 || teacher.homeroom;

  const run = async (work: () => Promise<string | void>) => {
    setIsBusy(true);
    setMessage(null);
    try {
      const text = await work();
      await onChanged();
      if (text) setMessage({ kind: 'success', text });
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to update the teacher.') });
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Modal isOpen onClose={onClose} title={`Classes · ${fullName(teacher)}`}>
      <div className="space-y-6">
        <Alert message={message} />
        {!teacher.is_active && <Alert message={{ kind: 'info', text: 'This account is deactivated. Hand its classes over to another teacher below.' }} />}

        <Select label="Homeroom class (marks its daily attendance)" disabled={isBusy} value={teacher.homeroom?.id ?? ''} onChange={(e) => {
          const section_id = e.target.value ? Number(e.target.value) : null;
          run(async () => ((await register(`/teachers/${teacher.id}/homeroom/`, { section_id })) ? 'Homeroom class saved.' : undefined));
        }}>
          <option value="">None</option>
          {sections.map((s) => (
            <option key={s.id} value={s.id}>{s.name}{s.homeroom_teacher_name && s.homeroom_teacher !== teacher.id ? ` (now ${s.homeroom_teacher_name})` : ''}</option>
          ))}
        </Select>

        <section>
          <h3 className="mb-2 text-sm font-semibold">Courses</h3>
          {teacher.courses.length === 0 && <p className="text-sm text-muted-foreground">No courses yet.</p>}
          {teacher.courses.map((c: any) => (
            <div key={c.id} className="flex items-center justify-between py-1 text-sm border-b">
              <span><strong>{c.subject_name}</strong> · {c.section_name}</span>
              <Button variant="ghost" className="px-2" title={`Remove ${c.subject_name} in ${c.section_name}`} disabled={isBusy} onClick={() => {
                if (window.confirm(`Remove ${c.subject_name} in ${c.section_name}? Its timetable periods are removed too. Grades are kept.`)) {
                  run(async () => { await api.delete(`/subject-teachers/${c.id}/`); return 'Course removed.'; });
                }
              }}><Trash2 size={14} /></Button>
            </div>
          ))}
          {adding ? (
            <form className="p-3 mt-3 space-y-3 border rounded-lg" onSubmit={(e) => {
              e.preventDefault();
              if (adding.sections.length === 0) {
                setMessage({ kind: 'error', text: 'Tick at least one class.' });
                return;
              }
              run(async () => {
                const saved = await register(`/teachers/${teacher.id}/assign/`, { subject_id: Number(adding.subject), section_ids: adding.sections });
                if (!saved) return;
                setAdding(null);
                return 'Course added.';
              });
            }}>
              <CourseFields value={adding} onChange={setAdding} subjects={subjects} sections={sections} />
              <div className="flex justify-end gap-3">
                <Button type="button" variant="ghost" size="sm" onClick={() => setAdding(null)}>Cancel</Button>
                <Button type="submit" size="sm" isLoading={isBusy}>Add</Button>
              </div>
            </form>
          ) : teacher.is_active && (
            <Button variant="outline" size="sm" className="mt-3" onClick={() => setAdding(EMPTY_COURSE)}><Plus size={14} /> Add a course</Button>
          )}
        </section>

        {hasClasses && (
          <details className="pt-4 text-sm border-t" open={!teacher.is_active}>
            <summary className="font-semibold cursor-pointer">Leaving the school? Hand over all classes</summary>
            <form className="grid items-end gap-3 mt-3 sm:grid-cols-[1fr_auto]" onSubmit={(e) => {
              e.preventDefault();
              if (!window.confirm(`Give every course, timetable period and the homeroom of ${fullName(teacher)} to the chosen teacher?`)) return;
              run(async () => {
                const { message: text } = (await api.post(`/teachers/${teacher.id}/hand_over/`, { to_teacher_id: Number(successor) })).data;
                setSuccessor('');
                return text;
              });
            }}>
              <Select label="New teacher" required value={successor} onChange={(e) => setSuccessor(e.target.value)}>
                <option value="">Choose a teacher...</option>
                {teachers.filter((t) => t.is_active && t.id !== teacher.id).map((t) => <option key={t.id} value={t.id}>{fullName(t)} ({t.username})</option>)}
              </Select>
              <Button type="submit" isLoading={isBusy}>Hand over</Button>
            </form>
          </details>
        )}
      </div>
    </Modal>
  );
};

export default ManageTeacher;
