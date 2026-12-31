import React, { useEffect, useState } from 'react';
import api from '../api/axios';
import { useDebouncedValue } from '../hooks/useDebouncedValue';
import { fullName } from '../utils/api';
import Input from './ui/Input';
import Select from './ui/Select';
import { UserCheck } from 'lucide-react';

export const RELATIONSHIPS = ['Father', 'Mother', 'Grandparent', 'Uncle', 'Aunt', 'Brother', 'Sister', 'Guardian', 'Other'];

export interface GuardianInput {
  existing: any | null;
  phone_number: string;
  first_name: string;
  last_name: string;
  relationship: string;
  allow_shared_phone: boolean;
}

export const EMPTY_GUARDIAN: GuardianInput = {
  existing: null, phone_number: '', first_name: '', last_name: '', relationship: '', allow_shared_phone: false,
};

/** What the API expects: a known guardian's id, or a new one's details. */
export function guardianPayload({ existing, ...details }: GuardianInput) {
  return existing ? { guardian_id: existing.id, relationship: details.relationship } : details;
}

/** Relationship options, keeping any older value that isn't in the list. */
export const RelationshipOptions: React.FC<{ current?: string }> = ({ current }) => (
  <>
    <option value="">Choose...</option>
    {current && !RELATIONSHIPS.includes(current) && <option value={current}>{current}</option>}
    {RELATIONSHIPS.map((r) => <option key={r} value={r}>{r}</option>)}
  </>
);

interface Props {
  value: GuardianInput;
  onChange: (value: GuardianInput) => void;
  /** Guardians that can't be chosen, e.g. those already linked. */
  excludeIds?: number[];
}

/**
 * One guardian. While the phone number or name is typed, people who are
 * already registered are offered, so a sibling's parent is one click away
 * and never gets a second account.
 */
const GuardianFields: React.FC<Props> = ({ value, onChange, excludeIds = [] }) => {
  const [matches, setMatches] = useState<any[]>([]);
  const set = (change: Partial<GuardianInput>) => onChange({ ...value, ...change });

  const phone = value.phone_number.replace(/\D/g, '');
  const name = `${value.first_name} ${value.last_name}`.trim();
  const query = useDebouncedValue(value.existing ? '' : phone.length >= 6 ? value.phone_number : name.length >= 3 ? name : '', 300);

  useEffect(() => {
    let isCurrent = true;
    setMatches([]);
    if (query) {
      api.get(`/guardians/?page_size=5&search=${encodeURIComponent(query)}`)
        .then((res) => isCurrent && setMatches(res.data))
        .catch((error) => console.error('Failed to search guardians', error));
    }
    return () => { isCurrent = false; };
  }, [query]);

  const relationship = (
    <Select label="Relationship to student *" required value={value.relationship} onChange={(e) => set({ relationship: e.target.value })}>
      <RelationshipOptions />
    </Select>
  );

  if (value.existing) {
    const children = value.existing.student_relations.map((r: any) => fullName(r)).join(', ');
    return (
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-3 p-3 text-sm border rounded-md bg-primary/10 border-primary/20">
          <span>
            <strong>{fullName(value.existing.user)}</strong> · {value.existing.user.phone_number || 'no phone'}
            {children && <span className="block text-xs text-muted-foreground">Guardian of {children}</span>}
          </span>
          <button type="button" className="text-xs underline shrink-0" onClick={() => onChange({ ...EMPTY_GUARDIAN, relationship: value.relationship })}>Change</button>
        </div>
        {relationship}
      </div>
    );
  }

  const offered = matches.filter((g) => !excludeIds.includes(g.id));

  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Phone number *" type="tel" required placeholder="0911 22 33 44" value={value.phone_number} onChange={(e) => set({ phone_number: e.target.value, allow_shared_phone: false })} />
        {relationship}
        <Input label="First name *" required value={value.first_name} onChange={(e) => set({ first_name: e.target.value })} />
        <Input label="Last name *" required value={value.last_name} onChange={(e) => set({ last_name: e.target.value })} />
      </div>
      {offered.length > 0 && (
        <div className="p-3 border rounded-md border-primary/30 bg-primary/5">
          <p className="mb-2 text-xs font-semibold">Already registered? Click to use the same person:</p>
          {offered.map((g) => (
            <button
              key={g.id} type="button"
              className="flex items-center w-full gap-2 px-2 py-2 text-sm text-left rounded-md hover:bg-primary/10"
              onClick={() => set({ existing: g })}
            >
              <UserCheck size={16} className="shrink-0" />
              <span>
                <strong>{fullName(g.user)}</strong> · {g.user.phone_number || 'no phone'}
                <span className="block text-xs text-muted-foreground">
                  {g.student_relations.length ? `Guardian of ${g.student_relations.map((r: any) => fullName(r)).join(', ')}` : 'No children linked'}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export default GuardianFields;
