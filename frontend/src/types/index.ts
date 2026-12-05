export type LanguageCode = 'en' | 'kn' | 'hi';

export type OrderStatus =
  | 'awaiting_approval'
  | 'approved'
  | 'partial_dispatch'
  | 'on_hold'
  | 'failed_recovery';

export interface ParsedItem {
  id: string;
  sku_code: string;
  sku_text: string;
  matched_name: string;
  alias_used: string;
  qty_requested: number;
  qty_available: number;
  qty_reserved: number;
  unit_price: number;
  gst_rate: number;
  confidence: number; // 0 to 1
  ambiguous?: boolean;
  note?: string;
}

export interface PlanStep {
  label: string;
  detail: string;
}

export interface Plan {
  id: string;
  code: 'A' | 'B' | 'C';
  title: string;
  summary: string;
  steps: PlanStep[];
  margin_pct: number;
  delay_days: number;
  credit_risk: 'low' | 'medium' | 'high';
  score: number;
  proposed_quantities: Record<string, number>;
  suggested_discount_pct: number;
}

export interface KhataSnapshot {
  customer_id: string;
  customer_name: string;
  city: string;
  tier: string;
  outstanding_inr: number;
  credit_limit_inr: number;
  overdue_days: number;
  avg_settlement_days: number;
  risk_flag: 'ok' | 'warning' | 'risk';
}

export interface Facts {
  ship_now_units: number;
  pending_units: number;
  subtotal_inr: number;
  gst_inr: number;
  total_inr: number;
  delivery_window: string;
  credit_flag: 'ok' | 'warning' | 'risk';
  credit_reason: string;
  plans: Plan[];
}

export interface AuditEvent {
  key: string;
  order_id: string;
  step: string;
  detail: string;
  status: 'attempted' | 'done' | 'failed';
  ts: string;
  idempotency_key: string;
  retryable?: boolean;
}

export interface Order {
  id: string;
  customer_id: string;
  customer_name: string;
  raw_message: string;
  translated_message: string;
  lang: 'kn-en' | 'hi-en' | 'en' | 'kn';
  confidence: number;
  delivery_requested: string;
  status: OrderStatus;
  created_at: string;
  items: ParsedItem[];
  khata: KhataSnapshot;
  facts: Facts;
  selected_plan_id: string;
  discount_pct: number;
  approved_quantities: Record<string, number>;
  events: AuditEvent[];
}

export interface Product {
  id: string;
  sku_code: string;
  name: string;
  category: string;
  aliases: string[];
  unit_price: number;
  gst_rate: number;
  stock_on_hand: number;
  stock_reserved: number;
  reorder_level: number;
  margin_pct: number;
}

export interface ChatMessage {
  id: string;
  sender: 'customer' | 'munim';
  text: string;
  translation?: string;
  lang?: string;
  ts: string;
  is_voice?: boolean;
}
