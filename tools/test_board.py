"""python3 -m unittest discover -s tools"""
import os
import subprocess
import sys
import unittest
from unittest import mock

import board

LANES = ["Refactor", "Correctness", "Speed", "Storage", "Memory", "Platforms", "Benchmarks"]


def issue(*labels, track=None, goal=None, status="Todo", on_board=True, archived=False, open=True, parent=None):
    item = {"id": "I", "archived": archived, "track": track, "goal": goal, "status": status} if on_board else None
    return {"id": "X", "number": 1, "open": open, "labels": list(labels), "item": item,
            "has_parent": parent is not None, "parent_goal": parent or None}


def decide(*labels, **state):
    return board.decide(issue(*labels, **state), LANES)


class Rules(unittest.TestCase):
    def test_version_and_goal_labels_set_both_fields(self):
        todo = decide("v3.0.0", "goal:speed", on_board=False)
        self.assertEqual((todo["track"], todo["goal"], todo["ask"]), ("Sprint 3", "Speed", None))

    def test_every_lane_has_its_label(self):
        for lane in LANES:
            self.assertEqual(decide("goal:" + lane.lower())["goal"], lane)

    def test_nothing_to_change_when_the_board_is_right(self):
        todo = decide("v3.0.0", "goal:speed", track="Sprint 3", goal="Speed")
        self.assertFalse(any(todo.values()))

    def test_a_done_or_closed_issue_is_never_touched(self):
        self.assertIn("skip", decide("v3.0.0", "goal:speed", status="Done"))
        self.assertIn("skip", decide("v3.0.0", "goal:speed", open=False))

    def test_the_parent_gives_the_goal(self):
        self.assertEqual(decide("v3.0.0", parent="Memory")["goal"], "Memory")

    def test_a_goal_label_wins_over_the_parent(self):
        self.assertEqual(decide("goal:storage", parent="Memory")["goal"], "Storage")

    def test_a_goal_set_by_hand_stays_and_nobody_is_asked(self):
        todo = decide("v3.0.0", track="Sprint 3", goal="Refactor")
        self.assertFalse(any(todo.values()))

    def test_no_goal_asks_for_a_label(self):
        self.assertIn("`goal:refactor`, `goal:correctness`", decide("v3.0.0")["ask"])
        self.assertNotIn("parent", decide("v3.0.0")["ask"])
        self.assertIn("parent", decide("v3.0.0", parent="")["ask"])

    def test_two_or_unknown_goal_labels_ask_and_set_nothing(self):
        for labels in (("goal:speed", "goal:memory"), ("goal:sped",)):
            todo = decide("v3.0.0", *labels, parent="Memory")
            self.assertIsNone(todo["goal"])
            self.assertIn("Keep one goal label", todo["ask"])

    def test_without_a_version_label_the_track_stays(self):
        self.assertIsNone(decide("goal:speed", track="Staging")["track"])
        self.assertIsNone(decide(track="Staging")["ask"])
        self.assertIn("skip", decide("goal:speed", on_board=False))

    def test_two_version_labels_leave_the_track_alone(self):
        todo = decide("v3.0.0", "v2.0.0", "goal:speed", track="Sprint 2")
        self.assertEqual((todo["track"], todo["goal"]), (None, "Speed"))

    def test_an_archived_issue_comes_back_only_with_a_version_label(self):
        self.assertTrue(decide("v3.0.0", "goal:speed", archived=True)["unarchive"])
        self.assertIn("skip", decide("goal:speed", archived=True))


class Comments(unittest.TestCase):
    def run_with(self, comments, ask):
        calls = []

        def gh(*args, token=None):
            calls.append(args)
            return board.json.dumps([comments])
        with mock.patch.object(board, "gh", gh):
            board.comment(1, ask)
        return ["delete" if "DELETE" in c else "post" for c in calls[1:]]

    def ours(self, ask):
        return {"id": 9, "user": {"login": board.BOT}, "body": f"{board.MARK}\n{ask}"}

    def test_asks_once_and_cleans_up(self):
        self.assertEqual(self.run_with([], "a"), ["post"])
        self.assertEqual(self.run_with([self.ours("a")], "a"), [])
        self.assertEqual(self.run_with([self.ours("a")], "b"), ["delete", "post"])
        self.assertEqual(self.run_with([self.ours("a")], None), ["delete"])
        self.assertEqual(self.run_with([self.ours("a"), {**self.ours("a"), "id": 10}], "a"), ["delete"])

    def test_never_deletes_a_comment_of_someone_else(self):
        other = {**self.ours("a"), "user": {"login": "someone"}}
        plain = {**self.ours("a"), "body": "a"}
        self.assertEqual(self.run_with([other, plain], None), [])


def node(number, *labels, track=None, goal=None, state="OPEN", on_board=True, parent_goal=None):
    """An issue as GitHub answers it, with an item of another board in front."""
    def items(track, goal):
        value = lambda name: {"name": name} if name else None
        ours = {"id": f"item{number}", "isArchived": False, "project": {"id": "B"},
                "track": value(track), "goal": value(goal), "status": value("Todo")}
        return {"nodes": [{**ours, "id": "other", "project": {"id": "Z"}}] + [ours] * on_board}
    return {"id": f"issue{number}", "number": number, "state": state,
            "labels": {"nodes": [{"name": label} for label in labels]}, "projectItems": items(track, goal),
            "parent": {"projectItems": items(None, parent_goal)} if parent_goal else None}


class Runs(unittest.TestCase):
    """The whole command, with GitHub replaced at `gh`."""

    def run_main(self, *argv, issues, comments=(), action=True):
        self.writes, self.reads = [], []

        def gh(*args, token=None):
            values = dict(a.split("=", 1) for a in args if "=" in a)
            text = values.get("query", "")
            if "graphql" not in args:
                if "DELETE" in args or any(a.startswith("body=") for a in args):
                    self.writes.append("delete" if "DELETE" in args else "post")
                    return ""
                return board.json.dumps([list(comments)])
            self.assertEqual(token, "secret" if action else None)
            if "mutation" in text:
                verb = text.split("{ ")[1].split("(")[0]
                self.writes.append((verb, values.get("i") or values.get("c"), values.get("f"), values.get("o")))
                data = {verb: {"item": {"id": "new"}}}
            elif "organization" in text:
                pick = lambda *names: {"id": names[0], "options": [{"id": f"o-{n}", "name": n} for n in names[1:]]}
                data = {"organization": {"projectV2": {
                    "id": "B", "track": pick("T", "Sprint 2", "Sprint 3"), "goal": pick("G", *LANES)}}}
            elif "issue(number" in text:
                data = {"repository": {"issue": issues[0]}}
            else:
                at = 1 if "after:" in text else 0
                self.reads.append(at)
                data = {"repository": {"issues": {"nodes": [issues[at]], "pageInfo": {
                    "hasNextPage": at + 1 < len(issues), "endCursor": "c"}}}}
            return board.json.dumps({"data": data})

        env = {"GITHUB_ACTIONS": "true", "BOARD_TOKEN": "secret"} if action else {}
        with mock.patch.object(board, "gh", gh), mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(sys, "argv", ["board.py", *argv]), mock.patch("builtins.print") as out:
            board.main()
        self.printed = " ".join(str(c.args[0]) for c in out.call_args_list)
        return self.writes

    def test_a_dry_run_writes_nothing(self):
        old = {"id": 9, "user": {"login": board.BOT}, "body": f"{board.MARK}\nx"}
        for issue in (node(1, "v3.0.0", "goal:speed", on_board=False), node(1, "v3.0.0"), node(1, state="CLOSED")):
            self.assertEqual(self.run_main("--number", "1", "--dry-run", comments=[old], issues=[issue]), [])

    def test_a_new_issue_is_added_and_both_fields_are_set(self):
        self.assertEqual(self.run_main("--number", "1", issues=[node(1, "v3.0.0", "goal:speed", on_board=False)]), [
            ("addProjectV2ItemById", "issue1", None, None),
            ("updateProjectV2ItemFieldValue", "new", "T", "o-Sprint 3"),
            ("updateProjectV2ItemFieldValue", "new", "G", "o-Speed")])

    def test_all_reads_every_page_and_clears_an_answered_question(self):
        old = {"id": 9, "user": {"login": board.BOT}, "body": f"{board.MARK}\nx"}
        writes = self.run_main("--all", comments=[old], issues=[
            node(1, "v3.0.0", track="Sprint 3", goal="Memory"), node(2, "v3.0.0", track="Sprint 3", parent_goal="Memory")])
        self.assertEqual(self.reads, [0, 1])
        self.assertEqual(writes, [("updateProjectV2ItemFieldValue", "item2", "G", "o-Memory"), "delete"])

    def test_closing_an_issue_clears_the_question_only(self):
        old = {"id": 9, "user": {"login": board.BOT}, "body": f"{board.MARK}\nx"}
        self.assertEqual(self.run_main("--number", "1", comments=[old], issues=[node(1, "v3.0.0", state="CLOSED")]), ["delete"])

    def test_from_a_computer_the_question_is_printed_not_posted(self):
        self.assertEqual(self.run_main("--number", "1", action=False, issues=[node(1, "v3.0.0", track="Sprint 3")]), [])
        self.assertIn("Add one goal label", self.printed)

    def test_number_zero_is_not_every_issue(self):
        self.run_main("--number", "0", issues=[node(0)])
        self.assertEqual(self.reads, [])


class Secret(unittest.TestCase):
    def test_without_the_secret_it_warns_and_calls_nothing(self):
        env = {k: v for k, v in os.environ.items() if k != "BOARD_TOKEN"}
        run = subprocess.run([sys.executable, board.__file__, "--number", "1"], capture_output=True, text=True,
                             env={**env, "GITHUB_ACTIONS": "true", "PATH": "/nowhere"})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("::warning::", run.stdout)


if __name__ == "__main__":
    unittest.main()
