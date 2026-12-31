import React, { type ReactNode } from 'react';

export interface Message {
  kind: 'success' | 'error' | 'info';
  text: ReactNode;
}

const styles = {
  success: 'bg-success/10 text-success border-success/20',
  error: 'bg-destructive/10 text-destructive border-destructive/20',
  info: 'bg-primary/10 text-foreground border-primary/20',
};

const Alert: React.FC<{ message: Message | null }> = ({ message }) =>
  message ? (
    <div role={message.kind === 'error' ? 'alert' : 'status'} className={`p-3 text-sm border rounded-md ${styles[message.kind]}`}>
      {message.text}
    </div>
  ) : null;

export default Alert;
