"""Audit fixes C1-C3 and H1-H9: wrong savings and weak gates must fail loudly, never pass quietly."""
from __future__ import annotations

import csv, json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                    "skills", "cross-site-purchase-comparison")
SCRIPT = os.path.join(ROOT, "scripts", "compare_prices.py")
EX = os.path.join(ROOT, "examples", "synthetic")
PLANTS = ("plant_A_purchases.csv", "plant_B_export.csv", "plant_C_report.csv", "plant_D_extract.csv")
HEAD = ["PO Date", "Material", "Material Description", "Order Qty", "UoM", "Net Price", "Curr", "Vendor", "Incoterm"]
A_ROW = ["2026-01-10", "A-1001", "Product label, white, specification X", "1000", "ROLL-500", "35", "USD", "Vendor 1", "DAP"]
B_ROW = ["2026-01-12", "880021", "White label, specification X", "500", "ROLL-1000", "60", "USD", "Vendor 2", "DAP"]
SCOPE = {"project": "t", "category": "c", "reporting_currency": "USD", "window": {"start": "2025-11-01", "end": "2026-10-31"},
         "files": [{"plant": "Plant A", "file": "plant_A.csv"}, {"plant": "Plant B", "file": "plant_B.csv"}]}
G1 = {"gate1": {"confirmed": True, "by": "Consultant"}}


def run(cwd, mode):
    cmd = [sys.executable, SCRIPT] + (["--mode", mode] if mode else [])
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return json.loads(p.stdout)


def put_csv(d, name, rows, head=HEAD, delimiter=",", encoding="utf-8"):
    with open(os.path.join(d, name), "w", newline="", encoding=encoding) as fh:
        w = csv.writer(fh, delimiter=delimiter)
        w.writerow(head)
        w.writerows(rows)


def put_json(d, name, obj):
    with open(os.path.join(d, name), "w") as fh:
        json.dump(obj, fh)


class Base(unittest.TestCase):
    def tmp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def folder(self, a=(A_ROW,), b=(B_ROW,), decisions=G1, scope=SCOPE):
        d = self.tmp()
        shutil.copy(os.path.join(EX, "rules.json"), d)
        put_csv(d, "plant_A.csv", a)
        put_csv(d, "plant_B.csv", b)
        put_json(d, "scope.json", scope)
        if decisions is not None:
            put_json(d, "decisions.json", decisions)
        return d


class Critical(Base):
    def test_baseline_figure(self):
        r = run(self.folder(), "run")
        self.assertEqual(r["status"], "DRAFT", r)
        self.assertEqual(r["opportunities"][0]["scenario_saving"], "5000.00")

    def test_c1_decimal_comma_price_is_refused_not_read_100x_high(self):
        a = list(A_ROW); a[5] = "35,00"
        r = run(self.folder(a=(a,)), "run")
        self.assertEqual(r["status"], "STOPPED_AT_GATE_1", r)
        self.assertIn("decimal comma", " ".join(r["gate1_open"]))
        self.assertNotIn("opportunities", r)

    def test_c1_thousands_separator_still_reads(self):
        a = list(A_ROW); a[3] = "1,000"
        r = run(self.folder(a=(a,)), "run")
        self.assertEqual(r["opportunities"][0]["scenario_saving"], "5000.00", r)

    def test_c1_decimal_comma_is_caught_at_setup_too(self):
        d = self.tmp()
        a = list(A_ROW); a[5] = "1,5"
        put_csv(d, "plant_A.csv", [a]); put_csv(d, "plant_B.csv", [B_ROW])
        r = run(d, "setup")
        self.assertIn("decimal comma", " ".join(q["ask"] for q in r["questions"]))

    def test_c2_same_plant_attached_twice_is_stopped_at_setup(self):
        d = self.tmp()
        put_csv(d, "plant_A.csv", [A_ROW])
        shutil.copy(os.path.join(d, "plant_A.csv"), os.path.join(d, "plant_A (1).csv"))
        put_csv(d, "plant_B.csv", [B_ROW])
        asks = " ".join(q["ask"] for q in run(d, "setup")["questions"])
        self.assertIn("same plant", asks)
        self.assertIn("identical content", asks)

    def test_c2_plant_listed_twice_in_scope_is_an_error(self):
        scope = json.loads(json.dumps(SCOPE))
        scope["files"].append({"plant": "plant a", "file": "plant_B.csv"})
        r = run(self.folder(scope=scope), "run")
        self.assertEqual(r["status"], "ERROR", r)
        self.assertIn("more than once", r["error"])

    def test_c2_two_scope_entries_with_identical_content_is_an_error(self):
        d = self.folder()
        shutil.copy(os.path.join(d, "plant_A.csv"), os.path.join(d, "plant_A2.csv"))
        scope = json.loads(json.dumps(SCOPE))
        scope["files"] = [{"plant": "Plant A", "file": "plant_A.csv"}, {"plant": "Plant B", "file": "plant_B.csv"}, {"plant": "Plant A2", "file": "plant_A2.csv"}]
        put_json(d, "scope.json", scope)
        r = run(d, "run")
        self.assertEqual(r["status"], "ERROR", r)
        self.assertIn("same file was attached twice", r["error"])

    def test_c3_duplicate_row_without_a_total_row_is_flagged_not_counted_twice(self):
        r = run(self.folder(a=(A_ROW, A_ROW)), "run")
        self.assertEqual(r["status"], "DRAFT", r)
        self.assertEqual(r["opportunities"][0]["labels"], "500000")
        self.assertEqual(r["files"][0]["reconciliation"]["duplicate_rows"], [3])
        self.assertGreaterEqual(r["counts"]["Needs review"], 1)


class Gates(Base):
    def test_h1_gate3_without_a_name_is_refused(self):
        r = run(self.folder(decisions={**G1, "gate3": {"approved": True}}), "run")
        self.assertEqual(r["status"], "ERROR", r)
        self.assertIn('"by"', r["error"])

    def test_h1_gate1_confirmed_without_a_name_is_refused(self):
        self.assertEqual(run(self.folder(decisions={"gate1": {"confirmed": True}}), "run")["status"], "ERROR")

    def test_h1_approved_must_be_a_real_boolean(self):
        r = run(self.folder(decisions={**G1, "gate3": {"approved": "yes", "by": "Lead"}}), "run")
        self.assertEqual(r["status"], "ERROR", r)
        self.assertIn("true or false", r["error"])

    def test_h2_match_decision_without_an_approver_is_refused(self):
        m = {"plant": "Plant A", "description": "x", "decision": "approve"}
        r = run(self.folder(decisions={**G1, "match_decisions": [m]}), "run")
        self.assertEqual(r["status"], "ERROR", r)
        self.assertIn("by", r["error"])

    def test_h3_a_typo_in_decision_is_an_error_not_a_rejection(self):
        for bad in ("approved", "yes", ""):
            m = {"plant": "Plant A", "description": "x", "decision": bad, "by": "Buyer"}
            r = run(self.folder(decisions={**G1, "match_decisions": [m]}), "run")
            self.assertEqual(r["status"], "ERROR", (bad, r))
            self.assertIn("approve", r["error"])

    def test_h4_a_decision_that_matches_no_line_is_an_error(self):
        m = {"plant": "Plant Z", "description": "Nothing", "decision": "approve", "by": "Buyer"}
        r = run(self.folder(decisions={**G1, "match_decisions": [m]}), "run")
        self.assertEqual(r["status"], "ERROR", r)
        self.assertIn("Plant Z", r["error"])

    def test_h4_a_decision_that_matches_a_line_is_accepted(self):
        m = {"plant": "plant a", "description": "Product label, white, specification X", "decision": "Reject", "by": "Buyer"}
        r = run(self.folder(decisions={**G1, "match_decisions": [m]}), "run")
        self.assertNotEqual(r["status"], "ERROR", r)


class AutoMode(Base):
    def test_h5_auto_with_plant_files_runs_setup_never_the_demo(self):
        d = self.folder(decisions=None)
        os.remove(os.path.join(d, "scope.json"))
        r = run(d, None)
        self.assertEqual(r["mode"], "setup", r)
        self.assertIn("auto_mode_note", r)

    def test_h5_auto_with_a_lone_decisions_file_does_not_run_the_demo(self):
        d = self.tmp()
        put_json(d, "decisions.json", G1)
        self.assertNotEqual(run(d, None).get("mode"), "BUILT_IN_DEMO")

    def test_h5_auto_in_an_empty_folder_is_still_the_demo(self):
        self.assertEqual(run(self.tmp(), None)["mode"], "BUILT_IN_DEMO")


class Formats(Base):
    def test_h6_latin1_file_loads_and_says_which_encoding(self):
        b = list(B_ROW); b[2] = "Etikett wei\u00df, specification X"
        d = self.folder()
        put_csv(d, "plant_B.csv", [b], encoding="cp1252")
        r = run(d, "run")
        self.assertNotEqual(r["status"], "ERROR", r)
        enc = {f["plant"]: f["encoding"] for f in r["files"]}
        self.assertEqual(enc["Plant B"], "cp1252")
        self.assertEqual(enc["Plant A"], "utf-8")

    def test_h7_semicolon_file_loads(self):
        d = self.folder()
        put_csv(d, "plant_A.csv", [A_ROW], delimiter=";")
        r = run(d, "run")
        self.assertEqual(r["status"], "DRAFT", r)
        self.assertEqual(r["opportunities"][0]["scenario_saving"], "5000.00")

    def test_h7_semicolon_file_with_decimal_commas_is_refused(self):
        a = list(A_ROW); a[5] = "35,00"
        d = self.folder()
        put_csv(d, "plant_A.csv", [a], delimiter=";")
        self.assertEqual(run(d, "run")["status"], "STOPPED_AT_GATE_1")

    def test_h8_a_stray_csv_is_not_treated_as_a_plant(self):
        d = self.tmp()
        put_csv(d, "plant_A.csv", [A_ROW]); put_csv(d, "plant_B.csv", [B_ROW])
        with open(os.path.join(d, "notes.csv"), "w") as fh:
            fh.write("topic,comment\nmeeting,bring coffee\n")
        with open(os.path.join(d, "item_master.csv"), "w") as fh:
            fh.write("Material,Material Description,Vendor\nA-1001,Product label,Vendor 1\n")
        r = run(d, "propose")
        self.assertEqual(sorted(r["found"]["plant_files"]), ["plant_A.csv", "plant_B.csv"])
        self.assertEqual(sorted(r["found"]["not_used"]), ["item_master.csv", "notes.csv"])


class Answers(Base):
    def setUp(self):
        self.d = self.tmp()
        for n in PLANTS:
            shutil.copy(os.path.join(EX, "inputs_csv", n), self.d)

    def answered(self, pack=None, fx=None):
        tpl = run(self.d, "setup")["setup_template"]
        tpl.update(confirmed_by="Procurement consultant", category="packaging-labels", reporting_currency="USD",
                   window={"start": "2025-11-01", "end": "2026-10-31"},
                   unit_pack_sizes=pack or {"M": 1000, "RL (500)": 500, "ROLL": None, "ROLL-1000": 1000, "ROLL-500": 500},
                   fx_rates=fx or {"EUR": {"rate": "1.08", "as_of": "2026-01-01", "note": "synthetic"}},
                   products={"approve": ["SPEC-1", "SPEC-2"], "leave_out": ["SPEC-3"], "hold_for_gate2": []})
        tpl["confirm"] = {k: True for k in tpl["confirm"]}
        put_json(self.d, "setup.json", tpl)
        return run(self.d, "setup")

    def asks(self, r):
        return " ".join(q["ask"] for q in r["questions"])

    def test_baseline_answers_are_accepted(self):
        self.assertEqual(self.answered()["status"], "SETUP_READY")

    def test_h9_fx_far_from_usual_range_is_asked_again(self):
        r = self.answered(fx={"EUR": {"rate": "108", "as_of": "2026-01-01", "note": "typo"}})
        self.assertEqual(r["status"], "SETUP_NEEDS_INPUT")
        self.assertIn("far from the usual range", self.asks(r))

    def test_h9_fx_far_from_usual_range_passes_when_confirmed(self):
        r = self.answered(fx={"EUR": {"rate": "108", "as_of": "2026-01-01", "note": "real", "confirm_unusual": True}})
        self.assertEqual(r["status"], "SETUP_READY")

    def test_h9_pack_size_must_be_a_whole_number(self):
        for bad in ("1000.5", "1e3", "NaN", "Infinity"):
            r = self.answered(pack={"M": bad, "RL (500)": 500, "ROLL": None, "ROLL-1000": 1000, "ROLL-500": 500})
            self.assertEqual(r["status"], "SETUP_NEEDS_INPUT", bad)
            self.assertIn("whole number", self.asks(r), bad)

    def test_h9_thousands_separator_in_a_pack_size_is_fine(self):
        r = self.answered(pack={"M": "1,000", "RL (500)": 500, "ROLL": None, "ROLL-1000": 1000, "ROLL-500": 500})
        self.assertEqual(r["status"], "SETUP_READY")



class AutoPartialSetup(Base):
    def test_auto_with_partial_setup_returns_the_open_questions_not_an_error(self):
        d = self.tmp()
        for n in PLANTS:
            shutil.copy(os.path.join(EX, "inputs_csv", n), d)
        tpl = run(d, "setup")["setup_template"]
        tpl["confirmed_by"] = "Procurement consultant"
        put_json(d, "setup.json", tpl)
        r = run(d, None)
        self.assertEqual(r["status"], "SETUP_NEEDS_INPUT", r)
        self.assertTrue(r["questions"])



class Medium(Base):
    def test_m3_r1_says_row_count_only_when_no_total_row(self):
        r = run(self.folder(), "run")
        r1 = next(c for c in r["release_checks"] if c["id"] == "R1")
        self.assertEqual(r1["result"], "PASS")
        self.assertIn("row count only", r1["detail"])

    def test_m4_window_that_excludes_every_line_stops(self):
        scope = json.loads(json.dumps(SCOPE))
        scope["window"] = {"start": "2030-01-01", "end": "2030-12-31"}
        r = run(self.folder(scope=scope), "run")
        self.assertEqual(r["status"], "STOPPED_NO_LINES_IN_WINDOW", r)
        self.assertIn("excludes every loaded line", " ".join(r["gate1_open"]))
        self.assertNotIn("opportunities", r)

    def test_m6_propose_is_no_longer_declared(self):
        with open(os.path.join(ROOT, "scripts", "manifest.json")) as fh:
            vals = json.load(fh)["scripts"]["compare_prices.py"]["arguments"]["--mode"]["values"]
        self.assertEqual(vals, ["auto", "demo", "run", "setup"])

    def test_m8_gate0_records_who_answered_and_who_approved(self):
        d = self.tmp()
        for n in PLANTS:
            shutil.copy(os.path.join(EX, "inputs_csv", n), d)
        tpl = run(d, "setup")["setup_template"]
        tpl.update(confirmed_by="Analyst", category="packaging-labels", reporting_currency="USD",
                   window={"start": "2025-11-01", "end": "2026-10-31"},
                   unit_pack_sizes={"M": 1000, "RL (500)": 500, "ROLL": None, "ROLL-1000": 1000, "ROLL-500": 500},
                   fx_rates={"EUR": {"rate": "1.08", "as_of": "2026-01-01", "note": "s"}},
                   products={"approve": ["SPEC-1"], "leave_out": ["SPEC-2", "SPEC-3"], "hold_for_gate2": []})
        tpl["confirm"] = {k: True for k in tpl["confirm"]}
        put_json(d, "setup.json", tpl)
        tpl["approval"] = dict(run(d, "setup")["approval_template"], by="Category lead")
        put_json(d, "setup.json", tpl)
        r = run(d, "run")
        gate0 = next(g for g in r["gates"] if g["gate"] == "Gate 0")
        self.assertEqual((gate0["by"], gate0["answers_given_by"]), ("Category lead", "Analyst"))
        self.assertIn("answers given by Analyst", r["case_card"]["gate0"])



class Holds(Base):
    def build(self, hold):
        d = self.tmp()
        for n in PLANTS:
            shutil.copy(os.path.join(EX, "inputs_csv", n), d)
        tpl = run(d, "setup")["setup_template"]
        tpl.update(confirmed_by="Procurement consultant", category="packaging-labels", reporting_currency="USD",
                   window={"start": "2025-11-01", "end": "2026-10-31"},
                   unit_pack_sizes={"M": 1000, "RL (500)": 500, "ROLL": None, "ROLL-1000": 1000, "ROLL-500": 500},
                   fx_rates={"EUR": {"rate": "1.08", "as_of": "2026-01-01", "note": "s"}},
                   products={"approve": ["SPEC-1"], "leave_out": ["SPEC-2", "SPEC-3"], "hold_for_gate2": hold})
        tpl["confirm"] = {k: True for k in tpl["confirm"]}
        put_json(d, "setup.json", tpl)
        return d, run(d, "setup")

    def test_hold_with_short_plant_name_stays_held(self):
        for name in ("D", "Plant D", "plant d"):
            d, r = self.build([{"plant": name, "description": "Lbl wht spec X"}])
            self.assertEqual(r["status"], "SETUP_READY", (name, r))
            row = next(i for i in r["files"]["rules.json"]["item_map"] if i["plant"] == "Plant D" and i["description"] == "Lbl wht spec X")
            self.assertEqual((row["status"], row["source"]), ("proposed", "agent_proposed"), name)

    def test_held_plant_d_is_out_of_the_comparison_and_in_the_gate2_queue(self):
        d, r = self.build([{"plant": "D", "description": "Lbl wht spec X"}])
        tpl = json.load(open(os.path.join(d, "setup.json")))
        tpl["approval"] = r["approval_template"]
        put_json(d, "setup.json", tpl)
        out = run(d, "run")
        self.assertEqual(out["status"], "DRAFT", out)
        self.assertEqual([o["plant"] for o in out["opportunities"]], ["Plant A"])
        self.assertEqual([q["plant"] for q in out["gate2_queue"]], ["Plant D"])

    def test_a_hold_that_matches_nothing_is_a_question_not_an_approval(self):
        d, r = self.build([{"plant": "Plant Z", "description": "Lbl wht spec X"}])
        self.assertEqual(r["status"], "SETUP_NEEDS_INPUT")
        self.assertIn("match no candidate item", " ".join(q["ask"] for q in r["questions"]))


if __name__ == "__main__":
    unittest.main()
