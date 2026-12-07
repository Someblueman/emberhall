"""Focused tests for the fixed-half proof replay (damaged-proof rejection)."""

import copy
import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from fixed_half_proof import (  # noqa: E402
    build_compatible,
    build_certificate,
    saved_halves,
    verify_certificate,
)


class FixedHalfProofTests(unittest.TestCase):
    def test_valid_certificate_verifies_and_bound_matches_completion(self):
        cert = build_certificate()
        result = verify_certificate(cert)
        assert result["fixed_half_vertices"] == 236
        assert result["claimed_bound"] == 17
        assert result["completion_size"] == 17
        assert result["zero_half_size"] == 19

    def test_compatible_rebuild_is_236(self):
        zero, _one = saved_halves()
        compat = build_compatible(zero)
        assert len(compat) == 236
        assert len(set(compat)) == 236
        assert all(w.endswith("1") for w in compat)

    def test_damaged_bound_rejected(self):
        cert = build_certificate()
        for bad_bound in (16, 18, 24):
            damaged = copy.deepcopy(cert)
            damaged["claimed_bound"] = bad_bound
            with self.assertRaises(ValueError):
                verify_certificate(damaged)

    def test_damaged_completion_rejected(self):
        cert = build_certificate()
        # swap one completion word with an incompatible non-compatible word
        damaged = copy.deepcopy(cert)
        damaged["completion"] = damaged["completion"][:-1] + ["000000000000"]  # zero-ending, not compatible
        with self.assertRaises(ValueError):
            verify_certificate(damaged)
        # drop one completion word
        damaged2 = copy.deepcopy(cert)
        damaged2["completion"] = damaged2["completion"][:-1]
        with self.assertRaises(ValueError):
            verify_certificate(damaged2)
        # add an extra (incompatible) word not in compatible
        damaged3 = copy.deepcopy(cert)
        damaged3["completion"] = damaged3["completion"] + ["111111111111"]  # already in completion? duplicate check will fail via compatible mismatch? use duplicate
        # duplicate is also rejected
        with self.assertRaises(ValueError):
            verify_certificate(damaged3)

    def test_damaged_proof_and_tautology_rejected(self):
        cert = build_certificate()
        # corrupt a RUP step: flip one literal
        damaged = copy.deepcopy(cert)
        # first proof step is [-var] where var >=2; change to a non-RUP clause
        # use a clause with a variable that has no conflict with completion (should still be RUP? choose a non-conflicting? but all remaining conflict, so any single negated remaining is RUP only if it conflicts; flip to a random tautology that is not RUP)
        # we corrupt by changing [-4] to [-2] (which is completion, not allowed as -var because completion vars are asserted true, so -completion is not RUP)
        damaged["proof"] = [[-2]] + damaged["proof"][1:]
        with self.assertRaises(ValueError):
            verify_certificate(damaged)

        # corrupt tautology: make a false tautology
        damaged2 = copy.deepcopy(cert)
        damaged2["tautologies"] = [[2, 3]]  # not a tautology given aux definition
        with self.assertRaises(ValueError):
            verify_certificate(damaged2)

        # corrupt variables: change aux definition
        damaged3 = copy.deepcopy(cert)
        damaged3["variables"][-1] = ["and", [2, 4]]
        with self.assertRaises(ValueError):
            verify_certificate(damaged3)

    def test_fixed_half_scope_explicit(self):
        # certificate must declare fixed-half scope via format and length; code must not claim global bound
        cert = build_certificate()
        assert cert["format"] == "fixed-half-two-deletion-bound-v1"
        assert cert["length"] == 12
        # ensure the module documents that scope is fixed to saved zero half
        text = (PROJECT_DIR / "fixed_half_proof.py").read_text(encoding="utf-8")
        assert "fixed to the saved zero half" in text.lower() or "saved zero half" in text.lower()
        # and that it rebuilds compatible rather than trusting input
        assert "build_compatible" in text


if __name__ == "__main__":
    unittest.main()
