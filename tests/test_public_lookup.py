import io
import json
import unittest
from unittest.mock import Mock

from discovery.llm import build_model_br
from discovery.public_lookup import PublicSource
from discovery.web import PilotSession


class PublicLookupTests(unittest.TestCase):
    def run_turn(self, lookup, *, trigger=True, approve=True):
        planner_contexts = []

        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                findings = [{
                    "description": "Public exchange coverage could affect the available choices.",
                    "owner": "rd", "user_actionable": False, "decision_impact": "Provider options.",
                    "evidence_ids": [context["current_message"]["id"]], "item_ids": [],
                    "suggested_mode": None, "public_lookup": trigger,
                }]
                return json.dumps({"verdict": "converged", "rationale": "RD can verify.", "findings": findings})
            if "Follow the review" in prompt:
                planner_contexts.append(context)
                return '{"mode":"summarize","reply":"RD still needs to verify account access."}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=lookup)
        session = PilotSession(graph, io.StringIO())
        offer = session.apply({"action": "message", "text": "Does the API cover both exchanges?"})["lookup_offer"]
        if lookup is not None:
            lookup.assert_not_called()
        if offer:
            session.apply({"action": "lookup" if approve else "skip_lookup", "lookup_offer": offer})
            with self.assertRaisesRegex(ValueError, "邀請已失效"):
                session.apply({"action": "lookup", "lookup_offer": offer})
        return graph._sessions[session.id].latest_outcome, planner_contexts[-1]

    def test_public_lookup_runs_once_and_does_not_store_a_requirement(self):
        source = PublicSource("Provider docs", "https://example.org/docs", "Market coverage excerpt")
        lookup = Mock(return_value=(source,))
        outcome, context = self.run_turn(lookup)
        lookup.assert_called_once_with()
        self.assertEqual(context["public_sources"][0]["url"], source.url)
        self.assertEqual(outcome.snapshot.messages[-1].public_sources, (source,))
        self.assertEqual(outcome.snapshot.items, ())
        self.assertEqual(outcome.public_lookup_status, "results")
        self.assertEqual(
            [attempt.stage for attempt in outcome.model_attempts],
            ["extract", "review", "plan"],
        )

    def test_missing_or_failed_lookup_keeps_the_normal_reply_path(self):
        lookup = Mock(side_effect=OSError)
        outcome, context = self.run_turn(lookup)
        self.assertEqual(context["public_lookup_status"], "unavailable")
        self.assertIn("verify account access", outcome.response)
        lookup.assert_called_once_with()
        lookup.reset_mock()
        outcome, context = self.run_turn(lookup, trigger=False)
        lookup.assert_not_called()
        self.assertIsNone(outcome.public_lookup_status)
        self.assertNotIn("public_sources", context)
        outcome, _ = self.run_turn(None)
        self.assertIsNone(outcome.public_lookup_status)


    def test_declining_an_offer_never_contacts_the_search_provider(self):
        lookup = Mock()
        outcome, context = self.run_turn(lookup, approve=False)
        self.assertNotEqual(outcome.public_lookup_status, "offered")
        self.assertIn("verify account access", outcome.response)
        self.assertNotIn("public_sources", context)
        lookup.assert_not_called()


class SearchAdapterTests(unittest.TestCase):
    def test_provider_payloads_and_citations(self):
        from unittest.mock import patch

        from discovery.public_lookup import (
            search_brave,
            search_chat_completions,
            search_gemini,
            search_responses,
        )

        annotation = {"type": "url_citation", "title": "Official docs",
                      "url": "https://example.org/docs", "start_index": 0, "end_index": 8}
        text = "Coverage varies."
        cases = [
            (search_responses, {"output": [{"type": "message", "content": [
                {"type": "output_text", "text": text, "annotations": [annotation]},
            ]}]}, "tools", [{"type": "web_search"}]),
            (search_chat_completions, {"choices": [{"message": {
                "content": text, "annotations": [{"type": "url_citation", "url_citation": annotation}],
            }}]}, "web_search_options", {}),
            (search_gemini, {"steps": [{"type": "model_output", "content": [
                {"type": "text", "text": text, "annotations": [annotation]},
            ]}]}, "tools", [{"type": "google_search"}]),
        ]
        for search, response, field, value in cases:
            with self.subTest(mode=search.__name__), patch(
                "discovery.public_lookup.request_json", return_value=response
            ) as request:
                result = search("https://example.org/api", "key", "search-model", "public topic")
                self.assertEqual(request.call_args.args[2][field], value)
                self.assertEqual(result, (PublicSource("Official docs", "https://example.org/docs", "Coverage"),))
        with patch("discovery.public_lookup.request_json", return_value={"web": {"results": [
            {"title": "Provider", "url": "https://example.org/docs", "description": "Coverage varies."},
            {"title": "Unsafe", "url": "javascript:alert(1)", "description": "Drop this"},
        ]}}):
            self.assertEqual(len(search_brave("https://example.org/api", "key", "public topic")), 1)

    def test_only_official_openai_endpoint_reuses_discovery_key(self):
        from discovery.public_lookup import configured_lookup

        env = {"DISCOVERY_MODEL_ENDPOINT": "https://api.openai.com/v1/chat/completions",
               "DISCOVERY_MODEL_API_KEY": "existing-key",
               "DISCOVERY_SEARCH_MODEL": "search-model",
               "DISCOVERY_SEARCH_QUERY": "calendar API documentation"}
        lookup = configured_lookup(env)
        self.assertEqual(lookup.args[1], "existing-key")
        self.assertEqual(lookup.args[-1], "calendar API documentation")
        with self.assertRaisesRegex(ValueError, "search API key"):
            configured_lookup({**env, "DISCOVERY_SEARCH_ENDPOINT": "https://another.example/v1/responses"})
