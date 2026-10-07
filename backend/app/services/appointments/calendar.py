"""Contract for a future Google Calendar connection.

Phase 1 does not call Google. When that integration is added, a class that
implements CalendarGateway can be passed into the appointment service to:

- check whether a slot is free
- create the calendar event and return its id
- update the event when the visit changes
- cancel the event when the appointment is cancelled

The returned id is stored on Appointment.calendar_event_id.
"""

from datetime import datetime
from typing import Protocol


class CalendarGateway(Protocol):
    def check_availability(self, start_time: datetime, end_time: datetime) -> bool:
        """Return whether the clinic calendar is free between these times."""

    def create_event(
        self,
        *,
        appointment_id: str,
        summary: str,
        start_time: datetime,
        end_time: datetime,
        description: str,
    ) -> str:
        """Create the calendar event and return the provider's event id."""

    def update_event(
        self,
        *,
        calendar_event_id: str,
        summary: str,
        start_time: datetime,
        end_time: datetime,
        description: str,
    ) -> None:
        """Update the existing calendar event to match the appointment."""

    def cancel_event(self, *, calendar_event_id: str) -> None:
        """Cancel the calendar event. The clinic appointment row is kept."""
