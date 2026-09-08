## License Review Notes

> ⚠️ **The previous revision of this file was wrong on the central fact.** It recorded the project as **MIT-licensed**. It is not, and as far as the repository history shows it never was: the root [`LICENSE`](../LICENSE) is the **Apache License 2.0** (201 lines, standard text), and the README has carried an Apache-2.0 badge throughout. A license note asserting the wrong license is worse than no note, so the original findings are replaced rather than annotated.

- **Date of Review:** 2026-09-07 (supersedes the 2024-06-09 entry)
- **File reviewed:** [`LICENSE`](../LICENSE) at the repository root.
- **License Type:** **Apache License 2.0**
- **Note on `docs/LICENSE`:** this path no longer holds a license text. It is a 3-line pointer to the root file. The earlier review named `docs/LICENSE` as the reviewed artefact, which is why it is worth stating plainly where the real text lives.
- **Companion file:** [`NOTICE`](../NOTICE) at the root — Apache 2.0 §4(d) gives it contractual weight, so it must be shipped with any redistribution and kept current when attribution changes.

### Review findings

- **Accuracy:** The text matches the canonical Apache License 2.0.
- **Completeness:** Complete, including the appendix and the copyright boilerplate.
- **Clarity:** Apache 2.0 is unambiguous and widely accepted. Relative to MIT it additionally grants an express patent licence and requires that modified files be marked and that the `NOTICE` file be propagated.

### Required updates

None to the license text itself.

**Open item, outside this file's scope:** third-party model and dataset licensing is *not* covered by this review. The project loads Hugging Face models (Qwen, SigLIP, CLIP, Jina, a cross-encoder, XTTS) and ingests catalogue metadata from third-party APIs, each under its own terms — several of which are more restrictive than Apache 2.0. That inventory has never been compiled, and it, not the project's own license, is where redistribution risk actually sits.
