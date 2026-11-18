from datetime import datetime, date
from loguru import logger
from sqlalchemy import func

from config.settings import settings
from database.db import get_db
from database.models import ApolloCredit


class CreditExhaustedError(Exception):
    """Raised when an Apollo operation would exceed the configured credit budget."""


class CreditTracker:
    """
    Tracks Apollo API credit consumption against daily and monthly budgets.

    Apollo credit costs:
      enrich_company    → 1 credit per call
      bulk_enrich       → 1 credit per domain submitted
      search_people     → 1 credit per contact returned
    """

    def used_today(self) -> int:
        today = datetime.combine(date.today(), datetime.min.time())
        with get_db() as db:
            result = db.query(func.sum(ApolloCredit.credits_used)).filter(
                ApolloCredit.recorded_at >= today
            ).scalar()
        return result or 0

    def used_this_month(self) -> int:
        month_start = datetime.combine(date.today().replace(day=1), datetime.min.time())
        with get_db() as db:
            result = db.query(func.sum(ApolloCredit.credits_used)).filter(
                ApolloCredit.recorded_at >= month_start
            ).scalar()
        return result or 0

    def check(self, operation: str, estimated_credits: int) -> None:
        """Raise CreditExhaustedError if the operation would exceed any budget."""
        daily_used = self.used_today()
        monthly_used = self.used_this_month()
        daily_limit = settings.apollo_daily_credit_limit
        monthly_limit = settings.apollo_monthly_credit_limit
        alert_pct = settings.apollo_credit_alert_pct

        if daily_used + estimated_credits > daily_limit:
            raise CreditExhaustedError(
                f"Apollo daily credit limit reached "
                f"(used={daily_used}, limit={daily_limit}, need={estimated_credits} for '{operation}')"
            )
        if monthly_used + estimated_credits > monthly_limit:
            raise CreditExhaustedError(
                f"Apollo monthly credit limit reached "
                f"(used={monthly_used}, limit={monthly_limit}, need={estimated_credits} for '{operation}')"
            )

        if daily_limit and (daily_used + estimated_credits) / daily_limit >= alert_pct:
            logger.warning(
                f"[CreditTracker] Apollo daily credits {daily_used}/{daily_limit} "
                f"({daily_used / daily_limit:.0%}) — approaching limit"
            )
        if monthly_limit and (monthly_used + estimated_credits) / monthly_limit >= alert_pct:
            logger.warning(
                f"[CreditTracker] Apollo monthly credits {monthly_used}/{monthly_limit} "
                f"({monthly_used / monthly_limit:.0%}) — approaching limit"
            )

    def record(self, operation: str, credits_used: int, context: str = "") -> None:
        """Persist actual credit consumption. Call this after the DB write session is closed."""
        if credits_used <= 0:
            return
        with get_db() as db:
            db.add(ApolloCredit(
                operation=operation,
                credits_used=credits_used,
                context=context[:255] if context else "",
            ))
        logger.debug(f"[CreditTracker] recorded {credits_used} credit(s) for '{operation}' ({context})")

    def status(self) -> dict:
        daily_used = self.used_today()
        monthly_used = self.used_this_month()
        daily_limit = settings.apollo_daily_credit_limit
        monthly_limit = settings.apollo_monthly_credit_limit
        return {
            "daily_used": daily_used,
            "daily_limit": daily_limit,
            "daily_remaining": max(0, daily_limit - daily_used),
            "monthly_used": monthly_used,
            "monthly_limit": monthly_limit,
            "monthly_remaining": max(0, monthly_limit - monthly_used),
        }

    def affordable_batch(self, credits_per_lead: int = 2) -> int:
        """Return how many leads can be processed given the remaining credit budget."""
        s = self.status()
        remaining = min(s["daily_remaining"], s["monthly_remaining"])
        return max(0, remaining // credits_per_lead) if credits_per_lead > 0 else 0
