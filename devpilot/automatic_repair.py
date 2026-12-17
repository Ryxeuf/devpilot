"""Host-owned, explicit repair authorization for automatic contracts."""
import json
from pathlib import Path
from dataclasses import asdict
from . import trust
from .budget import Budget
from .registry import unique_object
from .ticket import IDENT

def configure(state, ticket, registry, permanent):
    try:
        raw = trust.read_private(Path(state) / "trust" / "archipel-repair.json")
    except FileNotFoundError:
        return
    data = json.loads(raw, object_pairs_hook=unique_object)
    if (not isinstance(data, dict) or set(data) not in ({"version", "enabled", "assertion_checks", "inference"}, {"version", "enabled", "assertion_checks", "inference", "reserve_percent"})
            or type(data["version"]) is not int or data["version"] != 1
            or type(data["enabled"]) is not bool):
        raise ValueError("invalid automatic repair opt-in")
    names = data["assertion_checks"]
    if (not isinstance(names, list) or not names or len(names) > 100
            or any(not isinstance(n, str) or not IDENT.fullmatch(n) for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("invalid automatic repair checks")
    budget = Budget.from_policy(data["inference"])
    limit = min(ticket["max_attempts"], permanent.max_attempts)
    selected = sorted(set(names) & set(ticket["targeted_checks"]) - set(ticket["global_checks"]))
    if not data["enabled"] or limit < 2 or not selected:
        return
    from .contract_qualification import load_rules
    rules, _ = load_rules(state)
    for name in selected:
        if (registry["checks"][name]["runtime"] != "python3"
                or rules.get(name, {}).get("expected") != "assertion"):
            raise ValueError("repair requires qualified Python assertion")
    registry["repair"] = {"max_attempts": limit, "assertion_checks": selected,
                          "expected_assertions": {n: rules[n]["assertion"] for n in selected}}
    if "reserve_percent" in data:
        percent=data["reserve_percent"]
        if type(percent) is not int or not 1<=percent<=75 or budget.calls*(100-percent)//100<1 or budget.calls*percent//100<limit-1:
            raise ValueError("invalid repair reserve")
        registry["repair"]["reserve_percent"]=percent
    registry["inference"] = asdict(budget)
