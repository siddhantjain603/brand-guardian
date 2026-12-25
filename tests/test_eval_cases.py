import json

from evals.run_audit_eval import CASES, judge


def test_cases_are_well_formed():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    assert len(cases) >= 5
    for c in cases:
        assert c["expect"] in ("PASS", "FAIL")
        assert c["transcript"] and (c["expect"] == "PASS" or c["keywords"])


def test_judge():
    case = {"id": "x", "expect": "FAIL", "keywords": ["claim"]}
    ok = {"final_status": "FAIL", "compliance_results": [{"category": "Claims", "description": "d"}]}
    assert judge(case, ok)["passed"]
    assert not judge(case, {"final_status": "PASS", "compliance_results": []})["passed"]
    assert not judge(case, {"final_status": "ERROR", "compliance_results": []})["passed"]
    wrong = {"final_status": "FAIL", "compliance_results": [{"category": "Other", "description": "d"}]}
    assert not judge(case, wrong)["passed"]
    assert judge({"id": "y", "expect": "PASS", "keywords": []}, {"final_status": "PASS", "compliance_results": []})["passed"]
