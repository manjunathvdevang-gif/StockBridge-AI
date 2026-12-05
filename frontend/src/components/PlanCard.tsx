import { Check } from 'lucide-react';
import { Badge } from './ui/badge';
import type { Plan } from '@/types';

interface PlanCardProps {
  plan: Plan;
  selected: boolean;
  onSelect: () => void;
}

export function PlanCard({ plan, selected, onSelect }: PlanCardProps) {
  const riskVariant =
    plan.credit_risk === 'low' ? 'success' : plan.credit_risk === 'medium' ? 'warning' : 'danger';

  return (
    <button
      type="button"
      onClick={onSelect}
      className={`flex h-full flex-col rounded-xl border p-4 text-left transition-all cursor-pointer ${
        selected
          ? 'border-amber-400 bg-amber-400/10 shadow-[0_0_0_1px_rgba(251,191,36,0.4)]'
          : 'border-slate-800 bg-slate-900/70 hover:border-slate-600'
      }`}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge variant={selected ? 'warning' : 'default'}>Plan {plan.code}</Badge>
          {selected && (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-300">
              <Check className="h-3.5 w-3.5" /> Selected
            </span>
          )}
        </div>
        <span className="text-lg font-bold text-amber-400">{plan.score}/100</span>
      </div>

      <h4 className="text-sm font-semibold text-slate-100">{plan.title}</h4>
      <p className="mt-1 text-xs leading-relaxed text-slate-400">{plan.summary}</p>

      <div className="mt-3 space-y-1 border-t border-slate-800/80 pt-2.5 text-[11px] text-slate-300">
        {plan.steps.map((s) => (
          <div key={s.label} className="flex justify-between gap-2">
            <span className="text-slate-400">{s.label}:</span>
            <span className="font-medium text-right">{s.detail}</span>
          </div>
        ))}
      </div>

      <div className="mt-auto grid grid-cols-3 gap-2 border-t border-slate-800 pt-3 text-xs">
        <div>
          <span className="block text-[10px] uppercase text-slate-500">Margin</span>
          <strong className="text-slate-100">{plan.margin_pct}%</strong>
        </div>
        <div>
          <span className="block text-[10px] uppercase text-slate-500">Delay</span>
          <strong className="text-slate-100">{plan.delay_days === 0 ? 'On Time' : `+${plan.delay_days}d`}</strong>
        </div>
        <div>
          <span className="block text-[10px] uppercase text-slate-500">Credit Risk</span>
          <Badge variant={riskVariant} className="mt-0.5 capitalize">
            {plan.credit_risk}
          </Badge>
        </div>
      </div>
    </button>
  );
}
