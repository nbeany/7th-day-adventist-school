import React, { useState, useEffect } from 'react';
import api from '../../api/axios';
import AttendanceReport from '../../components/AttendanceReport';
import Alert, { type Message } from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import Select from '../../components/ui/Select';
import { Download } from 'lucide-react';
import { downloadFile, errorMessage } from '../../utils/api';

const daysAgo = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().split('T')[0];
};

const AttendanceHistory: React.FC = () => {
  const [sections, setSections] = useState<any[]>([]);
  const [selectedSection, setSelectedSection] = useState('');
  const [startDate, setStartDate] = useState(daysAgo(30));
  const [endDate, setEndDate] = useState(daysAgo(0));
  const [isExporting, setIsExporting] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  useEffect(() => {
    api.get('/sections/?page_size=1000')
      .then((res) => {
        setSections(res.data);
        if (res.data.length > 0) setSelectedSection(res.data[0].id.toString());
      })
      .catch((error) => console.error(error));
  }, []);

  const query = selectedSection ? `section=${selectedSection}&start_date=${startDate}&end_date=${endDate}` : null;

  const handleExport = async () => {
    setIsExporting(true);
    setMessage(null);
    try {
      await downloadFile(`/attendance/export/?${query}`, `attendance_${startDate}_to_${endDate}.csv`);
    } catch (error) {
      setMessage({ kind: 'error', text: errorMessage(error, 'Failed to export attendance.') });
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Attendance History & Reports</h1>
        <p className="text-sm text-muted-foreground">View attendance records and summary statistics.</p>
      </div>
      <div className="grid items-end gap-4 p-4 border rounded-lg sm:grid-cols-2 lg:grid-cols-4 bg-card">
        <Select label="Section" value={selectedSection} onChange={(e) => setSelectedSection(e.target.value)}>
          {sections.length === 0 && <option value="">No sections assigned</option>}
          {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Input label="From" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        <Input label="To" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
        <Button variant="outline" onClick={handleExport} isLoading={isExporting} disabled={!query}>
          <Download size={16} /> Export CSV
        </Button>
      </div>
      <Alert message={message} />
      <AttendanceReport query={query} />
    </div>
  );
};

export default AttendanceHistory;
