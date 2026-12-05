import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ArrowRight, CheckCircle2, Clock, ShieldAlert, TrendingUp } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { useOrders } from '@/api/client';
import { useAppStore } from '@/store/useAppStore';
import { formatINR } from '@/lib/utils';

export function Dashboard() {
  const { t } = useTranslation();
  const { data: orders = [] } = useOrders();
  const { setActiveOrderId } = useAppStore();

  const pendingCount = orders.filter((o) => o.status === 'awaiting_approval').length;
  const riskExposed = orders
    .filter((o) => o.khata.risk_flag === 'risk')
    .reduce((acc, o) => acc + o.khata.outstanding_inr, 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="text-xs font-medium uppercase tracking-widest text-amber-400">
            Operations Overview
          </span>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-slate-100">
            Digital Munim Command Center
          </h2>
        </div>
        <Link to="/enquiries">
          <Button>
            Open Live Enquiries <ArrowRight className="h-4 w-4" />
          </Button>
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs">{t('kpi.pendingApprovals')}</span>
              <Clock className="h-4 w-4 text-amber-400" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-100">{pendingCount}</p>
            <p className="mt-1 text-xs text-slate-400">Awaiting owner sign-off</p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs">{t('kpi.ordersToday')}</span>
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-100">{orders.length}</p>
            <p className="mt-1 text-xs text-slate-400">Kanglish, Hinglish &amp; Voice</p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs">{t('kpi.creditProtected')}</span>
              <ShieldAlert className="h-4 w-4 text-rose-400" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-100">{formatINR(riskExposed)}</p>
            <p className="mt-1 text-xs text-slate-400">Flagged via Khata guardrails</p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs">{t('kpi.avgExtraction')}</span>
              <TrendingUp className="h-4 w-4 text-amber-400" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-100">94.5%</p>
            <p className="mt-1 text-xs text-slate-400">With buyer alias memory</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Active WhatsApp &amp; Voice Queue</CardTitle>
          <Badge variant="outline">Real-Time Triage</Badge>
        </CardHeader>
        <CardContent className="divide-y divide-slate-800/80 p-0">
          {orders.map((ord) => (
            <div
              key={ord.id}
              className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-amber-300">{ord.id}</span>
                  <span className="font-medium text-slate-100">{ord.customer_name}</span>
                  <Badge variant={ord.khata.risk_flag === 'risk' ? 'danger' : 'success'}>
                    Khata: {formatINR(ord.khata.outstanding_inr)}
                  </Badge>
                  <Badge
                    variant={
                      ord.status === 'approved'
                        ? 'success'
                        : ord.status === 'failed_recovery'
                          ? 'danger'
                          : 'warning'
                    }
                  >
                    {ord.status.replace('_', ' ')}
                  </Badge>
                </div>
                <p className="text-sm text-slate-300">"{ord.raw_message}"</p>
                <p className="text-xs text-slate-400">{ord.facts.credit_reason}</p>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <Link
                  to="/enquiries"
                  onClick={() => setActiveOrderId(ord.id)}
                >
                  <Button size="sm" variant="outline">
                    Inspect &amp; Approve
                  </Button>
                </Link>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
