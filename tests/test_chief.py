from server import store


def test_an_answer_never_fills_chief_complaint():
    s = store.get_store()
    s.reset()
    s.add_evidence({"kind": "observation", "label": "Source observation", "observation": "The monitor shows HR 88.",
                    "value": "The monitor shows HR 88.", "fields": {}, "source": {"type": "frame"}})
    state = s.get()
    for item in state["evidence"]:
        item["status"] = "approved"
    sheet = s.build_handover_sheet(state)
    lines = {l["id"]: l for sec in sheet["sections"] for l in sec["lines"]}
    assert lines["chief"]["unknown"]
