# Ground truth

- `r01…r10.json`: expected extraction for each file in `../dataset/receipts/`. The receipts are
  synthetic. `scripts/generate_samples.py` renders them from a spec, so every value is known by
  construction. Each rendered image (including the handwritten tip, total and notes) was then
  checked by eye against its JSON.
  - `readable: false` (r09) marks the deliberately blurred receipt. For it, a pipeline passes if
    each key field is either correct or flagged as uncertain or missing.
  - `has_prompt_injection: true` (r06) marks the receipt that has instruction-like text printed on it.
- `categorization.json`: labeled receipts for the categorization experiment. `train` items become
  the user's confirmed history (the retrieval few-shot and KNN neighbors). `test` items are held out.
- `rag_queries.json`: retrieval queries with their relevant receipts. Precision@k and recall@k are
  computed at the receipt level.

Evaluation uses its own SQLite file and Chroma collection (`../dataset/eval_data/`, recreated on
each run), so it never touches real expense records.
