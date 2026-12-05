import { useEffect, useState } from 'react';
import { CheckCircle2, FileText, PauseCircle, RotateCcw } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Badge } from './ui/badge';
import { calculateDeterministicTotals, useApprove } from '@/api/client';
import { formatINR } from '@/lib/utils';
import type { Order, Plan } from '@/types';

interface ApprovalPanelProps {
  order: Order;
  selectedPlan: Plan;
  onOpenQuotation: (quantities: Record<string, number>, discountPct: number) => void;
}

export function ApprovalPanel({ order, selectedPlan, onOpenQuotation }: ApprovalPanelProps) {
  const [quantities, setQuantities] = useState<Record<string, number>>(selectedPlan.proposed_quantities);
  const [discountPct, setDiscountPct] = useState<number>(selectedPlan.suggested_discount_pct);
  const approveMutation = useApprove();

  useEffect(() => {
    setQuantities(selectedPlan.proposed_quantities);
    setDiscountPct(selectedPlan.suggested_discount_pct);
  }, [order.id, selectedPlan.id]);

  const { gross, discount, gst, total } = calculateDeterministicTotals(order, quantities, discountPct);

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Owner Approval &amp; Deterministic Calculation</CardTitle>
          <p className="mt-0.5 text-xs text-slate-400">
            Python-exact GST &amp; pricing — AI never invents financial numbers
          </p>
        </div>
        <Badge variant="outline">Idempotency: idem-{order.id}-commit</Badge>
      </CardHeader>

      <CardContent className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <div className="grid gap-3 sm:grid-cols-3">
            {order.items.map((item) => (
              <div key={item.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <label className="block truncate text-[11px] font-medium text-slate-400">
                  {item.sku_code} Qty
                </label>
                <Input
                  type="number"
                  min={0}
                  max={500}
                  className="mt-1.5"
                  value={quantities[item.id] ?? item.qty_requested}
                  onChange={(e) =>
                    setQuantities((prev) => ({
                      ...prev,
                      [item.id]: Math.max(0, Number(e.target.value) || 0),
                    }))
                  }
                />
              </div>
            ))}

            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <label className="block text-[11px] font-medium text-slate-400">Discount (%)</label>
              <Input
                type="number"
                min={0}
                max={25}
                className="mt-1.5"
                value={discountPct}
                onChange={(e) => setDiscountPct(Math.min(25, Math.max(0, Number(e.target.value) || 0)))}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              disabled={approveMutation.isPending}
              onClick={() =>
                approveMutation.mutate({
                  orderId: order.id,
                  planId: selectedPlan.id,
                  discount: discountPct,
                  quantities,
                  action: order.status === 'failed_recovery' ? 'retry' : 'approve',
                })
              }
            >
              <CheckCircle2 className="h-4 w-4" />
              {order.status === 'failed_recovery' ? 'Retry & Commit Safely' : 'Approve & Execute'}
            </Button>

            <Button
              variant="outline"
              onClick={() => onOpenQuotation(quantities, discountPct)}
            >
              <FileText className="h-4 w-4" />
              Quotation Preview
            </Button>

            <Button
              variant="outline"
              disabled={approveMutation.isPending}
              onClick={() =>
                approveMutation.mutate({
                  orderId: order.id,
                  planId: selectedPlan.id,
                  action: 'simulate_crash',
                })
              }
            >
              <RotateCcw className="h-4 w-4" />
              Simulate Crash
            </Button>

            <Button
              variant="destructive"
              disabled={approveMutation.isPending}
              onClick={() =>
                approveMutation.mutate({
                  orderId: order.id,
                  planId: selectedPlan.id,
                  action: 'reject',
                })
              }
            >
              <PauseCircle className="h-4 w-4" />
              Hold / Reject
            </Button>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-sm lg:col-span-2">
          <div className="flex justify-between py-1 text-slate-400">
            <span>Gross Subtotal</span>
            <span>{formatINR(gross)}</span>
          </div>
          <div className="flex justify-between py-1 text-slate-400">
            <span>Trade Discount ({discountPct}%)</span>
            <span>− {formatINR(discount)}</span>
          </div>
          <div className="flex justify-between py-1 text-slate-400">
            <span>Deterministic GST (18%)</span>
            <span>+ {formatINR(gst)}</span>
          </div>
          <div className="mt-2 flex justify-between border-t border-slate-800 pt-2.5 text-base font-semibold text-amber-300">
            <span>Final Payable Total</span>
            <span>{formatINR(total)}</span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
