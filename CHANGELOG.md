# Changelog

## 1.9.0

Guided steps, so people always see what is done and what comes next.

- **Step bar:** account, resume, your visa, questions, proof, result and plan. A finished step gets a check mark, and every step is a button.
  Account, resume and proof can be skipped. A skipped step gets no check mark.
- **After the account:** a new account opens the next step with a short welcome. A returning account goes on where it stopped.
- **Questions:** one topic at a time, with a mark on each answered question and the number that is still open.
- **No dead ends:** the result and the plan say what is missing and have one button that leads there.
- The account keeps which steps are finished. Files are still never saved.

## 1.8.0

A new front door for people who already live with a US visa. Version 1.7.0 is the job market page, which has its own pull request.

- **Home:** a page that tells the story while people scroll: the limits of US visas, what each status allows, and the first step at the end.
- **Find my visa:** account, resume, current visa with its end date, and what the person wants in their own words. The app shows the time
  that is left, groups the visa types with reasons, compares the rights and lists the steps of a switch. The options can be downloaded.
- **Header and footer:** the menu moved from the left side to the top, and every page ends with the same bottom bar. The agreement for the AI is now the
  button "AI help" at the top of each page.
- The overview of the EB-2 NIW check moved from the first page to "For applicants".

## 1.6.0

The data pipeline, from the official pages to the numbers about its use.

- **Rule updates:** a daily check of the official pages. A change becomes a pull request and goes live only when a person merges it.
- **Data quality checks:** a missing or impossible date, a link to another site or an outdated source stops the update. Every rule shows when it was last checked.
- **Status page:** "Rule updates" shows each step, when it last ran and what passed, and lets everybody try the checks.
- **Document intake:** scans and photos are read inside the app, files are sorted by type, and duplicates are found. Several files can be added at once.
- **Your history:** results over time. With a PostgreSQL database, applicants can make an account, and delete it with one button.
- **Usage numbers:** which visas are checked and what is missing most often, without any personal detail.

## 1.5.0

- **Guardrails switch:** on the evidence check, a switch turns the guardrails off and on for made-up candidates. A table shows
  what changes. Real files are always protected, the result carries a warning, and the review log says when the guardrails were off.
- **Trick demo:** a made-up candidate whose files hold hidden orders, hidden proof and personal details.

## 1.4.0

- **Simple and Professional:** a switch at the top of every page. Simple shows the result, the gaps and the next step.
  Professional adds points, sources, matches and the tests of the app. Results and warnings are the same in both.
- **Easier screens:** numbered steps on the overview, a progress bar in the profile, and a link to the next page after each step.
- **Learning:** a new part of the menu with three pages for new users: the idea, the problem it solves and how to use the app.

## 1.3.0

Security for the AI agents. Each part has its own branch: `hidden-instruction-protection`, `hide-personal-details`, `reviewer-sign-in` and `red-team-page`.

- **Hidden instructions:** text that a person cannot see is left out of PDF and Word files, and orders to the AI are kept away from it.
  The reviewer sees what was found, and the log counts it.
- **Personal details:** birth date, address, contact details, passport and other numbers are replaced with markers before the AI reads anything.
  The candidate's name stays readable.
- **Reviewer sign-in:** attorney, HR and auditor have different rights. Every decision carries the signed-in person.
- **Red team:** a page that runs 22 attacks live and shows which were blocked.

## 1.2.0

New part of the menu, "For employers and law firms". The pages for applicants work as in 1.1.0.

- **Evidence check:** every resume claim is marked as proven, weak or missing, next to the official text.
- **Visa comparison:** a separate match score for EB-2 NIW, EB-1A and O-1A, and apart from them one combined score.
- **Reviewer:** a person approves or corrects each finding. Every step goes into a log that shows later changes.
- **Accuracy test:** the check runs on 20 made-up candidates with known answers.
- "Your documents" has a third kind, "My own statement or plan", which never counts as proof of an achievement.

## 1.1.0

- New page "Visa types" with EB-1A, EB-1B, EB-1C, EB-2 with a job offer, EB-3 (skilled worker, professional, other worker),
  O-1A, O-1B (arts, film and television), H-1B, L-1A and L-1B, next to EB-2 NIW.
- Each one has its facts, a checklist from the regulations, the next steps, the waiting line, official links and a download.
- "Ask about the rules" can search one visa type or all of them.
- The EB-2 NIW questions, rules and results are the same as in 1.0.0. Saved answers keep working.

## 1.0.0

- EB-2 NIW profile check with documents, assessment and plan.
