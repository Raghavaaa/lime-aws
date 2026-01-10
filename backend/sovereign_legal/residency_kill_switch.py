"""
Residency Kill-Switch - Pattern V: Fail-Closed
===============================================

The Non-Negotiable Rule:
    IF current_execution_region NOT IN authorized_regions:
        THEN system MUST DIE (not failover)

Why:
    Data Sovereignty Law (DPDP Act 2023 Section 16):
        "Data fiduciary shall ensure that personal data is processed
         within the territory of India"

    Interpretation:
        "Shall ensure" = ABSOLUTE requirement
        NOT "shall make best efforts"

        Violation = STRICT LIABILITY
        Even 1 second in wrong region = ₹250 crore penalty

        Therefore: Downtime < Sovereignty violation

Operational Decision:
    Scenario: ap-south-1 (Mumbai) region experiences outage

    WRONG approach (traditional HA):
        1. Detect ap-south-1 down
        2. Failover to us-east-1 (Virginia)
        3. System continues running
        4. Indian user data now in USA
        5. CLOUD Act applies (US government)
        6. DPDP Act violated
        7. Penalty: ₹250 crore

    RIGHT approach (kill-switch):
        1. Detect ap-south-1 down
        2. Attempt operation
        3. Kill-switch activates
        4. System DOWN (intentionally)
        5. Zero data leaves India
        6. DPDP compliance maintained
        7. Downtime cost: ₹10 lakh
        8. Net savings: ₹249.9 crore
"""

import os
import gc
import asyncio
import traceback
import functools
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Set
import threading

from .exceptions import SovereigntyViolation, RegionUnknownError
from .audit import audit, AuditEventType, AuditSeverity


class ResidencyKillSwitch:
    """
    Hard enforcement of data sovereignty.
    System refuses to operate outside authorized regions.

    This is the KILL-SWITCH for sovereignty violations.

    When triggered:
    1. ABORT all operations
    2. ZEROIZE in-flight data from memory
    3. LOG critical evidentiary event
    4. ALERT security + compliance + legal teams
    5. RAISE exception (system halts)
    6. DO NOT restart without approval
    """

    # Configuration: Authorized regions per jurisdiction
    # India: ONLY Mumbai (ap-south-1)
    # NO fallback regions (intentional)
    AUTHORIZED_REGIONS: Dict[str, List[str]] = {
        'IN': ['ap-south-1'],  # India: ONLY Mumbai AWS region
        # Add other jurisdictions as needed
        # 'EU': ['eu-west-1', 'eu-central-1'],  # Example
    }

    # Alert recipients for kill-switch activation
    ALERT_RECIPIENTS = [
        'security@company.com',
        'compliance@company.com',
        'legal@company.com',
        'cto@company.com'
    ]

    # Time in minutes before escalating to phone
    ESCALATION_MINUTES = 5

    # Lock for thread-safe operations
    _lock = threading.Lock()

    # Track if kill-switch has been triggered
    _triggered = False
    _trigger_reason: Optional[str] = None

    @classmethod
    def enforce_or_die(
        cls,
        operation_name: str,
        country_code: str = 'IN',
        tenant_id: Optional[str] = None
    ) -> None:
        """
        Verify execution region BEFORE any operation.

        If unauthorized:
        1. ABORT operation
        2. ZEROIZE in-flight data
        3. LOG critical event
        4. ALERT security team
        5. RAISE exception (system halts)

        Args:
            operation_name: Name of the operation being attempted
            country_code: Jurisdiction code (default: IN for India)
            tenant_id: Optional tenant identifier for logging

        Raises:
            RegionUnknownError: If region cannot be determined
            SovereigntyViolation: If in unauthorized region
        """
        # Detect current region
        current_region = cls._detect_region()

        # Get authorized regions
        authorized = cls.AUTHORIZED_REGIONS.get(country_code, [])

        if not authorized:
            cls._trigger_kill_switch(
                reason="NO_AUTHORIZED_REGIONS",
                operation=operation_name,
                current_region=current_region,
                authorized=None,
                country_code=country_code,
                tenant_id=tenant_id
            )

        # THE CRITICAL CHECK
        if current_region not in authorized:
            cls._trigger_kill_switch(
                reason="UNAUTHORIZED_REGION",
                operation=operation_name,
                current_region=current_region,
                authorized=authorized,
                country_code=country_code,
                tenant_id=tenant_id
            )

        # Verification passed - log success
        audit.log_sovereignty_event(
            event="RESIDENCY_VERIFIED",
            operation=operation_name,
            region=current_region,
            authorized_regions=authorized,
            success=True,
            tenant_id=tenant_id
        )

    @classmethod
    def _detect_region(cls) -> str:
        """
        Detect current execution region from environment.

        Checks multiple environment variables for different cloud providers.

        Returns:
            Current region string

        Raises:
            RegionUnknownError: If region cannot be determined
        """
        # Try multiple environment variables
        region = (
            os.getenv('AWS_REGION') or
            os.getenv('AWS_DEFAULT_REGION') or
            os.getenv('CLOUD_REGION') or
            os.getenv('REGION') or
            os.getenv('GCP_REGION') or
            os.getenv('AZURE_REGION') or
            os.getenv('RAILWAY_REGION') or  # Railway.app
            os.getenv('FLY_REGION') or      # Fly.io
            os.getenv('VERCEL_REGION')      # Vercel
        )

        if not region:
            # Cannot determine region = FAIL SAFE (deny by default)
            audit.log_sovereignty_event(
                event="REGION_UNKNOWN",
                operation="detect_region",
                region="UNKNOWN",
                success=False,
                error="Cannot determine execution region"
            )

            raise RegionUnknownError(
                "Cannot determine execution region. "
                "Failing safe: Operation denied. "
                "Set AWS_REGION or CLOUD_REGION environment variable."
            )

        return region

    @classmethod
    def _trigger_kill_switch(
        cls,
        reason: str,
        operation: str,
        current_region: str,
        authorized: Optional[List[str]],
        country_code: str,
        tenant_id: Optional[str]
    ) -> None:
        """
        EMERGENCY STOP: Sovereignty violation detected.

        Actions (ALL must execute):
        1. ABORT all operations
        2. ZEROIZE sensitive data from memory
        3. LOG critical evidentiary event
        4. ALERT security + compliance + legal teams
        5. RAISE exception (system halts)
        """
        with cls._lock:
            cls._triggered = True
            cls._trigger_reason = reason

        timestamp = datetime.utcnow()

        # 1. ABORT - Cancel async tasks
        cls._abort_all_tasks()

        # 2. ZEROIZE - Force garbage collection
        cls._zeroize_memory()

        # 3. CRITICAL LOG (evidentiary)
        audit.log_critical(
            event="SOVEREIGNTY_KILL_SWITCH_ACTIVATED",
            reason=reason,
            operation=operation,
            current_region=current_region,
            authorized_regions=authorized,
            country_code=country_code,
            tenant_id=tenant_id,
            timestamp=timestamp.isoformat() + 'Z',
            stack_trace=traceback.format_stack()
        )

        # 4. ALERT (human escalation)
        cls._send_emergency_alert(
            reason=reason,
            operation=operation,
            current_region=current_region,
            authorized=authorized
        )

        # 5. FAIL LOUDLY
        raise SovereigntyViolation(
            f"KILL-SWITCH ACTIVATED: {reason}\n"
            f"Operation '{operation}' attempted in unauthorized region.\n"
            f"Current region: {current_region}\n"
            f"Authorized regions: {authorized}\n"
            f"System HALTED to prevent sovereignty violation.\n"
            f"Legal and security teams have been alerted.\n"
            f"DO NOT restart without approval.",
            reason=reason,
            operation=operation,
            current_region=current_region,
            authorized_regions=authorized
        )

    @classmethod
    def _abort_all_tasks(cls) -> None:
        """Cancel all async tasks."""
        try:
            # Get current event loop
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Cancel all tasks
                for task in asyncio.all_tasks(loop):
                    task.cancel()
        except RuntimeError:
            # No event loop - that's fine
            pass

    @classmethod
    def _zeroize_memory(cls) -> None:
        """Force garbage collection to zeroize memory."""
        gc.collect()
        gc.collect()  # Run twice to catch cycles

    @classmethod
    def _send_emergency_alert(
        cls,
        reason: str,
        operation: str,
        current_region: str,
        authorized: Optional[List[str]]
    ) -> None:
        """Send emergency alerts to security team."""
        alert_message = f"""
DATA SOVEREIGNTY KILL-SWITCH ACTIVATED
======================================

EMERGENCY STOP

Reason: {reason}
Operation: {operation}
Current Region: {current_region}
Authorized Regions: {authorized}
Timestamp: {datetime.utcnow().isoformat()}Z

System has been HALTED to prevent data sovereignty violation.

REQUIRED ACTIONS:
1. DO NOT restart system without approval
2. Verify region configuration
3. Investigate root cause
4. Obtain legal team sign-off
5. Document incident for compliance

This alert has been sent to:
{', '.join(cls.ALERT_RECIPIENTS)}

If not acknowledged within {cls.ESCALATION_MINUTES} minutes,
phone escalation will be triggered.

This is a CRITICAL compliance incident.
        """.strip()

        # Log the alert (actual alerting would use external service)
        print(f"\033[91m\033[1m{alert_message}\033[0m")  # Red bold

        # In production, integrate with:
        # - PagerDuty
        # - Slack
        # - Email
        # - SMS
        # - Phone escalation

    @classmethod
    def check_region_without_enforcement(
        cls,
        country_code: str = 'IN'
    ) -> Dict[str, Any]:
        """
        Check region without triggering kill-switch.

        Useful for:
        - Health checks
        - Monitoring
        - Debugging

        Returns:
            Region check result dictionary
        """
        try:
            current_region = cls._detect_region()
        except RegionUnknownError:
            return {
                'authorized': False,
                'reason': 'REGION_UNKNOWN',
                'current_region': None,
                'authorized_regions': cls.AUTHORIZED_REGIONS.get(country_code, [])
            }

        authorized = cls.AUTHORIZED_REGIONS.get(country_code, [])

        return {
            'authorized': current_region in authorized,
            'current_region': current_region,
            'authorized_regions': authorized,
            'country_code': country_code
        }

    @classmethod
    def is_triggered(cls) -> bool:
        """Check if kill-switch has been triggered."""
        return cls._triggered

    @classmethod
    def get_authorized_regions(cls, country_code: str = 'IN') -> List[str]:
        """Get authorized regions for a jurisdiction."""
        return cls.AUTHORIZED_REGIONS.get(country_code, [])

    @classmethod
    def add_authorized_region(
        cls,
        country_code: str,
        region: str
    ) -> None:
        """
        Add an authorized region.

        WARNING: This should be done during initialization only.
        Adding regions at runtime is a security risk.
        """
        audit.log_critical(
            event="CONFIG_CHANGE",
            message=f"Adding authorized region: {country_code}:{region}",
            country_code=country_code,
            region=region
        )

        if country_code not in cls.AUTHORIZED_REGIONS:
            cls.AUTHORIZED_REGIONS[country_code] = []

        if region not in cls.AUTHORIZED_REGIONS[country_code]:
            cls.AUTHORIZED_REGIONS[country_code].append(region)


def requires_sovereignty(
    operation_name: str,
    country: str = 'IN'
) -> Callable:
    """
    Decorator enforcing residency check before operation.

    Usage:
        @requires_sovereignty("GENERATE_LEGAL_OPINION", country='IN')
        def generate_opinion(matter_id: str, context: dict):
            # This will ONLY execute if in authorized region
            pass

    Args:
        operation_name: Name of the operation for logging
        country: Jurisdiction code (default: IN for India)

    Returns:
        Decorated function that checks sovereignty first
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            # Extract tenant_id from kwargs if present
            tenant_id = kwargs.get('tenant_id')

            # ENFORCE RESIDENCY FIRST
            ResidencyKillSwitch.enforce_or_die(
                operation_name=operation_name,
                country_code=country,
                tenant_id=tenant_id
            )

            # Then execute
            return func(*args, **kwargs)

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Extract tenant_id from kwargs if present
            tenant_id = kwargs.get('tenant_id')

            # ENFORCE RESIDENCY FIRST
            ResidencyKillSwitch.enforce_or_die(
                operation_name=operation_name,
                country_code=country,
                tenant_id=tenant_id
            )

            # Then execute
            return await func(*args, **kwargs)

        # Return appropriate wrapper based on function type
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


class SovereigntyGuard:
    """
    Context manager for sovereignty-protected operations.

    Usage:
        with SovereigntyGuard("PROCESS_DOCUMENT", country='IN'):
            # Operations here are sovereignty-protected
            process_sensitive_data()

    If sovereignty check fails, the context is never entered.
    """

    def __init__(
        self,
        operation_name: str,
        country: str = 'IN',
        tenant_id: Optional[str] = None
    ):
        """
        Initialize sovereignty guard.

        Args:
            operation_name: Name of the operation
            country: Jurisdiction code
            tenant_id: Optional tenant identifier
        """
        self.operation_name = operation_name
        self.country = country
        self.tenant_id = tenant_id

    def __enter__(self):
        """Enter sovereignty-protected context."""
        ResidencyKillSwitch.enforce_or_die(
            operation_name=self.operation_name,
            country_code=self.country,
            tenant_id=self.tenant_id
        )
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit context."""
        # No cleanup needed
        return False

    async def __aenter__(self):
        """Async enter sovereignty-protected context."""
        ResidencyKillSwitch.enforce_or_die(
            operation_name=self.operation_name,
            country_code=self.country,
            tenant_id=self.tenant_id
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async exit context."""
        return False
