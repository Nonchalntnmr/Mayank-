"""One lifecycle service for CLI/API. State persistence is owned by RunStateStore.

start/advance are separate: creating a run never starts an unreviewed background worker.
Every lifecycle mutation holds the same project lock; advance performs at most one worker.
"""
from __future__ import annotations

import dataclasses

from .agent import Agent
from .governor import Governor
from .orchestration import Coordinator, close_crashed_segments, close_segment, event
from .tasks import TaskQueue
from .types import new_id, utcnow
from .work_contracts import RunLimits, default_plan, validate_work
from .workspace import Workspace


class RunService:
    def __init__(self, ci, state=None, agent=None):
        self.ci, self.ws = ci, Workspace(ci)
        if state is None:
            from .run_state import RunStateStore
            state = RunStateStore(ci.store)
        self.state = state
        self.queue = agent.queue if agent else TaskQueue(self.ws, Governor(self.ws))
        self.agent = agent or Agent(ci, self.ws, self.queue)
        self.coordinator = Coordinator(ci, self.ws, self.queue, self.agent)

    def _save(self, uid, pid, run):
        run.pop('shown_status', None)  # derived on read, never stored
        saved = self.state.save(uid, pid, run['id'], run, run['revision'])
        self._events(uid, pid, saved)
        saved['shown_status'] = self._shown(uid, pid, saved)
        return saved

    def _events(self, uid, pid, run):
        if hasattr(self.state, 'append_event'):
            for e in run['events']:
                self.state.append_event(uid, pid, run['id'],
                                        e | {'actor': uid, 'run_id': run['id'], 'project_id': pid}, e['id'])

    def start(self, uid, project_id, goal, vendors, *, provider=None, model=None, work=None, limits=None):
        self.ws.get_project(uid, project_id)
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError('a run needs a goal')
        lim = limits if isinstance(limits, RunLimits) else RunLimits(**(limits or {}))
        items = validate_work(default_plan(goal) if work is None else
                              [w.as_dict() if hasattr(w, 'as_dict') else w for w in work])
        now = utcnow().isoformat()
        run = {'schema_version': 1, 'id': new_id('run'), 'goal': goal.strip(), 'project_id': project_id,
               'status': 'queued', 'created_at': now, 'revision': 0, 'work': items, 'attempts': [],
               'events': [], 'limits': dataclasses.asdict(lim), 'vendors': sorted(vendors),
               'provider': provider, 'model': model, 'steers': [], 'verification': None,
               'usage': {'steps': 0, 'tool_calls': 0}}
        event(run, 'run.created')
        with self.state.lock(uid, project_id):
            active = [r for r in self.state.list(uid, project_id)
                      if r['status'] not in ('succeeded', 'cancelled', 'exhausted')]
            if active:
                raise RuntimeError('project already has an unfinished run')
            created = self.state.create(uid, project_id, run)
            self._events(uid, project_id, created)
            return created

    def get(self, uid, project_id, run_id):
        self.ws.get_project(uid, project_id)
        run = self.state.get(uid, project_id, run_id)
        for attempt in run['attempts']:
            attempt['pending_detail'] = [self.queue.get(uid, tid).public() for tid in attempt.get('pending', [])]
        run['shown_status'] = self._shown(uid, project_id, run)
        return run

    # Adapters implementing only the RunState protocol (tests, in-memory doubles) have no durable requests.
    def _pending_control(self, uid, pid, rid):
        f = getattr(self.state, 'control_requested', None)
        return f(uid, pid, rid) if f else None

    def _mark_applied(self, uid, pid, rid, action):
        f = getattr(self.state, 'mark_control_applied', None)
        return f(uid, pid, rid, action) if f else None

    def _shown(self, uid, pid, run):
        # `running` with no worker holding the project lock is what a kill or Ctrl-C leaves behind: say so.
        if run['status'] in ('running', 'queued') and any(a['status'] == 'running' for a in run['attempts']) \
                and not getattr(self.state, 'is_live', lambda *_: True)(uid, pid):
            return 'interrupted'
        return run['status']

    def list(self, uid, project_id):
        self.ws.get_project(uid, project_id)
        return [r | {'shown_status': self._shown(uid, project_id, r)} for r in self.state.list(uid, project_id)]

    def advance(self, uid, project_id, run_id):
        with self.state.lock(uid, project_id):
            applied = self._apply_pending(uid, project_id, run_id)
            if applied is not None:
                return applied
            run = self.get(uid, project_id, run_id)
            check = lambda: self._pending_control(uid, project_id, run_id) is not None  # noqa: E731
            old = self.agent.pause_check, self.agent.cancel_check
            self.agent.pause_check = self.agent.cancel_check = check
            try:
                out = self.coordinator.advance(uid, project_id, run, lambda r: self._save(uid, project_id, r))
            finally:
                self.agent.pause_check, self.agent.cancel_check = old
            applied = self._apply_pending(uid, project_id, run_id)  # a request that arrived during the turn
            return applied if applied is not None else out

    def _control(self, uid, pid, rid, action, text=None):
        with self.state.lock(uid, pid):
            return self._apply(uid, pid, rid, action, text)

    def _apply(self, uid, pid, rid, action, text=None):
        """The lifecycle change itself; the caller holds the project lock."""
        run = self.get(uid, pid, rid)
        if run['status'] in ('succeeded', 'cancelled'):
            raise ValueError('run is terminal')
        if action in ('pause', 'resume') and run['status'] in ('interrupted', 'escalated', 'blocked'):
            raise ValueError(f"a {run['status']} run cannot be {action}d; reconcile it (interrupted) or advance it (blocked)")
        if action == 'cancel':
            self.queue.reconcile_running(uid, pid)
        if action == 'steer':
            if not text or not text.strip():
                raise ValueError('steering text is empty')
            run['steers'].append(text)
        elif action == 'resume':
            if run['status'] != 'paused':
                raise ValueError('only a paused run can resume; interrupted attempts require reconciliation')
            run['status'] = run.pop('before_pause')
        elif action == 'pause':
            if run['status'] != 'paused':
                run['before_pause'] = run['status']
                run['status'] = 'paused'
        elif action == 'cancel':
            # Close first: cancelling tasks must not resume their model conversation.
            for a in run['attempts']:
                if a.get('session_id') and a['status'] not in ('succeeded', 'failed', 'incomplete'):
                    # keep what the attempt did: a cancelled run still lists the writes left on disk
                    w0 = next(x for x in run['work'] if x['id'] == a['work_id'])
                    try:
                        a['evidence'] = self.coordinator.evidence(uid, pid, w0, a)
                        a['artifacts_left_on_disk'] = [x['path'] for x in a['evidence']['artifacts']]
                    except Exception:  # noqa: BLE001 - evidence must never block a cancel
                        pass
                if a.get('session_id'):
                    self.agent.close_session(uid, pid, a['session_id'])
                for tid in a.get('pending', []):
                    t = self.queue.get(uid, tid)
                    if t.status not in ('succeeded', 'failed', 'cancelled', 'denied', 'interrupted', 'expired'):
                        self.queue.cancel(uid, tid)
                if a['status'] not in ('succeeded', 'failed', 'incomplete'):
                    a['status'] = 'cancelled'
            for w in run['work']:
                if w['status'] != 'succeeded':
                    w['status'] = 'cancelled'
            run['status'] = 'cancelled'
        event(run, 'run.' + action)
        return self._save(uid, pid, run)

    def _request(self, uid, pid, rid, action):
        """cancel/pause: apply now if no worker holds the project; otherwise leave a durable request the worker
        reads at its next safe point (before its next model step), so the request is never lost to the lock."""
        from .run_state import LeaseConflict
        try:
            out = self._control(uid, pid, rid, action)
            self._mark_applied(uid, pid, rid, action)
            return out
        except LeaseConflict:
            if not hasattr(self.state, 'request_control'):
                raise
            run = self.get(uid, pid, rid)
            if run['status'] in ('succeeded', 'cancelled'):
                raise ValueError('run is terminal') from None
            self.state.request_control(uid, pid, rid, action)
            return run | {action + '_requested': True}

    def _apply_pending(self, uid, pid, rid):
        """Under the lock: apply a cancel or pause that was requested while a worker held the project."""
        pending = self._pending_control(uid, pid, rid)
        if pending:
            run = self.get(uid, pid, rid)
            try:
                if run['status'] not in ('succeeded', 'cancelled'):
                    run = self._apply(uid, pid, rid, pending)
            except ValueError:
                pass  # e.g. a pause on a run that is already interrupted: nothing to pause
            self._mark_applied(uid, pid, rid, pending)
            return self.get(uid, pid, rid)
        return None

    def pause(self, uid, project_id, run_id):
        return self._request(uid, project_id, run_id, 'pause')

    def resume(self, uid, project_id, run_id):
        return self._control(uid, project_id, run_id, 'resume')

    def cancel(self, uid, project_id, run_id):
        return self._request(uid, project_id, run_id, 'cancel')

    def steer(self, uid, project_id, run_id, text):
        return self._control(uid, project_id, run_id, 'steer', text)

    def reconcile(self, uid, project_id, run_id, decision):
        """Settle an interrupted attempt from the task records; nothing is ever re-run here.

        `accept_receipts`: the attempt succeeded only if its tasks all finished and the evidence has no problem.
        `retry`: the person accepts that effects may be unknown; the attempt is closed `incomplete` so `retry`
        (a new attempt, bounded) can follow. Writes that landed stay recorded in the attempt's evidence."""
        if decision not in ('accept_receipts', 'retry'):
            raise ValueError("decision is accept_receipts or retry")
        with self.state.lock(uid, project_id):
            run = self.get(uid, project_id, run_id)
            if run['status'] in ('running', 'queued') and any(a['status'] == 'running' for a in run['attempts']):
                # We hold the project lock, so no worker is live: what the person sees as "interrupted" is settled
                # first (the same step `advance` takes), instead of refusing with a status they cannot see.
                run = self.coordinator.advance(uid, project_id, run, lambda r: self._save(uid, project_id, r))
            if run['status'] != 'interrupted':
                raise ValueError(f"only an interrupted run needs reconciliation; this run is {run['status']}"
                                 + ('; advance it first' if run['status'] in ('running', 'queued', 'blocked') else ''))
            self.queue.reconcile_running(uid, project_id)
            close_crashed_segments(run)
            for a in run['attempts']:
                if a['status'] != 'interrupted':
                    continue
                w = next(x for x in run['work'] if x['id'] == a['work_id'])
                tasks = self.coordinator.tasks(uid, project_id, a['session_id']) if a.get('session_id') else []
                for t in tasks:  # waiting actions never run after the fact
                    if t['status'] in ('awaiting_approval', 'approved'):
                        self.queue.cancel(uid, t['id'])
                if a.get('session_id'):
                    self.agent.close_session(uid, project_id, a['session_id'])
                a['evidence'] = self.coordinator.evidence(uid, project_id, w, a)
                a['evidence_refs'] = (['task:' + x['task_id'] for x in a['evidence']['artifacts']]
                                      + ['task:' + t for t in a['evidence']['test_tasks']])
                a['finished_at'] = utcnow().isoformat()
                unknown = [t['id'] for t in self.coordinator.tasks(uid, project_id, a['session_id'])
                           if t['status'] == 'interrupted'] if a.get('session_id') else []
                ok = not a['evidence']['problems'] and not unknown
                if decision == 'accept_receipts':
                    if not ok:
                        raise ValueError('the evidence has problems or unknown outcomes; use decision=retry')
                    a['status'] = w['status'] = 'succeeded'
                else:
                    a['status'] = w['status'] = 'incomplete'
                    a['recovery_reason'] = 'reconciled by the person; effects may be unknown: ' + (', '.join(unknown) or 'none listed')
                event(run, 'work.reconciled', work_id=w['id'], attempt_id=a['id'], decision=decision, unknown_tasks=unknown)
            run['status'] = 'incomplete' if decision == 'retry' else 'queued'
            if all(w['status'] == 'succeeded' for w in run['work']):
                self.coordinator.verify_run(uid, project_id, run)
            return self._save(uid, project_id, run)

    def retry(self, uid, project_id, run_id, work_id):
        """Deliberate bounded retry of a completed unsuccessful turn, never ambiguous effects."""
        with self.state.lock(uid, project_id):
            run = self.get(uid, project_id, run_id)
            w = next(w for w in run['work'] if w['id'] == work_id)
            if run['status'] != 'incomplete' or w['status'] != 'incomplete':
                raise ValueError('only an incomplete work item can be retried')
            count = sum(a['work_id'] == work_id for a in run['attempts'])
            if count >= run['limits']['max_attempts_per_work'] or len(run['attempts']) >= run['limits']['max_attempts']:
                raise ValueError('attempt ceiling reached')
            w['status'] = run['status'] = 'queued'
            event(run, 'work.retry', work_id=work_id)
            return self._save(uid, project_id, run)

    def resolve(self, uid, project_id, run_id, task_id, *, approve):
        with self.state.lock(uid, project_id):
            run = self.get(uid, project_id, run_id)
            if run['status'] != 'awaiting_approval':
                raise ValueError('run is not waiting for approval')
            a = run['attempts'][-1]
            t = self.queue.get(uid, task_id)
            if task_id not in a['pending'] or t.project_id != project_id or t.session_id != a['session_id']:
                raise ValueError('approval does not belong to this attempt')
            if t.status != 'awaiting_approval':
                raise ValueError('approval already resolved; reconcile without replay')
            if not approve:
                # Human refusal is local control, not permission for another provider call.
                # Persist before changing queue/session state; ambiguity never auto-replays.
                a['status'] = run['status'] = 'running'
                run = self._save(uid, project_id, run)
                a = run['attempts'][-1]
                w = next(x for x in run['work'] if x['id'] == a['work_id'])
                try:
                    self.agent.close_session(uid, project_id, a['session_id'])
                    self.queue.deny(uid, task_id)
                    for sibling in a.get('pending', []):
                        if sibling != task_id:
                            task = self.queue.get(uid, sibling)
                            if task.status in ('awaiting_approval', 'approved'):
                                self.queue.cancel(uid, sibling)
                    a['pending'] = []
                    a['pending_detail'] = []
                    a['evidence'] = self.coordinator.evidence(uid, project_id, w, a)
                    a['finished_at'] = utcnow().isoformat()
                    a['status'] = w['status'] = run['status'] = 'incomplete'
                    event(run, 'work.denied', work_id=w['id'], attempt_id=a['id'], task_id=task_id)
                except Exception as error:
                    a['status'] = w['status'] = run['status'] = 'interrupted'
                    event(run, 'work.interrupted', attempt_id=a['id'], error_type=type(error).__name__)
                return self._save(uid, project_id, run)
            self.ws.require_provider(uid, project_id, a['route']['provider'])
            w = next(w for w in run['work'] if w['id'] == a['work_id'])
            base = self.agent.limits
            try:
                limits = self.coordinator.limits(run)
            except RuntimeError as error:
                # The run's working time or step budget is spent: stop cleanly, never leave the person's approval
                # hanging on an exception. Nothing runs: the waiting actions are cancelled with the session closed.
                self.agent.close_session(uid, project_id, a['session_id'])
                for tid in a.get('pending', []):
                    if self.queue.get(uid, tid).status in ('awaiting_approval', 'approved'):
                        self.queue.cancel(uid, tid)
                close_segment(a)
                a['pending'] = []
                a['evidence'] = self.coordinator.evidence(uid, project_id, w, a)
                a['finished_at'] = utcnow().isoformat()
                a['status'] = w['status'] = 'incomplete'
                run['status'] = 'exhausted'
                event(run, 'run.exhausted', reason=str(error), via='approval')
                return self._save(uid, project_id, run)
            a['status'] = w['status'] = run['status'] = 'running'
            a['segment_start'] = utcnow().isoformat()  # the wait for the person is over: the clock runs again
            run = self._save(uid, project_id, run)
            a, w = run['attempts'][-1], next(x for x in run['work'] if x['id'] == w['id'])
            self.agent.limits = limits
            try:
                turn = self.agent.resolve(uid, task_id, approve)
                if isinstance(turn, dict):
                    raise RuntimeError('session closed before resolution')
                self.coordinator.finish_turn(uid, project_id, run, w, a, turn)
            except Exception as e:
                a['status'] = w['status'] = run['status'] = 'interrupted'
                close_segment(a)
                event(run, 'work.interrupted', error_type=type(e).__name__)
            finally:
                self.agent.limits = base
            return self._save(uid, project_id, run)
