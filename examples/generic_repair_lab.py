"""Deterministic real Git + Bubblewrap repair acceptance; no Ollama or remote writes."""
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from devpilot.budget import Budget
from devpilot.worker import git, run_once

def main():
    with tempfile.TemporaryDirectory(prefix="devpilot-repair-") as directory:
        root=Path(directory)
        repo=root/"repo"
        repo.mkdir()
        state=root/"state"
        git(repo,"init","-q")
        git(repo,"config","user.name","DevPilot lab")
        git(repo,"config","user.email","lab@example.invalid")
        (repo/"app.py").write_text("value = 0\n")
        (repo/"test_app.py").write_text("import app\nassert app.value == 2\n")
        git(repo,"add",".")
        git(repo,"commit","-qm","fixture")
        base=git(repo,"rev-parse","HEAD")
        ticket={"schema_version":1,"id":"GENERIC-REPAIR-LAB","profile":"local-registry",
                "objective":"set value to two","context_paths":["app.py","test_app.py"],
                "allowed_paths":["app.py"],"acceptance_criteria":["value equals two"],
                "targeted_checks":["verify"],"global_checks":["regression"],"max_attempts":2}
        (repo/"test_regression.py").write_text("import app\nassert isinstance(app.value,int)\n")
        git(repo,"add",".")
        git(repo,"commit","-qm","independent regression")
        base=git(repo,"rev-parse","HEAD")
        policy=root/"policy.json"
        policy.write_text(json.dumps({"version":1,"repo":str(repo),"base":base,
            "files":["app.py","test_app.py","test_regression.py"],"editable":["app.py"],
            "checks":{"verify":{"runtime":"python3","script":"test_app.py","timeout":15},
                      "regression":{"runtime":"python3","script":"test_regression.py","timeout":15}},
            "required":["verify","regression"],"repair":{"max_attempts":2,"assertion_checks":["verify"]}}))
        calls=[]
        def agent(workspace,evidence,ticket,feedback,budget,*,session):
            assert (workspace/"app.py").read_text()=="value = 0\n"
            assert session.reserve(1024) is not None
            calls.append(session)
            if len(calls)==2:
                assert "verify" in feedback[0]
                assert session is calls[0]
            (workspace/"app.py").write_text("value = "+str(len(calls))+"\n")
            (evidence/"metrics.jsonl").write_text(json.dumps({"call":session.calls,"reserved":1024})+"\n")
        with patch("devpilot.candidate.run_agent",side_effect=agent):
            result=run_once(ticket,repo,base,state,"opencode",allow_experimental=True,
                            validate_checks=True,budget=Budget(4,4096,60),policy_path=policy)
        run=state/"runs"/result["run_id"]
        final=json.loads((run/"validation.json").read_text())
        first=json.loads((run/"attempt-01/validation.json").read_text())
        assert result["status"]=="validated" and result["attempts"]==2
        assert first["status"]=="rejected" and first["automatic_repair_eligible"]
        assert final["shared_budget"]["calls"]==2 and final["shared_budget"]["reserved"]==2048
        assert final["candidate_sha256"]==hashlib.sha256((run/"candidate.diff").read_bytes()).hexdigest()
        assert git(repo,"status","--short")=="" and git(repo,"rev-parse","HEAD")==base
        print(json.dumps({"first":first,"final":final,"source_clean":True},indent=2))
        git(repo,"worktree","remove","--force",result["worktree"])
        print("GENERIC REPAIR END-TO-END SUCCESS")

if __name__=="__main__":
    main()
