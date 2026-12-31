import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell } from 'lucide-react';
import api from '../../api/axios';
import Button from '../ui/Button';

const REFRESH_MS = 5 * 60 * 1000;

const NotificationBell: React.FC = () => {
  const navigate = useNavigate();
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState<any[] | null>(null);

  const fetchUnread = useCallback(async () => {
    try {
      setUnread((await api.get('/notifications/unread_count/')).data.unread);
    } catch (error) {
      console.error('Failed to load notifications', error);
    }
  }, []);

  useEffect(() => {
    fetchUnread();
    const timer = setInterval(fetchUnread, REFRESH_MS);
    return () => clearInterval(timer);
  }, [fetchUnread]);

  const toggle = async () => {
    if (items) {
      setItems(null);
      return;
    }
    try {
      setItems((await api.get('/notifications/?page_size=20')).data);
      if (unread > 0) {
        await api.post('/notifications/mark_all_read/');
        setUnread(0);
      }
    } catch (error) {
      console.error('Failed to load notifications', error);
    }
  };

  return (
    <div className="relative">
      <Button variant="ghost" onClick={toggle} className="relative px-2" title="Notifications" aria-label={`Notifications, ${unread} unread`}>
        <Bell size={16} />
        {unread > 0 && (
          <span className="absolute -top-1 -right-1 min-w-[18px] px-1 text-[10px] leading-[18px] text-center font-bold rounded-full bg-primary text-primary-foreground">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </Button>
      {items && (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setItems(null)} />
          <div className="fixed right-3 z-40 mt-2 overflow-y-auto border rounded-lg left-3 top-14 max-h-96 bg-card shadow-elevated sm:absolute sm:left-auto sm:right-0 sm:top-full sm:w-80">
            {items.length === 0 && <p className="p-6 text-sm text-center text-muted-foreground">No notifications yet.</p>}
            {items.map((n) => (
              <button
                key={n.id}
                className={`block w-full p-4 text-left text-sm border-b last:border-b-0 hover:bg-muted ${n.is_read ? '' : 'bg-primary/5'}`}
                onClick={() => {
                  setItems(null);
                  if (n.link) navigate(n.link);
                }}
              >
                <span className="block font-semibold">{n.title}</span>
                <span className="block mt-1 text-muted-foreground">{n.message}</span>
                <span className="block mt-1 text-xs text-muted-foreground">{new Date(n.created_at).toLocaleDateString()}</span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
};

export default NotificationBell;
