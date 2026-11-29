"""Offline format-equivalence, source-span and fail-closed judgment checks."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"src"))
from advanced_rag.judgment_validation import assess_judgment, validate_judgment, LEGACY_VERSION


def response(evidence):
    return json.dumps({"claims":[{"text":"A substantive claim","verdict":"supported","evidence":evidence}]})


class JudgmentValidationTests(unittest.TestCase):
    def test_whitespace_preserves_original_span_and_chunk_provenance(self):
        original="Header\r\nPolicy ID: POL-011\r\n\r\nVersion: 2.0\r\nEnd"
        audit=assess_judgment(response("Policy ID: POL-011 Version: 2.0"),[
            {"chunk_id":"returns.md#3","source_file":"returns.md","chunk_index":3,"text":original}])
        self.assertEqual(audit["decision"],"accepted")
        match=audit["evidence_matches"][0]
        self.assertEqual(match["matching"],"whitespace")
        self.assertEqual(match["chunk_id"],"returns.md#3")
        self.assertEqual(match["chunk_index"],3)
        self.assertEqual(original[match["start"]:match["end"]],match["source_span"])
        self.assertEqual(match["source_span"],"Policy ID: POL-011\r\n\r\nVersion: 2.0")

    def test_paired_prose_bold_preserves_all_words_and_raw_evidence(self):
        original="All refunds require **explicit approval before execution**, even a one-dollar adjustment."
        evidence="All refunds require explicit approval before execution, even a one-dollar adjustment."
        audit=assess_judgment(response(evidence),[original])
        self.assertEqual(audit["decision"],"accepted")
        match=audit["evidence_matches"][0]
        self.assertEqual(match["matching"],"whitespace_and_paired_prose_bold")
        self.assertEqual(match["source_span"],original)
        self.assertEqual(match["raw_evidence"],evidence)
        self.assertEqual(audit["judgment"]["claims"][0]["evidence"],evidence)

    def test_content_changes_are_not_formatting(self):
        pairs=[("fee 10%","fee 15%"),("date 2025-10-01","date 2025-01-01"),
            ("returns not allowed","returns allowed"),("1 + 2","1 - 2"),
            ("2 ** 3","2 * 3"),("2 **3** 2","2 3 2"),
            ("approval before execution","execution before approval"),
            ("Requires explicit approval before execution","Requires approval before execution"),
            ("a one-dollar adjustment","a small adjustment"),
            ("price ₹1,875.00 per EA","price $1,875.00 per EA"),
            ("price $18.50 per EA","price $18.50 per BOX"),
            ("SKU MS-VLV-0200","SKU ms-vlv-0200"),
            ("fee 10 %","fee 10%"),("**not permitted**","permitted")]
        # A short quotation can be a literal substring of a longer sentence;
        # matching alone never verifies the claim. Use complete evidence spans
        # here to isolate normalization's preservation of semantic characters.
        pairs[-1] = ("returns **not permitted** here","returns permitted here")
        for original,evidence in pairs:
            with self.subTest(original=original,evidence=evidence),self.assertRaises(ValueError):
                validate_judgment(response(evidence),[original])

    def test_code_unpaired_escaped_and_nonprose_markers_are_retained(self):
        for original,evidence in [
            ("`require **explicit approval** now`","require explicit approval now"),
            ("```text\nrequire **explicit approval** now\n```","require explicit approval now"),
            (r"require \**explicit approval** now","require explicit approval now"),
            ("require **explicit approval now","require explicit approval now"),
            ("gross_total","grosstotal"),("fee * 10","fee 10")]:
            with self.subTest(original=original),self.assertRaises(ValueError):
                validate_judgment(response(evidence),[original])

    def test_does_not_stitch_unrelated_chunks(self):
        quote="Policy ID: POL-011\nVersion: 2.0"
        chunks=["Policy ID: POL-011","Version: 2.0"]
        self.assertEqual(assess_judgment(response(quote),chunks,version=LEGACY_VERSION)["decision"],"accepted")
        with self.assertRaises(ValueError):validate_judgment(response(quote),chunks)

    def test_schema_and_strict_json_remain_required(self):
        invalid=["[]","null",'{"claims":null}','{"claims":[null]}',
            '{"claims":[],"extra":1}','{"claims":[],"claims":[]}',
            'Prose then {"claims":[]}','```json\n{"claims":[]}\n```']
        for claim in [dict(text="x",verdict="Supported",evidence="x"),
                      dict(text="x",verdict=[],evidence="x"),
                      dict(text=" ",verdict="supported",evidence="x"),
                      dict(text="x",verdict="supported",evidence="  "),
                      dict(text="x",verdict="supported",evidence=1)]:
            invalid.append(json.dumps({"claims":[claim]}))
        for text in invalid:
            with self.subTest(text=text),self.assertRaises(ValueError):validate_judgment(text,["x"])

    def test_never_drops_bad_claims_or_awards_empty_refusal_perfect_score(self):
        payload={"claims":[{"text":"a","verdict":"supported","evidence":"source"},
                           {"text":"b","verdict":"supported","evidence":"changed"}]}
        audit=assess_judgment(json.dumps(payload),["source"])
        self.assertEqual(audit["decision"],"rejected")
        self.assertIsNone(audit["judgment"])
        self.assertEqual(len(audit["evidence_matches"]),1)
        self.assertEqual(len(audit["evidence_failures"]),1)
        self.assertIsNone(validate_judgment('{"claims":[]}',["source"])["faithfulness"])
        payload["claims"][1]["verdict"]="unsupported"
        self.assertEqual(validate_judgment(json.dumps(payload),["source"])["faithfulness"],.5)

    def test_historical_live_reports_cannot_be_rescored_in_place(self):
        import copy
        from evaluate import ensure_validator_version
        historical={"provider_runs":[{"requests":[{}]}],"answers":{}}
        before=copy.deepcopy(historical)
        with self.assertRaisesRegex(ValueError,"historical"):
            ensure_validator_version(historical)
        self.assertEqual(historical,before)
        fresh={"provider_runs":[],"answers":{}}
        ensure_validator_version(fresh)
        self.assertEqual(fresh["judge_validator_version"],"format-aware-v2")


if __name__=="__main__":unittest.main()
