import re
from dataclasses import replace
from unittest.mock import Mock

import pytest
from pymilvus.exceptions import MilvusException

from travel_agent import retrieval
from travel_agent.catalog import CITIES


def test_milvus_sync_keeps_previous_corpus_and_only_searches_current_city(monkeypatch):
    client = Mock()
    client.has_collection.return_value = True
    client.list_indexes.return_value = ["vector"]
    rows = {}

    def get(*, ids, **kwargs):
        return [{"entry_id": pk} for pk in ids if pk in rows]

    def upsert(*, data, **kwargs):
        rows.update({entry["entry_id"]: entry for entry in data})

    def search(*, filter, limit, **kwargs):
        city, version = re.fullmatch(r'city == "([^"]+)" and corpus_version == "([^"]+)"', filter).groups()
        candidates = [
            {"distance": 1.0, "entity": entry}
            for entry in reversed(list(rows.values()))
            if (entry["city"], entry["corpus_version"]) == (city, version)
        ]
        return [candidates[:limit]]

    client.get.side_effect = get
    client.upsert.side_effect = upsert
    client.search.side_effect = search
    monkeypatch.setattr(retrieval, "MilvusClient", lambda **kwargs: client)

    destination = "杭州"
    city = CITIES[destination]
    terms = "室内历史"
    expected = [place.id for place in city.places]

    first = retrieval.Retrieval("http://milvus.example:19530")
    assert first.search(destination, terms) == (expected, False)
    original_rows = rows.copy()
    first.close()

    reopened = retrieval.Retrieval("http://milvus.example:19530")
    assert reopened.search(destination, terms) == (expected, False)
    assert client.upsert.call_count == 1
    reopened.close()

    new_place = replace(city.places[0], id="new-guide-location", name="行程新地点")
    monkeypatch.setitem(CITIES, destination, replace(city, places=(*city.places, new_place)))
    updated = retrieval.Retrieval("http://milvus.example:19530")
    assert updated.search(destination, terms) == (expected + ["new-guide-location"], False)
    assert updated.corpus_version != first.corpus_version
    assert all(rows[pk] == entry for pk, entry in original_rows.items())
    assert client.upsert.call_count == 2
    updated.close()


def test_unavailable_milvus_uses_memory_ranking_and_backs_off(monkeypatch):
    connect = Mock(side_effect=MilvusException(message="cannot connect"))
    monkeypatch.setattr(retrieval, "MilvusClient", connect)
    destination = "成都"
    terms = "室内历史"

    expected, fallback = retrieval.Retrieval().search(destination, terms)
    assert not fallback
    connect.assert_not_called()

    configured = retrieval.Retrieval("http://milvus.example:19530")
    assert configured.search(destination, terms) == (expected, True)
    assert configured.search(destination, terms) == (expected, True)
    connect.assert_called_once()


def test_lite_index_survives_close_and_reopen(tmp_path):
    pytest.importorskip("milvus_lite")
    uri = str(tmp_path / "guides.db")
    destination = "成都"
    terms = "成都博物馆 室内 历史"
    ranked, _ = retrieval.Retrieval().search(destination, terms)

    for _ in range(2):
        index = retrieval.Retrieval(uri)
        try:
            ids, fallback = index.search(destination, terms)
            assert not fallback
            assert set(ids) == set(ranked)
            assert ids[0] == ranked[0]
        finally:
            index.close()
