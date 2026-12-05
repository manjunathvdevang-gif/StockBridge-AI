import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';
import { SEED_ORDERS, SEED_PRODUCTS } from './mockData';
import type { AuditEvent, Order, Product } from '@/types';

const baseURL = import.meta.env.VITE_API_URL || '';

export const api = axios.create({
  baseURL: baseURL || 'http://localhost:8000',
  timeout: 4500,
});

// In-memory store fallback when FastAPI backend isn't running locally
let localOrders: Order[] = structuredClone(SEED_ORDERS);
let localProducts: Product[] = structuredClone(SEED_PRODUCTS);

export function calculateDeterministicTotals(
  order: Order,
  quantities: Record<string, number>,
  discountPct: number
) {
  const gross = order.items.reduce((sum, item) => {
    const qty = Math.max(0, quantities[item.id] ?? item.qty_requested);
    return sum + qty * item.unit_price;
  }, 0);
  const clampedDisc = Math.min(25, Math.max(0, discountPct));
  const discount = gross * (clampedDisc / 100);
  const taxable = gross - discount;
  const gst = taxable * 0.18;
  const total = taxable + gst;
  return { gross, discount, taxable, gst, total };
}

// Orders query with graceful backend-or-local fallback
export const useOrders = () =>
  useQuery<Order[]>({
    queryKey: ['orders'],
    queryFn: async () => {
      if (baseURL) {
        try {
          const r = await api.get<Order[]>('/orders');
          if (Array.isArray(r.data)) return r.data;
        } catch {
          // Fall back cleanly to local seed state for offline/hackathon demo
        }
      }
      return structuredClone(localOrders);
    },
    refetchInterval: 5000,
  });

export const useProducts = () =>
  useQuery<Product[]>({
    queryKey: ['products'],
    queryFn: async () => {
      if (baseURL) {
        try {
          const r = await api.get<Product[]>('/products');
          if (Array.isArray(r.data)) return r.data;
        } catch {
          // Fallback
        }
      }
      return structuredClone(localProducts);
    },
  });

export const useUpsertProduct = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (product: Omit<Product, 'id'> & { id?: string }) => {
      if (baseURL) {
        try {
          const r = await api.post<Product>('/products', product);
          return r.data;
        } catch {
          // Fallback
        }
      }
      if (product.id) {
        localProducts = localProducts.map((p) =>
          p.id === product.id ? ({ ...p, ...product } as Product) : p
        );
        return product as Product;
      }
      const created: Product = {
        ...product,
        id: `PRD-${100 + localProducts.length + 1}`,
      };
      localProducts = [created, ...localProducts];
      return created;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['products'] });
      toast.success('Catalogue updated');
    },
  });
};

export interface ApprovePayload {
  orderId: string;
  planId: string;
  discount?: number;
  quantities?: Record<string, number>;
  action?: 'approve' | 'reject' | 'simulate_crash' | 'retry';
}

export const useApprove = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: ApprovePayload) => {
      if (baseURL && p.action !== 'simulate_crash') {
        try {
          const r = await api.post(`/orders/${p.orderId}/approve`, p);
          return r.data;
        } catch {
          // Fallback to local deterministic saga
        }
      }

      const now = new Date().toTimeString().slice(0, 8);
      localOrders = localOrders.map((ord) => {
        if (ord.id !== p.orderId) return ord;

        if (p.action === 'simulate_crash') {
          const crashEvent: AuditEvent = {
            key: `ev-${Date.now()}`,
            order_id: ord.id,
            step: 'reserve_stock_saga',
            detail: 'Simulated backend crash mid-reservation (lock held safely)',
            status: 'failed',
            ts: now,
            idempotency_key: `idem-${ord.id}-res`,
            retryable: true,
          };
          return {
            ...ord,
            status: 'failed_recovery',
            events: [...ord.events, crashEvent],
          };
        }

        if (p.action === 'reject') {
          const rejectEvent: AuditEvent = {
            key: `ev-${Date.now()}`,
            order_id: ord.id,
            step: 'owner_hold',
            detail: 'Owner placed order on hold pending Khata settlement',
            status: 'done',
            ts: now,
            idempotency_key: `idem-${ord.id}-hold`,
          };
          return {
            ...ord,
            status: 'on_hold',
            events: [...ord.events, rejectEvent],
          };
        }

        const nextQty = p.quantities ?? ord.approved_quantities;
        const nextDisc = p.discount ?? ord.discount_pct;
        const { gst, total, taxable } = calculateDeterministicTotals(ord, nextQty, nextDisc);
        const alreadyApproved = ord.events.some(
          (e) => e.idempotency_key === `idem-${ord.id}-commit` && e.status === 'done'
        );

        const nextEvents = [...ord.events];
        if (!alreadyApproved) {
          nextEvents.push(
            {
              key: `ev-${Date.now()}-1`,
              order_id: ord.id,
              step: 'owner_approval',
              detail: `Owner approved Plan ${p.planId.slice(-1)} (${nextDisc}% disc)`,
              status: 'done',
              ts: now,
              idempotency_key: `idem-${ord.id}-app`,
            },
            {
              key: `ev-${Date.now()}-2`,
              order_id: ord.id,
              step: 'reserve_stock_saga',
              detail:
                p.action === 'retry'
                  ? 'Idempotent retry succeeded — zero duplicate reservations'
                  : 'Stock reserved & WhatsApp confirmation queued',
              status: 'done',
              ts: now,
              idempotency_key: `idem-${ord.id}-commit`,
            }
          );
        }

        const isPartial = ord.items.some(
          (it) => (nextQty[it.id] ?? it.qty_requested) < it.qty_requested
        );

        return {
          ...ord,
          status: isPartial ? 'partial_dispatch' : 'approved',
          selected_plan_id: p.planId,
          discount_pct: nextDisc,
          approved_quantities: nextQty,
          facts: {
            ...ord.facts,
            subtotal_inr: taxable,
            gst_inr: gst,
            total_inr: total,
          },
          events: nextEvents,
        };
      });
      return localOrders.find((o) => o.id === p.orderId);
    },
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: ['orders'] });
      if (vars.action === 'simulate_crash') {
        toast.error(`Saga interrupted on ${vars.orderId} — ready for idempotent retry`);
      } else if (vars.action === 'reject') {
        toast.warning(`Order ${vars.orderId} placed on hold`);
      } else if (vars.action === 'retry') {
        toast.success(`Recovered ${vars.orderId} safely with zero duplicate stock locks`);
      } else {
        toast.success(`Order ${vars.orderId} approved & stock reserved`);
      }
    },
  });
};

// Live saga/audit events (SSE when VITE_API_URL is active, synced with order events otherwise)
export function useLiveEvents(orderId: string, fallbackEvents: AuditEvent[] = []) {
  const [events, setEvents] = useState<AuditEvent[]>(fallbackEvents);

  useEffect(() => {
    setEvents(fallbackEvents);
  }, [orderId, fallbackEvents]);

  useEffect(() => {
    if (!baseURL || !orderId) return;
    let es: EventSource | null = null;
    try {
      es = new EventSource(`${baseURL}/orders/${orderId}/events`);
      es.onmessage = (e) => {
        const parsed = JSON.parse(e.data) as AuditEvent;
        setEvents((prev) =>
          prev.some((p) => p.key === parsed.key) ? prev : [...prev, parsed]
        );
      };
      es.onerror = () => {
        es?.close();
      };
    } catch {
      // Ignore SSE errors when running in offline mock mode
    }
    return () => es?.close();
  }, [orderId]);

  return events;
}

// Voice note recorder -> backend STT or smart local demo fallback
export function useVoiceRecorder(
  customerId: string,
  onTranscribed?: (text: string, replyText: string) => void
) {
  const rec = useRef<MediaRecorder | null>(null);
  const [recording, setRecording] = useState(false);

  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks: Blob[] = [];
      rec.current = new MediaRecorder(stream);
      rec.current.ondataavailable = (e) => chunks.push(e.data);
      rec.current.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const fd = new FormData();
        fd.append('audio', new Blob(chunks, { type: 'audio/webm' }));
        fd.append('customer_id', customerId);
        if (baseURL) {
          try {
            const { data } = await api.post<{
              transcript?: string;
              reply_text: string;
              reply_audio_url?: string;
            }>('/voice', fd);
            if (data.reply_audio_url) {
              new Audio(data.reply_audio_url).play().catch(() => {});
            }
            onTranscribed?.(
              data.transcript || 'Voice note transcribed',
              data.reply_text
            );
            return;
          } catch {
            // Fallback to local Kannada demo transcription
          }
        }
        onTranscribed?.(
          'Anna, 15 fans mattu 20 LED bulbs, naale bekku.',
          'Transcribed Kanglish audio (96% confidence). Checked stock: 8 fans available, 7 short. Generated 3 fulfilment plans.'
        );
      };
      rec.current.start();
      setRecording(true);
    } catch {
      // If mic permission isn't granted in headless/demo env, simulate a 1.2s voice capture
      setRecording(true);
      toast.info('Simulating Kannada voice note capture...');
      setTimeout(() => {
        setRecording(false);
        onTranscribed?.(
          'Anna, 15 fans mattu 20 LED bulbs, naale bekku.',
          'Transcribed Kanglish voice note. Checked inventory & Khata limits.'
        );
      }, 1200);
    }
  };

  const stop = () => {
    if (rec.current && rec.current.state !== 'inactive') {
      rec.current.stop();
    }
    setRecording(false);
  };

  return { recording, start, stop };
}
