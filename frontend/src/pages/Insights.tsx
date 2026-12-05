import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  ALIAS_LEARNING_CURVE,
  BENCHMARK_ACCURACY,
  ORDER_FUNNEL_DATA,
} from '@/api/mockData';

export function Insights() {
  return (
    <div className="space-y-6">
      <div>
        <span className="text-xs font-medium uppercase tracking-widest text-amber-400">
          ML Evaluation &amp; Telemetry
        </span>
        <h2 className="mt-0.5 text-2xl font-bold tracking-tight">
          Extraction Benchmarks &amp; Alias Learning Curve
        </h2>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Gemini Zero-Shot vs. Fine-Tuned + Alias Memory</CardTitle>
            <Badge variant="success">100-Order Benchmark</Badge>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={BENCHMARK_ACCURACY}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="segment" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', color: '#f8fafc' }}
                />
                <Legend />
                <Bar dataKey="geminiZeroShot" name="Gemini Zero-Shot (%)" fill="#64748b" radius={[4, 4, 0, 0]} />
                <Bar dataKey="fineTunedMemory" name="StockBridge + Memory (%)" fill="#fbbf24" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Customer Alias-Learning Curve (Weeks 1–8)</CardTitle>
            <Badge variant="warning">Compounding Memory</Badge>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={ALIAS_LEARNING_CURVE}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="week" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} domain={[50, 100]} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', color: '#f8fafc' }}
                />
                <Area
                  type="monotone"
                  dataKey="accuracy"
                  name="Auto-Resolution Accuracy (%)"
                  stroke="#fbbf24"
                  fill="#fbbf24"
                  fillOpacity={0.2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>End-to-End Wholesale Order Funnel</CardTitle>
          <Badge variant="outline">Weekly Throughput</Badge>
        </CardHeader>
        <CardContent className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={ORDER_FUNNEL_DATA} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis type="number" stroke="#94a3b8" fontSize={12} />
              <YAxis dataKey="stage" type="category" stroke="#cbd5e1" fontSize={12} width={170} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', color: '#f8fafc' }}
              />
              <Bar dataKey="count" name="Orders" fill="#34d399" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
