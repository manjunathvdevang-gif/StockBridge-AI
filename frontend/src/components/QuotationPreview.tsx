import { Printer } from 'lucide-react';
import { Dialog } from './ui/dialog';
import { Button } from './ui/button';
import { calculateDeterministicTotals } from '@/api/client';
import { formatINR } from '@/lib/utils';
import type { Order } from '@/types';

interface QuotationPreviewProps {
  open: boolean;
  onClose: () => void;
  order: Order;
  quantities: Record<string, number>;
  discountPct: number;
}

export function QuotationPreview({
  open,
  onClose,
  order,
  quantities,
  discountPct,
}: QuotationPreviewProps) {
  const { gross, discount, gst, total } = calculateDeterministicTotals(order, quantities, discountPct);

  return (
    <Dialog open={open} onClose={onClose} title={`Proforma GST Quotation · ${order.id}`}>
      <div className="space-y-4">
        <div className="flex flex-wrap justify-between gap-4 border-b border-slate-800 pb-3 text-sm">
          <div>
            <p className="text-xs uppercase tracking-wider text-slate-400">Billed To</p>
            <p className="font-semibold text-slate-100">{order.customer_name}</p>
            <p className="text-xs text-slate-400">
              {order.khata.city} · Buyer ID #{order.customer_id}
            </p>
          </div>
          <div className="text-right">
            <p className="text-xs uppercase tracking-wider text-slate-400">Delivery Window</p>
            <p className="font-medium text-amber-300">{order.facts.delivery_window}</p>
            <p className="text-xs text-slate-400">GSTIN: 29AABCS1429B1ZB</p>
          </div>
        </div>

        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase text-slate-400">
              <th className="py-2">SKU</th>
              <th className="py-2">Qty</th>
              <th className="py-2">Unit Rate</th>
              <th className="py-2 text-right">Line Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {order.items.map((it) => {
              const qty = quantities[it.id] ?? it.qty_requested;
              return (
                <tr key={it.id}>
                  <td className="py-2.5">
                    <div className="font-medium">{it.matched_name}</div>
                    <div className="text-xs text-slate-400">{it.sku_code}</div>
                  </td>
                  <td className="py-2.5">{qty}</td>
                  <td className="py-2.5">{formatINR(it.unit_price)}</td>
                  <td className="py-2.5 text-right">{formatINR(qty * it.unit_price)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>

        <div className="space-y-1 border-t border-slate-800 pt-3 text-right text-sm">
          <div className="text-slate-400">Subtotal: {formatINR(gross)}</div>
          <div className="text-slate-400">Trade Discount ({discountPct}%): − {formatINR(discount)}</div>
          <div className="text-slate-400">CGST + SGST (18%): + {formatINR(gst)}</div>
          <div className="pt-1 text-lg font-semibold text-amber-300">Grand Total: {formatINR(total)}</div>
        </div>

        <div className="no-print flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>
            Close
          </Button>
          <Button onClick={() => window.print()}>
            <Printer className="h-4 w-4" />
            Print / Export PDF
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
