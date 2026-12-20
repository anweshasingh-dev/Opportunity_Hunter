"""Exact reminder boundaries, worker clocks, concurrency and durable diagnostics."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import sqlite3
import threading
import unittest
from typing import Any
from unittest.mock import Mock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo
from pydantic import ValidationError
from opportunity_hunter.application.reminders import ReminderService
from opportunity_hunter.domain.models.reminder import ReminderProposal, ReminderStatus, reminder_payload_hash, reminder_idempotency_key
from opportunity_hunter.domain.services.timekeeping import utc_datetime
from opportunity_hunter.infrastructure.n8n import N8NSettings, N8NConfigurationError
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.reminder_repository import SQLiteReminderRepository
from opportunity_hunter.infrastructure.persistence.worker_repository import SQLiteWorkerRepository
from opportunity_hunter.infrastructure.reminder_dispatch import dispatch_due_reminders
from opportunity_hunter.infrastructure.reminder_status import read_worker_status
from opportunity_hunter.reminder_worker import main
from tests.support import opportunity_with
from tests.unit import test_reminders as support

class ReminderTimingTests(unittest.TestCase):
    def setUp(self):
        self.helper = support.ReminderServiceTests()
        self.helper.setUp()
        self.addCleanup(self.helper.doCleanups)
        self.database = self.helper.database
        self.base = self.helper.propose()
        assert self.base.remind_at is not None
        self.due = self.base.remind_at
        self.settings = N8NSettings(webhook_url="https://n8n.example.org/webhook/reminders", secret="local-test-secret")

    def schedule(self, *, remind_at=None, deadline_at=None, clear=True, **changes):
        data: dict[str, Any] = {**self.base.model_dump(), "id": str(uuid4()), "status": ReminderStatus.APPROVED,
            "reviewed_at": self.base.created_at, "automatic_delivery": True,
            "remind_at": remind_at or self.due, "deadline_at": deadline_at or self.base.deadline_at, **changes}
        data["payload_hash"] = reminder_payload_hash(**{key:data[key] for key in
            ("profile_id","workspace_id","opportunity_id","deadline_id","deadline_at",
             "subject","message","remind_at","source_snapshot_id")})
        data["idempotency_key"] = reminder_idempotency_key(data["workspace_id"],data["deadline_id"],data["payload_hash"])
        proposal = ReminderProposal.model_validate(data)
        with self.database.transaction() as connection:
            if clear:
                connection.execute("DELETE FROM reminder_proposals")
            SQLiteReminderRepository(connection).save(proposal)
        return proposal

    def test_stored_and_worker_offsets_obey_microsecond_due_and_expiry_boundaries(self):
        for stored_offset in (-8,0,5.5,14):
            for worker_offset in (-8,0,5.5,14):
                for position in ("before","exact","after","expired"):
                    with self.subTest(stored_offset=stored_offset,worker_offset=worker_offset,position=position):
                        zone = timezone(timedelta(hours=stored_offset))
                        due = self.due.replace(microsecond=123456)
                        proposal = self.schedule(remind_at=due.astimezone(zone),
                                                 deadline_at=self.base.deadline_at.astimezone(zone))
                        at = {"before":due-timedelta(microseconds=1),"exact":due,
                              "after":due+timedelta(microseconds=1),"expired":proposal.deadline_at}[position]
                        at = at.astimezone(timezone(timedelta(hours=worker_offset)))
                        with self.database.transaction() as connection:
                            repository = SQLiteReminderRepository(connection)
                            claimed = repository.claim_due(now=at)
                            self.assertEqual(bool(claimed),position in ("exact","after"))
                            self.assertEqual(repository.claim_due(now=at),())
                            if claimed:
                                self.assertEqual(claimed[0].payload_hash,proposal.payload_hash)

    def test_exact_deadline_and_naive_clocks_cannot_be_claimed_manually(self):
        proposal = self.schedule()
        with self.database.transaction() as connection:
            repository = SQLiteReminderRepository(connection)
            self.assertIsNone(repository.claim_delivery(proposal.id,now=proposal.deadline_at))
            for method in (lambda:repository.claim_due(now=self.due.replace(tzinfo=None)),
                           lambda:repository.claim_delivery(proposal.id,now=self.due.replace(tzinfo=None))):
                with self.assertRaises(ValueError):
                    method()

    def test_batch_limit_uses_instant_order_across_offsets(self):
        first = self.schedule(remind_at=(self.due-timedelta(seconds=1)).astimezone(timezone(timedelta(hours=14))))
        self.schedule(remind_at=self.due.astimezone(timezone(timedelta(hours=-8))), clear=False)
        with self.database.transaction() as connection:
            claimed = SQLiteReminderRepository(connection).claim_due(now=self.due,limit=1)
        self.assertEqual([item.id for item in claimed],[first.id])

    def test_one_day_is_24_elapsed_hours_on_both_dst_transitions(self):
        for stamp, expected in (("2026-03-08T12:00:00","2026-03-07T16:00:00+00:00"),
                                ("2026-11-01T12:00:00","2026-10-31T17:00:00+00:00")):
            with self.subTest(stamp=stamp):
                deadline = datetime.fromisoformat(stamp).replace(tzinfo=ZoneInfo("America/New_York"))
                opportunity = self.helper.opportunity.model_copy(update={"deadlines":(
                    self.helper.deadline.model_copy(update={"at":deadline}),)})
                reminders = Mock()
                reminders.list_for_workspace.return_value = ()
                reminders.get_by_idempotency_key.return_value = None
                workspaces, opportunities = Mock(), Mock()
                workspaces.get.return_value = self.helper.workspace
                opportunities.get.return_value = opportunity
                service = ReminderService(workspaces,opportunities,reminders,Mock())
                proposal = service.propose(self.base.profile_id,self.base.workspace_id,self.base.deadline_id,
                    now=utc_datetime(deadline)-timedelta(days=10),lead_time=timedelta(days=1))
                assert proposal.remind_at is not None
                self.assertEqual(utc_datetime(proposal.remind_at).isoformat(),expected)
                self.assertEqual((utc_datetime(deadline)-utc_datetime(proposal.remind_at)).total_seconds(),86400)

    def test_repeated_dst_hour_is_compared_by_instant_in_the_model(self):
        zone = ZoneInfo("America/New_York")
        created = datetime(2026,11,1,1,45,tzinfo=zone,fold=0)
        deadline = datetime(2026,11,1,1,15,tzinfo=zone,fold=1)
        proposal = self.schedule(created_at=created,reviewed_at=created,deadline_at=deadline,
                                 remind_at=utc_datetime(deadline)-timedelta(hours=1))
        self.assertGreater(utc_datetime(proposal.deadline_at),utc_datetime(proposal.created_at))
        with self.assertRaises(ValidationError):
            self.schedule(created_at=deadline,reviewed_at=deadline,deadline_at=created,
                          remind_at=utc_datetime(created)-timedelta(hours=1))

    def test_overlapping_workers_claim_and_send_once(self):
        self.schedule()
        barrier = threading.Barrier(2)
        sender = Mock()
        def run():
            barrier.wait(timeout=5)
            return dispatch_due_reminders(self.database,self.settings,now=self.due,sender=sender)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:run(),range(2)))
        self.assertEqual(sum(item.claimed for item in results),1)
        self.assertEqual(sum(item.delivered for item in results),1)
        sender.send.assert_called_once()
        with self.database.readonly() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reminder_worker_runs").fetchone()[0],2)

    def test_scheduled_and_manual_claims_share_one_lease(self):
        proposal = self.schedule()
        barrier = threading.Barrier(2)
        def run(scheduled):
            barrier.wait(timeout=5)
            with self.database.transaction() as connection:
                repository = SQLiteReminderRepository(connection)
                return bool(repository.claim_due(now=self.due) if scheduled else
                            repository.claim_delivery(proposal.id,now=self.due))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run,(True,False)))
        self.assertEqual(sum(results),1)

    def test_expired_reminders_are_disarmed_without_a_send(self):
        proposal = self.schedule()
        sender = Mock()
        report = dispatch_due_reminders(self.database,self.settings,now=proposal.deadline_at,sender=sender)
        self.assertEqual((report.expired,report.claimed,report.delivered),(1,0,0))
        sender.send.assert_not_called()
        with self.database.transaction() as connection:
            loaded = SQLiteReminderRepository(connection).get(proposal.id)
        assert loaded is not None
        self.assertEqual(loaded.status,ReminderStatus.EXPIRED)
        self.assertFalse(loaded.automatic_delivery)

    def test_changed_deadline_invalidates_approval_before_claiming(self):
        self.schedule()
        opportunity = self.helper.opportunity
        changed = opportunity_with(opportunity, source={**opportunity.source.model_dump(mode="json"),
            "id":"new-deadline-source","retrieved_at":(self.helper.now+timedelta(hours=1)).isoformat()},
            deadlines=(self.helper.deadline.model_copy(update={"at":self.helper.deadline.at+timedelta(days=2)}),))
        with self.database.transaction() as connection:
            SQLiteOpportunityRepository(connection).save(changed)
        sender = Mock()
        report = dispatch_due_reminders(self.database,self.settings,now=self.due,sender=sender)
        self.assertEqual(report.claimed,0)
        sender.send.assert_not_called()

    def test_each_send_has_a_fresh_clock_and_records_acceptance_time_and_delay(self):
        self.schedule()
        self.schedule(remind_at=self.due-timedelta(seconds=1),clear=False)
        value = [utc_datetime(self.due)]
        def send(**kwargs):
            value[0] += timedelta(seconds=2)
        sender = Mock()
        sender.send.side_effect = send
        report = dispatch_due_reminders(self.database,self.settings,clock=lambda:value[0],sender=sender)
        starts = [call.kwargs["now"] for call in sender.send.call_args_list]
        self.assertEqual(starts,[utc_datetime(self.due),utc_datetime(self.due)+timedelta(seconds=2)])
        self.assertEqual(report.max_dispatch_delay_seconds,2)
        self.assertEqual(report.late_count,2)
        status = read_worker_status(self.database,now=value[0])
        assert status.last_run is not None
        self.assertEqual(status.last_run.accepted_by_n8n,2)
        self.assertEqual(status.last_run.finished_at,value[0])
        with self.database.transaction() as connection:
            loaded = SQLiteReminderRepository(connection).list_for_profile(self.base.profile_id)
        for item in loaded:
            assert item.delivered_at is not None and item.delivery_attempted_at is not None
            self.assertGreater(item.delivered_at,item.delivery_attempted_at)
        self.assertEqual(report.finished_at,value[0])

    def test_expiry_while_waiting_in_a_batch_is_checked_again(self):
        self.schedule()
        self.schedule(remind_at=self.due-timedelta(seconds=1),clear=False)
        value = [utc_datetime(self.base.deadline_at)-timedelta(seconds=1)]
        sender = Mock()
        def send(**kwargs):
            value[0] += timedelta(seconds=2)
        sender.send.side_effect = send
        report = dispatch_due_reminders(self.database,self.settings,clock=lambda:value[0],sender=sender)
        self.assertEqual((report.claimed,report.delivered,report.expired,report.skipped),(2,1,1,1))
        sender.send.assert_called_once()

    def test_backward_clock_adjustment_rearms_without_sending_early(self):
        proposal = self.schedule()
        calls = [0]
        def clock():
            calls[0] += 1
            return self.due if calls[0] <= 2 else self.due-timedelta(seconds=1)
        sender = Mock()
        report = dispatch_due_reminders(self.database,self.settings,clock=clock,sender=sender)
        sender.send.assert_not_called()
        self.assertEqual(report.skipped,1)
        with self.database.transaction() as connection:
            loaded = SQLiteReminderRepository(connection).get(proposal.id)
        assert loaded is not None
        self.assertTrue(loaded.automatic_delivery)
        self.assertFalse(loaded.delivery_claimed)

    def test_failed_configuration_still_leaves_a_failed_worker_heartbeat(self):
        with self.assertRaises(N8NConfigurationError):
            dispatch_due_reminders(self.database,N8NSettings(),now=self.helper.now)
        status = read_worker_status(self.database,now=self.helper.now)
        assert status.last_run is not None
        self.assertEqual(status.last_run.status,"failed")
        self.assertEqual(status.last_run.error_code,"worker_aborted")

    def test_simulated_cli_time_cannot_send_and_dry_run_preserves_approval(self):
        proposal = self.schedule()
        with patch("opportunity_hunter.reminder_worker.dispatch_due_reminders") as dispatch:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["--db",str(self.database.path),"--now",self.due.isoformat()])
            dispatch.assert_not_called()
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["--db",str(self.database.path),"--dry-run","--now",self.due.isoformat(),"--json"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(output.getvalue())["due"],1)
        with self.database.transaction() as connection:
            loaded = SQLiteReminderRepository(connection).get(proposal.id)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reminder_worker_runs").fetchone()[0],0)
        self.assertEqual(loaded,proposal)

    def test_status_of_a_missing_database_creates_no_file(self):
        from pathlib import Path
        from opportunity_hunter.infrastructure.persistence.database import Database
        path = Path(self.helper.directory.name)/"missing.db"
        status = read_worker_status(Database(path),now=self.due)
        self.assertIsNone(status.last_run)
        self.assertFalse(path.exists())

    def test_schema_upgrade_preserves_exact_approved_payload(self):
        proposal = self.schedule()
        with self.database.transaction() as connection:
            before = connection.execute("SELECT payload FROM reminder_proposals WHERE id=?",(proposal.id,)).fetchone()[0]
            connection.execute("DROP TABLE workspace_timezones")
            connection.execute("DROP TABLE reminder_worker_runs")
            connection.execute("PRAGMA user_version=10")
        self.database.initialize()
        with self.database.transaction() as connection:
            after = connection.execute("SELECT payload FROM reminder_proposals WHERE id=?",(proposal.id,)).fetchone()[0]
        self.assertEqual(after,before)

    def test_display_zone_change_does_not_mutate_approved_schedule(self):
        from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
        from tests.support import FIXTURE_PATH
        proposal = self.schedule()
        store = WebStore(WebSettings(self.database.path,FIXTURE_PATH))
        store.set_display_timezone("America/New_York")
        reopened = WebStore(WebSettings(self.database.path,FIXTURE_PATH))
        self.assertEqual(reopened.display_timezone(),"America/New_York")
        with self.database.transaction() as connection:
            self.assertEqual(SQLiteReminderRepository(connection).get(proposal.id),proposal)
        with self.assertRaises(ValueError):
            store.set_display_timezone("Not/AZone")
