import { create } from 'zustand';
import type { LanguageCode, OrderStatus } from '@/types';

interface AppState {
  language: LanguageCode;
  currentCustomerId: string;
  activeOrderId: string;
  statusFilter: OrderStatus | 'all';
  searchQuery: string;
  setLanguage: (lang: LanguageCode) => void;
  setCurrentCustomerId: (id: string) => void;
  setActiveOrderId: (id: string) => void;
  setStatusFilter: (status: OrderStatus | 'all') => void;
  setSearchQuery: (q: string) => void;
}

export const useAppStore = create<AppState>((set) => ({
  language: 'en',
  currentCustomerId: 'KH-204',
  activeOrderId: 'ORD-8941',
  statusFilter: 'all',
  searchQuery: '',
  setLanguage: (language) => set({ language }),
  setCurrentCustomerId: (currentCustomerId) => set({ currentCustomerId }),
  setActiveOrderId: (activeOrderId) => set({ activeOrderId }),
  setStatusFilter: (statusFilter) => set({ statusFilter }),
  setSearchQuery: (searchQuery) => set({ searchQuery }),
}));
