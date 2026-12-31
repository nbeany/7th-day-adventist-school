import React, { type ReactNode } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Award, BookOpen, CalendarCheck, CalendarDays, ClipboardList, DollarSign, FileText, GraduationCap, History, Key,
  LayoutDashboard, LogOut, Menu, Presentation, Settings, Users, X, type LucideIcon
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useBranding } from '../../context/BrandingContext';
import NotificationBell from './NotificationBell';
import Button from '../ui/Button';
import Modal from '../ui/Modal';
import Input from '../ui/Input';
import api from '../../api/axios';

interface LayoutProps {
  children: ReactNode;
}

interface NavItem {
  to: string;
  label: string;
  title?: string;
  icon: LucideIcon;
  roles?: string[];
}

const STAFF = ['ADMIN', 'TEACHER'];
const FAMILY = ['STUDENT', 'PARENT'];

const MAIN_NAV: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/students', label: 'Students', title: 'Student Information System', icon: Users, roles: ['ADMIN'] },
  { to: '/guardians', label: 'Guardians', title: 'Guardian Profiles', icon: Users, roles: ['ADMIN'] },
  { to: '/teachers', label: 'Teachers', icon: Presentation, roles: ['ADMIN'] },
  { to: '/attendance', label: 'Attendance', title: 'Daily Attendance', icon: CalendarCheck, roles: STAFF },
  { to: '/attendance-history', label: 'Att. History', title: 'Attendance History & Reports', icon: ClipboardList, roles: STAFF },
  { to: '/my-attendance', label: 'Attendance', icon: CalendarCheck, roles: FAMILY },
  { to: '/academics', label: 'Academics', title: 'Academic Structure', icon: GraduationCap, roles: ['ADMIN'] },
  { to: '/timetable', label: 'Timetable', icon: CalendarDays },
  { to: '/gradebook', label: 'Gradebook', icon: BookOpen, roles: STAFF },
  { to: '/class-results', label: 'Class Results', icon: Award, roles: STAFF },
  { to: '/my-grades', label: 'My Grades', icon: BookOpen, roles: FAMILY },
  { to: '/report-cards', label: 'Report Cards', icon: FileText },
  { to: '/fees', label: 'Fee Structure', icon: DollarSign, roles: ['ADMIN'] },
  { to: '/invoices', label: 'Invoices & Payments', icon: DollarSign, roles: ['ADMIN', 'PARENT'] },
];

const SYSTEM_NAV: NavItem[] = [
  { to: '/users', label: 'User Accounts', icon: Users, roles: ['ADMIN'] },
  { to: '/settings', label: 'Settings', title: 'School Settings', icon: Settings, roles: ['ADMIN'] },
  { to: '/audit-log', label: 'Audit Log', icon: History, roles: ['ADMIN'] },
];

const Layout: React.FC<LayoutProps> = ({ children }) => {
  const { user, logout, replaceTokens } = useAuth();
  const { name: schoolName, logo } = useBranding();
  const location = useLocation();
  const [isMenuOpen, setIsMenuOpen] = React.useState(false);
  const mustChangePassword = !!user?.must_change_password;
  const [isPasswordModalOpen, setIsPasswordModalOpen] = React.useState(false);
  const [passwordData, setPasswordData] = React.useState({ old_password: '', new_password: '', confirm_password: '' });
  const [passwordStatus, setPasswordStatus] = React.useState({ error: '', success: '' });
  const [isChangingPassword, setIsChangingPassword] = React.useState(false);

  React.useEffect(() => {
    if (mustChangePassword) {
      setIsPasswordModalOpen(true);
    }
  }, [mustChangePassword]);

  const handleChangePassword = async () => {
    setPasswordStatus({ error: '', success: '' });
    if (passwordData.new_password !== passwordData.confirm_password) {
      setPasswordStatus({ error: 'New passwords do not match.', success: '' });
      return;
    }
    if (passwordData.new_password.length < 8) {
      setPasswordStatus({ error: 'New password must be at least 8 characters.', success: '' });
      return;
    }
    setIsChangingPassword(true);
    try {
      const { data } = await api.post('/users/change_password/', {
        old_password: passwordData.old_password,
        new_password: passwordData.new_password
      });
      replaceTokens(data.access, data.refresh);
      setPasswordStatus({ error: '', success: 'Password changed successfully!' });
      setTimeout(() => {
        setIsPasswordModalOpen(false);
        setPasswordData({ old_password: '', new_password: '', confirm_password: '' });
        setPasswordStatus({ error: '', success: '' });
      }, 1500);
    } catch (error: any) {
      setPasswordStatus({ error: error.response?.data?.error || 'Failed to change password.', success: '' });
    } finally {
      setIsChangingPassword(false);
    }
  };

  const visible = (items: NavItem[]) => items.filter((item) => !item.roles || item.roles.includes(user?.role || ''));
  const current = [...MAIN_NAV, ...SYSTEM_NAV].find((item) => location.pathname === item.to || location.pathname.startsWith(`${item.to}/`));
  const systemItems = visible(SYSTEM_NAV);

  const renderLink = ({ to, label, icon: Icon }: NavItem) => (
    <NavLink
      key={to}
      to={to}
      onClick={() => setIsMenuOpen(false)}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2 text-sm font-medium transition-colors rounded-md ${
          isActive ? 'bg-sidebar-primary text-sidebar-primary-foreground' : 'text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground'
        }`
      }
    >
      <Icon size={18} /> {label}
    </NavLink>
  );

  return (
    <div className="flex min-h-screen bg-background">
      {isMenuOpen && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setIsMenuOpen(false)} />}

      {/* Always visible on large screens, a slide-in drawer below that. */}
      <aside
        className={`fixed top-0 bottom-0 left-0 z-40 flex flex-col w-64 border-r transition-transform duration-200 bg-sidebar-background border-sidebar-border text-sidebar-foreground lg:translate-x-0 lg:visible ${
          isMenuOpen ? 'translate-x-0' : '-translate-x-full invisible'
        }`}
      >
        <div className="flex items-center h-16 gap-3 px-6 border-b shrink-0 border-sidebar-border text-sidebar-foreground">
          <img src={logo} alt="" className="object-contain w-8 h-8" />
          <span className="flex-1 text-sm font-bold leading-tight tracking-tight line-clamp-2">{schoolName}</span>
          <button className="p-1 lg:hidden" onClick={() => setIsMenuOpen(false)} aria-label="Close menu">
            <X size={18} />
          </button>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          <div className="px-3 pt-4 pb-2 text-xs font-semibold tracking-wider uppercase text-sidebar-foreground/50">Main</div>
          {visible(MAIN_NAV).map(renderLink)}
          {systemItems.length > 0 && (
            <div className="px-3 pt-6 pb-2 text-xs font-semibold tracking-wider uppercase text-sidebar-foreground/50">System</div>
          )}
          {systemItems.map(renderLink)}
        </nav>
      </aside>

      {/* min-w-0 lets wide tables scroll inside the page instead of stretching it. */}
      <main className="flex flex-col flex-1 min-w-0 lg:ml-64">
        <header className="sticky top-0 z-20 flex items-center justify-between h-16 gap-2 px-3 border-b sm:px-6 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60 border-border">
          <div className="flex items-center min-w-0 gap-2">
            <button className="p-2 rounded-md lg:hidden hover:bg-accent" onClick={() => setIsMenuOpen(true)} aria-label="Open menu">
              <Menu size={20} />
            </button>
            <div className="text-sm font-semibold tracking-tight truncate">{current?.title || current?.label || 'Portal'}</div>
          </div>
          <div className="flex items-center gap-1 sm:gap-4 shrink-0">
            <div className="flex items-center gap-2">
              <div className="flex items-center justify-center w-8 h-8 text-xs font-semibold rounded-full bg-primary text-primary-foreground">
                {user?.username?.charAt(0)?.toUpperCase() || '?'}
              </div>
              <span className="hidden text-sm font-medium sm:inline text-foreground">{user?.username || 'User'}</span>
            </div>
            {!mustChangePassword && <NotificationBell />}
            <Button variant="ghost" onClick={() => setIsPasswordModalOpen(true)} className="px-2" title="Change Password">
              <Key size={16} />
            </Button>
            <Button variant="ghost" onClick={logout} className="px-2" title="Log out">
              <LogOut size={16} />
            </Button>
          </div>
        </header>
        <div className="flex-1 p-3 sm:p-6 animate-fade-in">
          {!mustChangePassword && children}
        </div>
      </main>

      <Modal
        isOpen={isPasswordModalOpen}
        onClose={() => {
          if (mustChangePassword) return;
          setIsPasswordModalOpen(false);
          setPasswordStatus({ error: '', success: '' });
          setPasswordData({ old_password: '', new_password: '', confirm_password: '' });
        }}
        title="Change Password"
      >
        <div className="space-y-4">
          {mustChangePassword && (
            <div className="p-3 text-sm border rounded-md bg-primary/10 text-foreground border-primary/20">
              Your account was created with a temporary password. Set a new password to continue.
            </div>
          )}
          {passwordStatus.error && (
            <div className="p-3 text-sm border rounded-md bg-destructive/10 text-destructive border-destructive/20">{passwordStatus.error}</div>
          )}
          {passwordStatus.success && (
            <div className="p-3 text-sm border rounded-md bg-success/10 text-success border-success/20">✓ {passwordStatus.success}</div>
          )}
          <Input 
            label="Current Password" 
            type="password" 
            value={passwordData.old_password} 
            onChange={(e) => setPasswordData({...passwordData, old_password: e.target.value})} 
          />
          <Input 
            label="New Password" 
            type="password" 
            value={passwordData.new_password} 
            onChange={(e) => setPasswordData({...passwordData, new_password: e.target.value})} 
            placeholder="Min 8 characters"
          />
          <Input 
            label="Confirm New Password" 
            type="password" 
            value={passwordData.confirm_password} 
            onChange={(e) => setPasswordData({...passwordData, confirm_password: e.target.value})} 
          />
        </div>
        <div className="flex justify-end gap-3 pt-4">
          {!mustChangePassword && (
            <Button variant="ghost" onClick={() => setIsPasswordModalOpen(false)}>Cancel</Button>
          )}
          <Button variant="primary" onClick={handleChangePassword} isLoading={isChangingPassword}>Change Password</Button>
        </div>
      </Modal>
    </div>
  );
};

export default Layout;
