import { useEffect, useState } from 'react';
import { ChatSim } from '@/components/ChatSim';
import { ExtractionView } from '@/components/ExtractionView';
import { PlanCard } from '@/components/PlanCard';
import { ApprovalPanel } from '@/components/ApprovalPanel';
import { QuotationPreview } from '@/components/QuotationPreview';
import { AuditTimeline } from '@/components/AuditTimeline';
import { useApprove, useOrders } from '@/api/client';
import { useAppStore } from '@/store/useAppStore';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';

export function Enquiries() {
  const { data: orders = [] } = useOrders();
  const { activeOrderId, setActiveOrderId } = useAppStore();
  const approveMutation = useApprove();

  const order = orders.find((o) => o.id === activeOrderId) ?? orders[0];
  const [selectedPlanId, setSelectedPlanId] = useState<string>(order?.selected_plan_id ?? '');
  const [quoteOpen, setQuoteOpen] = useState(false);
  const [quoteData, setQuoteData] = useState<{
    quantities: Record<string, number>;
    discountPct: number;
  }>({ quantities: {}, discountPct: 0 });

  useEffect(() => {
    if (order) setSelectedPlanId(order.selected_plan_id);
  }, [order?.id, order?.selected_plan_id]);

  if (!order) return null;

  const selectedPlan =
    order.facts.plans.find((p) => p.id === selectedPlanId) ?? order.facts.plans[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="text-xs font-medium uppercase tracking-widest text-amber-400">
            LangGraph Agentic Flow
          </span>
          <h2 className="mt-0.5 text-2xl font-bold tracking-tight">
            Enquiry Workbench &amp; Plan Optimizer
          </h2>
        </div>

        <div className="flex flex-wrap gap-2">
          {orders.map((o) => (
            <button
              key={o.id}
              type="button"
              onClick={() => setActiveOrderId(o.id)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                o.id === order.id
                  ? 'border-amber-400 bg-amber-400/15 text-amber-300'
                  : 'border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-100'
              }`}
            >
              {o.id} · {o.customer_name}
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <ChatSim order={order} />
        </div>

        <div className="space-y-6 lg:col-span-8">
          <ExtractionView order={order} />

          <Card>
            <CardHeader>
              <CardTitle>Top 3 Ranked Fulfilment Plans</CardTitle>
              <Badge variant="outline">Inventory + Khata + Margin</Badge>
            </CardHeader>
            <CardContent className="grid gap-3 md:grid-cols-3">
              {order.facts.plans.map((plan) => (
                <PlanCard
                  key={plan.id}
                  plan={plan}
                  selected={plan.id === selectedPlan.id}
                  onSelect={() => setSelectedPlanId(plan.id)}
                />
              ))}
            </CardContent>
          </Card>

          <ApprovalPanel
            order={order}
            selectedPlan={selectedPlan}
            onOpenQuotation={(quantities, discountPct) => {
              setQuoteData({ quantities, discountPct });
              setQuoteOpen(true);
            }}
          />

          <AuditTimeline
            orderId={order.id}
            events={order.events}
            onRetry={() =>
              approveMutation.mutate({
                orderId: order.id,
                planId: selectedPlan.id,
                action: 'retry',
              })
            }
          />
        </div>
      </div>

      <QuotationPreview
        open={quoteOpen}
        onClose={() => setQuoteOpen(false)}
        order={order}
        quantities={quoteData.quantities}
        discountPct={quoteData.discountPct}
      />
    </div>
  );
}
