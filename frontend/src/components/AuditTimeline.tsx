import { AlertCircle, CheckCircle2, Clock, RotateCcw } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Button } from './ui/button';
import { useLiveEvents } from '@/api/client';
import type { AuditEvent } from '@/types';

interface AuditTimelineProps {
  orderId: string;
  events: AuditEvent[];
  onRetry?: () => void;
}

export function AuditTimeline({ orderId, events: fallbackEvents, onRetry }: AuditTimelineProps) {
  const events = useLiveEvents(orderId, fallbackEvents);

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Event-Sourced Saga &amp; Audit Timeline</CardTitle>
          <p className="mt-0.5 text-xs text-slate-400">
            Append-only execution log for {orderId} (SSE + Idempotency Keys)
          </p>
        </div>
        <Badge variant="outline">{events.length} Events</Badge>
      </CardHeader>
      <CardContent className="space-y-3">
        {events.map((ev) => (
          <div
            key={ev.key}
            className={`flex flex-col gap-2 rounded-lg border px-4 py-3 sm:flex-row sm:items-center sm:justify-between ${
              ev.status === 'done'
                ? 'border-emerald-500/30 bg-emerald-500/5'
                : ev.status === 'failed'
                  ? 'border-rose-500/40 bg-rose-500/10'
                  : 'border-amber-500/30 bg-amber-500/5'
            }`}
          >
            <div className="flex items-start gap-3">
              {ev.status === 'done' ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              ) : ev.status === 'failed' ? (
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              ) : (
                <Clock className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              )}
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-slate-100">{ev.step}</span>
                  <Badge
                    variant={
                      ev.status === 'done' ? 'success' : ev.status === 'failed' ? 'danger' : 'warning'
                    }
                  >
                    {ev.status}
                  </Badge>
                  {ev.status === 'failed' && ev.retryable && onRetry && (
                    <Button size="sm" variant="outline" onClick={onRetry} className="h-6 px-2 text-[11px]">
                      <RotateCcw className="h-3 w-3" /> Retry Safely
                    </Button>
                  )}
                </div>
                <p className="mt-1 text-xs text-slate-300">{ev.detail}</p>
              </div>
            </div>

            <div className="text-right font-mono text-[11px] text-slate-400">
              <div>{ev.ts}</div>
              <div>{ev.idempotency_key}</div>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
