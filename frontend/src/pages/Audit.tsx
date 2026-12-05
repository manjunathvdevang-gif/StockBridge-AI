import { useState } from 'react';
import { RotateCcw, ZapOff } from 'lucide-react';
import { useApprove, useOrders } from '@/api/client';
import { AuditTimeline } from '@/components/AuditTimeline';
import { Button } from '@/components/ui/button';

export function Audit() {
  const { data: orders = [] } = useOrders();
  const approveMutation = useApprove();
  const [selectedId, setSelectedId] = useState<string>('ORD-8943');

  const order = orders.find((o) => o.id === selectedId) ?? orders[0];
  if (!order) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="text-xs font-medium uppercase tracking-widest text-amber-400">
            Idempotency &amp; Failure Recovery
          </span>
          <h2 className="mt-0.5 text-2xl font-bold tracking-tight">Audit Log &amp; Saga Demo</h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {orders.map((o) => (
            <Button
              key={o.id}
              size="sm"
              variant={o.id === order.id ? 'default' : 'outline'}
              onClick={() => setSelectedId(o.id)}
            >
              {o.id}
            </Button>
          ))}
          <Button
            size="sm"
            variant="destructive"
            onClick={() =>
              approveMutation.mutate({
                orderId: order.id,
                planId: order.selected_plan_id,
                action: 'simulate_crash',
              })
            }
          >
            <ZapOff className="h-3.5 w-3.5" /> Simulate Crash
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              approveMutation.mutate({
                orderId: order.id,
                planId: order.selected_plan_id,
                action: 'retry',
              })
            }
          >
            <RotateCcw className="h-3.5 w-3.5" /> Retry Idempotently
          </Button>
        </div>
      </div>

      <AuditTimeline
        orderId={order.id}
        events={order.events}
        onRetry={() =>
          approveMutation.mutate({
            orderId: order.id,
            planId: order.selected_plan_id,
            action: 'retry',
          })
        }
      />
    </div>
  );
}
