# Final artifact status

Completed on 13 November 2026 from actual saved Habitat runs. The authoritative deliverables are report.docx, report.pdf, slides.pptx and slides.pdf in the project deliverables/output directory. No result values were fabricated.

## Final structure and verification

- Report: six pages total. Pages 1–5 are the main text, including figures and tables; page 6 contains references and the contribution/AI-use appendix. The main text is below the six-page maximum.
- Presentation: eleven slides, consisting of ten core slides plus one appendix. All eleven have Chinese speaker notes. Core notes suggest approximately 7 minutes 45 seconds, with the appendix available for questions or the longer schedule.
- Every report page and every final PDF slide was individually visually inspected. Final mapped trajectory figures are included; episode 71 has one clean x-axis tick.
- The PPTX passed package integrity, layout, native table ownership, native chart/workbook, font policy and Artifact Tool import checks. It contains four editable native tables and two editable native bar charts with embedded data workbooks.
- Arial is used so the native artifact preview and bundled LibreOffice PDF conversion agree. Plus signs, confidence intervals, chart labels and figure legends were checked in the final PDF. Native Microsoft PowerPoint was not opened.
- artifact_qa.json records final file sizes, SHA256 values, counts and QA scope. The slide finalizer receipt is retained privately in build/slides_v3.validation.json; the published slides.pptx has exactly that validated SHA256.

The report clearly discloses substantial OpenAI Codex assistance. Student identities and individual contributions were not supplied and are not invented. The team must complete its own truthful contribution declaration before submission. The handbook's conflicting talk durations are also recorded.

## Evidence used

The builders consume the real results/test/analysis/summary.json, selected_cases.json, frozen configuration, environment manifest and verified context. There are 150 test episodes for each of baseline, recovery, no-commitment ablation and oracle, totaling 600 rows. Three test lists each contain 50 episodes. The selected controller uses a 90-degree turn and eight committed forward steps, chosen only on 30 development episodes before the formal test.

Full-precision metrics remain in the raw and analysis files. Editable slide chart data is rounded to one decimal, matching its displayed labels. Confidence intervals and displayed table values are derived directly from the analysis JSON. The report limits deterministic rerun verification to all 50 test_a episodes for each primary method and ten metrics at absolute tolerance 1e-8.

## Builder files and local rebuild

- assemble_data.py derives artifact_data.json from the analysis and artifact_context.json.
- build_report.py creates DOCX using python-docx.
- build_slides.mjs creates PPTX using @oai/artifact-tool, renders PNG previews and runs the first-party finalizer.

These artifact builders target the local Codex workspace and bundled runtime, independently of the Linux experiment environment. Current workspace: /Users/leyiwu/Documents/Codex/2026-11-12/ni. To relocate authoring, update workspace/runtime constants in the builders and selected_config_path in artifact_context.json; then reassemble data so figure paths match the new workspace.

From that workspace:

```sh
/Users/leyiwu/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 work/habitat_project/artifacts/assemble_data.py --analysis work/habitat_project/results/test/analysis
/Users/leyiwu/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 work/habitat_project/artifacts/build_report.py
SLIDES_FILENAME=slides_revision.pptx /Users/leyiwu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node work/habitat_project/artifacts/build_slides.mjs
```

The PPTX finalizer refuses to overwrite an existing final file or receipt; choose a fresh revision name. After validation, rename/copy the verified revision to slides.pptx without modifying its bytes. Render DOCX with the document skill's render_docx.py --emit_pdf, and convert PPTX to PDF with bundled LibreOffice. Inspect every page after any content/layout change before publishing PDFs.

## Private QA assets

build/ contains intermediate revisions, receipts and rendered previews and is excluded from submission. Final report previews are build/report_final_render/page-1.png through page-6.png; final slide PDF previews are build/slides_final_pdf-01.png through slides_final_pdf-11.png. Superseded PPTX versions were removed from public outputs, and the stale report page-7 preview was removed. There is no node_modules symlink in this directory.
