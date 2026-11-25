import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import domain
import review
from openrouter_nova import MODEL
from storage_fixture import isolated_storage


class RouterReview(unittest.TestCase):
    def test_titan_batch_matches_vectors_by_response_index(self):
        from titan_retrieval import rank_openrouter, ROUTER_MODEL
        vectors = [[1, 0], [0, 1], [1, 0]]
        rows = [{"index": i, "embedding": vectors[i] + [0]*254} for i in (2, 0, 1)]
        with patch.dict(os.environ, OPENROUTER_API_KEY="test-only"), patch("titan_retrieval.HTTPSConnection") as conn:
            response = io.BytesIO(json.dumps({"model": "amazon.titan-embed-text-v2:0", "data": rows}).encode())
            response.status = 200
            conn.return_value.getresponse.return_value = response
            self.assertEqual(rank_openrouter({"other": "Other", "base": "Base"}), ["base", "other"])
            request = json.loads(conn.return_value.request.call_args.args[2])
            self.assertEqual(request["dimensions"], 256)
            self.assertEqual(request["input"][1:], ["Other", "Base"])

    def test_router_titan_missing_clause_holds_case(self):
        with patch.object(review, "MODE", "openrouter"), patch.dict(os.environ, QUAY_TITAN_PROVIDER="openrouter"):
            with patch("titan_retrieval.rank_openrouter", return_value=[]) as rank:
                with self.assertRaisesRegex(review.Problem, "Titan did not retrieve"):
                    review.authorized_tools(self.case, "A")("find_wording", {"building": "A"})
                self.assertTrue(set(rank.call_args.args[0]).issubset(domain.evidence_view(self.case, "A")))

    def setUp(self):
        isolated_storage(self)
        domain.seed_all()
        self.case = domain.view("harbour", "NQ")

    def test_two_turn_wire_protocol_and_audit(self):
        finding = review.analyze(self.case, "A")["finding"]
        names = review.NAMES[:3]
        calls = [{"id": name, "type": "function", "function": {"name": name, "arguments": '{"building":"A"}'}}
                 for name in names]
        choices = [{"finish_reason": "tool_calls", "message": {"content": None, "tool_calls": calls}},
                   {"finish_reason": "tool_calls", "message": {"tool_calls": [
                       {"id": "final", "type": "function", "function": {"name": "submit_finding",
                                                                        "arguments": json.dumps(finding)}}]}}]
        responses = []
        for choice in choices:
            stream = io.BytesIO(json.dumps({"model": MODEL, "choices": [choice],
                                "usage": {"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100}}).encode())
            stream.status = 200
            responses.append(stream)
        with patch.dict(os.environ, OPENROUTER_API_KEY="test-only"), patch("openrouter_nova.HTTPSConnection") as connection:
            http = connection.return_value
            http.getresponse.side_effect = responses
            with patch.object(review, "MODE", "openrouter"), patch.object(review, "MODEL", MODEL):
                result = review.analyze(self.case, "A")
            requests = [json.loads(call.args[2]) for call in http.request.call_args_list]
        self.assertEqual(result["finding"], finding)
        self.assertEqual({t["model"] for t in result["trace"]}, {MODEL})
        self.assertEqual(result["trace"][0]["usage"]["totalTokens"], 100)
        self.assertEqual(requests[0]["model"], MODEL)
        self.assertEqual([tool["function"]["name"] for tool in requests[1]["tools"]], ["submit_finding"])
        self.assertNotIn("tool_choice", requests[1])
        self.assertEqual([t["function"]["name"] for t in requests[0]["tools"]], list(review.NAMES))
        replies = [m for m in requests[1]["messages"] if m["role"] == "tool"]
        self.assertEqual([m["tool_call_id"] for m in replies], list(names))
        self.assertIn("verified_claim", json.loads(replies[0]["content"]))

    def test_titan_missing_controlling_wording_holds_review(self):
        with patch.object(review, "MODE", "openrouter"), patch.dict(os.environ, QUAY_TITAN_REGION="us-west-2"):
            with patch("titan_retrieval.rank_wording", return_value=[]) as rank:
                with self.assertRaisesRegex(review.Problem, "Titan did not retrieve"):
                    review.authorized_tools(self.case, "A")("find_wording", {"building": "A"})
            passages, region = rank.call_args.args
            self.assertEqual(region, "us-west-2")
            self.assertTrue(passages)
            self.assertTrue(set(passages).issubset(domain.evidence_view(self.case, "A")))
