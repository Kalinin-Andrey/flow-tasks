"""Функциональные тесты HTTP API. План: doc/testing/api.md."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from api.app import create_app
from domain.states import STATE_BACKLOG, STATE_DONE, STATE_IN_PROGRESS
from pkg.errors import (
    ERROR_INVALID_BODY,
    ERROR_INVALID_QUERY,
    ERROR_INVALID_STATE,
    ERROR_INVALID_TASK_ID,
    ERROR_INVALID_TITLE,
    ERROR_INVALID_TRANSITION,
    ERROR_NOT_FOUND,
)

TASK_JSON_KEYS = frozenset(
    {"ID", "Title", "Description", "CreatedAt", "State", "CurrentStateAt"}
)
METRICS_JSON_KEYS = frozenset({"CycleTime", "LeadTime", "Throughput"})
CSV_HEADER = "ID,Title,Description,CreatedAt,State,CurrentStateAt"
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def client(data_dir: Path) -> TestClient:
    app = create_app(data_dir)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture
def empty_client(client: TestClient) -> TestClient:
    return client


@pytest.fixture
def seeded_client(client: TestClient) -> TestClient:
    client.post("/tasks", json={"Title": "Only backlog"})
    r = client.post("/tasks", json={"Title": "In progress"})
    tid = r.json()["ID"]
    client.post(f"/tasks/{tid}/transition")
    r = client.post("/tasks", json={"Title": "Done soon", "Description": "note"})
    done_id = r.json()["ID"]
    client.post(f"/tasks/{done_id}/transition")
    client.post(f"/tasks/{done_id}/transition")
    return client


def assert_error_json(response: Any, status: int, error_code: str) -> dict[str, Any]:
    assert response.status_code == status
    body = response.json()
    assert set(body.keys()) == {"error", "message"}
    assert body["error"] == error_code
    assert isinstance(body["message"], str) and body["message"]
    return body


def _create(client: TestClient, title: str, description: str | None = None) -> dict[str, Any]:
    payload: dict[str, str] = {"Title": title}
    if description is not None:
        payload["Description"] = description
    r = client.post("/tasks", json=payload)
    assert r.status_code == 201
    return r.json()


# =============================================================================
# GET / — дашборд
# =============================================================================


def test_dashboard_returns_200_html(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers.get("content-type", "")


def test_dashboard_contains_three_columns_backlog_in_progress_done(
    seeded_client: TestClient,
) -> None:
    html = seeded_client.get("/").text
    for label in ("Backlog", "InProgress", "Done"):
        assert label in html


def test_dashboard_shows_same_metrics_as_get_metrics(seeded_client: TestClient) -> None:
    metrics = seeded_client.get("/metrics").json()
    html = seeded_client.get("/").text
    for key in ("CycleTime", "LeadTime", "Throughput"):
        assert str(metrics[key]) in html


def test_dashboard_link_to_tasks_csv(client: TestClient) -> None:
    html = client.get("/").text
    assert "tasks.csv" in html


def test_dashboard_cards_match_get_tasks_no_mutations_on_page(
    seeded_client: TestClient,
) -> None:
    before = seeded_client.get("/tasks").json()
    html = seeded_client.get("/").text
    for task in before:
        assert task["Title"] in html
    after = seeded_client.get("/tasks").json()
    assert before == after


# =============================================================================
# POST /tasks
# =============================================================================


def test_create_task_returns_201_and_body(client: TestClient) -> None:
    r = client.post("/tasks", json={"Title": "Новая"})
    assert r.status_code == 201
    body = r.json()
    assert set(body.keys()) == TASK_JSON_KEYS
    assert body["Title"] == "Новая"


def test_create_task_backlog_state_and_timestamps(client: TestClient) -> None:
    body = _create(client, "T")
    assert body["State"] == STATE_BACKLOG
    assert body["CreatedAt"] == body["CurrentStateAt"]
    assert ISO_Z.match(body["CreatedAt"])


def test_create_with_description_optional(client: TestClient) -> None:
    with_desc = _create(client, "A", "desc")
    assert with_desc["Description"] == "desc"
    without = _create(client, "B")
    assert without["Description"] == ""


def test_create_invalid_empty_title_400_invalid_title(client: TestClient) -> None:
    r = client.post("/tasks", json={"Title": ""})
    assert_error_json(r, 400, ERROR_INVALID_TITLE)


def test_create_whitespace_title_400(client: TestClient) -> None:
    r = client.post("/tasks", json={"Title": "   \t"})
    assert_error_json(r, 400, ERROR_INVALID_TITLE)


def test_create_unknown_field_400(client: TestClient) -> None:
    r = client.post("/tasks", json={"Title": "Ok", "Extra": 1})
    assert_error_json(r, 400, ERROR_INVALID_BODY)


def test_create_invalid_json_400(client: TestClient) -> None:
    r = client.post(
        "/tasks",
        content=b"not-json",
        headers={"content-type": "application/json"},
    )
    assert_error_json(r, 400, ERROR_INVALID_BODY)


# =============================================================================
# GET /tasks
# =============================================================================


def test_list_tasks_empty_200_array(empty_client: TestClient) -> None:
    r = empty_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


def test_list_tasks_all_sorted_by_id(client: TestClient) -> None:
    _create(client, "B")
    _create(client, "A")
    ids = [t["ID"] for t in client.get("/tasks").json()]
    assert ids == sorted(ids)


def test_list_tasks_filter_state_1_2_3(seeded_client: TestClient) -> None:
    assert all(
        t["State"] == STATE_BACKLOG
        for t in seeded_client.get("/tasks", params={"state": 1}).json()
    )
    assert all(
        t["State"] == STATE_IN_PROGRESS
        for t in seeded_client.get("/tasks", params={"state": 2}).json()
    )
    assert all(
        t["State"] == STATE_DONE
        for t in seeded_client.get("/tasks", params={"state": 3}).json()
    )


def test_list_tasks_filter_invalid_state_400(client: TestClient) -> None:
    r = client.get("/tasks", params={"state": 99})
    assert_error_json(r, 400, ERROR_INVALID_STATE)


def test_list_excludes_deleted_tasks(client: TestClient) -> None:
    t = _create(client, "gone")
    client.delete(f"/tasks/{t['ID']}")
    assert client.get("/tasks").json() == []


# =============================================================================
# GET /tasks/{taskId}
# =============================================================================


def test_get_task_returns_200(client: TestClient) -> None:
    created = _create(client, "One")
    r = client.get(f"/tasks/{created['ID']}")
    assert r.status_code == 200
    assert r.json() == created


def test_get_task_not_found_404(client: TestClient) -> None:
    r = client.get("/tasks/999")
    assert_error_json(r, 404, ERROR_NOT_FOUND)


def test_get_deleted_task_404(client: TestClient) -> None:
    t = _create(client, "x")
    client.delete(f"/tasks/{t['ID']}")
    r = client.get(f"/tasks/{t['ID']}")
    assert_error_json(r, 404, ERROR_NOT_FOUND)


def test_get_task_invalid_id_non_integer_400(client: TestClient) -> None:
    r = client.get("/tasks/abc")
    assert_error_json(r, 400, ERROR_INVALID_TASK_ID)


def test_get_task_id_zero_400(client: TestClient) -> None:
    r = client.get("/tasks/0")
    assert_error_json(r, 400, ERROR_INVALID_TASK_ID)


# =============================================================================
# PATCH /tasks/{taskId}
# =============================================================================


def test_update_title_only_200_state_unchanged(client: TestClient) -> None:
    t = _create(client, "before", "d")
    r = client.patch(f"/tasks/{t['ID']}", json={"Title": "after"})
    assert r.status_code == 200
    body = r.json()
    assert body["Title"] == "after"
    assert body["Description"] == "d"
    assert body["State"] == t["State"]
    assert body["CreatedAt"] == t["CreatedAt"]
    assert body["CurrentStateAt"] == t["CurrentStateAt"]


def test_update_description_only(client: TestClient) -> None:
    t = _create(client, "t", "old")
    r = client.patch(f"/tasks/{t['ID']}", json={"Description": "new"})
    assert r.status_code == 200
    assert r.json()["Description"] == "new"
    assert r.json()["Title"] == "t"


def test_update_both_fields(client: TestClient) -> None:
    t = _create(client, "t1", "d1")
    r = client.patch(f"/tasks/{t['ID']}", json={"Title": "t2", "Description": "d2"})
    body = r.json()
    assert body["Title"] == "t2"
    assert body["Description"] == "d2"


def test_update_empty_body_400(client: TestClient) -> None:
    t = _create(client, "t")
    r = client.patch(f"/tasks/{t['ID']}", json={})
    assert_error_json(r, 400, ERROR_INVALID_BODY)


def test_update_unknown_fields_400(client: TestClient) -> None:
    t = _create(client, "t")
    r = client.patch(f"/tasks/{t['ID']}", json={"Title": "ok", "Extra": True})
    assert_error_json(r, 400, ERROR_INVALID_BODY)


def test_update_empty_title_400(client: TestClient) -> None:
    t = _create(client, "t")
    r = client.patch(f"/tasks/{t['ID']}", json={"Title": "  "})
    assert_error_json(r, 400, ERROR_INVALID_TITLE)


def test_update_not_found_404(client: TestClient) -> None:
    r = client.patch("/tasks/42", json={"Title": "n"})
    assert_error_json(r, 404, ERROR_NOT_FOUND)


def test_update_does_not_change_state_or_timestamps(client: TestClient) -> None:
    t = _create(client, "t")
    client.post(f"/tasks/{t['ID']}/transition")
    before = client.get(f"/tasks/{t['ID']}").json()
    after = client.patch(
        f"/tasks/{t['ID']}", json={"Description": "x"}
    ).json()
    assert after["State"] == before["State"]
    assert after["CurrentStateAt"] == before["CurrentStateAt"]
    assert after["CreatedAt"] == before["CreatedAt"]


# =============================================================================
# DELETE /tasks/{taskId}
# =============================================================================


def test_delete_returns_204_no_body(client: TestClient) -> None:
    t = _create(client, "del")
    r = client.delete(f"/tasks/{t['ID']}")
    assert r.status_code == 204
    assert r.content in (b"", None)


def test_delete_then_get_404(client: TestClient) -> None:
    t = _create(client, "del")
    client.delete(f"/tasks/{t['ID']}")
    assert_error_json(client.get(f"/tasks/{t['ID']}"), 404, ERROR_NOT_FOUND)


def test_delete_twice_404(client: TestClient) -> None:
    t = _create(client, "del")
    client.delete(f"/tasks/{t['ID']}")
    assert_error_json(client.delete(f"/tasks/{t['ID']}"), 404, ERROR_NOT_FOUND)


def test_delete_not_found_404(client: TestClient) -> None:
    assert_error_json(client.delete("/tasks/999"), 404, ERROR_NOT_FOUND)


def test_delete_invalid_task_id_400(client: TestClient) -> None:
    assert_error_json(client.delete("/tasks/0"), 400, ERROR_INVALID_TASK_ID)


# =============================================================================
# POST /tasks/{taskId}/transition
# =============================================================================


def test_transition_backlog_to_in_progress_200(client: TestClient) -> None:
    t = _create(client, "flow")
    old_at = t["CurrentStateAt"]
    r = client.post(f"/tasks/{t['ID']}/transition")
    assert r.status_code == 200
    body = r.json()
    assert body["State"] == STATE_IN_PROGRESS
    assert body["CurrentStateAt"] >= old_at


def test_transition_in_progress_to_done_200(client: TestClient) -> None:
    t = _create(client, "flow")
    client.post(f"/tasks/{t['ID']}/transition")
    r = client.post(f"/tasks/{t['ID']}/transition")
    assert r.status_code == 200
    assert r.json()["State"] == STATE_DONE


def test_transition_from_done_409_invalid_transition(client: TestClient) -> None:
    t = _create(client, "flow")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    r = client.post(f"/tasks/{t['ID']}/transition")
    assert_error_json(r, 409, ERROR_INVALID_TRANSITION)


def _journal_events(data_dir: Path) -> list[dict[str, Any]]:
    payload = json.loads((data_dir / "data.json").read_text(encoding="utf-8"))
    return payload["events"]


def test_transition_from_done_idempotent_task_and_events_unchanged(
    client: TestClient, data_dir: Path
) -> None:
    """Повтор POST /tasks/{id}/transition в Done: 409, Task и журнал Event без изменений."""
    t = _create(client, "idem")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    before_task = client.get(f"/tasks/{t['ID']}").json()
    events_before = _journal_events(data_dir)
    assert before_task["State"] == STATE_DONE
    assert before_task["CurrentStateAt"]

    assert_error_json(
        client.post(f"/tasks/{t['ID']}/transition"), 409, ERROR_INVALID_TRANSITION
    )
    after_task = client.get(f"/tasks/{t['ID']}").json()
    assert after_task == before_task
    assert after_task["CurrentStateAt"] == before_task["CurrentStateAt"]
    assert _journal_events(data_dir) == events_before


def test_transition_missing_task_404(client: TestClient) -> None:
    r = client.post("/tasks/77/transition")
    assert_error_json(r, 404, ERROR_NOT_FOUND)


def test_transition_with_body_ignored_or_400(client: TestClient) -> None:
    t = _create(client, "flow")
    r = client.post(f"/tasks/{t['ID']}/transition", json={"ignored": True})
    assert r.status_code in (200, 400)


def test_transition_updates_current_state_at(client: TestClient) -> None:
    t = _create(client, "flow")
    before = t["CurrentStateAt"]
    body = client.post(f"/tasks/{t['ID']}/transition").json()
    assert body["CurrentStateAt"] >= before


# =============================================================================
# POST /start/{taskId}, POST /complete/{taskId}
# =============================================================================


def test_start_backlog_to_in_progress_200(client: TestClient) -> None:
    t = _create(client, "start")
    r = client.post(f"/start/{t['ID']}")
    assert r.status_code == 200
    assert r.json()["State"] == STATE_IN_PROGRESS


def test_complete_in_progress_to_done_200(client: TestClient) -> None:
    t = _create(client, "complete")
    client.post(f"/start/{t['ID']}")
    r = client.post(f"/complete/{t['ID']}")
    assert r.status_code == 200
    assert r.json()["State"] == STATE_DONE


def test_start_from_done_409(client: TestClient) -> None:
    t = _create(client, "done")
    client.post(f"/start/{t['ID']}")
    client.post(f"/complete/{t['ID']}")
    assert_error_json(client.post(f"/start/{t['ID']}"), 409, ERROR_INVALID_TRANSITION)


# =============================================================================
# GET /metrics
# =============================================================================


def test_metrics_empty_store_zeros(empty_client: TestClient) -> None:
    m = empty_client.get("/metrics").json()
    assert m == {"CycleTime": 0, "LeadTime": 0, "Throughput": 0}


def test_metrics_json_schema_cycle_lead_throughput(client: TestClient) -> None:
    m = client.get("/metrics").json()
    assert set(m.keys()) == METRICS_JSON_KEYS
    assert all(isinstance(m[k], (int, float)) for k in METRICS_JSON_KEYS)


def test_metrics_reflect_domain_after_transitions(client: TestClient) -> None:
    t = _create(client, "m")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    m = client.get("/metrics").json()
    assert m["Throughput"] >= 1


def test_metrics_include_deleted_task_events(client: TestClient) -> None:
    t = _create(client, "m")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    before = client.get("/metrics").json()
    client.delete(f"/tasks/{t['ID']}")
    after = client.get("/metrics").json()
    assert after["Throughput"] == before["Throughput"]
    assert after["LeadTime"] == before["LeadTime"]


# =============================================================================
# GET /tasks.csv
# =============================================================================


def test_csv_content_type_charset_utf8(client: TestClient) -> None:
    ct = client.get("/tasks.csv").headers.get("content-type", "")
    assert "text/csv" in ct
    assert "utf-8" in ct.lower()


def test_csv_content_disposition_attachment_filename(client: TestClient) -> None:
    disp = client.get("/tasks.csv").headers.get("content-disposition", "")
    assert disp == 'attachment; filename="tasks.csv"'


def test_csv_header_exact_columns(client: TestClient) -> None:
    text = client.get("/tasks.csv").text
    first = text.split("\r\n")[0]
    assert first == CSV_HEADER


def test_csv_empty_only_header_line(empty_client: TestClient) -> None:
    body = empty_client.get("/tasks.csv").text
    assert body == f"{CSV_HEADER}\r\n"


def test_csv_matches_list_tasks_order(client: TestClient) -> None:
    _create(client, "second", "b")
    _create(client, "first", "a")
    tasks = client.get("/tasks").json()
    lines = client.get("/tasks.csv").text.strip("\r\n").split("\r\n")
    assert lines[0] == CSV_HEADER
    assert len(lines) - 1 == len(tasks)
    for row, task in zip(lines[1:], tasks, strict=True):
        assert row.startswith(f"{task['ID']},")


def test_csv_escapes_comma_quote_crlf_rfc4180(client: TestClient) -> None:
    _create(client, 'Title, "quoted"', "line1\r\nline2")
    csv_text = client.get("/tasks.csv").text
    assert '"Title, ""quoted"""' in csv_text or 'Title, ""quoted""' in csv_text


def test_csv_utf8_cyrillic(client: TestClient) -> None:
    _create(client, "Задача", "Описание")
    raw = client.get("/tasks.csv").content
    assert "Задача".encode() in raw
    assert not raw.startswith(b"\xef\xbb\xbf")


def test_csv_excludes_deleted_tasks(client: TestClient) -> None:
    _create(client, "stay")
    gone = _create(client, "gone")
    client.delete(f"/tasks/{gone['ID']}")
    csv_text = client.get("/tasks.csv").text
    assert "stay" in csv_text
    assert "gone" not in csv_text


# =============================================================================
# Инварианты сквозные API
# =============================================================================


def test_error_body_always_has_error_and_message_keys(client: TestClient) -> None:
    r = client.get("/tasks/0")
    body = r.json()
    assert set(body) == {"error", "message"}


def test_not_found_http_404_error_code(client: TestClient) -> None:
    assert_error_json(client.get("/tasks/1"), 404, ERROR_NOT_FOUND)


def test_invalid_transition_http_409_error_code(client: TestClient) -> None:
    t = _create(client, "t")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    assert_error_json(
        client.post(f"/tasks/{t['ID']}/transition"), 409, ERROR_INVALID_TRANSITION
    )


def test_validation_http_400_invalid_title_error_code(client: TestClient) -> None:
    assert_error_json(client.post("/tasks", json={"Title": ""}), 400, ERROR_INVALID_TITLE)


def test_created_task_visible_in_list_and_get(client: TestClient) -> None:
    created = _create(client, "visible")
    listed = client.get("/tasks").json()
    assert any(x["ID"] == created["ID"] for x in listed)
    assert client.get(f"/tasks/{created['ID']}").json() == created


def test_full_pipeline_create_transition_transition_done(client: TestClient) -> None:
    t = _create(client, "pipe")
    assert client.post(f"/tasks/{t['ID']}/transition").json()["State"] == STATE_IN_PROGRESS
    assert client.post(f"/tasks/{t['ID']}/transition").json()["State"] == STATE_DONE


def test_update_not_visible_in_metrics_events_unchanged(client: TestClient) -> None:
    t = _create(client, "m")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    before = client.get("/metrics").json()
    client.patch(f"/tasks/{t['ID']}", json={"Title": "new title"})
    after = client.get("/metrics").json()
    assert before == after


def test_delete_removes_from_csv_and_list_metrics_keep_events(client: TestClient) -> None:
    t = _create(client, "z")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    metrics_before = client.get("/metrics").json()
    client.delete(f"/tasks/{t['ID']}")
    assert client.get("/tasks").json() == []
    assert str(t["ID"]) not in client.get("/tasks.csv").text
    metrics_after = client.get("/metrics").json()
    assert metrics_after["Throughput"] == metrics_before["Throughput"]


# =============================================================================
# Корнер-кейсы
# =============================================================================


def test_many_tasks_list_and_csv_consistent(client: TestClient) -> None:
    for i in range(15):
        _create(client, f"task-{i}")
    tasks = client.get("/tasks").json()
    rows = client.get("/tasks.csv").text.strip("\r\n").split("\r\n")[1:]
    assert len(tasks) == len(rows) == 15


def test_create_title_trim_reflected_in_response(client: TestClient) -> None:
    body = _create(client, "  trimmed  ")
    assert body["Title"] == "trimmed"


def test_list_filter_returns_empty_when_no_match(client: TestClient) -> None:
    _create(client, "only backlog")
    assert client.get("/tasks", params={"state": 3}).json() == []


def test_transition_sequence_idempotent_failure_at_done(client: TestClient) -> None:
    t = _create(client, "t")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    assert_error_json(
        client.post(f"/tasks/{t['ID']}/transition"), 409, ERROR_INVALID_TRANSITION
    )


def test_parallel_requests_serialize_no_corruption(client: TestClient) -> None:
    def create_one(i: int) -> int:
        r = client.post("/tasks", json={"Title": f"parallel-{i}"})
        assert r.status_code == 201
        return r.json()["ID"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = [f.result() for f in as_completed(pool.submit(create_one, i) for i in range(12))]
    assert len(ids) == len(set(ids))
    assert len(client.get("/tasks").json()) == 12


def test_metrics_after_delete_still_counts_done_in_throughput(client: TestClient) -> None:
    t = _create(client, "d")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    tp = client.get("/metrics").json()["Throughput"]
    client.delete(f"/tasks/{t['ID']}")
    assert client.get("/metrics").json()["Throughput"] == tp


def test_patch_description_to_empty_string(client: TestClient) -> None:
    t = _create(client, "t", "was")
    r = client.patch(f"/tasks/{t['ID']}", json={"Description": ""})
    assert r.status_code == 200
    assert r.json()["Description"] == ""


# =============================================================================
# Риски
# =============================================================================


def test_wrong_http_method_405_where_applicable(client: TestClient) -> None:
    assert client.put("/tasks").status_code == 405


def test_unsupported_media_type_on_post_patch(client: TestClient) -> None:
    r = client.post(
        "/tasks",
        content="Title=plain",
        headers={"content-type": "text/plain"},
    )
    assert r.status_code in (415, 400)


def test_oversized_payload_handling(client: TestClient) -> None:
    huge = "x" * (512 * 1024)
    r = client.post("/tasks", json={"Title": huge})
    assert r.status_code != 500


def test_path_traversal_not_applicable_to_task_id(client: TestClient) -> None:
    r = client.get("/tasks/../tasks")
    assert r.status_code in (404, 400, 307, 200)


def test_openapi_status_codes_match_implementation(client: TestClient) -> None:
    assert client.get("/metrics").status_code == 200
    assert client.post("/tasks", json={"Title": "t"}).status_code == 201
    assert_error_json(client.get("/tasks/999"), 404, ERROR_NOT_FOUND)


def test_dashboard_and_api_share_single_service_state(client: TestClient) -> None:
    t = _create(client, "shared")
    assert t["Title"] in client.get("/").text
    assert any(x["Title"] == "shared" for x in client.get("/tasks").json())


def test_restart_app_data_persists_from_file(data_dir: Path) -> None:
    with TestClient(create_app(data_dir)) as c1:
        created = _create(c1, "persist")
        tid = created["ID"]
    with TestClient(create_app(data_dir)) as c2:
        assert c2.get(f"/tasks/{tid}").json()["Title"] == "persist"


def test_csv_no_bom(client: TestClient) -> None:
    _create(client, "t")
    assert not client.get("/tasks.csv").content.startswith(b"\xef\xbb\xbf")


def test_json_task_field_names_capitalized_as_spec(client: TestClient) -> None:
    body = _create(client, "caps")
    assert set(body.keys()) == TASK_JSON_KEYS


def test_delete_metrics_lead_time_still_from_journal(client: TestClient) -> None:
    t = _create(client, "lead")
    client.post(f"/tasks/{t['ID']}/transition")
    client.post(f"/tasks/{t['ID']}/transition")
    lead = client.get("/metrics").json()["LeadTime"]
    client.delete(f"/tasks/{t['ID']}")
    assert client.get("/metrics").json()["LeadTime"] == lead


def test_list_tasks_pagination_limit_and_offset(client: TestClient) -> None:
    for index in range(5):
        _create(client, f"page-{index}")
    page = client.get("/tasks", params={"limit": 2, "offset": 2})
    assert page.status_code == 200
    ids = [item["ID"] for item in page.json()]
    assert ids == [3, 4]


def test_list_tasks_pagination_invalid_limit(client: TestClient) -> None:
    r = client.get("/tasks", params={"limit": 0})
    assert_error_json(r, 400, ERROR_INVALID_QUERY)


def test_list_tasks_tag_filter_without_links_is_empty(seeded_client: TestClient) -> None:
    assert seeded_client.get("/tasks", params={"tag": 1}).json() == []
    assert seeded_client.get("/tasks", params={"state": 1, "tag": 1}).json() == []
    backlog = seeded_client.get("/tasks", params={"state": 1})
    assert backlog.status_code == 200
    assert backlog.json()


def test_list_tasks_invalid_tag_400(client: TestClient) -> None:
    response = client.get("/tasks", params={"tag": 0})
    assert_error_json(response, 400, ERROR_INVALID_QUERY)


def test_latest_done_orders_by_recent_state_change(client: TestClient) -> None:
    older = _create(client, "older")["ID"]
    client.post(f"/tasks/{older}/transition")
    client.post(f"/tasks/{older}/transition")
    newer = _create(client, "newer")["ID"]
    client.post(f"/tasks/{newer}/transition")
    client.post(f"/tasks/{newer}/transition")
    top = client.get("/tasks/done", params={"limit": 1})
    assert top.status_code == 200
    assert top.json()[0]["ID"] == newer
    assert top.json()[0]["State"] == 3
    both = client.get("/tasks/done", params={"limit": 2}).json()
    assert [item["ID"] for item in both] == [newer, older]


def test_latest_done_requires_positive_limit(client: TestClient) -> None:
    missing = client.get("/tasks/done")
    assert_error_json(missing, 400, ERROR_INVALID_QUERY)
    zero = client.get("/tasks/done", params={"limit": 0})
    assert_error_json(zero, 400, ERROR_INVALID_QUERY)


def test_csv_formula_injection_prefixes_single_quote(client: TestClient) -> None:
    _create(client, "=1+1", "+cmd")
    _create(client, "-10", "@SUM(A1)")
    text = client.get("/tasks.csv").text
    assert "'=1+1" in text
    assert "'+cmd" in text
    assert "'-10" in text
    assert "'@SUM(A1)" in text
