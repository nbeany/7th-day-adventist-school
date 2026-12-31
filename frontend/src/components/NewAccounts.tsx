import React from 'react';
import { useBranding } from '../context/BrandingContext';
import Button from './ui/Button';
import { Printer } from 'lucide-react';

export interface Account {
  name: string;
  role: string;
  username: string;
  temporary_password: string;
}

/** Sign-in details to hand over. The passwords exist only on this screen. */
const NewAccounts: React.FC<{ message: string; accounts: Account[]; onDone: () => void }> = ({ message, accounts, onDone }) => {
  const { name: schoolName } = useBranding();

  const print = () => {
    const page = window.open('', '_blank', 'width=700,height=600');
    if (!page) {
      alert('The browser blocked the print window. Allow pop-ups for this site and try again.');
      return;
    }
    // Built with textContent, so a name can never be read as HTML.
    const add = (parent: HTMLElement, tag: string, text: string, style = '') => {
      const element = page.document.createElement(tag);
      element.textContent = text;
      element.setAttribute('style', style);
      parent.appendChild(element);
      return element;
    };
    page.document.title = 'Sign-in details';
    page.document.body.setAttribute('style', 'font-family: sans-serif; padding: 24px');
    accounts.forEach((account) => {
      const slip = add(page.document.body, 'section', '', 'border: 1px dashed #888; padding: 16px; margin-bottom: 16px; break-inside: avoid');
      add(slip, 'h2', schoolName, 'margin: 0 0 8px; font-size: 18px');
      add(slip, 'p', `${account.name} (${account.role})`, 'margin: 0 0 12px');
      add(slip, 'p', `Website: ${window.location.origin}`, 'margin: 4px 0');
      add(slip, 'p', `Username: ${account.username}`, 'margin: 4px 0; font-family: monospace; font-size: 16px');
      add(slip, 'p', `Temporary password: ${account.temporary_password}`, 'margin: 4px 0; font-family: monospace; font-size: 16px');
      add(slip, 'p', 'You will choose your own password the first time you sign in.', 'margin: 12px 0 0; font-size: 12px');
    });
    page.focus();
    page.print();
  };

  return (
    <div className="space-y-4">
      <div className="p-3 text-sm border rounded-md bg-primary/10 border-primary/20" role="status">✓ {message}</div>
      {accounts.length > 0 && (
        <>
          <p className="text-sm text-muted-foreground">
            Print or write these down now. The passwords can't be shown again, but you can reset them later.
          </p>
          {accounts.map((a) => (
            <div key={a.username} className="p-3 text-sm border rounded-md">
              <p className="font-semibold">{a.name} <span className="font-normal text-muted-foreground">({a.role})</span></p>
              <p className="mt-1 font-mono">Username: <span className="select-all">{a.username}</span></p>
              <p className="font-mono">Password: <span className="select-all">{a.temporary_password}</span></p>
            </div>
          ))}
        </>
      )}
      <div className="flex justify-end gap-3">
        {accounts.length > 0 && <Button variant="outline" onClick={print}><Printer size={16} /> Print</Button>}
        <Button onClick={onDone}>Done</Button>
      </div>
    </div>
  );
};

export default NewAccounts;
