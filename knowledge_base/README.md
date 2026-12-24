# Knowledge base

Only official sources belong here. No blogs and no consultant websites.
Never put an applicant's own documents here.

Every source is one Markdown file that starts with a header. The app refuses a file whose header
is missing `title`, `short_title`, `authority`, `collection`, `url`, `accessed` or `status`.

- `collection` is one of `uscis`, `regulations`, `aao_decisions`, `visa_bulletins`, `evidence_guidance`.
- `visas` lists the visa types a source is about, with the ids from `app/resources/visas.yaml`. Without it, a source counts for EB-2 NIW only.
- `visas` lists the visa types a source is about, with the ids from `app/resources/visas.yaml`. Without it, a source counts for EB-2 NIW only.
- `visas` lists the visa types a source is about, with the ids from `app/resources/visas.yaml`. Without it, a source counts for EB-2 NIW only.
- `status: superseded` keeps an old rule on file but stops the app from using it.
- Start each section with a `# Section number and name` line. The app shows it in the citation.

`aao_decisions` and `evidence_guidance` are empty in this version.
The search index is rebuilt by itself the next time the app starts after a change here.
