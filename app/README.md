# ARES Architecture

## Core

Центральные системные компоненты.

- config
- security
- logging
- idempotency

## API

HTTP/API слой.

- clients
- attribution
- experiments
- funnel
- ai
- control
- finance

## AI

AI orchestration.

- router
- analyst
- agents
- telemetry

## Funnel

Funnel intelligence and lifecycle.

## Attribution

Traffic, clicks, postbacks and conversion attribution.

## Experiments

A/B tests, control groups and experiment rollout.

## Watchdog

System health, anomaly detection and operational monitoring.

## Models

Database models and persistence layer.

## Services

Reusable business services.

## Finance

Revenue, expenses, subscriptions, budgets and financial intelligence.

## Migration Strategy

The current production `main.py` remains the source of truth during migration.

Modules are extracted incrementally.

No blind rewrite.
No destructive migration.
Every extraction must pass:

1. Python syntax check
2. application startup
3. health check
4. service check
5. relevant API check
