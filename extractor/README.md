# extractor/

The two RAP extractor scripts these skills are built on. Python 3.9+, standard library only.

| File | What it is |
|---|---|
| `extract_pega_rap.py` | The **fixed** extractor. Byte-identical to `skills/pega-ui-foundation/scripts/extract_pega_rap.py`, which is the copy the pipeline actually runs. Fixes: access-group role lists (`pyUserRoles`), stale-count value lists, java-value attributes, `extraction_audit.json`, quarantine of bad records. |
| `extract_pega_rap.orig.py` | The **original** extractor, kept only as the reference the fixed one was diffed against (every record decodes identically except the three documented repairs). Do not run it in the pipeline. |

Usage: `python -I extract_pega_rap.py <rap_folder> <output_folder>`. Jars are found by content, so the folder may hold the unzipped RAP,
nested zips or renamed jars. Output: one XML file per rule under `other/`, `decision_tables/` and `decision_trees/`, the schema XML under
`schema_xml/`, plus `manifest.csv` and `extraction_audit.json`.

Put only the RAP files in `<rap_folder>`. Extra copies of the jars there are found too, and every rule is then written twice.

If you change the extractor, change `skills/pega-ui-foundation/scripts/extract_pega_rap.py` and copy it here, so the two never drift.
