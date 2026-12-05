# StockBridge AI — Frontend-to-Backend API Integration Map

This document maps the existing React + TypeScript frontend (`frontend/src/`, live at `https://stock-bridge-ai.vercel.app/`) to the FastAPI backend (`backend/app/`) without altering any frontend UI, components, routes, or styling.

---

## 1. Existing Frontend Inspection Summary

### Frontend Environment Variable
- `frontend/src/api/client.ts` reads `import.meta.env.VITE_API_URL`.
- When `VITE_API_URL` is configured (e.g. in Vercel Project Settings -> Environment Variables: `VITE_API_URL=https://YOUR-RENDER-BACKEND.onrender.com`), Axios and `EventSource` target the Render backend directly.
- Note: Also documented in Render/Vercel setups alongside `VITE_API_BASE_URL` if referenced externally, while `VITE_API_URL` is the exact variable read by the unmodified `frontend/src/api/client.ts`.

### Existing Frontend Routes (`frontend/src/App.tsx`)
| Route | Page Component | Purpose |
| :--- | :--- | :--- |
| `/` | `Dashboard.tsx` | KPIs (pending approvals, orders count, credit exposure, accuracy) & WhatsApp/Voice triage queue |
| `/enquiries` | `Enquiries.tsx` | `ChatSim` (text + voice), `ExtractionView` (items + Khata card), `PlanCard` (3 ranked plans), `ApprovalPanel`, `AuditTimeline` (SSE), `QuotationPreview` |
| `/orders` | `Orders.tsx` | Searchable & status-filterable order register with Khata risk badges and Proforma Quote modal |
| `/catalogue` | `Catalogue.tsx` | Active SKU inventory table (`available = stock_on_hand - stock_reserved`) & Add SKU modal |
| `/audit` | `Audit.tsx` | Event-sourced saga timeline, Simulate Crash & Idempotent Retry controls |
| `/insights` | `Insights.tsx` | Recharts evaluation benchmarks, alias-learning curve, and order funnel |

---

## 2. Frontend-to-Backend Integration Mapping

### A. Direct Existing Frontend Endpoints (Exact `client.ts` Contract)
| Existing Frontend Feature | Required Backend API | HTTP Method | Notes / Payload Contract |
| :--- | :--- | :--- | :--- |
| Dashboard KPIs, Order Queue, Enquiries Workbench, Orders Register | `/orders` | `GET` | Returns `Order[]` matching `frontend/src/types/index.ts` (`items`, `khata`, `facts.plans`, `approved_quantities`, `events`) |
| Catalogue Table (`useProducts`) | `/products` | `GET` | Returns `Product[]` (`id`, `sku_code`, `name`, `category`, `aliases`, `unit_price`, `gst_rate`, `stock_on_hand`, `stock_reserved`, `reorder_level`, `margin_pct`) |
| Add / Update SKU Form (`useUpsertProduct`) | `/products` | `POST` | Accepts `ProductUpsertIn`, persists SKU in DB, returns `Product` |
| Approve & Execute / Hold-Reject / Simulate Crash / Retry Safely (`useApprove`) | `/orders/{order_id}/approve` | `POST` | Accepts `{ orderId, planId, discount, quantities, action }`, executes transactional saga idempotently, returns updated `Order` |
| Live Audit & Saga Timeline (`useLiveEvents` / `EventSource`) | `/orders/{order_id}/events` | `GET` | Server-Sent Events (`text/event-stream`) emitting `AuditEvent` JSON (`?once=true` supported for polling/tests) |
| Voice Note Recorder (`useVoiceRecorder` in `ChatSim.tsx`) | `/voice` | `POST` | Multipart `audio` + `customer_id`, transcribes via Gemini (or fallback), creates enquiry order, returns `{ transcript, reply_text, order_id }` |
| Health Checks (Render) | `/health`, `/healthz` | `GET` | Returns `{"status": "healthy", "service": "StockBridge AI Backend"}` |

> **Security Note on Compatibility Routes:** Whenever an `Authorization: Bearer <jwt>` header is sent to `/orders`, `/products`, `/orders/{id}/approve`, `/orders/{id}/events`, or `/voice`, the backend enforces full JWT + RBAC + customer data isolation (`403` if a customer attempts approval or inventory mutation). When `ALLOW_DEMO_FRONTEND_COMPAT=true` and no Bearer token is provided, the unmodified Vercel demo UI can still operate seamlessly; set `ALLOW_DEMO_FRONTEND_COMPAT=false` to lock down all compatibility routes behind JWT as well.

### B. Full Authenticated Customer & Owner Portal APIs (`/api/*`, Strict JWT + RBAC)
| Feature / Portal Action | Backend API | HTTP Method | Allowed Roles |
| :--- | :--- | :--- | :--- |
| Login (JWT issuance) | `/api/auth/login` | `POST` | Public |
| Current Authenticated User | `/api/auth/me` | `GET` | `owner`, `staff`, `customer` |
| Customer Profile & Credit Summary | `/api/customer/profile` | `GET` | `customer` |
| Customer Product Catalogue & Search | `/api/customer/products` | `GET` | `customer`, `owner`, `staff` |
| Customer Product Detail | `/api/customer/products/{sku_or_code}` | `GET` | `customer`, `owner`, `staff` |
| Submit Text Order Enquiry (Kn/Hi/En/Code-Mixed) | `/api/customer/enquiries` | `POST` | `customer` (returns `is_confirmed: false`, awaiting owner approval) |
| Submit Voice Order Enquiry | `/api/customer/enquiries/voice` | `POST` | `customer` |
| Submit Cart Order | `/api/customer/orders` | `POST` | `customer` |
| Customer Order History (Isolated) | `/api/customer/orders` | `GET` | `customer` (own orders only) |
| Customer Order Tracking (Isolated) | `/api/customer/orders/{order_code}` | `GET` | `customer` (403 on other customers) |
| Customer Khata & Ledger Entries (Isolated) | `/api/customer/khata` | `GET` | `customer` (own ledger only) |
| Customer Payment History (Isolated) | `/api/customer/payments` | `GET` | `customer` (own payments only) |
| Customer Quotations (Isolated) | `/api/customer/quotations` | `GET` | `customer` (own quotations only) |
| Owner Order Inbox | `/api/owner/orders` | `GET` | `owner`, `staff` |
| Owner Order Detail + Top-3 Match Candidates | `/api/owner/orders/{order_code}` | `GET` | `owner`, `staff` |
| Owner Approve / Modify / Reject / Crash / Retry | `/api/owner/orders/{order_code}/approve` | `POST` | `owner` |
| Owner Resolve Ambiguous SKU & Save Alias | `/api/owner/orders/{order_code}/items/{item_code}/resolve` | `POST` | `owner` |
| Owner Inventory List & Low-Stock Flags | `/api/owner/inventory` | `GET` | `owner`, `staff` |
| Owner Upsert Inventory SKU | `/api/owner/inventory` | `POST` | `owner`, `staff` |
| Owner Customer List & Khata Status | `/api/owner/customers` | `GET` | `owner`, `staff` |
| Owner Overdue Customers Report | `/api/owner/customers/overdue` | `GET` | `owner`, `staff` |
| Generate Multilingual Khata Reminder Draft | `/api/owner/customers/{customer_code}/reminder-draft` | `POST` | `owner` (`sent: false` explicitly) |
| List / Save Customer Product Aliases | `/api/owner/aliases` | `GET`, `POST` | `owner`, `staff` (`GET`) / `owner` (`POST`) |
| Manage Supplier Purchase Requests | `/api/owner/supplier-requests`, `/api/owner/supplier-requests/{request_code}` | `GET`, `PATCH` | `owner`, `staff` |
| Update Shop Overdue Credit Policy | `/api/owner/policy` | `PATCH` | `owner` |
| Record Cash / UPI Payment (Idempotent) | `/api/payments/record` | `POST` | `owner` |
| Payment History | `/api/payments` | `GET` | `owner`, `staff`, `customer` (isolated) |
| Customer Ledger (Isolated) | `/api/ledger/{customer_ref}` | `GET` | `owner`, `staff`, `customer` (isolated) |
| Quotation JSON & Downloadable PDF | `/api/quotations/{code_or_order}`, `/api/quotations/{code_or_order}/pdf` | `GET` | `owner`, `staff`, `customer` (isolated) |
