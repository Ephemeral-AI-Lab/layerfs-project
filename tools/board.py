#!/usr/bin/env python3
"""Keep the project board in step with an issue's labels.

A version label (VERSIONS) puts an open issue on the board and sets its Track.
A `goal:<lane>` label sets Goal to the lane of that name; without one, an issue
takes the Goal of its parent. The lanes are the options of the board's Goal
field, so a new lane needs only its option there and its label here.

An issue that is closed, or whose Status is Done, is never touched: the board
closes a Done issue as soon as any of its fields is edited.

  board.py --number 123 [--dry-run]    one issue
  board.py --all [--dry-run]           every open issue

BOARD_TOKEN edits the board and GH_TOKEN comments on issues. When they are
unset, `gh` uses its own login. Comments are written only by the workflow: a run
from a computer prints the question instead.
"""
import argparse
import json
import os
import re
import subprocess
import sys

OWNER, REPO, BOARD = "Ephemeral-AI-Lab", "layerfs-project", 2
VERSIONS = {"v3.0.0": "Sprint 3"}
VERSION = re.compile(r"v\d+\.\d+\.\d+")
GOAL = "goal:"
MARK = "<!-- board: goal -->"
BOT = "github-actions[bot]"

SELECT = "... on ProjectV2ItemFieldSingleSelectValue { name }"
ITEMS = f"""projectItems(first: 20, includeArchived: true) {{ nodes {{
  id isArchived project {{ id }}
  track: fieldValueByName(name: "Track") {{ {SELECT} }}
  goal: fieldValueByName(name: "Goal") {{ {SELECT} }}
  status: fieldValueByName(name: "Status") {{ {SELECT} }}
}} }}"""
ISSUE = f"id number state labels(first: 100) {{ nodes {{ name }} }} parent {{ {ITEMS} }} {ITEMS}"
WHERE = f'repository(owner: "{OWNER}", name: "{REPO}")'


def gh(*args, token=None):
    env = dict(os.environ)
    if token:
        env["GH_TOKEN"] = token
    run = subprocess.run(["gh", *args], capture_output=True, text=True, env=env)
    if run.returncode:
        raise SystemExit(f"gh {args[0]} failed: {run.stderr.strip() or run.stdout.strip()}")
    return run.stdout


def query(text, **values):
    args = [x for k, v in values.items() for x in ("-F" if isinstance(v, int) else "-f", f"{k}={v}")]
    return json.loads(gh("api", "graphql", "-f", f"query={text}", *args, token=os.environ.get("BOARD_TOKEN")))["data"]


def load_board():
    """The board's id, and the id and options of its Track and Goal fields."""
    field = "{ ... on ProjectV2SingleSelectField { id options { id name } } }"
    board = query(f"""{{ organization(login: "{OWNER}") {{ projectV2(number: {BOARD}) {{
      id track: field(name: "Track") {field} goal: field(name: "Goal") {field} }} }} }}""")["organization"]["projectV2"]
    fields = {name: {"id": board[name]["id"], "options": {o["name"]: o["id"] for o in board[name]["options"]}}
              for name in ("track", "goal")}
    return {"id": board["id"], **fields}


def flatten(issue, board_id):
    """The parts of an issue that the rules read."""
    def item(node):
        for i in (node or {}).get("projectItems", {}).get("nodes", []):
            if i["project"]["id"] == board_id:
                return {"id": i["id"], "archived": i["isArchived"],
                        **{f: (i[f] or {}).get("name") for f in ("track", "goal", "status")}}
        return None
    return {"id": issue["id"], "number": issue["number"], "open": issue["state"] == "OPEN",
            "labels": [n["name"] for n in issue["labels"]["nodes"]], "item": item(issue),
            "has_parent": issue["parent"] is not None, "parent_goal": (item(issue["parent"]) or {}).get("goal")}


def decide(issue, lanes):
    """What to do for one issue: a dict with track, goal, ask, and why nothing is done.

    `ask` is the text to post, or None when no question is open.
    """
    item = issue["item"] or {}
    if not issue["open"]:
        return {"skip": "closed"}
    if item.get("status") == "Done":
        return {"skip": "its Status is Done"}
    tracks = [t for label, t in VERSIONS.items() if label in issue["labels"]]
    # Two versions: the issue is being moved from one sprint to another by hand.
    moving = sum(bool(VERSION.fullmatch(label)) for label in issue["labels"]) > 1
    if not tracks and not issue["item"]:
        return {"skip": "not on the board, and no version label"}
    if not tracks and item["archived"]:
        return {"skip": "archived, and no version label"}

    by_label = {GOAL + lane.lower(): lane for lane in lanes}
    names = "`, `".join(by_label)
    asked = [label for label in issue["labels"] if label.startswith(GOAL)]
    goal, ask = None, None
    if len(asked) == 1 and asked[0] in by_label:
        goal = by_label[asked[0]]
    elif asked:
        ask = f"Keep one goal label on this issue: `{names}`. Until then its Goal on the board stays as it is."
    elif issue["parent_goal"]:
        goal = issue["parent_goal"]
    elif tracks and not item.get("goal"):
        ask = f"Add one goal label, so that this issue shows in its lane on the board: `{names}`."
        if issue["has_parent"]:
            ask += " A goal label on its parent works too, for all of the parent's sub-issues."
    return {"track": tracks[0] if tracks and not moving and item.get("track") != tracks[0] else None,
            "goal": goal if goal != item.get("goal") else None,
            "unarchive": bool(tracks and item.get("archived")), "ask": ask}


def set_field(board, item_id, field, value):
    query("""mutation($p: ID!, $i: ID!, $f: ID!, $o: String!) { updateProjectV2ItemFieldValue(input: {
      projectId: $p, itemId: $i, fieldId: $f, value: {singleSelectOptionId: $o}}) { projectV2Item { id } } }""",
          p=board["id"], i=item_id, f=board[field]["id"], o=board[field]["options"][value])


def apply(issue, todo, board):
    item = issue["item"]
    if not item:
        item = query("""mutation($p: ID!, $c: ID!) { addProjectV2ItemById(input: {
          projectId: $p, contentId: $c}) { item { id } } }""", p=board["id"], c=issue["id"])["addProjectV2ItemById"]["item"]
    if todo["unarchive"]:
        query("""mutation($p: ID!, $i: ID!) { unarchiveProjectV2Item(input: {
          projectId: $p, itemId: $i}) { item { id } } }""", p=board["id"], i=item["id"])
    for field in ("track", "goal"):
        if todo[field]:
            set_field(board, item["id"], field, todo[field])


def comment(number, ask):
    """Keep at most one comment of our own, and only while the question is open."""
    path = f"repos/{OWNER}/{REPO}/issues"
    pages = json.loads(gh("api", "--paginate", "--slurp", f"{path}/{number}/comments?per_page=100"))
    mine = [c for page in pages for c in page if c["user"]["login"] == BOT and c["body"].startswith(MARK)]
    body = f"{MARK}\n{ask}"
    kept = next((old for old in mine if ask and old["body"] == body), None)
    for old in mine:
        if old is not kept:
            gh("api", "-X", "DELETE", f"{path}/comments/{old['id']}")
    if ask and not kept:
        gh("api", f"{path}/{number}/comments", "-f", f"body={body}")


def read(number=None):
    if number is not None:
        found = query(f"{{ {WHERE} {{ issue(number: {number}) {{ {ISSUE} }} }} }}")["repository"]["issue"]
        return [found]
    issues, after = [], ""
    while True:
        page = query(f"{{ {WHERE} {{ issues(states: OPEN, first: 25{after}) {{ pageInfo {{ hasNextPage endCursor }} "
                     f"nodes {{ {ISSUE} }} }} }} }}")["repository"]["issues"]
        issues += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return issues
        after = f', after: "{page["pageInfo"]["endCursor"]}"'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--number", type=int)
    which.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="print what would change; change nothing")
    args = parser.parse_args()

    one, action = args.number is not None, bool(os.environ.get("GITHUB_ACTIONS"))
    if action and not os.environ.get("BOARD_TOKEN"):
        print("::warning::The secret BOARD_TOKEN is not set, so the board was not changed. See README.md.")
        return
    board = load_board()
    for raw in read(args.number):
        issue = flatten(raw, board["id"])
        todo = decide(issue, list(board["goal"]["options"]))
        if "skip" in todo:
            if one:
                print(f"#{issue['number']}: nothing to do, {todo['skip']}")
                if action and not args.dry_run:
                    comment(issue["number"], None)
            continue
        changes = [f"{k} = {todo[k]}" for k in ("track", "goal") if todo[k]]
        changes += ["off the archive"] * todo["unarchive"] + ["ask for a goal label"] * bool(todo["ask"])
        if changes or one:
            print(f"#{issue['number']}: {', '.join(changes) or 'already right'}")
        if args.dry_run:
            continue
        if any(todo[k] for k in ("track", "goal", "unarchive")) or not issue["item"]:
            apply(issue, todo, board)
        if todo["ask"] and not action:
            print(f"  {todo['ask']}")
        elif action and (one or todo["ask"] or todo["goal"]):
            comment(issue["number"], todo["ask"])


if __name__ == "__main__":
    sys.exit(main())
