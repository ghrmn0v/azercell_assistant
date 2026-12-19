"""Domen hadisələrinin istehlakçıları. Hər istehlakçı idempotentdir (platform.consumed cədvəli).

Hadisə adları və sxem (version 1):
  QuoteCreated        {session_id, quote_request_id, pack_id, price_q, mobile_q, wallet_q}
  QuoteCancelled      {session_id, request_id}
  PackageActivated    {session_id, request_id, receipt_id, pack_id, price_q, paid_mobile_q, paid_wallet_q}
  ActivationFailed    {session_id, request_id, pack_id, reason}
  SupportHandoffRequested {session_id}
  SupportTicketCreated    {session_id, ticket_id, category}
  ConversationAssigned    {session_id, agent}
  ConversationResolved    {session_id, agent}
  KnowledgeUpdated        {version}
"""
from . import platform
from .platform import audit, cache, metrics, on


@on("PackageActivated", "audit")
def _pa_audit(e):
    audit("package.activated", "system", "assistant", target=e.get("pack_id"), result="ok",
          correlation_id=e.get("session_id"), request_id=e.get("request_id"), receipt_id=e.get("receipt_id"),
          price_q=e.get("price_q"), paid_mobile_q=e.get("paid_mobile_q"), paid_wallet_q=e.get("paid_wallet_q"))


@on("PackageActivated", "ledger")
def _pa_ledger(e):
    platform.record_transaction(e)  # qiymət snapshot-u; receipt_id unikal -> təkrar yazılmır


@on("PackageActivated", "analytics")
def _pa_analytics(e):
    metrics.inc("biz.activations")
    metrics.inc("biz.revenue_q", int(e.get("price_q") or 0))
    metrics.inc(f"biz.activations.{e.get('pack_id')}")


@on("PackageActivated", "cache")
def _pa_cache(e):
    # hesab məlumatı keşlənmir (həmişə hesab xidmətindən); yalnız sessiyaya bağlı türəmə keşləri təmizlənir
    cache.invalidate(f"session:{e.get('session_id')}")


@on("ActivationFailed", "audit")
def _af_audit(e):
    audit("package.activation_failed", "system", "assistant", target=e.get("pack_id"), result="failed",
          correlation_id=e.get("session_id"), request_id=e.get("request_id"), reason=e.get("reason"))
    metrics.inc("biz.activation_failed")


@on("QuoteCreated", "audit")
def _qc_audit(e):
    audit("quote.created", "assistant", "assistant", target=e.get("pack_id"), correlation_id=e.get("session_id"),
          request_id=e.get("quote_request_id"), price_q=e.get("price_q"), mobile_q=e.get("mobile_q"), wallet_q=e.get("wallet_q"))
    metrics.inc("biz.quotes")


@on("QuoteCancelled", "audit")
def _qx_audit(e):
    audit("quote.cancelled", "customer", e.get("session_id"), correlation_id=e.get("session_id"), request_id=e.get("request_id"))
    metrics.inc("biz.quotes_cancelled")


@on("SupportHandoffRequested", "audit")
def _ho_audit(e):
    audit("support.handoff_requested", "customer", e.get("session_id"), correlation_id=e.get("session_id"))
    metrics.inc("support.handoffs")


@on("SupportTicketCreated", "audit")
def _tc_audit(e):
    audit("support.ticket_created", "customer", e.get("session_id"), target=e.get("ticket_id"),
          correlation_id=e.get("session_id"), category=e.get("category"))
    metrics.inc("support.tickets")


@on("ConversationAssigned", "audit")
def _as_audit(e):
    audit("support.assigned", "agent", e.get("agent"), correlation_id=e.get("session_id"))


@on("ConversationResolved", "audit")
def _cr_audit(e):
    audit("support.resolved", "agent", e.get("agent"), correlation_id=e.get("session_id"))
    metrics.inc("support.resolved")


@on("KnowledgeUpdated", "cache")
def _kb_cache(e):
    cache.invalidate("kb")  # bilik bazası dəyişəndə köhnə axtarış nəticələri etibarsızdır


def start():
    platform.worker.start()
    try:
        platform.seed_tariffs()
    except Exception as e:  # noqa: BLE001
        print(f"[INFRA] tarif kataloqu yazılmadı: {type(e).__name__}", flush=True)
    platform.replay_pending()
