
"""DA-04: read-only GitHub provenance verification."""

import hashlib
import json
import re
import subprocess

from pathlib import Path

from . import queue, trust
from .contract_builder import canonical
from .registry import unique_object


QUERY = """
query($number: Int!) {
  repository(owner: "Ryxeuf", name: "archipel") {
    id
    nameWithOwner
    defaultBranchRef {
      name
      target {
        oid
      }
    }
    issue(number: $number) {
      id
      number
      state
      body
      createdAt
      lastEditedAt
      includesCreatedEdit
      authorAssociation
      author {
        login
        ... on User {
          id
        }
      }
      labels(first: 100) {
        totalCount
        nodes {
          name
        }
        pageInfo {
          hasNextPage
        }
      }
    }
  }
}
"""


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def load_identity(state):
    path = Path(state) / "trust" / "archipel-identity.json"
    raw = trust.read_private(path)

    data = json.loads(
        raw,
        object_pairs_hook=unique_object,
    )

    if (
        not isinstance(data, dict)
        or set(data) != {
            "version",
            "repository_id",
            "authors",
        }
        or type(data["version"]) is not int
        or data["version"] != 1
    ):
        raise ValueError("invalid GitHub identity policy")

    repository_id = data["repository_id"]

    if (
        not isinstance(repository_id, str)
        or not 1 <= len(repository_id) <= 200
    ):
        raise ValueError("invalid repository identity")

    authors = data["authors"]

    if (
        not isinstance(authors, dict)
        or not 1 <= len(authors) <= 100
    ):
        raise ValueError("invalid GitHub authors")

    for login, node_id in authors.items():
        if (
            not trust.LOGIN.fullmatch(login)
            or not isinstance(node_id, str)
            or not 1 <= len(node_id) <= 200
        ):
            raise ValueError("invalid author identity")

    if len({x.casefold() for x in authors}) != len(authors):
        raise ValueError("duplicate author identity")

    if len(set(authors.values())) != len(authors):
        raise ValueError("duplicate author node ID")

    return data, sha256(raw)


def fetch(number):
    """Fixed read-only query; no issue-controlled endpoint."""

    if type(number) is not int or number < 1:
        raise ValueError("invalid issue number")

    raw = subprocess.check_output(
        [
            "gh",
            "api",
            "--hostname", "github.com",
            "graphql",
            "-f", "query=" + QUERY,
            "-F", "number=" + str(number),
        ],
        timeout=30,
    )

    if len(raw) > 1024 * 1024:
        raise ValueError("GitHub response too large")

    response = json.loads(
        raw,
        object_pairs_hook=unique_object,
    )

    if response.get("errors"):
        raise ValueError("GitHub GraphQL errors")

    repository = response.get("data", {}).get("repository")

    if not isinstance(repository, dict):
        raise ValueError("GitHub repository unavailable")

    return repository


def verify(state, row, repository):
    """Verify a remote snapshot without authorizing execution."""

    policy = trust.load(state)

    if not policy or not policy.enabled:
        raise ValueError("permanent trust disabled")

    identity, identity_digest = load_identity(state)

    if row["status"] != "pending":
        raise ValueError("pending ticket required")

    if repository.get("id") != identity["repository_id"]:
        raise ValueError("repository identity mismatch")

    if repository.get("nameWithOwner") != policy.remote:
        raise ValueError("repository name mismatch")

    branch = repository.get("defaultBranchRef") or {}

    if branch.get("name") != policy.branch:
        raise ValueError("default branch mismatch")

    base = (branch.get("target") or {}).get("oid")

    if (
        not isinstance(base, str)
        or not re.fullmatch(r"[a-f0-9]{40}", base)
    ):
        raise ValueError("invalid remote base")

    issue = repository.get("issue")

    if not isinstance(issue, dict):
        raise ValueError("issue unavailable")

    if issue.get("number") != row["number"]:
        raise ValueError("issue number mismatch")

    if issue.get("state") != "OPEN":
        raise ValueError("issue is not open")

    issue_id = issue.get("id")

    if (
        not isinstance(issue_id, str)
        or not 1 <= len(issue_id) <= 200
    ):
        raise ValueError("invalid issue identity")

    if (
        "lastEditedAt" not in issue
        or issue["lastEditedAt"] is not None
        or issue.get("includesCreatedEdit") is not False
    ):
        raise ValueError("edited issue requires manual review")

    if issue.get("authorAssociation") != "OWNER":
        raise ValueError("issue author is not owner")

    author = issue.get("author") or {}
    login = author.get("login")

    if not isinstance(login, str):
        raise ValueError("missing issue author")

    authors = {
        name.casefold(): node_id
        for name, node_id in identity["authors"].items()
    }

    expected_id = authors.get(login.casefold())

    if not expected_id or author.get("id") != expected_id:
        raise ValueError("untrusted GitHub author identity")

    labels = issue.get("labels") or {}
    nodes = labels.get("nodes")

    if (
        not isinstance(nodes, list)
        or (labels.get("pageInfo") or {}).get(
            "hasNextPage"
        ) is not False
        or type(labels.get("totalCount")) is not int
        or labels["totalCount"] != len(nodes)
    ):
        raise ValueError("incomplete issue labels")

    if not any(
        item.get("name") == queue.LABEL
        for item in nodes
    ):
        raise ValueError("missing execution label")

    body = issue.get("body")

    if not isinstance(body, str):
        raise ValueError("invalid issue body")

    imported = queue.parse_issue({
        "number": issue["number"],
        "state": issue["state"],
        "labels": nodes,
        "body": body,
    })

    payload = json.loads(row["payload"])

    ticket_digest = sha256(
        canonical(payload).encode()
    )

    if ticket_digest != row["digest"]:
        raise ValueError("local ticket digest mismatch")

    remote_number, remote_digest, remote_payload, _, _ = imported

    if remote_number != row["number"]:
        raise ValueError("parsed issue number mismatch")

    if remote_payload != canonical(payload):
        raise ValueError("remote ticket payload mismatch")

    if remote_digest != ticket_digest:
        raise ValueError("remote ticket digest mismatch")

    if not trust.permits(
        policy, login, payload["ticket"]
    ):
        raise ValueError("ticket exceeds permanent trust")

    result = {
        "version": 1,
        "status": "verified",
        "execution_enabled": False,
        "repository_id": repository["id"],
        "issue_id": issue_id,
        "number": row["number"],
        "author": login,
        "author_id": expected_id,
        "base": base,
        "ticket_sha256": ticket_digest,
        "body_sha256": sha256(body.encode()),
        "trust_sha256": policy.digest,
        "identity_sha256": identity_digest,
    }

    result["provenance_sha256"] = sha256(
        canonical(result).encode()
    )

    return result


def inspect(state, row):
    return verify(
        state,
        row,
        fetch(row["number"]),
    )



def revalidate(state, row, previous):
    """Require the same trusted remote snapshot.

    No authorization or publication side effects.
    """

    current = inspect(state, row)

    if current != previous:
        raise ValueError("GitHub provenance changed")

    return current


def revalidate_stale(state,row,previous,observed_base):
    """Read-only comparison: only the verified remote base may differ."""
    current=inspect(state,row)
    if current["base"]!=observed_base or previous["base"]!=row["base"]:
        raise ValueError("stale provenance base mismatch")
    expected=dict(previous,base=observed_base)
    expected.pop("provenance_sha256")
    expected["provenance_sha256"]=sha256(canonical(expected).encode())
    if current!=expected:
        raise ValueError("GitHub provenance changed beyond base")
    return current
