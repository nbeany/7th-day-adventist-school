import React from 'react';
import Select from './ui/Select';

export interface CourseInput {
  subject: string;
  sections: number[];
}

export const EMPTY_COURSE: CourseInput = { subject: '', sections: [] };

interface Props {
  value: CourseInput;
  onChange: (value: CourseInput) => void;
  subjects: any[];
  sections: any[];
}

/** One subject and the classes it is taught in. */
const CourseFields: React.FC<Props> = ({ value, onChange, subjects, sections }) => (
  <div className="space-y-3">
    <Select label="Subject" required value={value.subject} onChange={(e) => onChange({ ...value, subject: e.target.value })}>
      <option value="">Choose a subject...</option>
      {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
    </Select>
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium">In which classes?</legend>
      <div className="grid gap-1 overflow-y-auto sm:grid-cols-2 max-h-40">
        {sections.map((s) => (
          <label key={s.id} className="flex items-center gap-2 px-2 py-1 text-sm rounded-md hover:bg-muted">
            <input
              type="checkbox" checked={value.sections.includes(s.id)}
              onChange={(e) => onChange({
                ...value, sections: e.target.checked ? [...value.sections, s.id] : value.sections.filter((id) => id !== s.id),
              })}
            />
            {s.name}
          </label>
        ))}
      </div>
    </fieldset>
  </div>
);

export default CourseFields;
