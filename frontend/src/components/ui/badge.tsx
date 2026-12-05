import * as React from 'react';
import { cn } from '@/lib/utils';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: 'default' | 'success' | 'warning' | 'danger' | 'outline';
}

export function Badge({ className, variant = 'default', ...props }: BadgeProps) {
  const styles: Record<NonNullable<BadgeProps['variant']>, string> = {
    default: 'bg-slate-800 text-slate-200 border-slate-700',
    success: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    warning: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
    danger: 'bg-rose-500/15 text-rose-300 border-rose-500/35',
    outline: 'bg-transparent text-slate-300 border-slate-700',
  };
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium',
        styles[variant],
        className
      )}
      {...props}
    />
  );
}
