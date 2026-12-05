"""Order enquiry creation, safe transactional approval, idempotency, and frontend serialization."""
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..ai.gemini_client import extract_order_with_gemini
from ..models import (
    Customer,
    CustomerAlias,
    ExecutionEvent,
    LedgerEntry,
    Order,
    OrderItem,
    Product,
    Shop,
    SupplierRequest,
)
from ..schemas.frontend_compat import (
    ApprovePayloadIn,
    AuditEventOut,
    FactsOut,
    KhataSnapshotOut,
    OrderOut,
    ParsedItemOut,
    PlanOut,
    PlanStepOut,
    ProductOut,
)
from ..utils.events import broker, format_hms, utc_now
from ..utils.money import (
    clamp_discount_bps,
    compute_line_totals_paise,
    paise_to_inr,
    pct_to_bps,
)
from .credit import evaluate_customer_credit
from .inventory import available_stock, reserve_stock
from .matching import resolve_product
from .planner import generate_fulfilment_plans
from .quotation import create_or_update_quotation


def serialize_product(prod: Product) -> ProductOut:
    return ProductOut(
        id=prod.product_code,
        sku_code=prod.sku_code,
        name=prod.name,
        category=prod.category,
        aliases=list(prod.aliases_json or []),
        unit_price=paise_to_inr(int(prod.unit_price_paise)),
        gst_rate=round(int(prod.gst_rate_bps) / 100.0, 2),
        stock_on_hand=int(prod.stock_on_hand),
        stock_reserved=int(prod.stock_reserved),
        reorder_level=int(prod.reorder_level),
        margin_pct=round(int(prod.margin_bps) / 100.0, 1),
    )


def serialize_event(ev: ExecutionEvent, order_code: str) -> AuditEventOut:
    return AuditEventOut(
        key=ev.event_key,
        order_id=order_code,
        step=ev.step,
        detail=ev.detail,
        status=ev.status,
        ts=ev.ts_display,
        idempotency_key=ev.idempotency_key,
        retryable=bool(ev.retryable),
    )


def serialize_order(db: Session, order: Order) -> OrderOut:
    shop = db.query(Shop).filter(Shop.id == order.shop_id).first()
    customer = order.customer
    credit = evaluate_customer_credit(db, customer, shop, int(order.total_paise))

    parsed_items: list[ParsedItemOut] = []
    ship_now = 0
    pending_units = 0
    approved_map = order.approved_quantities_json or {}

    for it in order.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first() if it.product_id else None
        avail = available_stock(prod) if prod else 0
        reserved = int(prod.stock_reserved) if prod else int(it.qty_reserved)
        target_q = int(approved_map.get(it.item_code, min(it.qty_requested, avail)))
        ship_now += min(target_q, avail) if not order.is_executed else int(it.qty_reserved)
        pending_units += max(0, int(it.qty_requested) - min(int(it.qty_requested), avail))

        parsed_items.append(
            ParsedItemOut(
                id=it.item_code,
                sku_code=it.sku_code,
                sku_text=it.sku_text,
                matched_name=it.matched_name,
                alias_used=it.alias_used,
                qty_requested=int(it.qty_requested),
                qty_available=avail,
                qty_reserved=reserved,
                unit_price=paise_to_inr(int(it.unit_price_paise)),
                gst_rate=round(int(it.gst_rate_bps) / 100.0, 2),
                confidence=round(int(it.confidence_bps) / 10000.0, 2),
                ambiguous=bool(it.ambiguous),
                note=it.note,
            )
        )

    plans_out = [
        PlanOut(
            id=p["id"],
            code=p["code"],
            title=p["title"],
            summary=p["summary"],
            steps=[PlanStepOut(**s) for s in p.get("steps", [])],
            margin_pct=float(p.get("margin_pct", 18.0)),
            delay_days=int(p.get("delay_days", 0)),
            credit_risk=p.get("credit_risk", "low"),
            score=int(p.get("score", 80)),
            proposed_quantities={k: int(v) for k, v in p.get("proposed_quantities", {}).items()},
            suggested_discount_pct=float(p.get("suggested_discount_pct", 0)),
        )
        for p in (order.plans_json or [])
    ]

    khata_out = KhataSnapshotOut(
        customer_id=customer.customer_code,
        customer_name=customer.name,
        city=customer.city,
        tier=customer.tier,
        outstanding_inr=paise_to_inr(credit.outstanding_paise),
        credit_limit_inr=paise_to_inr(credit.credit_limit_paise),
        overdue_days=credit.overdue_days,
        avg_settlement_days=int(customer.avg_settlement_days),
        risk_flag=credit.risk_flag,
    )

    facts_out = FactsOut(
        ship_now_units=ship_now,
        pending_units=pending_units,
        subtotal_inr=paise_to_inr(int(order.taxable_paise)),
        gst_inr=paise_to_inr(int(order.gst_paise)),
        total_inr=paise_to_inr(int(order.total_paise)),
        delivery_window=order.delivery_window,
        credit_flag=credit.risk_flag,
        credit_reason=order.credit_reason or credit.reason,
        plans=plans_out,
    )

    events_out = [serialize_event(ev, order.order_code) for ev in order.events]
    created_iso = order.created_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return OrderOut(
        id=order.order_code,
        customer_id=customer.customer_code,
        customer_name=customer.name,
        raw_message=order.raw_message,
        translated_message=order.translated_message,
        lang=order.language,
        confidence=round(int(order.confidence_bps) / 10000.0, 2),
        delivery_requested=order.delivery_requested,
        status=order.status,
        created_at=created_iso,
        items=parsed_items,
        khata=khata_out,
        facts=facts_out,
        selected_plan_id=order.selected_plan_id,
        discount_pct=round(int(order.discount_bps) / 100.0, 2),
        approved_quantities={k: int(v) for k, v in (order.approved_quantities_json or {}).items()},
        events=events_out,
    )


def _append_event(
    db: Session,
    order: Order,
    step: str,
    detail: str,
    status_val: str,
    idempotency_key: str,
    retryable: bool = False,
) -> ExecutionEvent:
    ev = ExecutionEvent(
        event_key=f"ev-{uuid.uuid4().hex[:10]}",
        order_id=order.id,
        step=step,
        detail=detail,
        status=status_val,
        idempotency_key=idempotency_key,
        retryable=retryable,
        ts_display=format_hms(),
    )
    db.add(ev)
    db.flush()
    broker.publish(
        order.order_code,
        {
            "key": ev.event_key,
            "order_id": order.order_code,
            "step": ev.step,
            "detail": ev.detail,
            "status": ev.status,
            "ts": ev.ts_display,
            "idempotency_key": ev.idempotency_key,
            "retryable": ev.retryable,
        },
    )
    return ev


def _next_order_code(db: Session) -> str:
    count = db.query(Order).count()
    candidate = f"ORD-{8941 + count}"
    while db.query(Order).filter(Order.order_code == candidate).first():
        count += 1
        candidate = f"ORD-{8941 + count}"
    return candidate


def create_enquiry_order(
    db: Session,
    shop: Shop,
    customer: Customer,
    message: str,
    idempotency_key: str | None = None,
    explicit_items: list[tuple[str, int]] | None = None,
    delivery_override: str | None = None,
) -> Order:
    idem = idempotency_key or f"enq-{customer.customer_code}-{uuid.uuid4().hex[:12]}"
    existing = db.query(Order).filter(Order.idempotency_key == idem).first()
    if existing:
        return existing

    alias_rows = db.query(CustomerAlias).filter(CustomerAlias.customer_id == customer.id).all()
    alias_hints = [a.alias_text for a in alias_rows]

    if explicit_items is not None:
        raw_items = [(sku, qty, f"{qty} {sku}") for sku, qty in explicit_items]
        lang = customer.preferred_language or "en"
        delivery = delivery_override or "Tomorrow"
        translated = message
        conf_bps = 9800
    else:
        extraction = extract_order_with_gemini(message, alias_hints)
        if not extraction.items:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "error": "Could not extract product quantities reliably from enquiry",
                    "extraction_status": extraction.extraction_status,
                    "confidence": extraction.confidence,
                    "hint": "Specify quantities and item names, e.g. '15 ceiling fans and 20 LED bulbs tomorrow'.",
                },
            )
        raw_items = [(it.product_text, it.qty, f"{it.qty} {it.product_text}") for it in extraction.items]
        lang = extraction.language
        delivery = delivery_override or extraction.delivery
        translated = extraction.translated_text or message
        conf_bps = int(round(extraction.confidence * 10000))

    order_code = _next_order_code(db)
    delivery_window = "Tomorrow 9:00 AM" if "tomorrow" in delivery.lower() else ("Today (Urgent)" if "today" in delivery.lower() else delivery)

    order = Order(
        shop_id=shop.id,
        order_code=order_code,
        customer_id=customer.id,
        idempotency_key=idem,
        raw_message=message,
        translated_message=translated,
        language=lang,
        confidence_bps=conf_bps,
        delivery_requested=delivery,
        delivery_window=delivery_window,
        status="awaiting_approval",
        selected_plan_id=f"PLN-{order_code}-A",
    )
    db.add(order)
    db.flush()

    created_items: list[OrderItem] = []
    for idx, (prod_text, qty, sku_text) in enumerate(raw_items, start=1):
        match = resolve_product(db, shop.id, customer.id, prod_text)
        prod = match.matched
        avail = available_stock(prod) if prod else 0
        shortage = max(0, qty - avail)
        note = match.note
        if not note and shortage > 0:
            note = f"{shortage} units short of requested {qty}"

        cand_list = [
            {
                "product_id": c.product.id,
                "sku_code": c.product.sku_code,
                "name": c.product.name,
                "unit_price_paise": int(c.product.unit_price_paise),
                "available_stock": available_stock(c.product),
                "score": c.score,
                "match_source": c.source,
            }
            for c in match.candidates
        ]

        oi = OrderItem(
            order_id=order.id,
            item_code=f"ITM-{order_code}-{idx}",
            product_id=prod.id if prod else None,
            sku_code=prod.sku_code if prod else "UNRESOLVED",
            sku_text=sku_text,
            matched_name=prod.name if prod else f"Unresolved: {prod_text}",
            alias_used=match.alias_used,
            qty_requested=qty,
            qty_approved=min(qty, avail),
            qty_reserved=0,
            unit_price_paise=int(prod.unit_price_paise) if prod else 0,
            gst_rate_bps=int(prod.gst_rate_bps) if prod else 1800,
            confidence_bps=int(round(match.confidence * 10000)),
            ambiguous=match.ambiguous,
            candidates_json=cand_list,
            note=note,
        )
        db.add(oi)
        created_items.append(oi)
    db.flush()

    # Preliminary totals for Plan A
    prelim_tuples = [(it.qty_approved, int(it.unit_price_paise), int(it.gst_rate_bps)) for it in created_items]
    prelim_totals = compute_line_totals_paise(prelim_tuples, 0)
    credit = evaluate_customer_credit(db, customer, shop, prelim_totals["total_paise"])
    plans = generate_fulfilment_plans(db, created_items, credit, order_code)

    plan_a = plans[0]
    disc_bps = pct_to_bps(plan_a.get("suggested_discount_pct", 0))
    prop_qtys = plan_a["proposed_quantities"]
    final_tuples = [
        (int(prop_qtys.get(it.item_code, it.qty_requested)), int(it.unit_price_paise), int(it.gst_rate_bps))
        for it in created_items
    ]
    totals = compute_line_totals_paise(final_tuples, disc_bps)

    order.plans_json = plans
    order.selected_plan_id = plan_a["id"]
    order.discount_bps = totals["discount_bps"]
    order.approved_quantities_json = prop_qtys
    order.subtotal_paise = totals["gross_paise"]
    order.discount_paise = totals["discount_paise"]
    order.taxable_paise = totals["taxable_paise"]
    order.gst_paise = totals["gst_paise"]
    order.total_paise = totals["total_paise"]
    order.credit_flag = credit.risk_flag
    order.credit_reason = credit.reason

    _append_event(
        db,
        order,
        step="extract_order",
        detail=f"{lang.upper()} NLP parsed {len(created_items)} item(s) ({round(conf_bps/100)}% conf)",
        status_val="done",
        idempotency_key=f"idem-{order_code}-ext",
    )
    _append_event(
        db,
        order,
        step="check_inventory_khata",
        detail=f"Stock & Khata checked · {credit.reason}",
        status_val="done",
        idempotency_key=f"idem-{order_code}-chk",
    )
    _append_event(
        db,
        order,
        step="owner_approval",
        detail="Enquiry queued — awaiting owner sign-off (not confirmed yet)",
        status_val="attempted",
        idempotency_key=f"idem-{order_code}-app",
    )

    db.commit()
    db.refresh(order)
    return order


def execute_order_action(
    db: Session,
    order_code: str,
    payload: ApprovePayloadIn,
    actor_user_id: int | None = None,
) -> Order:
    stmt = db.query(Order).filter(Order.order_code == order_code)
    if db.bind and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    order = stmt.first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Order {order_code} not found")

    action = payload.action

    if action == "simulate_crash":
        if order.is_executed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot simulate crash on an already-executed order",
            )
        order.status = "failed_recovery"
        _append_event(
            db,
            order,
            step="reserve_stock_saga",
            detail="Simulated backend crash mid-reservation (lock held safely)",
            status_val="failed",
            idempotency_key=f"idem-{order.order_code}-res",
            retryable=True,
        )
        db.commit()
        db.refresh(order)
        return order

    if action == "reject":
        if order.is_executed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order is already executed and cannot be held/rejected",
            )
        order.status = "on_hold"
        _append_event(
            db,
            order,
            step="owner_hold",
            detail="Owner placed order on hold pending Khata / stock review",
            status_val="done",
            idempotency_key=f"idem-{order.order_code}-hold",
        )
        db.commit()
        db.refresh(order)
        return order

    # Idempotent guard for approve / retry
    commit_key = f"idem-{order.order_code}-commit"
    already_committed = (
        order.is_executed
        or db.query(ExecutionEvent)
        .filter(
            ExecutionEvent.order_id == order.id,
            ExecutionEvent.idempotency_key == commit_key,
            ExecutionEvent.status == "done",
        )
        .first()
        is not None
    )
    if already_committed:
        # Safe idempotent retry: return existing state with zero duplicate reservations/debits
        return order

    # Resolve selected plan
    plans = order.plans_json or []
    plan_id = payload.planId or order.selected_plan_id
    selected_plan = next((p for p in plans if p["id"] == plan_id), None)
    if selected_plan is None and plans:
        selected_plan = plans[0]
        plan_id = selected_plan["id"]

    plan_type = selected_plan.get("plan_type", "partial") if selected_plan else "partial"
    next_qty_map = payload.quantities if payload.quantities is not None else (
        selected_plan.get("proposed_quantities", {}) if selected_plan else (order.approved_quantities_json or {})
    )
    next_disc_pct = payload.discount if payload.discount is not None else (
        selected_plan.get("suggested_discount_pct", 0) if selected_plan else 0
    )
    next_disc_bps = clamp_discount_bps(pct_to_bps(next_disc_pct))

    # Block execution of unresolved/ambiguous items with >0 qty
    for it in order.items:
        q = max(0, int(next_qty_map.get(it.item_code, it.qty_requested)))
        if q > 0 and it.product_id is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Item {it.item_code} ({it.sku_text}) is unresolved; resolve SKU before approving.",
            )

    # Atomic stock reservation according to plan rules
    for it in order.items:
        desired_q = max(0, int(next_qty_map.get(it.item_code, it.qty_requested)))
        if desired_q == 0:
            it.qty_approved = 0
            it.qty_reserved = 0
            continue

        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if not prod:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product missing for {it.sku_code}")

        avail = available_stock(prod)
        if desired_q <= avail:
            reserve_stock(db, prod.id, desired_q)
            it.qty_approved = desired_q
            it.qty_reserved = desired_q
        elif plan_type == "restock":
            # Reserve what is available now and raise an idempotent SupplierRequest for the shortage
            reserve_stock(db, prod.id, avail)
            short = desired_q - avail
            it.qty_approved = desired_q
            it.qty_reserved = avail
            po_idem = f"po-{order.order_code}-{prod.sku_code}"
            if not db.query(SupplierRequest).filter(SupplierRequest.idempotency_key == po_idem).first():
                db.add(
                    SupplierRequest(
                        shop_id=order.shop_id,
                        request_code=f"PO-{order.order_code.split('-')[-1]}-{prod.id}",
                        order_id=order.id,
                        product_id=prod.id,
                        sku_code=prod.sku_code,
                        product_name=prod.name,
                        qty_requested=short,
                        status="pending",
                        supplier_name="Authorized Brand Distributor",
                        eta_days=1,
                        idempotency_key=po_idem,
                    )
                )
        elif plan_type == "substitute" and prod.substitute_sku_code:
            sub = db.query(Product).filter(Product.sku_code == prod.substitute_sku_code).first()
            short = desired_q - avail
            if not sub or available_stock(sub) < short:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Insufficient stock even with substitute for {prod.sku_code}",
                )
            reserve_stock(db, prod.id, avail)
            reserve_stock(db, sub.id, short)
            it.qty_approved = desired_q
            it.qty_reserved = desired_q
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient available stock for {prod.sku_code}: requested {desired_q}, available {avail}",
            )

    # Deterministic backend integer-paise financial calculation
    calc_items = [
        (max(0, int(next_qty_map.get(it.item_code, it.qty_requested))), int(it.unit_price_paise), int(it.gst_rate_bps))
        for it in order.items
    ]
    totals = compute_line_totals_paise(calc_items, next_disc_bps)

    is_partial = any(
        int(next_qty_map.get(it.item_code, it.qty_requested)) < int(it.qty_requested)
        or it.qty_reserved < int(next_qty_map.get(it.item_code, it.qty_requested))
        for it in order.items
    )

    order.selected_plan_id = plan_id
    order.discount_bps = totals["discount_bps"]
    order.approved_quantities_json = {
        it.item_code: max(0, int(next_qty_map.get(it.item_code, it.qty_requested)))
        for it in order.items
    }
    order.subtotal_paise = totals["gross_paise"]
    order.discount_paise = totals["discount_paise"]
    order.taxable_paise = totals["taxable_paise"]
    order.gst_paise = totals["gst_paise"]
    order.total_paise = totals["total_paise"]
    order.status = "partial_dispatch" if is_partial else "approved"
    order.is_executed = True
    order.executed_at = utc_now()
    order.execution_idempotency_key = commit_key

    # Record ledger debit EXACTLY ONCE
    ledger_idem = f"ledger-debit-{order.order_code}"
    if totals["total_paise"] > 0 and not db.query(LedgerEntry).filter(LedgerEntry.idempotency_key == ledger_idem).first():
        db.add(
            LedgerEntry(
                shop_id=order.shop_id,
                customer_id=order.customer_id,
                order_id=order.id,
                entry_type="debit",
                amount_paise=totals["total_paise"],
                description=f"Order {order.order_code} approved ({order.status})",
                idempotency_key=ledger_idem,
                created_by_user_id=actor_user_id,
            )
        )

    create_or_update_quotation(db, order, status="issued")

    _append_event(
        db,
        order,
        step="owner_approval",
        detail=f"Owner approved Plan {plan_id.split('-')[-1]} ({round(totals['discount_bps']/100, 2)}% disc)",
        status_val="done",
        idempotency_key=f"idem-{order.order_code}-app",
    )
    _append_event(
        db,
        order,
        step="reserve_stock_saga",
        detail=(
            "Idempotent retry succeeded — zero duplicate reservations"
            if action == "retry"
            else "Stock reserved, Khata ledger debited & quotation issued"
        ),
        status_val="done",
        idempotency_key=commit_key,
    )

    db.commit()
    db.refresh(order)
    return order
