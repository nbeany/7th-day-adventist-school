import React, { useEffect, useState } from 'react';
import api from '../api/axios';
import { usePagedList } from '../hooks/usePagedList';
import LoadMore from './ui/LoadMore';
import Table from './ui/Table';

const BADGES: Record<string, string> = {
  PRESENT: 'bg-green-500/10 text-green-700',
  ABSENT: 'bg-red-500/10 text-red-700',
  LATE: 'bg-yellow-500/10 text-yellow-700',
  EXCUSED: 'bg-blue-500/10 text-blue-700',
};

const CARDS = [
  { key: 'present', label: 'Present' },
  { key: 'absent', label: 'Absent' },
  { key: 'late', label: 'Late' },
  { key: 'excused', label: 'Excused' },
];

/** Totals and records for any attendance filter (?student=…&start_date=…).
 *  Totals come from the server, so they cover every page. */
const AttendanceReport: React.FC<{ query: string | null; showStudent?: boolean }> = ({ query, showStudent = true }) => {
  const [summary, setSummary] = useState<any>(null);
  const { items, count, isLoading, loadMore } = usePagedList(query && `/attendance/?${query}`);

  useEffect(() => {
    let isCurrent = true;
    setSummary(null);
    if (query) {
      api.get(`/attendance/summary/?${query}`)
        .then((res) => isCurrent && setSummary(res.data))
        .catch((error) => console.error('Failed to load attendance totals', error));
    }
    return () => { isCurrent = false; };
  }, [query]);

  return (
    <div className="space-y-6">
      {summary?.total > 0 && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {CARDS.map(({ key, label }) => (
            <div key={key} className="p-4 border rounded-lg bg-card">
              <p className="text-sm text-muted-foreground">{label}</p>
              <p className="text-2xl font-bold">{summary[key]}</p>
              <p className="text-xs text-muted-foreground">{((summary[key] / summary.total) * 100).toFixed(1)}% of {summary.total}</p>
            </div>
          ))}
        </div>
      )}

      <Table columns={showStudent ? ['Date', 'Student', 'Status', 'Notes'] : ['Date', 'Status', 'Notes']}>
        {items.map((r) => (
          <tr key={r.id}>
            <td className="p-4 whitespace-nowrap">{r.date}</td>
            {showStudent && <td className="p-4 font-medium">{r.student_name}</td>}
            <td className="p-4">
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${BADGES[r.status]}`}>{r.status}</span>
            </td>
            <td className="p-4 text-muted-foreground">{r.notes || '—'}</td>
          </tr>
        ))}
        {items.length === 0 && (
          <tr>
            <td colSpan={4} className="p-8 text-center text-muted-foreground">
              {isLoading ? 'Loading...' : 'No attendance recorded for this period.'}
            </td>
          </tr>
        )}
      </Table>
      <LoadMore shown={items.length} count={count} isLoading={isLoading} onLoadMore={loadMore} />
    </div>
  );
};

export default AttendanceReport;
