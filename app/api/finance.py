from fastapi import Depends, HTTPException, Request, APIRouter

from app.models.schemas import (
    LoginRequest,
    ClientPatchRequest,
    PostbackRequest,
    LiquidateRequest,
    AttributionClickRequest,
    AttributionBindRequest,
)
from fastapi.responses import JSONResponse, HTMLResponse
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import json
import uuid

from app.core.security import require_admin
from app.services.database import SessionLocal
"""
ARES API module: finance.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/finance/overview
async def finance_overview():
    db = _finance_session()

    try:
        expenses = db.query(FinanceExpense).all()
        revenue = db.query(FinanceRevenue).all()
        subscriptions = db.query(FinanceSubscription).filter(
            FinanceSubscription.active == True
        ).all()

        total_expenses = sum(float(x.amount or 0) for x in expenses)
        total_revenue = sum(float(x.amount or 0) for x in revenue)
        monthly_subscriptions = sum(
            float(x.amount or 0)
            for x in subscriptions
            if x.period == "monthly"
        )

        return {
            "ok": True,
            "revenue": round(total_revenue, 2),
            "expenses": round(total_expenses, 2),
            "net": round(total_revenue - total_expenses, 2),
            "monthly_subscription_burn": round(
                monthly_subscriptions, 2
            ),
            "active_subscriptions": len(subscriptions),
        }

    finally:
        db.close()

# Route: /api/finance/expenses
async def finance_expenses():
    db = _finance_session()

    try:
        rows = (
            db.query(FinanceExpense)
            .order_by(FinanceExpense.expense_date.desc())
            .limit(500)
            .all()
        )

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "category": x.category,
                    "title": x.title,
                    "amount": x.amount,
                    "currency": x.currency,
                    "recurring": x.recurring,
                    "date": str(x.expense_date),
                    "note": x.note,
                }
                for x in rows
            ],
        }

    finally:
        db.close()

# Route: /api/finance/revenue
async def finance_revenue():
    db = _finance_session()

    try:
        rows = (
            db.query(FinanceRevenue)
            .order_by(FinanceRevenue.revenue_date.desc())
            .limit(500)
            .all()
        )

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "source": x.source,
                    "title": x.title,
                    "amount": x.amount,
                    "currency": x.currency,
                    "conversions": x.conversions,
                    "geo": x.geo,
                    "date": str(x.revenue_date),
                    "note": x.note,
                }
                for x in rows
            ],
        }

    finally:
        db.close()

# Route: /api/finance/subscriptions
async def finance_subscriptions():
    db = _finance_session()

    try:
        rows = (
            db.query(FinanceSubscription)
            .order_by(FinanceSubscription.next_charge.asc())
            .all()
        )

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "service": x.service,
                    "category": x.category,
                    "amount": x.amount,
                    "currency": x.currency,
                    "period": x.period,
                    "next_charge": (
                        str(x.next_charge)
                        if x.next_charge else None
                    ),
                    "active": x.active,
                    "budget_limit": x.budget_limit,
                    "note": x.note,
                }
                for x in rows
            ],
        }

    finally:
        db.close()

# Route: /api/finance/budgets
async def finance_budgets():
    db = _finance_session()

    try:
        rows = (
            db.query(FinanceBudget)
            .filter(FinanceBudget.active == True)
            .all()
        )

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "category": x.category,
                    "amount": x.amount,
                    "currency": x.currency,
                    "period": x.period,
                }
                for x in rows
            ],
        }

    finally:
        db.close()

# Route: /api/finance/ai
async def finance_ai():
    db = _finance_session()

    try:
        rows = (
            db.query(FinanceAIUsage)
            .order_by(FinanceAIUsage.usage_date.desc())
            .limit(500)
            .all()
        )

        total = sum(float(x.cost or 0) for x in rows)

        return {
            "ok": True,
            "total_cost": round(total, 4),
            "items": [
                {
                    "id": x.id,
                    "model": x.model,
                    "requests": x.requests,
                    "input_tokens": x.input_tokens,
                    "output_tokens": x.output_tokens,
                    "cost": x.cost,
                    "currency": x.currency,
                    "date": str(x.usage_date),
                }
                for x in rows
            ],
        }

    finally:
        db.close()

# Route: /api/finance/watchdog
async def finance_watchdog():
    db = _finance_session()

    try:
        events = []

        budgets = (
            db.query(FinanceBudget)
            .filter(FinanceBudget.active == True)
            .all()
        )

        for budget in budgets:

            spent = sum(
                float(x.amount or 0)
                for x in db.query(FinanceExpense)
                .filter(FinanceExpense.category == budget.category)
                .all()
            )

            if budget.amount <= 0:
                continue

            ratio = spent / budget.amount

            if ratio >= 1:
                severity = "critical"
                title = "Budget exceeded"
            elif ratio >= 0.8:
                severity = "warning"
                title = "Budget warning"
            else:
                severity = "ok"
                title = "Budget normal"

            events.append({
                "category": budget.category,
                "severity": severity,
                "title": title,
                "spent": round(spent, 2),
                "budget": round(float(budget.amount), 2),
                "usage_percent": round(ratio * 100, 1),
            })

        return {
            "ok": True,
            "items": events,
        }

    finally:
        db.close()