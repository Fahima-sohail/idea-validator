import pytest
from pydantic import ValidationError
from libs.schemas.models import DimensionScore, EvidenceItem, IdeaCard, StudentProfile, TraceRecord, Verdict


def test_guide_json_examples_validate():
    idea = IdeaCard.model_validate({"id":"card_8f21","name":"ExampleApp","summary":"One line on what it does","problem":"...","customer":"...","niche_tags":["devtools"],"stage":"launched | seed | ... | unknown","funding_usd":1500000,"source":"hackernews","url":"https://...","published_at":"2026-03-02","fetched_at":"2026-11-10","text":"Cleaned text used for embeddings"})
    profile = StudentProfile.model_validate({"user_id":"u_12","skills":["python","react"],"hours_per_week":10,"weeks_available":12,"team_size":2,"compute":"laptop | free_gpu | paid","goal":"startup | portfolio | course_project","interests":["education"]})
    evidence = EvidenceItem.model_validate({"evidence_id":"card_8f21#c2","card_id":"card_8f21","quote":"Export is slow","source":"hackernews","url":"https://...","retrieved_at":"..."})
    score_data = {"dimension":"demand_pain","score":3.5,"confidence":0.7,"evidence_ids":["card_8f21#c2","card_77a1#c0"],"features":{"n_sources":4,"trend_growth":0.31},"reason":"Short explanation that cites the ids above","rubric_version":"demand_pain@v3","model":"scorer-lora@v2"}
    score = DimensionScore.model_validate(score_data)
    dimensions = ["demand_pain","competition","differentiation","feasibility","risk","learning"]
    verdict = Verdict.model_validate({"idea_id":"idea_5","version":2,"run_id":"run_90","verdict":"GO","stability":"STABLE","score":70.5,"confidence":0.74,"gates":{"evidence":"pass","feasibility":"pass","risk":"pass","duplicate":"pass"},"weights":{"demand_pain":15,"competition":15,"differentiation":15,"feasibility":25,"risk":10,"learning":20},"thresholds":{"T_go":70,"T_no":50,"floor":1.5},"scores":[dict(score_data,dimension=d) for d in dimensions],"weakest_dimension":"competition","what_would_make_go":[{"change":"Narrow to X segment","new_score":73.5,"new_verdict":"GO"}],"sensitivity":{"runs":14,"flipped":3},"versions":{"engine":"m11@v1","rubrics":"r5","profile_weights":"w2"}})
    trace = TraceRecord.model_validate({"run_id":"run_90","step_id":12,"parent_step":9,"agent":"competition_scorer","kind":"tool_call","tool":"search_kb","input":"...","output":"...","tokens_in":812,"tokens_out":140,"cost_usd":0.0004,"latency_ms":930,"retries":0,"model":"scorer-lora@v2","cache_hit":False,"error":None,"ts":"..."})
    assert (idea.id, profile.user_id, evidence.evidence_id, score.dimension, verdict.verdict, trace.run_id) == ("card_8f21","u_12","card_8f21#c2","demand_pain","GO","run_90")


@pytest.mark.parametrize(("field", "value"), [("score",-0.1),("score",5.1),("confidence",-0.1),("confidence",1.1)])
def test_dimension_score_ranges_rejected(field, value):
    data = {"dimension":"demand_pain","score":3,"confidence":0.5,"evidence_ids":[],"features":{},"reason":"","rubric_version":"v1","model":"m1"}
    data[field] = value
    with pytest.raises(ValidationError):
        DimensionScore.model_validate(data)
