import React, { useState, useEffect } from 'react';
import api from '../../api/axios';
import Input from '../../components/ui/Input';
import Button from '../../components/ui/Button';
import Select from '../../components/ui/Select';
import { useBranding } from '../../context/BrandingContext';
import { errorMessage } from '../../utils/api';

interface SchoolConfig {
  id?: number;
  name: string;
  primary_color: string;
  secondary_color: string;
  grading_scale: string;
  missing_score_policy: string;
  pass_mark: string;
  max_failed_subjects: number | string | null;
  auto_fee_reminders: boolean;
  logo?: string | null;
  principal_signature?: File | string | null;
}

const Settings: React.FC = () => {
  const [config, setConfig] = useState<SchoolConfig>({
    name: 'My School',
    primary_color: '#000000',
    secondary_color: '#FFFFFF',
    grading_scale: 'PERCENTAGE',
    missing_score_policy: 'INCOMPLETE',
    pass_mark: '50',
    max_failed_subjects: null,
    auto_fee_reminders: false,
    principal_signature: null
  });
  const { refreshBranding } = useBranding();
  const [logoFile, setLogoFile] = useState<File | null>(null);
  const [signatureFile, setSignatureFile] = useState<File | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    const fetchConfig = async () => {
      try {
        const response = await api.get('/schools/');
        if (response.data.length > 0) {
          setConfig(response.data[0]);
        }
      } catch (error) {
        console.error("Failed to fetch settings", error);
      }
    };
    fetchConfig();
  }, []);

  const handleSave = async () => {
    setIsSaving(true);
    setMessage('');
    try {
      const formData = new FormData();
      formData.append('name', config.name);
      formData.append('primary_color', config.primary_color);
      formData.append('secondary_color', config.secondary_color);
      formData.append('grading_scale', config.grading_scale);
      formData.append('missing_score_policy', config.missing_score_policy);
      formData.append('pass_mark', config.pass_mark);
      formData.append('max_failed_subjects', String(config.max_failed_subjects ?? ''));
      formData.append('auto_fee_reminders', String(config.auto_fee_reminders));
      if (logoFile) {
        formData.append('logo', logoFile);
      }
      if (signatureFile) {
        formData.append('principal_signature', signatureFile);
      }

      const headers = { 'Content-Type': 'multipart/form-data' };

      const res = config.id
        ? await api.patch(`/schools/${config.id}/`, formData, { headers })
        : await api.post('/schools/', formData, { headers });
      setConfig(res.data);
      setLogoFile(null);
      setSignatureFile(null);
      await refreshBranding();
      setMessage('Settings saved successfully!');
    } catch (error) {
      setMessage(errorMessage(error, 'Failed to save settings.'));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">School Settings</h1>
        <p className="text-sm text-muted-foreground">Configure your school's branding and grading system.</p>
      </div>
      
      <div className="p-6 border rounded-lg shadow-sm bg-card text-card-foreground">
        {message && (
          <div className={`p-3 mb-6 text-sm border rounded-md ${message.includes('success') ? 'bg-success/10 text-success border-success/20' : 'bg-destructive/10 text-destructive border-destructive/20'}`}>
            {message.includes('success') ? '✓' : '✗'} {message}
          </div>
        )}
        
        <div className="space-y-4">
          <Input 
            label="School Name"
            value={config.name}
            onChange={(e) => setConfig({...config, name: e.target.value})}
          />
          
          <div className="grid gap-4 md:grid-cols-2">
            <Input 
              label="Primary Color"
              type="color"
              value={config.primary_color}
              onChange={(e) => setConfig({...config, primary_color: e.target.value})}
              className="h-10 p-1"
            />
            <Input 
              label="Secondary Color"
              type="color"
              value={config.secondary_color}
              onChange={(e) => setConfig({...config, secondary_color: e.target.value})}
              className="h-10 p-1"
            />
          </div>
          
          <div>
            <label className="block mb-1.5 text-sm font-medium" htmlFor="logo">School Logo (PNG/JPG)</label>
            {config.logo && <img src={config.logo} alt="Current logo" className="object-contain h-16 mb-2" />}
            <input id="logo" type="file" accept="image/*" className="w-full text-sm" onChange={(e) => setLogoFile(e.target.files?.[0] ?? null)} />
          </div>
          <p className="text-xs text-muted-foreground">The name, logo and colours appear across the portal, on report cards and on receipts. Black with white keeps the standard theme.</p>

          <h2 className="pt-4 font-semibold border-t">Grading rules</h2>
          <Select label="Show scores as" value={config.grading_scale} onChange={(e) => setConfig({...config, grading_scale: e.target.value})}>
            <option value="PERCENTAGE">Percentage (0-100)</option>
            <option value="GPA">GPA (0.0-4.0)</option>
            <option value="LETTER">Letter Grade (A, B, C...)</option>
          </Select>
          <Select label="When a student has no score for an exam" value={config.missing_score_policy} onChange={(e) => setConfig({...config, missing_score_policy: e.target.value})}>
            <option value="INCOMPLETE">Keep the result incomplete until it is resolved</option>
            <option value="ZERO">Count it as zero</option>
          </Select>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Pass mark (%)" type="number" min="0" max="100" step="0.01" value={config.pass_mark} onChange={(e) => setConfig({...config, pass_mark: e.target.value})} />
            <Input label="Most failed subjects allowed" type="number" min="0" placeholder="No limit" value={config.max_failed_subjects ?? ''} onChange={(e) => setConfig({...config, max_failed_subjects: e.target.value})} />
          </div>
          <p className="text-xs text-muted-foreground">Used to suggest who passes the year. Changing the missing-score rule applies the next time term grades are computed.</p>

          <h2 className="pt-4 font-semibold border-t">Fees</h2>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={config.auto_fee_reminders} onChange={(e) => setConfig({...config, auto_fee_reminders: e.target.checked})} />
            Remind guardians automatically about invoices that are overdue or due within a week
          </label>

          <div className="flex flex-col w-full mb-4">
            <label className="mb-1.5 text-sm font-medium text-foreground">Principal Signature (PNG/JPG)</label>
            {typeof config.principal_signature === 'string' && config.principal_signature && (
              <div className="mb-2">
                <img src={config.principal_signature} alt="Current Signature" className="h-16 object-contain bg-white border p-1 rounded" />
              </div>
            )}
            <input 
              type="file"
              accept="image/*"
              className="flex w-full px-3 py-2 text-sm bg-input border rounded-md border-border text-foreground"
              onChange={(e) => {
                if (e.target.files && e.target.files[0]) {
                  setSignatureFile(e.target.files[0]);
                }
              }}
            />
          </div>
          
          <div className="flex justify-end pt-4">
            <Button variant="primary" onClick={handleSave} isLoading={isSaving}>
              Save Settings
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Settings;
