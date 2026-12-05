from server.errors import CaseError
from server.store import get_store, reset_singleton


CREW = {"id": "ravi", "name": "Alex Rivera", "role": "crew"}
NURSE = {"id": "priya", "name": "Sam Okonkwo", "role": "hospital", "facility_id": "vbgh"}


def setup_function():
    reset_singleton()
    get_store().reset()


def test_prepare_and_approve_publishes_exact_version():
    store = get_store()
    store.choose_destination("vbgh", CREW)
    prepared = store.prepare(12, actor=CREW)
    assert prepared["status"] == "prepared"
    assert store.hospital_view("vbgh")["published"] is None
    published = store.approve(prepared["version"], actor=CREW, phrase="approved")
    assert published["status"] == "committed"
    assert published["eta_minutes"] == 12
    assert store.get()["published_version"] == prepared["version"]


def test_stale_approval_of_superseded_draft_fails():
    store = get_store()
    store.choose_destination("vbgh", CREW)
    store.prepare(12, actor=CREW)
    store.prepare(5, actor=CREW)
    try:
        store.approve(1, actor=CREW)
        raise AssertionError("older draft was published")
    except CaseError as exc:
        assert exc.error == "stale_approval"
    assert store.get()["published_version"] is None
    store.approve(2, actor=CREW)
    assert store.get()["published_version"] == 2


def test_late_ack_of_v12_leaves_v5_pending():
    store = get_store()
    store.choose_destination("vbgh", CREW)
    store.approve(store.prepare(12, actor=CREW)["version"], actor=CREW)
    store.approve(store.prepare(5, actor=CREW)["version"], actor=CREW)
    late = store.acknowledge(1, actor=NURSE)
    assert late["accepted"] is False
    assert "v2" in (late.get("reason") or "") and "pending" in (late.get("reason") or "")
    ok = store.acknowledge(2, actor=NURSE)
    assert ok["accepted"] is True


def test_idempotent_prepare_and_approve():
    store = get_store()
    store.choose_destination("vbgh", CREW)
    first = store.prepare(12, actor=CREW, idempotency_key="draft-1")
    again = store.prepare(5, actor=CREW, idempotency_key="draft-1")
    assert again["version"] == first["version"]
    assert again["eta_minutes"] == 12
    published = store.approve(first["version"], actor=CREW, idempotency_key="pub-1")
    retry = store.approve(first["version"], actor=CREW, idempotency_key="pub-1")
    assert retry["version"] == published["version"]


def test_unknown_evidence_stores_no_value():
    store = get_store()
    item = store.add_evidence({"kind": "unknown", "label": "Monitor", "unknown": True, "value": "guess"})
    assert item["unknown"] is True
    assert item["value"] is None


def test_bay_ready_is_separate_from_ack():
    store = get_store()
    store.choose_destination("vbgh", CREW)
    store.approve(store.prepare(12, actor=CREW)["version"], actor=CREW)
    store.acknowledge(1, actor=NURSE)
    bay = store.mark_bay("ready", actor=NURSE)
    assert bay["status"] == "ready"
    assert store.get()["metrics"]["bay_ready_at"]


def test_unit_activation_retains_preroll():
    store = get_store()
    unit = store.activate_unit(reason="loud speech + motion", confidence=0.86, pre_roll_retained=True)
    assert unit["state"] == "activated"
    assert unit["pre_roll_retained"] is True
    assert unit["recording"] is True
