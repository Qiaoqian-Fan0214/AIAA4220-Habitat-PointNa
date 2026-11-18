"""Build the course report from verified artifact_data.json, never mock values."""
import json
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parents[1] / "outputs/habitat_project"
DATA = Path(__file__).parent / "artifact_data.json"


def build(d):
    assert d["verified_real_results"] is True
    OUT.mkdir(parents=True, exist_ok=True)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    sec.top_margin = sec.bottom_margin = Inches(.68)
    sec.left_margin = sec.right_margin = Inches(.72)
    sec.footer_distance = Inches(.3)
    for name in ["Normal", "Body Text", "Title", "Subtitle", "Heading 1", "Heading 2", "Caption"]:
        s=doc.styles[name]; s.font.name="Arial"; s.font.color.rgb=RGBColor(0,0,0)
        s.font.size=Pt(10.5)
        s.paragraph_format.space_after=Pt(6)
        s.paragraph_format.line_spacing=1.08
    doc.styles["Title"].font.size=Pt(21)
    doc.styles["Title"].font.bold=True
    doc.styles["Heading 1"].font.size=Pt(13)
    doc.styles["Heading 2"].font.size=Pt(11)
    for name in ["Heading 1", "Heading 2"]:
        doc.styles[name].font.bold=True
        doc.styles[name].paragraph_format.space_before=Pt(8)
        doc.styles[name].paragraph_format.keep_with_next=True
    doc.styles["Caption"].font.size=Pt(9)
    doc.styles["Caption"].font.italic=True
    fp=sec.footer.paragraphs[0]; fp.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=fp.add_run(); fld=OxmlElement("w:fldSimple"); fld.set(qn("w:instr"),"PAGE"); r._r.append(fld)
    def p(t,style=None): return doc.add_paragraph(t,style)
    def h(t): return doc.add_heading(t,1)
    def page(): doc.add_page_break()
    def figure(path,caption,width=6.7):
        path=Path(path)
        assert path.exists(),path
        r=p(""); r.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r.paragraph_format.space_after=Pt(3)
        pic=r.add_run().add_picture(str(path),width=Inches(width))
        pic._inline.docPr.set("descr",caption)
        p(caption,"Caption")
    def table(headers, rows, widths=None):
        t=doc.add_table(rows=1,cols=len(headers)); t.alignment=WD_TABLE_ALIGNMENT.CENTER
        t.autofit=False
        for j,x in enumerate(headers):t.rows[0].cells[j].text=str(x)
        for row in rows:
            for j,x in enumerate(row):t.add_row() if False else None
            cells=t.add_row().cells
            for j,x in enumerate(row): cells[j].text=str(x)
        for i,row in enumerate(t.rows):
            for j,c in enumerate(row.cells):
                if widths:c.width=Inches(widths[j])
                c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                tcPr=c._tc.get_or_add_tcPr()
                shd=OxmlElement("w:shd"); shd.set(qn("w:fill"),"17364D" if i==0 else ("F1F5F7" if i%2==0 else "FFFFFF"));tcPr.append(shd)
                borders=OxmlElement("w:tcBorders")
                for edge in ["top","left","bottom","right"]:
                    item=OxmlElement("w:"+edge);item.set(qn("w:val"),"single");item.set(qn("w:sz"),"4");item.set(qn("w:color"),"D9D9D9");borders.append(item)
                tcPr.append(borders)
                mar=OxmlElement("w:tcMar")
                for edge in ["top","left","bottom","right"]:
                    item=OxmlElement("w:"+edge);item.set(qn("w:w"),"75");item.set(qn("w:type"),"dxa");mar.append(item)
                tcPr.append(mar)
                for para in c.paragraphs:
                    para.paragraph_format.space_after=Pt(1);para.paragraph_format.line_spacing=1
                    for run in para.runs:
                        run.font.size=Pt(9);run.font.bold=i==0
                        run.font.color.rgb=RGBColor.from_string("FFFFFF" if i==0 else "000000")
        repeat=OxmlElement("w:tblHeader"); t.rows[0]._tr.get_or_add_trPr().append(repeat)
        p("").paragraph_format.space_after=Pt(0)
        return t

    p("Collision Recovery for Reactive PointNav in Habitat","Title")
    p("AIAA4220 Embodied AI  |  Final Simulation Project  |  Track 5")
    h("Abstract")
    p(d["abstract"])
    h("1 Task and hypothesis")
    p("PointGoal navigation asks an agent to reach a target using its relative distance and bearing. A goal-facing reactive controller can repeatedly attempt a blocked forward action because the target direction does not specify a traversable route. This experiment tests whether a bounded recovery routine improves navigation without a learned policy, a map, depth sensing, or privileged path information.")
    p("The primary hypothesis is that detecting motion stalls and temporarily committing to a detour increases Success weighted by Path Length (SPL) and episode Success. Additional turns and detours can increase action count or reduce path efficiency. The primary comparison is fixed before test evaluation; the oracle and ablation are separate diagnostic conditions.")
    h("2 Baseline and observation boundary")
    p("The baseline follows the handbook exactly. It stops if the PointGoal distance is below 0.2 m. Otherwise, it turns toward the target if the absolute bearing exceeds 15 degrees, and moves forward when aligned. Positive bearing selects a left turn. Actions are STOP, MOVE_FORWARD, TURN_LEFT and TURN_RIGHT. Every episode resets all controller memory.")
    p("Both experimental policies receive only the two-value pointgoal_with_gps_compass observation. They cannot access simulator pose, world-coordinate goals, depth, a top-down map, geodesic actions, or the oracle. Ground-truth positions and collision measurements are collected by the evaluator for metrics and post-hoc visualization only. Habitat provides the task and metric implementation [1, 2].")
    table(["Baseline requirement","Implementation evidence"],d["baseline_evidence"],[2.1,4.5])

    page(); h("3 Collision recovery method")
    p("After a forward action, the controller converts each observed polar goal into an egocentric Cartesian vector. Because forward motion preserves heading in this simulator, the norm of the difference between consecutive vectors estimates planar displacement. Unlike a range-only difference, this detects lateral sliding as movement. The mechanism is a motion-stall proxy rather than ground-truth collision sensing.")
    p("A forward action is classified as blocked when inferred displacement is below 0.03 m. After the selected number of consecutive blocked forwards, the controller enters a finite recovery sequence: turn, attempt a short forward detour, then resume the baseline rule. Detour sides alternate across recovery attempts. A blockage during committed forward motion triggers an opposite turn with twice the initial turn budget. Reaching the stopping radius overrides recovery.")
    table(["Parameter","Frozen value"],d["parameter_rows"],[3.7,2.9])
    h("4 Controlled protocol")
    p(d["protocol_text"])
    p("Development selection maximizes mean SPL, breaking ties by Success and then fewer actions. Test episodes are never used for parameter selection. All methods share complete episodes, start states, targets, action increments, the 500-action limit and the same evaluation code. Test lists are disjoint by the joint scene and episode key. No policy training is performed.")
    table(["Condition","Purpose"],[["Baseline","Required unmodified reactive controller"],["Recovery","Primary comparison with the frozen recovery routine"],["No commitment","Ablation removing only the forward detour commitment"],["Oracle","ShortestPathFollower reference, excluded from policy decisions"]],[1.6,5.0])
    p("SPL is the mean of S × L / max(L, P), where S is episode success, L is the initial geodesic distance and P is actual traveled distance [3]. The evaluator independently reconstructs this metric from recorded positions. Failed episodes remain in every aggregate. Action count includes turns and STOP; collisions and turns with no translation do not directly lengthen P.")

    page(); h("5 Quantitative results")
    p(d["results_lead"])
    table(d["main_table"]["headers"],d["main_table"]["rows"],[1.2,1.5,1.4,1.1,1.4])
    p("Table 1. Episode means on the frozen test lists. Brackets give 95% stratified bootstrap confidence intervals for Success and SPL. Collision and action columns include failures.","Caption")
    figure(d["main_results_figure"],"Figure 1. Paired evaluation of navigation quality and interaction cost. Intervals quantify episode sampling within the fixed test sets.")
    p(d["paired_text"])
    p(d["paired_tradeoff"])
    p("Uncertainty uses 5,000 bootstrap resamples with seed 20261112. Resampling occurs within each of the three test sets and preserves the episode pairing across methods. Pooled estimates weight episodes equally. These intervals describe the selected scenes and episodes; they do not establish generalization to unseen buildings. Scene-level summaries are descriptive.")

    page(); h("6 Behavior and failure analysis")
    p(d["cases_intro"])
    figure(d["trajectory_figure"],"Figure 2. Deterministically selected paired trajectories with identical start and target. Maps or world coordinates are used only for this analysis.",width=6.2)
    for c in d["case_texts"]:p(c)
    p(d["collision_text"])

    page(); h("7 Ablation and interpretation")
    p(d["ablation_text"])
    table(d["set_table"]["headers"],d["set_table"]["rows"],[1.1,1.2,1.3,1.4,1.6])
    p("Table 2. Per-set results preserve the three-list evaluation required by the course. Sets are disjoint episode samples, not independent training seeds.","Caption")
    h("8 Limitations")
    p("A local recovery controller is not a complete planner. It can revisit the same obstacle, choose an unhelpful detour side, or fail in layouts requiring a long excursion away from the target. PointGoal-based stall detection depends on accurate odometry and on forward actions preserving heading. Thresholds selected in these simulated scenes may not transfer to sensor noise, different motion increments or real robots.")
    p("The test dataset contains a limited collection of scenes. Episode-level uncertainty does not measure variability across an open population of buildings. The oracle receives privileged navigation information and is reported only as a reference. No claim is made about learned navigation, sim-to-real transfer, or generalization beyond the evaluated task distribution.")
    h("9 Reproducibility and conclusion")
    p(d["environment_text"])
    p(d["reproducibility_text"])
    p(d["conclusion"])

    page(); h("10 Follow-up experiment on slow motion")
    p("Castle episode 142 exposed a weakness in the stall detector. The last three forward moves before its first recovery covered 2.0, 1.8 and 1.8 cm. The original controller treated each move as a blockage and diverted at action 15. Yet the baseline could keep sliding toward the goal.")
    h("One change to the trigger")
    p("We kept the turn angle, eight-step detour and stopping rule fixed. The follow-up controller triggers after three nearly stationary forward actions (at most 1 mm each). For other slow forward moves (under 3 cm each), it examines six consecutive moves and triggers when their net translation is under 3 cm. A turn or a full forward move resets this history.")
    p("We fixed this rule before its development run and fresh evaluation. On the original 30 development episodes, the six-step check completed 27 tasks and scored 0.852 SPL. Original recovery completed 29 and scored 0.886. We also tested the fixed rule on the remaining 150 official test episodes, balanced across the same two scenes. Keys and start/rotation/goal tuples were disjoint from the original development and test lists. All three methods received the same 500-action budget.")
    table(["Policy","Goals reached","Mean SPL","Collisions","Actions"],d["followup_rows"],[1.6,1.3,1.1,1.3,1.3])
    p("Table 3. Follow-up on 150 previously unused episodes. The two cost columns are means per episode, including timeouts.","Caption")
    p(d["followup_effect"]+" The six-step check lost two tasks that original recovery completed and rescued none of its eight failures. It also increased mean collisions from 14.1 to 24.2. Uncertainty uses 5,000 paired resamples within three fixed sets of 50 episodes.")
    h("Why the original rule remains the primary method")
    p("In a separate diagnostic replay of the five known original failures, the six-step check solved episode 142 in 52 actions with zero recoveries. The other four still timed out. Episode 142 motivated the change, so that replay illustrates its mechanism. The fresh comparison provides the performance evidence. It supports keeping the original recovery for this project.")
    page(); h("References")
    for r in d["references"]:p(r)
    p("Software and data versions, hashes and exact commands are retained with the project archive. The course handbook defines the environment, controller rules, episode budgets and reporting requirements.")
    h("Contribution and AI use appendix")
    p("Generative AI use")
    p("OpenAI Codex was used substantially for project implementation, environment debugging, experiment orchestration, statistical analysis code, visualization and drafting of this report and the presentation. Reported numerical results were computed from actual saved simulation runs. No successful outcomes, measurements, citations or human contribution records were invented. The repository preserves executable code, raw episode results, configuration and verification records so the claims can be checked.")
    p("Human contribution declaration")
    p("Individual student identities and contribution records have not been provided. Before submission, the team must add an accurate account of each member's work and verify the final report, presentation and code. Every member must be able to explain the complete project, including the observation boundary, recovery logic, test split and statistical analysis. This statement does not attribute AI-produced work to any particular student.")
    p("Presentation timing")
    p("The handbook contains two timing specifications: 8 minutes plus 2 minutes of questions, and 12 minutes plus 3 minutes of questions. The deck supports a compact core presentation. The team should use the instructor's final schedule.")
    doc.core_properties.title="Collision Recovery for Reactive PointNav in Habitat"
    doc.core_properties.subject="AIAA4220 controlled simulation experiment"
    doc.core_properties.author="AIAA4220 project team"
    doc.save(OUT/"report.docx")
    print(OUT/"report.docx")

if __name__=="__main__":build(json.loads(DATA.read_text()))
