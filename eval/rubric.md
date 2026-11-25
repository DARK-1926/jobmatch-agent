# Match explanation rubric (used by the LLM judge and by the human spot-check)

Score one match explanation (the reasons, dealbreakers and missing skills for one job) against the user request and the job text. Give each criterion an integer from 1 to 5.

## relevance
Do the reasons explain why this job fits *this* request?
- 5: every reason ties a part of the request to the job.
- 3: some reasons are generic ("great company").
- 1: the reasons have nothing to do with the request.

## specificity
Are the reasons concrete (named skills, tasks, location, contract type) rather than vague?
- 5: all concrete.
- 3: a mix of concrete and vague.
- 1: only vague praise.

## no_hallucination
Is every claim supported by the job text? Missing skills and dealbreakers count too.
- 5: nothing unsupported.
- 3: one claim is unsupported or exaggerated.
- 1: several invented facts.

Return JSON: `{"relevance": n, "specificity": n, "no_hallucination": n, "comment": "one short sentence"}`
