import { useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from '@tanstack/react-table';
import { Plus } from 'lucide-react';
import { useProducts, useUpsertProduct } from '@/api/client';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Dialog } from '@/components/ui/dialog';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { formatINR } from '@/lib/utils';
import type { Product } from '@/types';

const productSchema = z.object({
  sku_code: z.string().min(2, 'Required'),
  name: z.string().min(3, 'Required'),
  category: z.string().min(2, 'Required'),
  aliasesText: z.string().min(2, 'Enter comma-separated aliases'),
  unit_price: z.coerce.number().positive(),
  gst_rate: z.coerce.number().min(0).max(28),
  stock_on_hand: z.coerce.number().int().min(0),
  stock_reserved: z.coerce.number().int().min(0),
  reorder_level: z.coerce.number().int().min(0),
  margin_pct: z.coerce.number().min(0).max(100),
});

type ProductForm = z.infer<typeof productSchema>;
const colHelper = createColumnHelper<Product>();

export function Catalogue() {
  const { data: products = [] } = useProducts();
  const upsert = useUpsertProduct();
  const [open, setOpen] = useState(false);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProductForm>({
    resolver: zodResolver(productSchema),
    defaultValues: {
      gst_rate: 18,
      stock_reserved: 0,
      reorder_level: 10,
      margin_pct: 18,
    },
  });

  const onSubmit = (values: ProductForm) => {
    upsert.mutate(
      {
        sku_code: values.sku_code,
        name: values.name,
        category: values.category,
        aliases: values.aliasesText.split(',').map((s) => s.trim()).filter(Boolean),
        unit_price: values.unit_price,
        gst_rate: values.gst_rate,
        stock_on_hand: values.stock_on_hand,
        stock_reserved: values.stock_reserved,
        reorder_level: values.reorder_level,
        margin_pct: values.margin_pct,
      },
      {
        onSuccess: () => {
          reset();
          setOpen(false);
        },
      }
    );
  };

  const columns = useMemo(
    () => [
      colHelper.accessor('sku_code', {
        header: 'SKU',
        cell: (i) => <span className="font-mono text-xs text-amber-300">{i.getValue()}</span>,
      }),
      colHelper.accessor('name', {
        header: 'Product Name',
        cell: (i) => (
          <div>
            <div className="font-medium text-slate-100">{i.getValue()}</div>
            <div className="text-xs text-slate-400">Aliases: {i.row.original.aliases.join(', ')}</div>
          </div>
        ),
      }),
      colHelper.accessor('unit_price', {
        header: 'Unit Rate',
        cell: (i) => formatINR(i.getValue()),
      }),
      colHelper.display({
        id: 'available',
        header: 'Available / Reserved',
        cell: (i) => {
          const p = i.row.original;
          const avail = Math.max(0, p.stock_on_hand - p.stock_reserved);
          return (
            <div className="flex items-center gap-2">
              <Badge variant={avail <= p.reorder_level ? 'warning' : 'success'}>
                {avail} free
              </Badge>
              <span className="text-xs text-slate-400">({p.stock_reserved} locked)</span>
            </div>
          );
        },
      }),
      colHelper.accessor('margin_pct', {
        header: 'Margin',
        cell: (i) => `${i.getValue()}%`,
      }),
    ],
    []
  );

  const table = useReactTable({
    data: products,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <span className="text-xs font-medium uppercase tracking-widest text-amber-400">
            Inventory &amp; Alias Memory
          </span>
          <h2 className="mt-0.5 text-2xl font-bold tracking-tight">Electrical Shop Catalogue</h2>
        </div>
        <Button onClick={() => setOpen(true)}>
          <Plus className="h-4 w-4" /> Add SKU
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Active SKUs ({products.length})</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((hg) => (
                <TableRow key={hg.id}>
                  {hg.headers.map((h) => (
                    <TableHead key={h.id}>
                      {flexRender(h.column.columnDef.header, h.getContext())}
                    </TableHead>
                  ))}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {table.getRowModel().rows.map((r) => (
                <TableRow key={r.id}>
                  {r.getVisibleCells().map((c) => (
                    <TableCell key={c.id}>
                      {flexRender(c.column.columnDef.cell, c.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Dialog open={open} onClose={() => setOpen(false)} title="Add Catalogue SKU">
        <form onSubmit={handleSubmit(onSubmit)} className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="text-xs text-slate-400">SKU Code</label>
            <Input {...register('sku_code')} placeholder="CAB-POL-15" className="mt-1" />
            {errors.sku_code && <p className="mt-1 text-xs text-rose-400">{errors.sku_code.message}</p>}
          </div>
          <div>
            <label className="text-xs text-slate-400">Category</label>
            <Input {...register('category')} placeholder="Cables" className="mt-1" />
          </div>
          <div className="sm:col-span-2">
            <label className="text-xs text-slate-400">Product Name</label>
            <Input {...register('name')} placeholder="Polycab 1.5sqmm FR Wire (90m)" className="mt-1" />
          </div>
          <div className="sm:col-span-2">
            <label className="text-xs text-slate-400">Customer Shorthand Aliases (comma separated)</label>
            <Input {...register('aliasesText')} placeholder="1.5 wire, polycab coil, red wire" className="mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-400">Unit Price (INR)</label>
            <Input type="number" {...register('unit_price')} className="mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-400">Stock on Hand</label>
            <Input type="number" {...register('stock_on_hand')} className="mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-400">Margin (%)</label>
            <Input type="number" step="0.1" {...register('margin_pct')} className="mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-400">GST Rate (%)</label>
            <Input type="number" {...register('gst_rate')} className="mt-1" />
          </div>
          <div className="mt-2 flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={upsert.isPending}>
              Save SKU
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
