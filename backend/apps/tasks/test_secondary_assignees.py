"""负责人集合（统一 assignee_ids 契约）测试。

历史背景：这里原先测试“主要负责人 + 次要负责人”的分裂字段。Issue #65 之前的重构把两者合并为
一个 `assignee_ids` 负责人集合（见 `docs/backend/api-design.md` §3.2）：
- 新客户端只使用 `assignee_ids` / `assignees`；
- 旧字段 `assignee_id`、`secondary_assignee_ids` 仅为兼容已部署客户端保留，不能再与 `assignee_ids` 混用；
- 权限上负责人之间没有主次差异，但主负责人（`assignee`）仍是历史 FK 的第一个元素。
"""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import AppOperationAuditLog, User

from .models import Task, TaskSecondaryAssignee
from .test_midterm_ljc_tasks_notifications import (
    APPROVED, DUE, NOTICE, PENDING, TASKS, MidtermTaskFixtures,
)


def _ids(*users):
    return [user.pk for user in users]


class AssigneeSetTests(MidtermTaskFixtures):
    def notification_recipients(self, task, kind, *, unresolved=False):
        rows = task.notifications.filter(notification_type=kind)
        if unresolved:
            rows = rows.filter(resolved_at__isnull=True)
        return set(rows.values_list("recipient_id", flat=True))

    def approve(self, task):
        self.request(self.manager, "post", self.route(task, "approval/"), 200, decision=APPROVED)

    def create(self, creator, assignee, status=201, assignee_ids=None, **values):
        """默认走旧字段兼容路径；显式传 assignee_ids 时走统一负责人集合。"""
        payload = {
            "title": "新任务", "description": "需求", "due_at": DUE.isoformat(), **values,
        }
        if assignee_ids is None:
            payload["assignee_id"] = assignee.pk
        else:
            payload["assignee_ids"] = assignee_ids
        return self.request(creator, "post", TASKS, status, **payload)

    def test_create_validates_duplicate_inactive_and_role_scope_before_writing(self):
        for assignees in (
            _ids(self.worker, self.worker),                    # 重复
            _ids(self.worker, self.disabled),                  # 已停用
            _ids(self.worker, self.other_worker),              # 超出创建人的可指派范围
        ):
            with self.subTest(assignees=assignees):
                result = self.create(self.leader, self.worker, 400, assignee_ids=assignees)
                self.assertIn("assignee_ids", result)
        for creator, primary, invalid in (
            (self.manager, self.other_manager, self.worker),
            (self.worker, self.worker, self.leader),
        ):
            self.assertIn("assignee_ids", self.create(
                creator, primary, 400, assignee_ids=_ids(primary, invalid),
            ))
        self.assertFalse(Task.objects.exists())
        self.assertFalse(AppOperationAuditLog.objects.exists())

    def test_cannot_mix_assignee_ids_with_legacy_fields(self):
        data = self.request(self.founder, "post", TASKS, 400,
                            assignee_ids=_ids(self.worker, self.leader),
                            assignee_id=self.worker.pk, title="混用", description="需求",
                            due_at=DUE.isoformat())
        self.assertIn("assignee_ids", data)
        self.assertFalse(Task.objects.exists())

    def test_legacy_fields_still_map_to_assignee_set(self):
        data = self.create(self.founder, self.worker, secondary_assignee_ids=_ids(self.leader))
        task = Task.objects.get(pk=data["id"])
        self.assertTaskState(task, assignee_id=self.worker.pk)
        self.assertCountEqual(task.secondary_assignees.all(), [self.leader])
        self.assertCountEqual(self.task_assignee_ids(data), _ids(self.worker, self.leader))

    def task_assignee_ids(self, data):
        return data["assignee_ids"]

    def test_founder_can_create_with_multiple_assignees(self):
        secondary = [self.other_worker, self.leader, self.founder]
        data = self.create(
            self.founder, self.worker, assignee_ids=_ids(self.worker, *secondary),
        )
        task = Task.objects.get(pk=data["id"])
        self.assertTaskState(task, approval_status=APPROVED, assignee_id=self.worker.pk)
        self.assertCountEqual(task.secondary_assignees.all(), secondary)
        self.assertCountEqual([row["id"] for row in data["secondary_assignees"]], _ids(*secondary))
        self.assertCountEqual(data["assignee_ids"], _ids(self.worker, *secondary))
        # 创建人（founder）自己也在此次负责人集合中，按规则不生成派发通知。
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED),
                         {self.worker.pk, self.other_worker.pk, self.leader.pk})
        with self.assertRaises(IntegrityError), transaction.atomic():
            TaskSecondaryAssignee.objects.create(task=task, user=self.leader)

    def test_candidate_search_by_role_keeps_assignment_scope(self):
        url = "/api/v1/app/organization/assignable-users/"
        for user, keyword, expected in (
            (self.founder, "employee", {self.worker.pk, self.other_worker.pk}),
            (self.leader, User.Role.EMPLOYEE.label, {self.worker.pk}),
            (self.worker, "team_leader", set()),
        ):
            with self.subTest(user=user.pk, keyword=keyword):
                self.assertEqual({row["id"] for row in self.results(user, url, keyword=keyword)}, expected)

    def test_approval_gates_visibility_then_lists_and_pins_without_duplicates(self):
        data = self.create(
            self.manager, self.other_manager,
            assignee_ids=_ids(self.other_manager, self.leader, self.manager),
        )
        task = Task.objects.get(pk=data["id"])
        self.assertEqual(self.results(self.leader, TASKS), [])
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED), set())
        self.request(self.leader, "get", self.route(task), 404)
        self.request(self.leader, "post", self.route(task, "updates/"), 400, content="尚不可执行")
        self.request(self.founder, "post", self.route(task, "approval/"), 200, decision=APPROVED)

        for user in (self.other_manager, self.manager, self.leader):
            rows = self.results(user, TASKS, scope="all")
            self.assertEqual([row["id"] for row in rows], [task.pk])
            self.assertEqual(rows[0]["assignee_name"], self.other_manager.display_name)
        detail = self.request(self.leader, "get", self.route(task), 200)
        self.assertCountEqual([row["id"] for row in detail["secondary_assignees"]],
                              _ids(self.leader, self.manager))
        self.assertCountEqual(detail["assignee_ids"], _ids(self.other_manager, self.leader, self.manager))
        for keyword in ("", self.leader.display_name):
            rows = self.results(self.manager, TASKS + "subordinates/", user_id=self.leader.pk, keyword=keyword)
            self.assertEqual([row["id"] for row in rows], [task.pk])
        rows = self.results(self.founder, TASKS + "subordinates/")
        self.assertEqual([row["id"] for row in rows], [task.pk])
        self.request(self.other_manager, "get", TASKS + "subordinates/", 403, user_id=self.leader.pk)
        self.request(self.other_worker, "get", self.route(task), 404)
        self.request(self.leader, "post", self.route(task, "pin/"), 201)
        self.assertEqual([row["id"] for row in self.results(self.leader, TASKS + "pinned/")], [task.pk])
        # 创建人 manager 不在通知接收人内（本人创建的任务不给自己派发提醒）。
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED),
                         {self.other_manager.pk, self.leader.pk})

    def test_patch_treats_list_as_set_and_reapproves_only_an_actual_change(self):
        worker_two = User.objects.create_user(
            username="second-worker", display_name="第二位成员", account_type=User.AccountType.BUSINESS,
            business_role=User.Role.EMPLOYEE, manager=self.leader, team=self.worker.team,
            department=self.worker.department,
        )
        data = self.create(
            self.leader, self.worker,
            assignee_ids=_ids(self.worker, worker_two, self.leader),
        )
        task = Task.objects.get(pk=data["id"])
        self.approve(task)
        # 顺序不同但集合相同，视为未变更
        self.request(self.leader, "patch", self.route(task), 200,
                     assignee_ids=_ids(self.leader, worker_two, self.worker))
        self.request(self.leader, "patch", self.route(task), 200, association_note="只改关联说明")
        self.assertTaskState(task, approval_status=APPROVED)
        self.assertEqual(task.approval_records.count(), 1)
        self.assertCountEqual(task.secondary_assignees.all(), [worker_two, self.leader])

        # 混用旧字段被拒绝
        mixed = self.request(self.leader, "patch", self.route(task), 400, assignee_id=worker_two.pk)
        self.assertIn("assignee_ids", mixed)
        self.assertTaskState(task, assignee_id=self.worker.pk, approval_status=APPROVED)

        # 移除全部协作负责人（只保留主负责人）→ 需要重新审批
        self.request(self.leader, "patch", self.route(task), 200, assignee_ids=_ids(self.worker))
        self.assertTaskState(task, approval_status=PENDING)
        self.assertEqual(task.approval_records.count(), 2)
        self.assertFalse(task.secondary_assignees.exists())

        removed = self.results(self.leader, self.route(task, "history/"))[-1]["changes"]["assignee_ids"]
        self.assertCountEqual([row["id"] for row in removed["before"]],
                              _ids(self.worker, worker_two, self.leader))
        self.assertCountEqual([row["id"] for row in removed["after"]], _ids(self.worker))
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED, unresolved=True), set())
        self.approve(task)
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED, unresolved=True),
                         {self.worker.pk})
        self.request(worker_two, "get", self.route(task), 404)

        recorded_name = worker_two.display_name
        User.objects.filter(pk=worker_two.pk).update(display_name="变更后的姓名")
        history = self.results(self.leader, self.route(task, "history/"))[-1]["changes"]["assignee_ids"]
        self.assertIn({"id": worker_two.pk, "display_name": recorded_name}, history["before"])
        audit = (
            AppOperationAuditLog.objects.filter(actor=self.leader, action="update", object_id=task.pk)
            .order_by("-id").first()
        )
        self.assertIsNotNone(audit)
        self.assertEqual(audit.before_data["assignee_ids"], history["before"])

    def test_founder_remains_approved_and_notifies_only_new_participants_on_edit(self):
        data = self.create(self.founder, self.worker, assignee_ids=_ids(self.worker, self.leader))
        task = Task.objects.get(pk=data["id"])
        self.request(self.founder, "patch", self.route(task), 200,
                     assignee_ids=_ids(self.worker, self.other_worker))
        self.assertTaskState(task, approval_status=APPROVED)
        self.assertFalse(task.approval_records.exists())
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED, unresolved=True),
                         {self.worker.pk, self.other_worker.pk})
        self.assertEqual(
            task.notifications.filter(recipient=self.worker, notification_type=NOTICE.ASSIGNMENT_RECEIVED).count(), 1,
        )
        self.assertIsNotNone(
            task.notifications.get(recipient=self.leader, notification_type=NOTICE.ASSIGNMENT_RECEIVED).resolved_at,
        )

    def test_any_assignee_can_submit_and_only_first_submitter_resubmits(self):
        data = self.create(self.founder, self.worker, assignee_ids=_ids(self.worker, self.leader))
        task = Task.objects.get(pk=data["id"])
        self.request(self.leader, "post", self.route(task, "updates/"), 201, content="协作进展")
        self.assertEqual(task.updates.get().author, self.leader)

        url = self.route(task, "submissions/")
        # 负责人之间没有主次差异：协作负责人同样可以提交成果。
        first = self.request(self.leader, "post", url, 201, completion_note="第一版")
        self.assertEqual(first["submitted_by"]["id"], self.leader.pk)
        self.request(self.founder, "post", self.route(task, f"submissions/{first['id']}/review/"), 200,
                     decision="returned", comment="补充证明")
        # 退回后仅首次提交者可以重新提交。
        self.request(self.worker, "post", url, 403, completion_note="其他人不能重提")
        second = self.request(self.leader, "post", url, 201, completion_note="第二版")
        self.request(self.founder, "post", self.route(task, f"submissions/{second['id']}/review/"), 200,
                     decision="accepted")
        self.assertEqual(task.submissions.count(), 2)
        for kind in (NOTICE.SUBMISSION_RETURNED, NOTICE.SUBMISSION_ACCEPTED):
            self.assertEqual(self.notification_recipients(task, kind), {self.leader.pk})

    def test_cancellation_notifies_other_assignees_and_resolves_assignment_reminders(self):
        cases = (
            ("creator_is_primary", [self.founder.pk, self.leader.pk, self.worker.pk],
             {self.leader.pk, self.worker.pk}),
            ("creator_is_secondary", [self.worker.pk, self.founder.pk, self.leader.pk],
             {self.worker.pk, self.leader.pk}),
            ("creator_is_neither", [self.leader.pk], {self.leader.pk}),
            ("creator_is_only_assignee", [self.founder.pk], set()),
        )
        for name, assignee_ids, expected_recipients in cases:
            with self.subTest(name=name):
                data = self.create(self.founder, self.worker, assignee_ids=assignee_ids)
                task = Task.objects.get(pk=data["id"])
                self.request(self.founder, "post", self.route(task, "cancel/"), 200, reason="范围取消")
                self.assertTaskState(task, lifecycle_status=Task.Lifecycle.CANCELLED)
                self.assertEqual(self.notification_recipients(task, NOTICE.TASK_CANCELLED), expected_recipients)
                self.assertEqual(
                    self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED, unresolved=True), set(),
                )
                unread = task.notifications.filter(notification_type=NOTICE.TASK_CANCELLED, is_read=False)
                self.assertEqual(unread.count(), len(expected_recipients))

    def test_self_completion_resolves_assignment_without_review_notice(self):
        data = self.create(self.founder, self.founder, assignee_ids=_ids(self.founder, self.worker))
        task = Task.objects.get(pk=data["id"])
        submission = self.request(self.founder, "post", self.route(task, "submissions/"), 201, completion_note="办结")
        self.assertEqual(submission["review_status"], "self_completed")
        self.assertEqual(self.notification_recipients(task, NOTICE.ASSIGNMENT_RECEIVED, unresolved=True), set())
        self.assertEqual(set(task.notifications.values_list("notification_type", flat=True)),
                         {NOTICE.ASSIGNMENT_RECEIVED})

    def test_work_views_show_bars_for_all_assignees_but_events_only_for_actual_actor(self):
        today = timezone.localdate()
        now = timezone.now()
        data = self.create(
            self.founder, self.worker, assignee_ids=_ids(self.worker, self.leader),
            estimated_start_at=(now - timedelta(minutes=1)).isoformat(),
            due_at=(now + timedelta(days=1)).isoformat(),
        )
        task = Task.objects.get(pk=data["id"])
        self.request(self.leader, "post", self.route(task, "updates/"), 201, content="协作进展")
        base = "/api/v1/app/work-views/"
        for user in (self.leader, self.worker):
            month = self.request(user, "get", base + "month/", 200, year=today.year, month=today.month)
            day_slot = next(day for day in month["days"] if str(day["date"]) == today.isoformat())
            self.assertEqual([row["task_id"] for row in day_slot["bars"]], [task.pk])
            for span in ("week", "day"):
                payload = self.request(user, "get", f"{base}{span}/", 200, date=today.isoformat())
                self.assertEqual([row["task_id"] for row in payload["all_day_tasks"]], [task.pk])
                update_events = [
                    row["task_id"] for row in payload["events"] if row["event_type"] == "progress_updated"
                ]
                self.assertEqual(update_events, [task.pk] if user == self.leader else [])
        manager = self.request(self.manager, "get", base + "day/", 200,
                               date=today.isoformat(), user_id=self.leader.pk)
        self.assertEqual([row["task_id"] for row in manager["all_day_tasks"]], [task.pk])
