import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { formatINR } from '@/lib/utils';
import type { Order } from '@/types';

interface ExtractionViewProps {
  order: Order;
}

export function ExtractionView({ order }: ExtractionViewProps) {
  const { khata } = order;
  const utilPct = Math.min(100, Math.round((khata.outstanding_inr / khata.credit_limit_inr) * 100));

  const confBadge = (conf: number, ambiguous?: boolean) => {
    if (conf >= 0.9 && !ambiguous) return <Badge variant="success">{Math.round(conf * 100)}% Match</Badge>;
    if (conf >= 0.75) return <Badge variant="warning">{Math.round(conf * 100)}% Check</Badge>;
    return <Badge variant="danger">{Math.round(conf * 100)}% Ambiguous</Badge>;
  };

  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card className="lg:col-span-3">
        <CardHeader>
          <CardTitle>Extraction &amp; Smart Inventory Check</CardTitle>
          <Badge variant="success">Alias Memory Active</Badge>
        </CardHeader>
        <CardContent className="divide-y divide-slate-800/70 p-0">
          {order.items.map((item) => {
            const shortfall = Math.max(0, item.qty_requested - item.qty_available);
            const pct = Math.min(100, Math.round((item.qty_available / Math.max(1, item.qty_requested)) * 100));
            return (
              <div key={item.id} className="flex flex-col gap-2 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-slate-100">{item.matched_name}</span>
                    {item.ambiguous && (
                      <span className="inline-flex items-center gap-1 text-xs text-amber-400">
                        <AlertTriangle className="h-3.5 w-3.5" /> Ambiguous
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Raw: <code className="text-slate-300">"{item.sku_text}"</code> · {item.alias_used}
                  </p>
                  {item.note && <p className="mt-1 text-xs text-amber-300/90">{item.note}</p>}
                </div>

                <div className="flex items-center gap-3 sm:shrink-0">
                  <div className="w-28 text-right">
                    <div className="text-xs text-slate-300">
                      {item.qty_requested} req / <span className={shortfall > 0 ? 'text-amber-400 font-semibold' : 'text-emerald-400'}>{item.qty_available} avail</span>
                    </div>
                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full ${shortfall > 0 ? 'bg-amber-400' : 'bg-emerald-400'}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                  {shortfall > 0 ? (
                    <Badge variant="warning">{shortfall} Short</Badge>
                  ) : (
                    <Badge variant="success">In Stock</Badge>
                  )}
                  {confBadge(item.confidence, item.ambiguous)}
                </div>
              </div>
            );
          })}
        </CardContent>
      </Card>

      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>Khata Credit Intelligence</CardTitle>
          <Badge variant={khata.risk_flag === 'risk' ? 'danger' : khata.risk_flag === 'warning' ? 'warning' : 'success'}>
            {khata.risk_flag === 'risk' ? (
              <><ShieldAlert className="h-3 w-3" /> Credit Risk</>
            ) : (
              <><CheckCircle2 className="h-3 w-3" /> Healthy</>
            )}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <div className="flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-slate-100">{formatINR(khata.outstanding_inr)}</span>
              <span className="text-xs text-slate-400">Limit {formatINR(khata.credit_limit_inr)} ({utilPct}%)</span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className={`h-full transition-all ${utilPct > 80 ? 'bg-rose-500' : utilPct > 55 ? 'bg-amber-400' : 'bg-emerald-400'}`}
                style={{ width: `${utilPct}%` }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 border-t border-slate-800 pt-3 text-xs">
            <div>
              <span className="text-slate-400">Overdue Ageing</span>
              <p className={`mt-0.5 text-sm font-semibold ${khata.overdue_days > 30 ? 'text-rose-400' : 'text-slate-100'}`}>
                {khata.overdue_days} days
              </p>
            </div>
            <div>
              <span className="text-slate-400">Avg Settlement</span>
              <p className="mt-0.5 text-sm font-semibold text-slate-100">{khata.avg_settlement_days} days</p>
            </div>
          </div>

          <p className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-slate-300">
            {order.facts.credit_reason}
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
