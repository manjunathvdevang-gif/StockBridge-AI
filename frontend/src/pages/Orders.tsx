import { useMemo, useState } from 'react';
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  useReactTable,
} from '@tanstack/react-table';
import { FileText, Search } from 'lucide-react';
import { useOrders } from '@/api/client';
import { useAppStore } from '@/store/useAppStore';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input, Select } from '@/components/ui/input';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { QuotationPreview } from '@/components/QuotationPreview';
import { formatINR } from '@/lib/utils';
import type { Order, OrderStatus } from '@/types';

const colHelper = createColumnHelper<Order>();

export function Orders() {
  const { data: orders = [] } = useOrders();
  const { statusFilter, setStatusFilter, searchQuery, setSearchQuery } = useAppStore();
  const [quoteOrder, setQuoteOrder] = useState<Order | null>(null);

  const filteredData = useMemo(() => {
    return orders.filter((o) => {
      const matchesStatus = statusFilter === 'all' || o.status === statusFilter;
      const q = searchQuery.toLowerCase();
      const matchesText =
        !q ||
        o.id.toLowerCase().includes(q) ||
        o.customer_name.toLowerCase().includes(q) ||
        o.raw_message.toLowerCase().includes(q);
      return matchesStatus && matchesText;
    });
  }, [orders, statusFilter, searchQuery]);

  const columns = useMemo(
    () => [
      colHelper.accessor('id', {
        header: 'Order ID',
        cell: (info) => <span className="font-mono text-xs text-amber-300">{info.getValue()}</span>,
      }),
      colHelper.accessor('customer_name', {
        header: 'Buyer',
        cell: (info) => (
          <div>
            <div className="font-medium text-slate-100">{info.getValue()}</div>
            <div className="text-xs text-slate-400">{info.row.original.khata.city}</div>
          </div>
        ),
      }),
      colHelper.accessor('lang', {
        header: 'Language',
        cell: (info) => <Badge variant="outline">{info.getValue().toUpperCase()}</Badge>,
      }),
      colHelper.accessor((row) => row.facts.total_inr, {
        id: 'total_inr',
        header: 'Total (incl. GST)',
        cell: (info) => <span className="font-medium">{formatINR(info.getValue())}</span>,
      }),
      colHelper.accessor((row) => row.khata.risk_flag, {
        id: 'khata',
        header: 'Khata Risk',
        cell: (info) => {
          const val = info.getValue();
          return (
            <Badge variant={val === 'risk' ? 'danger' : val === 'warning' ? 'warning' : 'success'}>
              {val === 'risk' ? 'Overdue / Risk' : 'Healthy'}
            </Badge>
          );
        },
      }),
      colHelper.accessor('status', {
        header: 'Status',
        cell: (info) => {
          const s = info.getValue();
          return (
            <Badge
              variant={
                s === 'approved'
                  ? 'success'
                  : s === 'failed_recovery' || s === 'on_hold'
                    ? 'danger'
                    : 'warning'
              }
            >
              {s.replace('_', ' ')}
            </Badge>
          );
        },
      }),
      colHelper.display({
        id: 'actions',
        header: 'Quote',
        cell: (info) => (
          <Button size="sm" variant="outline" onClick={() => setQuoteOrder(info.row.original)}>
            <FileText className="h-3.5 w-3.5" /> Quote
          </Button>
        ),
      }),
    ],
    []
  );

  const table = useReactTable({
    data: filteredData,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="text-xs font-medium uppercase tracking-widest text-amber-400">
            Deterministic Ledger
          </span>
          <h2 className="mt-0.5 text-2xl font-bold tracking-tight">Orders &amp; Khata Tracking</h2>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <Input
              className="pl-9"
              placeholder="Search buyer or order ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as OrderStatus | 'all')}
          >
            <option value="all">All Statuses</option>
            <option value="awaiting_approval">Awaiting Approval</option>
            <option value="partial_dispatch">Partial Dispatch</option>
            <option value="approved">Approved</option>
            <option value="failed_recovery">Failed Recovery</option>
            <option value="on_hold">On Hold</option>
          </Select>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Order Register ({filteredData.length})</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((hg) => (
                <TableRow key={hg.id}>
                  {hg.headers.map((header) => (
                    <TableHead key={header.id}>
                      {flexRender(header.column.columnDef.header, header.getContext())}
                    </TableHead>
                  ))}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {table.getRowModel().rows.map((row) => (
                <TableRow key={row.id}>
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {quoteOrder && (
        <QuotationPreview
          open={Boolean(quoteOrder)}
          onClose={() => setQuoteOrder(null)}
          order={quoteOrder}
          quantities={quoteOrder.approved_quantities}
          discountPct={quoteOrder.discount_pct}
        />
      )}
    </div>
  );
}
