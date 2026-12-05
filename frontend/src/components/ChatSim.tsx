import { useState } from 'react';
import { Mic, MicOff, Send, Volume2 } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Input } from './ui/input';
import { Button } from './ui/button';
import { useVoiceRecorder } from '@/api/client';
import type { ChatMessage, Order } from '@/types';

interface ChatSimProps {
  order: Order;
  onSendMessage?: (text: string) => void;
}

export function ChatSim({ order, onSendMessage }: ChatSimProps) {
  const [draft, setDraft] = useState('');
  const [extraMessages, setExtraMessages] = useState<ChatMessage[]>([]);

  const { recording, start, stop } = useVoiceRecorder(order.customer_id, (transcript, reply) => {
    const now = new Date().toTimeString().slice(0, 5);
    setExtraMessages((prev) => [
      ...prev,
      { id: `m-${Date.now()}-1`, sender: 'customer', text: transcript, ts: now, is_voice: true },
      { id: `m-${Date.now()}-2`, sender: 'munim', text: reply, ts: now },
    ]);
    onSendMessage?.(transcript);
  });

  const baseMessages: ChatMessage[] = [
    {
      id: `${order.id}-in`,
      sender: 'customer',
      text: order.raw_message,
      translation: order.translated_message,
      lang: order.lang,
      ts: '10:42',
    },
    {
      id: `${order.id}-out`,
      sender: 'munim',
      text: `Evaluated ${order.items.length} SKU(s) via customer memory. ${order.facts.credit_reason}. Ranked 3 fulfilment plans for owner approval.`,
      ts: '10:42',
    },
  ];

  const messages = [...baseMessages, ...extraMessages];

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    const now = new Date().toTimeString().slice(0, 5);
    setExtraMessages((prev) => [
      ...prev,
      { id: `m-${Date.now()}-c`, sender: 'customer', text, ts: now },
      {
        id: `m-${Date.now()}-m`,
        sender: 'munim',
        text: `Parsed "${text}" — updated deterministic stock check and ranked plans.`,
        ts: now,
      },
    ]);
    onSendMessage?.(text);
    setDraft('');
  };

  return (
    <Card className="flex h-full flex-col">
      <CardHeader>
        <div>
          <CardTitle>WhatsApp &amp; Voice Simulator</CardTitle>
          <p className="mt-0.5 text-xs text-slate-400">
            {order.customer_name} · #{order.customer_id} ({order.khata.city})
          </p>
        </div>
        <Badge variant="success">{order.lang.toUpperCase()} Detected</Badge>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex-1 space-y-3 overflow-y-auto rounded-lg border border-slate-800/80 bg-slate-950/70 p-3.5 max-h-[340px]">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`max-w-[88%] rounded-xl px-3.5 py-2.5 text-sm ${
                m.sender === 'customer'
                  ? 'bg-slate-800/90 text-slate-100'
                  : 'ml-auto border border-amber-500/30 bg-amber-500/10 text-amber-50'
              }`}
            >
              <div className="mb-1 flex items-center justify-between gap-3 text-[10px] uppercase tracking-wider text-slate-400">
                <span className="flex items-center gap-1">
                  {m.is_voice && <Volume2 className="h-3 w-3 text-amber-400" />}
                  {m.sender === 'customer' ? order.customer_name : 'StockBridge AI Munim'}
                </span>
                <span>{m.ts}</span>
              </div>
              <p className="leading-relaxed">{m.text}</p>
              {m.translation && (
                <p className="mt-1.5 border-t border-slate-700/70 pt-1.5 text-xs text-slate-400">
                  {m.translation}
                </p>
              )}
            </div>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="flex items-center gap-2">
          <Button
            type="button"
            variant={recording ? 'destructive' : 'outline'}
            size="icon"
            onClick={recording ? stop : start}
            title={recording ? 'Stop recording' : 'Record voice note'}
          >
            {recording ? <MicOff className="h-4 w-4 animate-pulse" /> : <Mic className="h-4 w-4" />}
          </Button>
          <Input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder='Try "Anna, 10 fans mattu 20 bulbs..."'
          />
          <Button type="submit" size="md">
            <Send className="h-3.5 w-3.5" />
            Send
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
