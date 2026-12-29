#!/usr/bin/env python3
"""check_artifact.py の受け入れテスト。標準ライブラリだけで動く。
境目の数は limits.json から作る（数を変えてもテストを直さずに済むように）。

USAGE: python3 -m unittest discover -s <このディレクトリ> -p 'test_*.py'
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import check_artifact  # noqa: E402

L = check_artifact.load_limits()
SCRIPT = HERE.parent / "scripts" / "check_artifact.py"
CASES = HERE / "cases"

THEME = """<!DOCTYPE html>
<title>t</title><style>
:root { --bg: #fff; --fg: #111; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg: #111; --fg: #eee; color-scheme: dark; } }
:root[data-theme="dark"] { --bg: #111; --fg: #eee; color-scheme: dark; }
body { background: var(--bg); color: var(--fg);
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.scroll { overflow-x: auto; }
</style>"""
LEAD = "<h1>題</h1><ul><li>結論を書く。</li></ul>"


def check(html, cid):
    return next(c for c in check_artifact.run(html)["checks"] if c["id"] == cid)


def page(body):
    return THEME + LEAD + body


class PublicCases(unittest.TestCase):
    """tests/cases の悪い例が、評価が指す決まりで不合格になり、良い例がすべて合格になる"""

    def test_every_case_names_the_rules_its_feedback_is_about(self):
        for d in sorted(x for x in CASES.iterdir() if (x / "case.json").is_file()):
            case = json.loads((d / "case.json").read_text(encoding="utf-8"))
            self.assertTrue(case["rules"], d.name)
            labels = {p["label"] for p in case["pages"]}
            self.assertIn("good", labels, d.name)  # 良いと言われただけの評価は、bad のページを持たない
            self.assertLessEqual(labels, {"bad", "good"}, d.name)

    def test_cases_have_no_gap_between_checker_and_human_verdict(self):
        out = check_artifact.score_cases([CASES], L)
        self.assertGreaterEqual(len(out["cases"]), 2)
        self.assertEqual(out["gaps"], [])

    def test_good_pages_score_full_and_bad_pages_score_lower(self):
        for c in check_artifact.score_cases([CASES], L)["cases"]:
            scores = {p["label"]: p["scores"]["readability"] for p in c["pages"]}
            self.assertEqual(scores["good"], 100, c["id"])
            if "bad" in scores:
                self.assertLess(scores["bad"], scores["good"], c["id"])


class GuideAndMustFix(unittest.TestCase):
    """文の量の検査は目安として出し、NG と終了コード 1 は必ず直す検査だけにする"""

    def run_page(self, html):
        f = Path(tempfile.mkdtemp()) / "page.html"
        f.write_text(html, encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), str(f)], capture_output=True, text=True)

    def test_page_over_the_prose_guide_is_not_an_error(self):
        r = self.run_page(page("<h2>節</h2><p>" + "あ" * (L["page-prose"]["max_chars"] + 1) + "</p>"))
        self.assertRegex(r.stdout, r"(?m)^目安 *read page-prose ")
        self.assertNotRegex(r.stdout, r"(?m)^NG ")
        self.assertEqual(r.returncode, 0)

    def test_page_breaking_a_publish_rule_is_an_error(self):
        r = self.run_page(page('<img src="https://example.com/a.png">'))
        self.assertRegex(r.stdout, r"(?m)^NG +publ external ")
        self.assertEqual(r.returncode, 1)

    def test_skill_doc_names_the_same_must_fix_checks(self):
        doc = (HERE.parent / "SKILL.md").read_text(encoding="utf-8")
        named = re.search(r"publish の全項目と (.+?) は、`NG` が無くなるまで直す", doc).group(1)
        self.assertEqual(set(re.findall(r"`([\w-]+)`", named)), check_artifact.MUST_FIX)


class SkillDocMatchesLimits(unittest.TestCase):
    """SKILL.md の表の、目安か決まりの列の数が、limits.json の数と同じ"""

    def test_each_row_has_the_same_numbers_as_limits(self):
        doc = (HERE.parent / "SKILL.md").read_text(encoding="utf-8")
        rows = dict(re.findall(r"^\| `([\w-]+)` \|[^|]*\|([^|]*)\|\s*$", doc, flags=re.M))  # 数の列だけ
        readability = [cid for cid, group, _, _ in check_artifact.CHECKS if group == "readability"]
        self.assertEqual(sorted(rows), sorted(readability))
        for cid, row in rows.items():
            in_doc = {int(n) for n in re.findall(r"(?<![A-Za-z\d])\d+", row)}
            in_limits = set(L[cid].values())
            self.assertEqual(in_doc, in_limits, f"SKILL.md の {cid} の行: 表 {sorted(in_doc)} / limits.json {sorted(in_limits)}")


def write_feedback(path, records):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


def record(verdict, before="", after="", status="open"):
    return {"at": "2026-01-10T10:00:00+09:00", "skill": "readable-artifact", "verdict": verdict, "quote": "q",
            "target": "t", "before": before, "after": after, "note": "", "status": status}


class AddCases(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bad = str(CASES / "labels-without-lines" / "before.html")
        self.good = str(CASES / "labels-without-lines" / "after.html")

    def pages(self, case_id):
        case = json.loads((self.tmp / "cases" / case_id / "case.json").read_text(encoding="utf-8"))
        return {p["file"]: p["label"] for p in case["pages"]}

    def test_verdict_goes_to_before_when_bad_and_after_when_good(self):
        fb = self.tmp / "fb.jsonl"
        write_feedback(fb, [record("bad", before=self.bad, after=self.good), record("good", before=self.bad, after=self.good)])
        check_artifact.add_cases(fb, self.tmp / "cases", L)
        self.assertEqual(self.pages("2026-01-10-01"), {"before.html": "bad", "after.html": "unrated"})
        self.assertEqual(self.pages("2026-01-10-02"), {"before.html": "unrated", "after.html": "good"})

    def test_bad_verdict_without_before_leaves_only_an_unrated_page(self):
        fb = self.tmp / "fb.jsonl"
        write_feedback(fb, [record("bad", after=self.good)])
        check_artifact.add_cases(fb, self.tmp / "cases", L)
        self.assertEqual(self.pages("2026-01-10-01"), {"after.html": "unrated"})

    def test_only_open_lines_become_cases_and_only_their_status_changes(self):
        fb = self.tmp / "fb.jsonl"
        recs = [record("bad", before=self.bad, status="used"), record("bad", before=self.bad)]
        write_feedback(fb, recs)
        made = check_artifact.add_cases(fb, self.tmp / "cases", L)
        self.assertEqual(made, [("2026-01-10-02", True, [])])
        lines = [json.loads(x) for x in fb.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(lines, [recs[0], {**recs[1], "status": "used"}])

    def test_other_feedback_on_a_reused_line_number_gets_its_own_case(self):
        fb = self.tmp / "fb.jsonl"
        write_feedback(fb, [record("bad", before=self.bad)])
        check_artifact.add_cases(fb, self.tmp / "cases", L)
        write_feedback(fb, [{**record("good", after=self.good), "quote": "別の評価"}])
        made = check_artifact.add_cases(fb, self.tmp / "cases", L)
        self.assertEqual(made, [("2026-01-10-01-2", True, [])])
        self.assertEqual(self.pages("2026-01-10-01"), {"before.html": "bad"})

    def test_same_feedback_twice_makes_one_case(self):
        fb = self.tmp / "fb.jsonl"
        write_feedback(fb, [record("bad", before=self.bad)])
        check_artifact.add_cases(fb, self.tmp / "cases", L)
        write_feedback(fb, [record("bad", before=self.bad)])
        self.assertEqual(check_artifact.add_cases(fb, self.tmp / "cases", L), [("2026-01-10-01", False, [])])

    def test_missing_file_is_reported_and_kept_in_the_case(self):
        fb = self.tmp / "fb.jsonl"
        gone = str(self.tmp / "gone.html")
        write_feedback(fb, [record("bad", before=gone, after=self.good)])
        self.assertEqual(check_artifact.add_cases(fb, self.tmp / "cases", L), [("2026-01-10-01", True, [gone])])
        self.assertEqual(self.pages("2026-01-10-01"), {"after.html": "unrated"})

    def test_rewriting_the_feedback_keeps_its_file_mode(self):
        fb = self.tmp / "fb.jsonl"
        write_feedback(fb, [record("bad", before=self.bad)])
        fb.chmod(0o644)
        check_artifact.add_cases(fb, self.tmp / "cases", L)
        self.assertEqual(fb.stat().st_mode & 0o777, 0o644)

    def test_case_records_scores_at_creation(self):
        fb = self.tmp / "fb.jsonl"
        write_feedback(fb, [record("bad", before=self.bad)])
        check_artifact.add_cases(fb, self.tmp / "cases", L)
        case = json.loads((self.tmp / "cases" / "2026-01-10-01" / "case.json").read_text(encoding="utf-8"))
        self.assertLess(case["pages"][0]["scores_at_creation"]["readability"], 100)
        self.assertIsNone(case["rules"])
        self.assertEqual(case["feedback"]["quote"], "q")


class Gaps(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def make(self, case_id, rules, pages):
        d = self.tmp / case_id
        d.mkdir()
        for name, label, src in pages:
            (d / name).write_text((CASES / "labels-without-lines" / src).read_text(encoding="utf-8"), encoding="utf-8")
        case = {"id": case_id, "rules": rules, "pages": [{"file": n, "label": lb} for n, lb, _ in pages]}
        (d / "case.json").write_text(json.dumps(case), encoding="utf-8")

    def keys(self):
        return [g["key"] for g in check_artifact.score_cases([self.tmp], L)["gaps"]]

    def test_page_judged_good_but_failing_a_rule_is_a_gap(self):
        self.make("c", ["shape"], [("p.html", "good", "before.html")])
        self.assertIn("good-low:c/p.html", self.keys())
        self.assertIn("good-rule-fail:c/p.html:shape", self.keys())

    def test_page_judged_bad_but_passing_its_rule_is_a_gap(self):
        self.make("c", ["shape"], [("p.html", "bad", "after.html")])
        self.assertEqual(self.keys(), ["bad-high:c/p.html", "bad-rule-pass:c/p.html:shape"])

    def test_rated_case_with_unset_rules_is_reported(self):
        self.make("c", None, [("p.html", "bad", "before.html")])
        self.assertEqual(self.keys(), ["rules-unset:c"])

    def test_empty_rules_means_no_check_covers_the_feedback(self):
        self.make("c", [], [("p.html", "bad", "before.html")])
        self.assertEqual(self.keys(), [])

    def test_unrated_pages_are_scored_but_never_a_gap(self):
        self.make("c", [], [("p.html", "unrated", "before.html")])
        self.assertEqual(self.keys(), [])

    def test_compare_fails_only_on_gaps_that_were_not_there_before(self):
        self.make("c", ["shape"], [("p.html", "good", "before.html")])
        old = self.tmp.parent / (self.tmp.name + "-old.json")
        run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "--cases", str(self.tmp), *a], capture_output=True, text=True)
        first = run("--json")
        self.assertEqual(first.returncode, 1)
        old.write_text(first.stdout, encoding="utf-8")
        self.assertEqual(run("--compare", str(old)).returncode, 0)
        self.make("d", ["shape"], [("p.html", "good", "before.html")])
        self.assertEqual(run("--compare", str(old)).returncode, 1)


class Readability(unittest.TestCase):
    def test_lead_allows_points_and_meta_lines_up_to_the_limit(self):
        meta = "<p>1 月 10 日時点。</p>" * L["lead"]["meta_max_lines"]
        ok = THEME + "<h1>題</h1>" + meta + "<ul>" + "<li>要点。</li>" * L["lead"]["max_points"] + "</ul>"
        self.assertTrue(check(ok, "lead")["pass"])

    def test_lead_allows_a_topic_sentence_next_to_the_date_line(self):
        topic = "<p>申請の控えを紙からデータに替えると、受付の待ち時間が短くなるか、控えの無くし物が減るかを、窓口 1 か所で 1 週間試した結果。</p>"
        ok = THEME + "<h1>題</h1>" + topic + "<ul><li>要点。</li></ul><p>1 月 10 日時点。</p>"
        self.assertTrue(check(ok, "lead")["pass"])

    def test_lead_rejects_more_other_sentences_than_the_limit(self):
        ng = THEME + "<h1>題</h1>" + "<p>1 月 10 日時点。</p>" * (L["lead"]["meta_max_lines"] + 1) + "<ul><li>要点。</li></ul>"
        self.assertFalse(check(ng, "lead")["pass"])

    def test_lead_rejects_another_sentence_over_the_limit(self):
        ng = THEME + "<h1>題</h1><p>" + "あ" * (L["lead"]["meta_max_chars"] + 1) + "</p><ul><li>要点。</li></ul>"
        self.assertFalse(check(ng, "lead")["pass"])

    def test_lead_rejects_more_points_than_the_limit(self):
        ng = THEME + "<h1>題</h1><ul>" + "<li>要点。</li>" * (L["lead"]["max_points"] + 1) + "</ul>"
        self.assertFalse(check(ng, "lead")["pass"])

    def test_lead_rejects_too_many_sentences_in_one_point(self):
        ng = THEME + "<h1>題</h1><ul><li>" + "文。" * (L["lead"]["point_max_sentences"] + 1) + "</li></ul>"
        self.assertFalse(check(ng, "lead")["pass"])

    def test_table_of_contents_is_not_counted_as_lead(self):
        toc = THEME + "<h1>題</h1><ul><li>結論。</li></ul><ol>" + '<li><a href="#s">節</a></li>' * 6 + "</ol>"
        self.assertTrue(check(toc, "lead")["pass"])

    def test_section_prose_over_limit_fails(self):
        ng = page("<h2>節</h2><figure><table><tr><td>a</td></tr></table></figure><p>" + "あ" * (L["section-prose"]["max_chars"] + 1) + "</p>")
        self.assertFalse(check(ng, "section-prose")["pass"])

    def test_text_in_closed_details_is_not_counted(self):
        ok = page("<h2>節</h2><figure><svg viewBox='0 0 100 50'></svg></figure><details><summary>根拠</summary><p>"
                  + "あ" * (L["page-prose"]["max_chars"] + 1) + "</p></details>")
        self.assertTrue(check(ok, "section-prose")["pass"])
        self.assertTrue(check(ok, "page-prose")["pass"])

    def test_long_section_without_figure_fails(self):
        ng = page("<h2>節</h2><p>" + "あ" * (L["figure-first"]["needs_figure_over"] + 1) + "</p>")
        self.assertFalse(check(ng, "figure-first")["pass"])

    def test_prose_before_first_figure_fails(self):
        ng = page("<h2>節</h2><p>" + "あ" * (L["figure-first"]["before_figure_max"] + 1) + "</p><figure><table><tr><td>a</td></tr></table></figure>")
        self.assertFalse(check(ng, "figure-first")["pass"])

    def test_div_figure_is_not_counted_as_figure(self):
        ng = page('<h2>節</h2><div class="fig"><p>' + "あ" * (L["figure-first"]["needs_figure_over"] + 1) + "</p></div>")
        self.assertFalse(check(ng, "figure-first")["pass"])

    def test_caption_with_too_many_sentences_fails(self):
        text = "文。" * (L["caption"]["max_sentences"] + 1)
        ng = page(f"<h2>節</h2><figure><svg viewBox='0 0 100 50'></svg><figcaption>{text}</figcaption></figure>")
        self.assertFalse(check(ng, "caption")["pass"])

    def test_bullet_with_too_many_sentences_fails(self):
        text = "文。" * (L["bullet"]["max_sentences"] + 1)
        ng = page(f"<h2>節</h2><ul><li>{text}</li></ul>")
        self.assertFalse(check(ng, "bullet")["pass"])

    def test_decimal_version_is_not_a_sentence_end(self):
        ok = page("<h2>節</h2><ul><li>版 8.7.0 を待つ。</li></ul>")
        self.assertTrue(check(ok, "bullet")["pass"])

    def test_table_cell_with_too_many_sentences_fails(self):
        text = "文。" * (L["cell"]["max_sentences"] + 1)
        ng = page(f"<h2>節</h2><figure><div class='scroll'><table><tr><td>{text}</td></tr></table></div></figure>")
        self.assertFalse(check(ng, "cell")["pass"])

    def test_same_wording_in_lead_and_body_fails(self):
        s = ("キューに移すと送るまでの遅れが一時間からほぼ零になる" * 3)[:L["repeat"]["min_chars"]]
        ng = THEME + f"<h1>題</h1><ul><li>{s}。</li></ul><h2>節</h2><p>{s}。</p>"
        self.assertFalse(check(ng, "repeat")["pass"])

    def test_labels_without_lines_fail(self):
        chips = "".join(f'<span class="tag">部品{i}</span>' for i in range(L["shape"]["chips_min"]))
        ng = page(f"<h2>節</h2><div>{chips}</div>")
        self.assertFalse(check(ng, "shape")["pass"])

    def test_labels_next_to_a_drawn_diagram_pass(self):
        chips = "".join(f'<span class="tag">部品{i}</span>' for i in range(L["shape"]["chips_min"]))
        ok = page(f"<h2>節</h2><figure><div class='scroll'><svg viewBox='0 0 600 200'></svg></div></figure><div>{chips}</div>")
        self.assertTrue(check(ok, "shape")["pass"])

    def test_flow_written_with_arrows_fails(self):
        steps = [f"段{i}" for i in range(L["shape"]["arrows_min"] + 1)]
        ng = page("<h2>節</h2><p>" + " → ".join(steps) + "</p>")
        self.assertFalse(check(ng, "shape")["pass"])


HLJS = ('<script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/highlight.min.js"></script>'
        '<script>hljs.highlightAll();</script>')
HLJS_CSS = THEME.replace(".scroll {", ".hljs-keyword { color: var(--fg); } .scroll {")


def card(n, code, lang="language-ts"):
    head = f'<div class="code-head"><span class="num">{n}</span>置き場所 {n}</div>' if n else ""
    return f'<figure class="code-card">{head}<pre><code class="{lang}">{code}</code></pre></figure>'


def badges(*ns):
    return "<figure><svg viewBox='0 0 100 50'>" + "".join(
        f'<circle class="d-num"/><text class="d-numtext">{n}</text>' for n in ns) + "</svg></figure>"


class Code(unittest.TestCase):
    def test_page_without_code_is_not_scored_by_code_checks(self):
        html = page("<h2>節</h2><p>文。</p>")
        out = check_artifact.run(html)
        for cid in ("code-block", "code-color", "code-number"):
            self.assertIsNone(check(html, cid)["ratio"])
        self.assertEqual(out["scores"]["readability"], 100)

    def test_several_code_blocks_in_one_figure_without_headings_fail(self):
        ng = page("<h2>節</h2><figure><pre><code>a()</code></pre><pre><code>b()</code></pre></figure>")
        self.assertFalse(check(ng, "code-block")["pass"])

    def test_one_card_per_code_block_with_a_heading_passes(self):
        ok = page("<h2>節</h2>" + card(1, "a()") + card(2, "b()"))
        self.assertTrue(check(ok, "code-block")["pass"])

    def test_code_blocks_back_to_back_in_a_section_fail(self):
        ng = page("<section><h2>節</h2><pre><code>a()</code></pre><pre><code>b()</code></pre></section>")
        self.assertFalse(check(ng, "code-block")["pass"])

    def test_code_without_language_class_or_highlighter_fails(self):
        ng = page("<h2>節</h2><pre><code>a()</code></pre>")
        self.assertFalse(check(ng, "code-color")["pass"])

    def test_language_class_highlighter_and_token_colors_pass(self):
        ok = HLJS_CSS + LEAD + "<h2>節</h2>" + card(None, "a()") + HLJS
        self.assertTrue(check(ok, "code-color")["pass"])

    def test_highlighter_loaded_but_never_called_fails(self):
        ng = HLJS_CSS + LEAD + "<h2>節</h2>" + card(None, "a()") + HLJS.replace("hljs.highlightAll();", "")
        self.assertFalse(check(ng, "code-color")["pass"])

    def test_command_and_output_in_plain_pre_are_not_code(self):
        ok = page("<h2>節</h2><pre>$ make test</pre><pre>ok 12 tests</pre>")
        self.assertIsNone(check(ok, "code-block")["ratio"])

    def test_plain_pre_and_nohighlight_are_not_colored(self):
        ok = page('<h2>節</h2><pre>$ make test</pre><pre><code class="nohighlight">ok</code></pre>')
        self.assertIsNone(check(ok, "code-color")["ratio"])

    def test_mermaid_is_not_code(self):
        ok = page('<h2>節</h2><pre class="mermaid">flowchart LR; a-->b</pre><pre class="mermaid">flowchart LR; c-->d</pre>')
        self.assertIsNone(check(ok, "code-block")["ratio"])
        self.assertIsNone(check(ok, "code-color")["ratio"])

    def test_numbers_on_code_and_figure_must_match(self):
        ok = page("<h2>節</h2>" + badges(1, 2) + card(1, "a()") + card(2, "b()"))
        ng = page("<h2>節</h2>" + badges(1, 2, 3) + card(1, "a()") + card(2, "b()"))
        self.assertTrue(check(ok, "code-number")["pass"])
        self.assertFalse(check(ng, "code-number")["pass"])

    def test_numbered_code_without_badges_in_the_figure_fails(self):
        ng = page("<h2>節</h2><figure><svg viewBox='0 0 100 50'></svg></figure>" + card(1, "a()"))
        self.assertFalse(check(ng, "code-number")["pass"])

    def test_figure_numbers_without_numbered_code_are_not_checked(self):
        ok = page("<h2>節</h2>" + badges(1, 2) + card(None, "a()"))
        self.assertIsNone(check(ok, "code-number")["ratio"])


def shot_row(marks, rows):
    """1 行の figure: 画像の上の番号付きの枠と、同じ番号の表"""
    return ('<figure><div class="shot"><img src="data:image/png;base64,AA" alt="画面">'
            + "".join(f'<span class="mark"><span class="num">{n}</span></span>' for n in marks)
            + '</div><div class="scroll"><table><tbody>'
            + "".join(f'<tr><td><span class="num">{n}</span></td><td>部品 {n}</td></tr>' for n in rows)
            + "</tbody></table></div></figure>")


class ImageNumber(unittest.TestCase):
    def test_same_numbers_on_image_and_table_pass(self):
        ok = page("<h2>節</h2>" + shot_row([1, 2], [1, 2]))
        self.assertTrue(check(ok, "image-number")["pass"])

    def test_number_only_on_one_side_fails(self):
        self.assertFalse(check(page("<h2>節</h2>" + shot_row([1, 2, 3], [1, 2])), "image-number")["pass"])
        self.assertFalse(check(page("<h2>節</h2>" + shot_row([1], [1, 2])), "image-number")["pass"])

    def test_one_part_marked_several_times_on_the_image_passes(self):
        ok = page("<h2>節</h2>" + shot_row([1, 2, 2, 2], [1, 2]))
        self.assertTrue(check(ok, "image-number")["pass"])

    def test_numbers_are_compared_within_each_row(self):
        ng = page("<h2>節</h2>" + shot_row([1, 2], [1]) + shot_row([1], [1, 2]))
        self.assertFalse(check(ng, "image-number")["pass"])

    def test_page_without_numbered_images_is_not_scored(self):
        ok = page('<h2>節</h2><figure><img src="data:image/png;base64,AA" alt="画面"><figcaption>画面。</figcaption></figure>')
        self.assertIsNone(check(ok, "image-number")["ratio"])


S = L["svg-space"]
MARKER = ('<defs><marker id="m" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
          'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z"/></marker></defs>')


def svg(body, view="0 0 400 200"):
    return page(f'<h2>節</h2><figure><div class="scroll"><svg viewBox="{view}" role="img">{MARKER}{body}</svg></div></figure>')


def box(x, y, extra=""):
    return f'<rect x="{x}" y="{y}" width="80" height="30" fill="none" stroke="var(--fg)" {extra}/>'


def arrow(points):
    return f'<polyline points="{points}" fill="none" stroke="var(--fg)" marker-end="url(#m)"/>'


class SvgSpace(unittest.TestCase):
    def test_outline_closer_than_the_limit_to_the_edge_fails(self):
        e = S["edge_min"]
        self.assertFalse(check(svg(f'<rect x="{e - 1}" y="20" width="50" height="20" fill="var(--fg)"/>'), "svg-space")["pass"])
        self.assertTrue(check(svg(f'<rect x="{e}" y="20" width="50" height="20" fill="var(--fg)"/>'), "svg-space")["pass"])

    def test_background_filling_the_whole_view_is_not_the_outline(self):
        bg = '<rect x="0" y="0" width="400" height="200" fill="var(--bg)"/>'
        self.assertTrue(check(svg(bg + box(20, 20)), "svg-space")["pass"])

    def test_stroke_from_css_and_text_count_toward_the_outline(self):
        e = S["edge_min"]
        wide = THEME.replace(".scroll {", ".n { stroke: var(--fg); stroke-width: 4; } .scroll {")
        ng = svg(f'<rect x="{e}" y="20" width="50" height="20" fill="none" class="n"/>').replace(THEME, wide)
        self.assertFalse(check(ng, "svg-space")["pass"])
        text = f'<text x="{400 - e}" y="100" font-size="13" text-anchor="end">あいう</text>'
        self.assertTrue(check(svg(text), "svg-space")["pass"])
        self.assertFalse(check(svg(text.replace('text-anchor="end"', 'text-anchor="middle"')), "svg-space")["pass"])

    def test_arrow_passing_close_to_a_box_in_between_fails(self):
        g = S["node_gap_min"]
        ends = box(20, 20) + box(20, 150) + arrow("60,50 60,148")
        self.assertFalse(check(svg(ends + box(61 + g - 1, 85)), "svg-space")["pass"])
        self.assertTrue(check(svg(ends + box(61 + g, 85)), "svg-space")["pass"])

    def test_bent_arrow_needs_a_long_final_straight_run(self):
        r = S["final_run_min"]
        ends = box(20, 20) + box(220, 150)
        self.assertFalse(check(svg(ends + arrow(f"60,50 60,{148 - r + 4} 260,{148 - r + 4} 260,148")), "svg-space")["pass"])
        self.assertTrue(check(svg(ends + arrow(f"60,50 60,{148 - r} 260,{148 - r} 260,148")), "svg-space")["pass"])

    def test_arrow_may_cross_the_frame_of_a_group(self):
        group = '<rect x="12" y="12" width="200" height="80" fill="none" stroke="var(--fg)" stroke-dasharray="6 4"/>'
        self.assertTrue(check(svg(group + box(20, 20) + box(20, 150) + arrow("60,148 60,52")), "svg-space")["pass"])

    def test_shapes_it_cannot_measure_are_left_out(self):
        curve = '<path d="M0,0 C50,0 50,100 100,100" stroke="var(--fg)" fill="none"/>'
        tspan = '<text x="0" y="10"><tspan>あ</tspan></text>'
        turned = '<g transform="rotate(10)"><rect x="0" y="0" width="10" height="10" fill="var(--fg)"/></g>'
        nested = '<svg x="0" y="0" viewBox="0 0 10 10"><rect width="10" height="10" fill="var(--fg)"/></svg>'
        for body in (curve, tspan, turned, nested, '<path d="" stroke="var(--fg)"/>'):
            self.assertIsNone(check(svg(body), "svg-space")["ratio"], body)

    def test_svg_outside_a_figure_is_not_checked(self):
        icon = page('<h2>節</h2><p><svg viewBox="0 0 16 16"><rect width="16" height="16" fill="var(--fg)"/></svg> 文。</p>')
        self.assertIsNone(check(icon, "svg-space")["ratio"])


class Publish(unittest.TestCase):
    def test_complete_document_starting_with_doctype_passes_skeleton(self):
        ok = THEME.replace("<!DOCTYPE html>\n", '<!DOCTYPE html>\n<!-- 説明 -->\n<html lang="ja"><head><meta charset="utf-8">')
        self.assertTrue(check(ok + "</head><body>" + LEAD + "</body></html>", "skeleton")["pass"])

    def test_page_without_doctype_title_or_style_fails_skeleton(self):
        no_title = THEME.replace("<title>t</title>", "")
        for ng in [THEME.replace("<!DOCTYPE html>\n", "") + LEAD, no_title + LEAD,
                   no_title + LEAD + '<svg viewBox="0 0 10 10"><title>図の名前</title></svg>',
                   "<!DOCTYPE html><title>t</title>" + LEAD]:
            with self.subTest(ng=ng[:40]):
                self.assertFalse(check(ng, "skeleton")["pass"])

    def test_missing_dark_attribute_block_fails(self):
        ng = THEME.replace(':root[data-theme="dark"] { --bg: #111; --fg: #eee; color-scheme: dark; }', "") + LEAD
        self.assertFalse(check(ng, "theme")["pass"])

    def test_token_defined_only_in_dark_fails(self):
        ng = THEME.replace(':root[data-theme="dark"] { --bg: #111;', ':root[data-theme="dark"] { --extra: #f00; --bg: #111;') + LEAD
        self.assertFalse(check(ng, "theme")["pass"])

    def test_color_literal_outside_root_fails(self):
        ng = THEME.replace(".scroll {", ".x { color: #ff0000; } .scroll {") + LEAD
        self.assertFalse(check(ng, "color-literal")["pass"])

    def test_svg_fill_literal_fails_and_variable_passes(self):
        ng = page('<h2>節</h2><figure><svg viewBox="0 0 100 50"><rect fill="#123456"/></svg></figure>')
        ok = page('<h2>節</h2><figure><svg viewBox="0 0 100 50"><rect fill="var(--fg)"/></svg></figure>')
        self.assertFalse(check(ng, "color-literal")["pass"])
        self.assertTrue(check(ok, "color-literal")["pass"])

    def test_external_image_and_script_fail(self):
        ng = page('<img src="https://example.com/a.png"><script src="https://example.com/x.js"></script>')
        self.assertFalse(check(ng, "external")["pass"])

    def test_allowed_font_and_cdn_pass(self):
        ok = page('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">'
                  '<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>')
        self.assertTrue(check(ok, "external")["pass"])

    def test_wide_svg_outside_scroll_box_fails(self):
        wide = L["scroll-box"]["svg_max_width"] + 1
        ng = page(f'<h2>節</h2><figure><svg viewBox="0 0 {wide} 200"></svg></figure>')
        ok = page(f'<h2>節</h2><figure><div class="scroll"><svg viewBox="0 0 {wide} 200"></svg></div></figure>')
        self.assertFalse(check(ng, "scroll-box")["pass"])
        self.assertTrue(check(ok, "scroll-box")["pass"])


if __name__ == "__main__":
    unittest.main()
