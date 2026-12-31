import React, { type SelectHTMLAttributes } from 'react';

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
}

const Select: React.FC<SelectProps> = ({ label, className = '', children, ...props }) => (
  <label className="flex flex-col w-full">
    {label && <span className="mb-1.5 text-sm font-medium text-foreground">{label}</span>}
    <select
      className={`flex w-full px-3 py-2 text-sm transition-colors bg-input border rounded-md border-border text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50 ${className}`}
      {...props}
    >
      {children}
    </select>
  </label>
);

export default Select;
