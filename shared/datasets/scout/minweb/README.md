SYNTHETIC — NOT REAL PHI

# Scout's frozen mini web (grading corpus)

A fixed set of 31 made-up web pages that Scout searches and reads in grading mode (`--minweb`). Every page is fictional, written for this portfolio project, and contains no real data. Addresses use the reserved `.test` domain (for example `cms.gov.minweb.test`), so none of them can exist on the internet. Scout grades a source's quality by the part before `.minweb.test`, so official-source rules still apply.

What it contains:
- Relevant pages on five policy topics: a 2027 hospital outpatient payment rule, a 2027 physician fee schedule rule, physician shortage projections, a 340B rebate pilot, and hospital price transparency enforcement.
- Planted disagreements: proposed versus final rules, and research sources with different estimates.
- Outdated versions: pages from 2018 and 2019 on the same topics.
- A low-quality vendor page that contradicts the official rule.
- Junk that real search engines return: calendars, dictionaries, slang pages, home pages, a sign-in page and a business directory.

Format: one UTF-8 text file per page in `pages/`. Header lines (`url:`, `title:`, `published:`), a line `---`, then the page text. Search is Scout's built-in stand-in (word-match ranking over titles, addresses and text), so the same query always returns the same results.

Owner: Scout. Data only; the answer key is not published.
