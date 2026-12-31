import React, { type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  size?: 'md' | 'lg';
}

const Modal: React.FC<ModalProps> = ({ isOpen, onClose, title, children, size = 'md' }) => {
  if (!isOpen) return null;

  // Rendered on <body>: inside the page it would sit under the top bar.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 bg-background/80 backdrop-blur-sm animate-fade-in" onClick={onClose}>
      <div 
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`relative w-full max-h-[calc(100dvh-1.5rem)] overflow-y-auto p-4 sm:p-6 border rounded-lg shadow-elevated bg-card text-card-foreground animate-slide-up ${size === 'lg' ? 'max-w-3xl' : 'max-w-lg'}`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4 pb-4 border-b border-border">
          <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
          <button 
            className="p-1 transition-colors rounded-sm opacity-70 hover:opacity-100 hover:bg-accent" 
            onClick={onClose}
            aria-label="Close"
          >
            <X size={20} />
          </button>
        </div>
        <div>
          {children}
        </div>
      </div>
    </div>,
    document.body
  );
};

export default Modal;
